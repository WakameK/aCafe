"""
カウンターの1往復(CounterTurn)の採点と、学習用JSONLへの書き出し。

周回のイメージ:
  聡介と話す → 返答に1〜5点・模範解答・なぜダメかを付ける → JSONLで書き出す
  → ローカルで学習して次のモデル(v6…)を作る → Ollama に入れて SOSUKE_MODEL を変える → また話す
"""
from pathlib import Path

from django.utils import timezone

from .layers import split_layers
from .models import CounterTurn

FORMATS = ("sft", "dpo", "raw")

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


def load_choices(name):
    """prompts/<name>.txt の一覧(1行1つ、#と空行は無視)。毎回読むので書き換えたらすぐ反映。"""
    try:
        lines = (PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def record_turn(user, trace, user_message, crisis=False, drink_id=""):
    """generate_sosuke_reply の trace から1往復を保存する。"""
    return CounterTurn.objects.create(
        user=user,
        model_name=trace.get("model", ""),
        messages=trace.get("messages", []),
        user_message=user_message,
        raw=trace.get("raw", ""),
        reading=trace.get("reading", ""),
        deliberation=trace.get("deliberation", ""),
        reply=trace.get("reply", ""),
        crisis=crisis,
        drink_id=drink_id or "",
    )


def turn_to_dict(turn):
    """画面(採点欄)に返す形。ideal_layers は模範解答を三層に分けたもの(直す欄の初期値用)。"""
    return {
        "turn_id": turn.pk,
        "model": turn.model_name,
        "reading": turn.reading,
        "deliberation": turn.deliberation,
        "reply": turn.reply,
        "raw": turn.raw,
        "ideal_layers": split_layers(turn.ideal) if turn.ideal else None,
        "score": turn.score,
        "ideal": turn.ideal,
        "comment": turn.comment,
    }


class FeedbackError(Exception):
    pass


def apply_feedback(turn, body):
    """送られてきた項目だけ更新する(点数だけ先、模範解答はあとから、もOK)。"""
    if "score" in body:
        score = body["score"]
        if score is not None:
            try:
                score = int(score)
            except (TypeError, ValueError):
                raise FeedbackError("score must be 1-5")
            if not 1 <= score <= 5:
                raise FeedbackError("score must be 1-5")
        turn.score = score
    if "ideal" in body:
        ideal = (body.get("ideal") or "").strip()
        # 生出力から何も変えていなければ(見出しの書き方・改行の違いは無視して)、模範解答としては扱わない
        unchanged = ideal == turn.raw.strip() or split_layers(ideal) == split_layers(turn.raw)
        turn.ideal = "" if unchanged else ideal
    if "comment" in body:
        turn.comment = (body.get("comment") or "").strip()
    turn.rated_at = timezone.now()
    turn.save()
    return turn


def rated_turns(model=None):
    turns = CounterTurn.objects.exclude(score__isnull=True, ideal="")
    if model:
        turns = turns.filter(model_name=model)
    return turns


def corrected_replies(turns):
    """
    {(user_id, そのとき実際に返した返答): 直した返答} の対応表。
    書き出すとき、あとの往復の履歴に残っている「ダメだった返答」を、直した返答に差し替えるのに使う
    (直す前の返答が文脈に残ったままだと、それも一緒に覚えてしまうため)。
    """
    table = {}
    users = {t.user_id for t in turns}
    for t in CounterTurn.objects.filter(user_id__in=users).exclude(ideal=""):
        fixed = split_layers(t.ideal)["reply"]
        if fixed and t.reply:
            table[(t.user_id, t.reply.strip())] = fixed
    return table


def clean_messages(messages, user_id=None, corrections=None):
    """
    学習に使える形に整える。
    - system は先頭に1つだけ
    - 最初の来談者の発言より前のマスターのひとこと(注文の受け答えなど)は落とす
    - 同じ役が続くところ(ドリンクの台詞が続いた、など)は1つにまとめる(user と assistant が交互になるように)
    - 直した返答があれば、履歴の中の返答を差し替える
    """
    corrections = corrections or {}
    systems = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
    out = [{"role": "system", "content": "\n\n".join(systems)}] if systems else []
    seen_user = False
    for m in messages:
        role, content = m.get("role"), (m.get("content") or "").strip()
        if role == "system" or not content:
            continue
        if role == "assistant":
            if not seen_user:
                continue
            content = corrections.get((user_id, content), content)
        else:
            seen_user = True
        if out and out[-1]["role"] == role:
            out[-1] = {"role": role, "content": out[-1]["content"] + "\n" + content}
        else:
            out.append({"role": role, "content": content})
    return out


def export_records(turns, fmt, min_score):
    """
    fmt:
      sft : 教師あり学習用。模範解答があればそれを、無ければ min_score 以上の生出力を正解にする
      dpo : 好み学習用。模範解答(chosen)と生出力(rejected)のペア。模範解答があり min_score 未満のターン
      raw : 全項目(ノートブック側で自由に加工する用。messages は送ったまま、messages_clean は整えたもの)
    sft / dpo の messages は clean_messages で整えてある(交互の会話・直した返答への差し替え)。
    """
    turns = list(turns)
    corrections = corrected_replies(turns)
    for t in turns:
        meta = {"turn_id": t.pk, "model": t.model_name, "score": t.score, "comment": t.comment,
                "crisis": t.crisis, "drink_id": t.drink_id}
        ideal = t.ideal.strip()
        prompt = clean_messages(t.messages, t.user_id, corrections)
        if fmt == "sft":
            if ideal:
                target = ideal
            elif t.score is not None and t.score >= min_score:
                target = t.raw.strip()
            else:
                continue
            yield {"messages": prompt + [{"role": "assistant", "content": target}], **meta}
        elif fmt == "dpo":
            if not ideal or (t.score is not None and t.score >= min_score):
                continue
            yield {"prompt": prompt, "chosen": ideal, "rejected": t.raw.strip(), **meta}
        else:
            yield {**turn_to_dict(t), **meta, "messages": t.messages, "messages_clean": prompt,
                   "user_message": t.user_message, "created_at": t.created_at.isoformat(),
                   "rated_at": t.rated_at.isoformat() if t.rated_at else None}
