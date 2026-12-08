"""
彩花のアトリエ: 会話 → 造形物 → 欠片 → 新しい造形物 の流れをまとめたモジュール。

  1. listen_and_craft(): ユーザー本人の発言を拾い、Ollama に「感情の値」とタイトルだけを出させて造形物を作る
  2. break_sculpture(): 造形物を壊す。欠片(色・感情ラベル・形の癖)だけをゴミ箱タンクに残す
  3. fuse_if_full(): タンクが満タンになったら、欠片を混ぜて誰のものでもない新しい造形物を作る

形そのものはフロント(three.js)が params と seed から組み立てる。ここでは数値しか作らない。
"""
import logging
import os
import random
import threading
from collections import Counter

import requests
from django.conf import settings
from django.db import close_old_connections, transaction

from desk.ai_manager import OllamaClient
from desk.models import Message
from sosuke.models import ChatLog

from .models import Fragment, ListeningMark, Sculpture

# ---------------------------------------------------------------------
# 設定(環境変数で変えられる)
# ---------------------------------------------------------------------
TANK_CAPACITY = int(os.environ.get("ATELIER_TANK_CAPACITY", "7"))      # ゴミ箱タンクの容量
LISTEN_THRESHOLD = int(os.environ.get("ATELIER_LISTEN_THRESHOLD", "12"))  # 何回発言したら作品を作るか
LLM_TIMEOUT = int(os.environ.get("ATELIER_LLM_TIMEOUT", "180"))  # CPUだけのOllamaは遅いので長めに待つ
MANUAL_MIN_MESSAGES = 3      # 手動で作ってもらうときに最低限必要な発言数
MAX_MESSAGES_FOR_LLM = 40    # 1作品の素材にする発言の上限
TITLE_MAX = 40
NOTE_MAX = 200

# ---------------------------------------------------------------------
# 感情と色
# ---------------------------------------------------------------------
EMOTIONS = ["sadness", "anger", "anxiety", "loneliness", "joy", "calm"]
EMOTION_LABELS = {
    "sadness": "悲しみ",
    "anger": "怒り",
    "anxiety": "不安",
    "loneliness": "寂しさ",
    "joy": "喜び",
    "calm": "安らぎ",
}
EMOTION_COLORS = {
    "sadness": "#3f6fb5",
    "anger": "#c0392b",
    "anxiety": "#7d6aa8",
    "loneliness": "#8a9bb0",
    "joy": "#f2b33d",
    "calm": "#6fb59a",
}

# LLMが使えないときに欠片の作品につける名前
FALLBACK_FUSED_TITLES = [
    "名前のない夜明け",
    "誰かたちの灯り",
    "寄せ集めの星座",
    "ひとつになった破片",
    "まだ温かい灰",
]


logger = logging.getLogger(__name__)


class CraftError(Exception):
    """彩花が作品を作れなかった理由(画面やログに出す)。"""


def _call_ollama_json(prompt, temperature):
    """
    Ollama にJSONで答えてもらう。失敗したら理由をつけて CraftError を投げる。
    「つながらない」「モデルが無い」「遅すぎる」「JSONで返ってこない」を区別する。
    """
    host = settings.OLLAMA_HOST
    model = settings.OLLAMA_MODEL
    try:
        data, raw = OllamaClient().chat_json(
            [{"role": "user", "content": prompt}], temperature=temperature, timeout=LLM_TIMEOUT
        )
    except requests.exceptions.ConnectionError:
        raise CraftError(f"Ollama({host})につながりません")
    except requests.exceptions.Timeout:
        raise CraftError(f"Ollamaの返事が{LLM_TIMEOUT}秒以内に来ませんでした")
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else "?"
        if status == 404:
            raise CraftError(f"モデル「{model}」がOllamaに入っていません(ollama pull {model})")
        raise CraftError(f"OllamaがHTTP {status}を返しました")
    except Exception as e:  # 想定外のエラーも理由だけは残す
        raise CraftError(f"Ollamaの呼び出しで失敗しました: {e.__class__.__name__}")
    if not data:
        logger.warning("ayaka: JSONとして読めない返事: %s", (raw or "")[:300])
        raise CraftError("返事をJSONとして読めませんでした")
    return data


# =====================================================================
# 数値の整形
# =====================================================================
def _clamp(value, low, high, default):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, v))


def _clean_text(text, max_len):
    text = str(text or "").strip().strip("「」『』\"'")
    return text.replace("\n", " ")[:max_len]


def build_params(raw_emotions, arousal=None, intensity=None):
    """
    LLMの出力(信用しきれない)から、フロントが安心して使えるパラメータを作る。
    すべての値を範囲内に丸め、色はサーバー側で感情から決める。
    """
    raw_emotions = raw_emotions if isinstance(raw_emotions, dict) else {}
    emotions = {e: round(_clamp(raw_emotions.get(e), 0.0, 1.0, 0.0), 3) for e in EMOTIONS}
    if sum(emotions.values()) <= 0:
        emotions["calm"] = 0.5  # 何も読み取れなかったときは静かな形にする

    negative = emotions["sadness"] + emotions["anger"] + emotions["anxiety"] + emotions["loneliness"]
    positive = emotions["joy"] + emotions["calm"]
    total = negative + positive
    valence = round((positive - negative) / total, 3) if total else 0.0

    ranked = sorted(EMOTIONS, key=lambda e: emotions[e], reverse=True)
    palette = [EMOTION_COLORS[e] for e in ranked if emotions[e] > 0.15][:3] or [EMOTION_COLORS[ranked[0]]]

    return {
        "version": 1,
        "emotions": emotions,
        "dominant": ranked[0],
        "valence": valence,
        "arousal": round(_clamp(arousal, 0.0, 1.0, 0.4), 3),
        "intensity": round(_clamp(intensity, 0.0, 1.0, 0.5), 3),
        "palette": palette,
    }


# =====================================================================
# 1. 聴いて、作る
# =====================================================================
def collect_new_messages(user, source):
    """しおり以降の「本人の発言だけ」を古い順に返す。(texts, 最後の発言時刻)"""
    mark = ListeningMark.objects.filter(user=user, source=source).first()
    since = mark.last_heard_at if mark else None

    if source == Sculpture.SOURCE_SOSUKE:
        qs = ChatLog.objects.filter(user=user, role="user")
        text_field = "message"
    else:
        qs = Message.objects.filter(user=user, sender_type=Message.SENDER_HUMAN)
        text_field = "content"

    if since:
        qs = qs.filter(created_at__gt=since)
    rows = list(qs.order_by("-created_at")[:MAX_MESSAGES_FOR_LLM])
    rows.reverse()
    texts = [getattr(r, text_field) for r in rows]
    last_at = rows[-1].created_at if rows else None
    return texts, last_at


def count_new_messages(user, source):
    mark = ListeningMark.objects.filter(user=user, source=source).first()
    if source == Sculpture.SOURCE_SOSUKE:
        qs = ChatLog.objects.filter(user=user, role="user")
    else:
        qs = Message.objects.filter(user=user, sender_type=Message.SENDER_HUMAN)
    if mark:
        qs = qs.filter(created_at__gt=mark.last_heard_at)
    return qs.count()


def ask_ayaka_for_feelings(texts):
    """
    発言をなんとなく聴いて、感情の値・抽象的なタイトル・ひとことメモを返す。
    失敗したら CraftError(作品は作らない。次の機会にもう一度聴く)。
    """
    joined = "\n".join(f"- {t}" for t in texts)
    prompt = f"""あなたは隠れ家の奥にアトリエを持つ造形作家の女性です。
ある人の独り言のような言葉を、細かい意味までは追わずに「なんとなく」聴いて、
そこに漂っている気持ちを抽象的な立体作品にします。

聴こえてきた言葉:
{joined}

次のルールで、JSONだけを出力してください。他の文章は書かないこと。
- emotions: 6つの感情がどれくらい漂っていたか(0.0〜1.0)
- arousal: 気持ちの高ぶり・ざわつき(0.0 静か 〜 1.0 激しい)
- intensity: 気持ちの強さ・重さ(0.0〜1.0)
- title: 作品のタイトル。抽象的で詩的な日本語、20文字以内。
  言葉の中の固有名詞・具体的な出来事・人物は絶対に入れないこと(誰の話か分からないように)
- note: 作家としての短い制作メモ(60文字以内)。相手を評価・否定・説教しないこと

{{
  "emotions": {{"sadness": 0.0, "anger": 0.0, "anxiety": 0.0, "loneliness": 0.0, "joy": 0.0, "calm": 0.0}},
  "arousal": 0.0,
  "intensity": 0.0,
  "title": "...",
  "note": "..."
}}"""
    data = _call_ollama_json(prompt, temperature=0.8)
    if not _clean_text(data.get("title"), TITLE_MAX):
        raise CraftError("返事にタイトルが入っていませんでした")
    return data


def listen_and_craft(user, source, min_messages=1, raise_errors=False):
    """
    本人の新しい発言から造形物を1つ作る。素材が足りない・LLMが失敗したら None。
    raise_errors=True なら、LLMの失敗は CraftError のまま投げる(画面に理由を出すため)。
    """
    texts, last_at = collect_new_messages(user, source)
    if len(texts) < min_messages:
        return None

    try:
        data = ask_ayaka_for_feelings(texts)
    except CraftError as e:
        logger.warning("ayaka: 作品を作れませんでした(user=%s, source=%s): %s", user.pk, source, e)
        if raise_errors:
            raise
        return None

    params = build_params(data.get("emotions"), data.get("arousal"), data.get("intensity"))
    title = _clean_text(data.get("title"), TITLE_MAX)

    with transaction.atomic():
        sculpture = Sculpture.objects.create(
            owner=user,
            source=source,
            status=Sculpture.STATUS_DISPLAYED,
            params=params,
            seed=random.randint(1, 2**31 - 1),
            ayaka_title=title,
            title=title,
            note=_clean_text(data.get("note"), NOTE_MAX),
        )
        ListeningMark.objects.update_or_create(
            user=user, source=source, defaults={"last_heard_at": last_at}
        )
    return sculpture


# ---------------------------------------------------------------------
# 自動で聴く(シグナルから呼ばれる)
# ---------------------------------------------------------------------
_in_flight = set()
_in_flight_lock = threading.Lock()


def run_in_background(func, *args):
    """LLMを待つ処理をリクエストやWebSocketの処理から切り離す。テストではここを差し替える。"""
    def _target():
        try:
            func(*args)
        finally:
            close_old_connections()

    threading.Thread(target=_target, daemon=True).start()


def _craft_job(user_id, source):
    from sosuke.models import Users

    try:
        user = Users.objects.get(pk=user_id)
        listen_and_craft(user, source, min_messages=LISTEN_THRESHOLD)
    finally:
        with _in_flight_lock:
            _in_flight.discard((user_id, source))


def maybe_listen(user, source):
    """新しい発言が溜まっていたら、裏で作品を作り始める。"""
    if count_new_messages(user, source) < LISTEN_THRESHOLD:
        return False
    key = (user.pk, source)
    with _in_flight_lock:
        if key in _in_flight:
            return False
        _in_flight.add(key)
    run_in_background(_craft_job, user.pk, source)
    return True


# =====================================================================
# 2. 壊す
# =====================================================================
def tank_state():
    """タンクの溜まり具合。見せるのは欠片の色だけ(誰のものかは分からない)。"""
    colors = list(Fragment.objects.order_by("created_at").values_list("color", flat=True)[:TANK_CAPACITY])
    return {"count": len(colors), "capacity": TANK_CAPACITY, "colors": colors}


def break_sculpture(sculpture, keep_fragment=True):
    """
    造形物を壊す。keep_fragment なら、色・感情ラベル・形の癖だけを欠片としてタンクに落とす。
    造形物の行(タイトル・別名・メモ・持ち主)はここで完全に消える。
    戻り値: タンクが満タンになって融合を始めたかどうか
    """
    params = sculpture.params or {}
    with transaction.atomic():
        if keep_fragment:
            dominant = params.get("dominant", "calm")
            Fragment.objects.create(
                emotion=dominant if dominant in EMOTIONS else "calm",
                color=EMOTION_COLORS.get(dominant, EMOTION_COLORS["calm"]),
                shape={
                    "intensity": params.get("intensity", 0.5),
                    "arousal": params.get("arousal", 0.4),
                    "valence": params.get("valence", 0.0),
                },
            )
        sculpture.delete()

    if keep_fragment and Fragment.objects.count() >= TANK_CAPACITY:
        run_in_background(fuse_if_full)
        return True
    return False


# =====================================================================
# 3. タンクが満タンになったら、新しいモノを作る
# =====================================================================
def ask_ayaka_for_fused_title(emotion_labels):
    labels = "、".join(emotion_labels)
    prompt = f"""あなたは造形作家の女性です。
誰かが壊していった作品の欠片を集めて、ひとつの新しい作品を作りました。
欠片に残っていた気持ちは「{labels}」でした。誰の欠片かは分かりません。

この新しい作品に、抽象的で詩的な日本語のタイトル(20文字以内)と、
短い制作メモ(60文字以内)をつけてください。JSONだけを出力すること。
{{"title": "...", "note": "..."}}"""
    try:
        data = _call_ollama_json(prompt, temperature=0.9)
    except CraftError as e:
        logger.warning("ayaka: 欠片の作品のタイトルは予備のものを使います: %s", e)
        data = {}
    title = _clean_text((data or {}).get("title"), TITLE_MAX) or random.choice(FALLBACK_FUSED_TITLES)
    note = _clean_text((data or {}).get("note"), NOTE_MAX) or "名前も知らない誰かたちの欠片から。"
    return title, note


def fuse_if_full():
    """
    タンクの欠片(古い順に容量ぶん)を混ぜて、誰のものでもない造形物を作る。
    LLMを待つ間はロックを持たず、最後に欠片を「取り合い」して数が合ったときだけ作品にする。
    """
    peek = list(Fragment.objects.order_by("created_at")[:TANK_CAPACITY])
    if len(peek) < TANK_CAPACITY:
        return None

    title, note = ask_ayaka_for_fused_title([EMOTION_LABELS.get(f.emotion, f.emotion) for f in peek])

    emotion_counts = Counter(f.emotion for f in peek)
    raw_emotions = {e: emotion_counts.get(e, 0) / len(peek) for e in EMOTIONS}
    avg = lambda key, default: sum(f.shape.get(key, default) for f in peek) / len(peek)  # noqa: E731
    params = build_params(raw_emotions, arousal=avg("arousal", 0.4), intensity=avg("intensity", 0.5))
    params["fused"] = True
    params["strata"] = [f.color for f in peek]  # 欠片の色を地層のように重ねる

    ids = [f.pk for f in peek]
    with transaction.atomic():
        deleted, _ = Fragment.objects.filter(pk__in=ids).delete()
        if deleted != len(ids):
            # 別の処理が先に欠片を使った。何もなかったことにする
            transaction.set_rollback(True)
            return None
        return Sculpture.objects.create(
            owner=None,
            source=Sculpture.SOURCE_FUSED,
            status=Sculpture.STATUS_DISPLAYED,
            params=params,
            seed=random.randint(1, 2**31 - 1),
            ayaka_title=title,
            title=title,
            note=note,
            fragment_count=len(ids),
        )

