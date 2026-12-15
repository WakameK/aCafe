import json
import os

from django.conf import settings
from django.db.models import Avg, Count
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desk.ai_manager import OllamaClient
from desk.services import get_or_create_guest, valid_anon_id
from . import drinks, orders, scoring
from .ai import generate_sosuke_reply
from .crisis import CRISIS_MESSAGE, CRISIS_RESOURCES, detect_suicidal_ideation
from .models import ChatLog, CounterTurn, InformationSheet, Users

MAX_MESSAGE_LENGTH = 2000

SHEET_FIELDS = [
    "severity", "worries", "sleepStatus", "appetiteStatus", "functioning",
    "physicalSymptoms", "mentalSymptoms", "consultationGoal", "duration",
    "mainComplaint", "changesFromBefore", "cues", "timeZone",
    "suicidalIdeation", "questions", "supportNeeded",
]


@csrf_exempt
@require_http_methods(["POST"])
def generate_information_sheet(request, user_id):
    """
    ユーザーとの会話ログから、「次の診察で話そうと思っていたのに忘れそうなこと」を
    整理した下書きを作る。狙いは臨床的な評価書を作ることではなく、ユーザー自身が
    薬のこと・日常の困りごとなどを診察の場で言い忘れないための備忘録。

    出力はあくまで会話から拾えた内容の下書きであり、専門家の診断や評価の代わりには
    ならない。特に suicidalIdeation の項目は、ユーザー自身が診察の場で伝える・
    人間の専門家が内容を確認する、という前提を崩さないこと。
    """
    try:
        user = Users.objects.get(pk=user_id)
    except Users.DoesNotExist:
        return JsonResponse({"error": "user not found"}, status=404)

    logs = ChatLog.objects.filter(user=user).order_by("created_at")
    if not logs.exists():
        return JsonResponse({"error": "no chat logs for this user"}, status=400)

    log_text = "\n".join(f"{log.role}: {log.message}" for log in logs)

    client = OllamaClient()
    prompt = f"""以下は「{user.name}」さんとの会話ログです。
この人が次の診察で「話したかったのに忘れてしまう」ことがないように、
会話の中で語られた薬のこと・日常の困りごと・気になっていることを整理してください。
ログに書かれていない・読み取れない項目は、正直に空文字にしてください(推測で埋めないこと)。

会話ログ:
{log_text}

出力は次のJSON形式のみ。他の文章は付けないでください。
{{
  "severity": <1〜5の整数。困り度、読み取れなければ0>,
  "worries": "...", "sleepStatus": "...", "appetiteStatus": "...",
  "functioning": "...", "physicalSymptoms": "...", "mentalSymptoms": "...",
  "consultationGoal": "...", "duration": "...", "mainComplaint": "...",
  "changesFromBefore": "...", "cues": "...", "timeZone": "...",
  "suicidalIdeation": "...", "questions": "...", "supportNeeded": "..."
}}"""

    data, raw_reply = client.chat_json([{"role": "user", "content": prompt}], temperature=0.3)
    if not data:
        return JsonResponse({"error": "failed to parse model output", "raw": raw_reply}, status=502)

    sheet_kwargs = {field: data.get(field, "") for field in SHEET_FIELDS if field != "severity"}
    try:
        severity = int(data.get("severity", 0) or 0)
    except (TypeError, ValueError):
        severity = 0

    sheet = InformationSheet.objects.create(user_id=user, severity=severity, **sheet_kwargs)

    return JsonResponse(
        {
            "sheet_id": sheet.sheet_id,
            "is_draft": True,
            "note": "これは会話から拾った下書きのメモです。実際の診察では、内容を見ながら自分の言葉で伝えてください。",
            **{field: getattr(sheet, field) for field in SHEET_FIELDS},
        },
        status=201,
    )


@csrf_exempt
@require_http_methods(["POST"])
def chat(request):
    """
    マスター(聡介)との1対1チャット。
    まず一杯頼んでから話す(SOSUKE_REQUIRE_ORDER)。頼んでいなければ 409 と need_order=true を返す。
    ただし希死念慮がうかがえる発言は、頼んでいなくても受け止めて返事をする。
    ユーザーの発言に希死念慮・自殺念慮がうかがえる場合は crisis=true と相談窓口の一覧を返し、
    フロント側でチャット窓の下に表示する。判定はAIではなくキーワード照合で行う(crisis.py)。
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid json"}, status=400)

    anon_id = body.get("anon_id")
    message = (body.get("message") or "").strip()
    if not anon_id:
        return JsonResponse({"error": "anon_id is required"}, status=400)
    if not message:
        return JsonResponse({"error": "message is required"}, status=400)
    if len(message) > MAX_MESSAGE_LENGTH:
        return JsonResponse({"error": "message is too long"}, status=400)

    user = get_or_create_guest(anon_id)
    # 「やけに氷の多いお冷」を頼んでいる間は、言葉にしていなくても希死念慮があるものとして扱う
    order = orders.current_order(user)
    secret = order is not None and drinks.is_secret(order.drink_id)
    crisis = detect_suicidal_ideation(message) or secret

    # まず一杯頼んでから話す。ただし、つらさがうかがえる言葉は、頼んでいなくても必ず受け止める
    if order is None and not crisis and getattr(settings, "SOSUKE_REQUIRE_ORDER", True):
        return JsonResponse(
            {"error": "まずは黒板から一杯どうぞ。話は、それを淹れながら聞きます。", "need_order": True,
             "crisis": False},
            status=409,
        )

    history = list(ChatLog.objects.filter(user=user).order_by("-created_at")[:12])[::-1]
    ChatLog.objects.create(user=user, role="user", message=message)

    trace = {}
    try:
        reply, provider, search_info = generate_sosuke_reply(
            history, message, crisis=crisis, extra_instruction=drinks.ai_instruction(order), trace=trace,
            # 来談者の手元の時刻(おはよう/こんにちは/こんばんはの使い分け用)
            context={"client_time": body.get("client_time"), "tz_offset": body.get("tz_offset")},
        )
    except Exception:
        # AIが落ちていても、窓口の案内だけは必ず返す
        payload = {"error": "AIに接続できませんでした", "crisis": crisis}
        if crisis:
            payload.update({"crisis_message": CRISIS_MESSAGE, "resources": CRISIS_RESOURCES})
        return JsonResponse(payload, status=502)

    ChatLog.objects.create(user=user, role="sosuke", message=reply)

    payload = {"reply": reply, "provider": provider, "crisis": crisis}
    # Ollama が答えたときだけ、採点用に1往復を記録する(mock の返答は学習に使わない)
    if provider == "ollama" and trace:
        turn = scoring.record_turn(user, trace, message, crisis=crisis,
                                   drink_id=order.drink_id if order is not None else "")
        payload["turn"] = scoring.turn_to_dict(turn)
    # 淹れている途中なら、1回話すごとに工程が1つ進む
    if order is not None:
        if orders.advance(order):
            served = drinks.served_line(order.drink_id)
            ChatLog.objects.create(user=user, role="sosuke", message=served)
            payload["served_line"] = served
        payload["order"] = orders.order_to_dict(order)
    if search_info:
        payload["search"] = search_info
    if crisis:
        payload.update({"crisis_message": CRISIS_MESSAGE, "resources": CRISIS_RESOURCES})
    return JsonResponse(payload)


# ========================================================================
# ドリンク(メニューの中身は drinks.py、注文の処理は orders.py)
# ========================================================================

def _body(request):
    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _with_crisis(payload, order):
    """裏メニューを頼んだときは、聞く・聞かないにかかわらず相談窓口を必ず添える。"""
    secret = order is not None and drinks.is_secret(order.drink_id)
    payload["crisis"] = secret
    if secret:
        payload.update({"crisis_message": CRISIS_MESSAGE, "resources": CRISIS_RESOURCES})
    return payload


@require_http_methods(["GET"])
def drink_menu(request):
    """メニュー。裏メニューは secret に分けて返す。"""
    return JsonResponse(drinks.menu())


@csrf_exempt
@require_http_methods(["POST"])
def drink_order(request):
    """
    ドリンクを頼む。body: {anon_id, drink_id, straw?}
    straw は「やけに氷の多いお冷」のときだけ必要(true=聞いてほしい / false=聞かないでほしい)。
    マスターのひとことはAIを使わずに決まった文を返す(AIが落ちていても注文はできるように)。
    """
    body = _body(request)
    if body is None:
        return JsonResponse({"error": "invalid json"}, status=400)
    anon_id = body.get("anon_id")
    if not valid_anon_id(anon_id):
        return JsonResponse({"error": "anon_id is required"}, status=400)

    user = get_or_create_guest(anon_id)
    try:
        order, line = orders.place_order(user, body.get("drink_id"), body.get("straw"))
    except orders.OrderError as e:
        return JsonResponse({"error": e.message}, status=400)

    ChatLog.objects.create(user=user, role="sosuke", message=line)
    payload = {"line": line, "order": orders.order_to_dict(order)}
    return JsonResponse(_with_crisis(payload, order), status=201)


@csrf_exempt
@require_http_methods(["POST"])
def drink_wait(request):
    """話さずに待つ。工程が1つ進む。body: {anon_id}"""
    body = _body(request)
    if body is None:
        return JsonResponse({"error": "invalid json"}, status=400)
    anon_id = body.get("anon_id")
    if not valid_anon_id(anon_id):
        return JsonResponse({"error": "anon_id is required"}, status=400)

    user = get_or_create_guest(anon_id)
    order = orders.current_order(user)
    if order is None or order.status != order.STATUS_BREWING:
        return JsonResponse({"error": "淹れている途中のドリンクはありません。"}, status=409)

    step_name = drinks.get_drink(order.drink_id)["steps"][order.step]
    lines = [drinks.wait_line(step_name)]
    if orders.advance(order):
        lines.append(drinks.served_line(order.drink_id))
    for line in lines:
        ChatLog.objects.create(user=user, role="sosuke", message=line)
    return JsonResponse({"lines": lines, "order": orders.order_to_dict(order)})


@require_http_methods(["GET"])
def drink_current(request):
    """手元にある一杯(本人用)。?anon_id="""
    anon_id = request.GET.get("anon_id")
    if not valid_anon_id(anon_id):
        return JsonResponse({"error": "anon_id is required"}, status=400)
    user = get_or_create_guest(anon_id)
    order = orders.current_order(user)
    return JsonResponse(_with_crisis({"order": orders.order_to_dict(order)}, order))


@csrf_exempt
@require_http_methods(["POST"])
def chat_reset(request):
    """
    カウンターの会話の文脈(マスターが覚えている直近のやりとり)を消して、最初からにする。body: {anon_id}
    採点した記録(CounterTurn)と手元の一杯は残す。開発用バーの「会話をリセット」から呼ぶ。
    """
    body = _body(request)
    if body is None:
        return JsonResponse({"error": "invalid json"}, status=400)
    anon_id = body.get("anon_id")
    if not anon_id:
        return JsonResponse({"error": "anon_id is required"}, status=400)
    user = Users.objects.filter(anon_id=anon_id).order_by("pk").first()
    deleted = ChatLog.objects.filter(user=user).delete()[0] if user else 0
    return JsonResponse({"ok": True, "deleted": deleted})


# ========================================================================
# 採点と学習用の書き出し(中身は scoring.py)
# ========================================================================

@csrf_exempt
@require_http_methods(["PATCH", "POST"])
def turn_feedback(request, turn_id):
    """
    1往復に採点する。body: {anon_id, score(1〜5), ideal(模範解答), comment(なぜダメか)}
    送った項目だけ更新する。本人(同じ anon_id)のターンだけ採点できる。
    """
    body = _body(request)
    if body is None:
        return JsonResponse({"error": "invalid json"}, status=400)
    try:
        turn = CounterTurn.objects.select_related("user").get(pk=turn_id)
    except CounterTurn.DoesNotExist:
        return JsonResponse({"error": "turn not found"}, status=404)
    if not body.get("anon_id") or turn.user.anon_id != body.get("anon_id"):
        return JsonResponse({"error": "not your turn"}, status=403)
    try:
        scoring.apply_feedback(turn, body)
    except scoring.FeedbackError as e:
        return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse(scoring.turn_to_dict(turn))


@require_http_methods(["GET"])
def scoring_choices(request):
    """採点画面の「直す」で検討に差し込む、意図と技法の一覧(prompts/intents.txt・techniques.txt)。"""
    return JsonResponse({"intents": scoring.load_choices("intents"),
                         "techniques": scoring.load_choices("techniques")})


def _export_allowed(request):
    """
    書き出し・集計は全員の会話が見えてしまうので、開発中(DEBUG)か、
    環境変数 SOSUKE_EXPORT_TOKEN と同じ ?token= が付いているときだけ許可する。
    """
    token = os.environ.get("SOSUKE_EXPORT_TOKEN", "")
    if token:
        return request.GET.get("token") == token
    return settings.DEBUG


@require_http_methods(["GET"])
def turns_export(request):
    """
    採点したターンを学習用JSONLで書き出す。
      ?format=sft|dpo|raw   (既定 sft)
      &min_score=4          sftで「そのまま正解にしてよい」点数の下限 / dpoで「直す必要あり」の境目
      &model=sosuke-v5      特定モデルの返答だけ
    例: http://localhost:8000/api/sosuke/turns/export/?format=dpo
    """
    if not _export_allowed(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    fmt = request.GET.get("format", "sft")
    if fmt not in scoring.FORMATS:
        return JsonResponse({"error": "format must be sft, dpo or raw"}, status=400)
    try:
        min_score = int(request.GET.get("min_score", 4))
    except ValueError:
        min_score = 4

    turns = scoring.rated_turns(request.GET.get("model"))
    lines = [json.dumps(r, ensure_ascii=False) for r in scoring.export_records(turns, fmt, min_score)]
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    resp = HttpResponse("\n".join(lines) + ("\n" if lines else ""), content_type="application/jsonl; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="sosuke_{fmt}_{stamp}.jsonl"'
    return resp


@require_http_methods(["GET"])
def turns_stats(request):
    """モデルごとの平均点・採点数(周回で良くなっているかを見る用)。"""
    if not _export_allowed(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    rows = (
        CounterTurn.objects.values("model_name")
        .annotate(turns=Count("id"), rated=Count("score"), avg_score=Avg("score"))
        .order_by("model_name")
    )
    return JsonResponse({"models": [
        {**r, "avg_score": round(r["avg_score"], 2) if r["avg_score"] is not None else None}
        for r in rows
    ]})
