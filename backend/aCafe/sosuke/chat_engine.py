"""
カウンター(マスター聡介)との1対1チャットの中身。

- 設定・systemプロンプトは sosuke/prompts/ のファイルから毎回読み込む
  (コードを触らずに調整できるように。再起動も不要)
- 学習済みモデル(v5など)の出力を「読み / 検討 / 返答」の三層に切り分け、
  来談者には【返答】だけを見せる
- 1ターンごとの送信内容・生出力を CounterTurn に保存する
  (画面から点数・模範解答・ダメ出しを付け、JSONLに書き出して次の学習に使う)
"""
import json
import os
from pathlib import Path

import requests
from django.conf import settings

from .models import ChatLog, CounterTurn

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
SETTINGS_PATH = PROMPT_DIR / "settings.json"
SYSTEM_PATH = PROMPT_DIR / "system.txt"

DEFAULTS = {
    "model": "sosuke-v5",
    "temperature": 0.6,
    "top_p": 0.9,
    "num_ctx": 4096,
    "timeout_sec": 180,
    "history_turns": 12,
    "send_system_prompt": True,
    "markers": {
        "reading": ["【読み】"],
        "deliberation": ["【検討】"],
        "reply": ["【返答】"],
    },
    "opening_line": "",
}


def load_settings():
    conf = dict(DEFAULTS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            conf.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    except (OSError, json.JSONDecodeError):
        pass
    # 環境変数があればモデル名だけ上書き(.envで切り替えたいとき用)
    if os.environ.get("SOSUKE_MODEL"):
        conf["model"] = os.environ["SOSUKE_MODEL"]
    return conf


def load_system_prompt():
    try:
        return SYSTEM_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


# ------------------------------------------------------------
# 三層の切り分け
# ------------------------------------------------------------
def _find_marker(text, candidates, start=0):
    """候補の見出しのうち、start以降で最初に出てくるものの (位置, 見出し) を返す。"""
    best = None
    for m in candidates:
        idx = text.find(m, start)
        if idx != -1 and (best is None or idx < best[0]):
            best = (idx, m)
    return best


def split_layers(raw, markers):
    """
    モデルの生出力を {"reading", "deliberation", "reply"} に分ける。
    返答の見出しが無ければ、出力全体を返答として扱う(三層で学習していないモデルでも動くように)。
    """
    text = (raw or "").strip()
    found = {}
    for key in ("reading", "deliberation", "reply"):
        hit = _find_marker(text, markers.get(key, []))
        if hit:
            found[key] = hit

    if "reply" not in found:
        return {"reading": "", "deliberation": "", "reply": _clean(text)}

    # 見出しの位置順に並べて、次の見出しまでを各層の中身にする
    ordered = sorted(found.items(), key=lambda kv: kv[1][0])
    result = {"reading": "", "deliberation": "", "reply": ""}
    for i, (key, (pos, marker)) in enumerate(ordered):
        body_start = pos + len(marker)
        body_end = ordered[i + 1][1][0] if i + 1 < len(ordered) else len(text)
        result[key] = _clean(text[body_start:body_end])
    return result


def _clean(s):
    s = s.strip()
    # <返答>...</返答> 形式の閉じタグを落とす
    for tag in ("</読み>", "</検討>", "</返答>"):
        s = s.replace(tag, "")
    return s.strip()


# ------------------------------------------------------------
# 会話
# ------------------------------------------------------------
def build_messages(user, conf, new_message):
    messages = []
    if conf.get("send_system_prompt"):
        system = load_system_prompt()
        if system:
            messages.append({"role": "system", "content": system})

    limit = max(int(conf.get("history_turns", 12)), 0) * 2
    if limit:
        recent = list(ChatLog.objects.filter(user=user).order_by("-created_at")[:limit])
        for log in reversed(recent):
            role = "user" if log.role == "user" else "assistant"
            # 履歴には【返答】だけを入れる(本番で来談者が見ている会話と同じ形)
            messages.append({"role": role, "content": log.message})

    messages.append({"role": "user", "content": new_message})
    return messages


def call_ollama(messages, conf):
    resp = requests.post(
        f"{settings.OLLAMA_HOST}/api/chat",
        json={
            "model": conf["model"],
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": conf["temperature"],
                "top_p": conf["top_p"],
                "num_ctx": conf["num_ctx"],
            },
        },
        timeout=conf["timeout_sec"],
    )
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def talk(user, message):
    """来談者の発言を受けて聡介の返答を作り、ChatLogに保存して返す。"""
    conf = load_settings()
    messages = build_messages(user, conf, message)
    raw = call_ollama(messages, conf)
    layers = split_layers(raw, conf.get("markers", {}))
    reply = layers["reply"] or "……"

    ChatLog.objects.create(user=user, role="user", message=message)
    ChatLog.objects.create(user=user, role="sosuke", message=reply)

    turn = CounterTurn.objects.create(
        user=user,
        model_name=conf["model"],
        temperature=conf["temperature"],
        messages=messages,
        user_message=message,
        raw=raw,
        reading=layers["reading"],
        deliberation=layers["deliberation"],
        reply=reply,
    )
    return turn_to_dict(turn)


def turn_to_dict(turn):
    return {
        "turn_id": turn.pk,
        "model": turn.model_name,
        "user_message": turn.user_message,
        "reading": turn.reading,
        "deliberation": turn.deliberation,
        "reply": turn.reply,
        "raw": turn.raw,
        "score": turn.score,
        "ideal": turn.ideal,
        "comment": turn.comment,
    }


# ------------------------------------------------------------
# 学習用の書き出し
# ------------------------------------------------------------
def export_records(turns, fmt, min_score):
    """
    fmt:
      raw : 全部の項目をそのまま(ノートブック側で自由に加工する用)
      sft : 教師あり学習用。模範解答があればそれを、無ければ min_score 以上の生出力を正解にする
      dpo : 好み学習用。模範解答(chosen)と生出力(rejected)のペア。模範解答があり点数が低いターンだけ
    """
    for t in turns:
        prompt = t.messages
        if fmt == "raw":
            yield {**turn_to_dict(t), "messages": prompt, "temperature": t.temperature,
                   "created_at": t.created_at.isoformat(),
                   "rated_at": t.rated_at.isoformat() if t.rated_at else None}
        elif fmt == "sft":
            if t.ideal.strip():
                target = t.ideal.strip()
            elif t.score is not None and t.score >= min_score:
                target = t.raw.strip()
            else:
                continue
            yield {"messages": prompt + [{"role": "assistant", "content": target}],
                   "score": t.score, "comment": t.comment, "turn_id": t.pk, "model": t.model_name}
        elif fmt == "dpo":
            if not t.ideal.strip() or (t.score is not None and t.score >= min_score):
                continue
            yield {"prompt": prompt, "chosen": t.ideal.strip(), "rejected": t.raw.strip(),
                   "score": t.score, "comment": t.comment, "turn_id": t.pk, "model": t.model_name}
