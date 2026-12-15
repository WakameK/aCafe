import json
import os

import requests
from django.conf import settings
from django.db.models import Avg, Count
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desk.ai_manager import OllamaClient
from desk.tables import get_or_create_guest
from . import chat_engine
from .models import ChatLog, CounterTurn, InformationSheet, Users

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


# ====================================
# カウンター(マスター聡介)との1対1チャット
# ====================================
@csrf_exempt
@require_http_methods(["GET", "POST", "DELETE"])
def counter_chat(request):
    """
    GET    ?anon_id=...         : 今の会話(ターンごと、採点込み)と最初のひとことを返す
    POST   {anon_id, message}   : 聡介に話しかける。返答と、確認用に読み・検討も返す
    DELETE {anon_id}            : 会話をリセットする(文脈は消えるが、採点したターンは残る)
    """
    if request.method == "GET":
        anon_id = request.GET.get("anon_id")
        body = {}
    else:
        try:
            body = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "invalid json"}, status=400)
        anon_id = body.get("anon_id")
    if not anon_id:
        return JsonResponse({"error": "anon_id is required"}, status=400)

    user = get_or_create_guest(anon_id)

    if request.method == "GET":
        conf = chat_engine.load_settings()
        turns = CounterTurn.objects.filter(user=user, archived=False)
        return JsonResponse({
            "model": conf["model"],
            "opening_line": conf.get("opening_line", ""),
            "turns": [chat_engine.turn_to_dict(t) for t in turns],
        })

    if request.method == "DELETE":
        ChatLog.objects.filter(user=user).delete()
        CounterTurn.objects.filter(user=user, archived=False).update(archived=True)
        return JsonResponse({"ok": True})

    message = (body.get("message") or "").strip()
    if not message:
        return JsonResponse({"error": "message is required"}, status=400)
    if len(message) > 2000:
        return JsonResponse({"error": "message is too long"}, status=400)

    try:
        result = chat_engine.talk(user, message)
    except requests.Timeout:
        return JsonResponse({"error": "モデルの応答が時間切れになりました"}, status=504)
    except requests.HTTPError as e:
        # モデル名の間違い(ollama create していない等)はここに来る
        return JsonResponse({"error": f"Ollamaエラー: {e.response.text[:300]}"}, status=502)
    except requests.RequestException as e:
        return JsonResponse({"error": f"Ollamaに接続できません: {e}"}, status=502)

    return JsonResponse(result, status=201)


@csrf_exempt
@require_http_methods(["PATCH", "POST"])
def turn_feedback(request, turn_id):
    """
    1ターンに採点する。{anon_id, score(1〜5), ideal(模範解答), comment(なぜダメか)}
    送った項目だけ更新する(点数だけ先に付けて、模範解答はあとから、もOK)。
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid json"}, status=400)

    try:
        turn = CounterTurn.objects.select_related("user").get(pk=turn_id)
    except CounterTurn.DoesNotExist:
        return JsonResponse({"error": "turn not found"}, status=404)
    if turn.user.anon_id != body.get("anon_id"):
        return JsonResponse({"error": "not your turn"}, status=403)

    if "score" in body:
        score = body["score"]
        if score is not None:
            try:
                score = int(score)
            except (TypeError, ValueError):
                return JsonResponse({"error": "score must be 1-5"}, status=400)
            if not 1 <= score <= 5:
                return JsonResponse({"error": "score must be 1-5"}, status=400)
        turn.score = score
    if "ideal" in body:
        turn.ideal = (body.get("ideal") or "").strip()
    if "comment" in body:
        turn.comment = (body.get("comment") or "").strip()
    turn.rated_at = timezone.now()
    turn.save()
    return JsonResponse(chat_engine.turn_to_dict(turn))


def _export_allowed(request):
    """
    書き出し・集計は全来談者の会話が見えてしまうので、開発中(DEBUG)か、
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
      &min_score=4          sftで「そのまま正解にしてよい」点数の下限 / dpoで「直す必要あり」とみなす上限の境目
      &model=sosuke-v5      特定モデルの返答だけ
      &rated_only=1         rawで未採点を除く(既定1)
    例: http://localhost:8000/api/sosuke/turns/export/?format=sft
    """
    if not _export_allowed(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    fmt = request.GET.get("format", "sft")
    if fmt not in ("sft", "dpo", "raw"):
        return JsonResponse({"error": "format must be sft, dpo or raw"}, status=400)
    try:
        min_score = int(request.GET.get("min_score", 4))
    except ValueError:
        min_score = 4

    turns = CounterTurn.objects.all()
    if request.GET.get("model"):
        turns = turns.filter(model_name=request.GET["model"])
    if fmt != "raw" or request.GET.get("rated_only", "1") == "1":
        turns = turns.exclude(score__isnull=True, ideal="")

    lines = [json.dumps(r, ensure_ascii=False) for r in chat_engine.export_records(turns, fmt, min_score)]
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
