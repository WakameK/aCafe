"""
学習済みモデル(v4以降)の出力を「読み / 検討 / 返答」の三層に切り分ける。

来談者に見せるのは【返答】だけ。読み・検討は採点画面(開発用)で確認するために残す。
返答の見出しが見つからない出力(三層で学習していないモデルや mock)は、全体を返答として扱う。

見出しの書き方を学習データに合わせて変えたいときは、環境変数
  SOSUKE_LAYER_MARKERS='{"reply": ["【返答】"], "reading": ["【読み】"], "deliberation": ["【検討】"]}'
のように JSON で上書きできる(書かなければ下の DEFAULT_MARKERS)。
"""
import json
import os

DEFAULT_MARKERS = {
    "reading": ["【読み】", "<読み>", "読み:", "読み："],
    "deliberation": ["【検討】", "<検討>", "検討:", "検討："],
    "reply": ["【返答】", "<返答>", "返答:", "返答："],
}
CLOSING_TAGS = ("</読み>", "</検討>", "</返答>")
KEYS = ("reading", "deliberation", "reply")


def load_markers():
    raw = os.environ.get("SOSUKE_LAYER_MARKERS", "")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return {k: list(data.get(k) or DEFAULT_MARKERS[k]) for k in KEYS}
        except json.JSONDecodeError:
            pass
    return DEFAULT_MARKERS


def _clean(text):
    for tag in CLOSING_TAGS:
        text = text.replace(tag, "")
    return text.strip()


def _first_marker(text, candidates):
    """候補の見出しのうち、いちばん前に出てくるものの (位置, 見出し)。無ければ None。"""
    best = None
    for marker in candidates:
        idx = text.find(marker)
        if idx != -1 and (best is None or idx < best[0]):
            best = (idx, marker)
    return best


def split_layers(raw, markers=None):
    """生出力を {"reading", "deliberation", "reply"} に分ける。"""
    markers = markers or load_markers()
    text = (raw or "").strip()

    found = {}
    for key in KEYS:
        hit = _first_marker(text, markers.get(key, []))
        if hit:
            found[key] = hit
    if "reply" not in found:
        return {"reading": "", "deliberation": "", "reply": _clean(text)}

    # 見出しの位置順に並べ、次の見出しまでをその層の中身にする
    ordered = sorted(found.items(), key=lambda kv: kv[1][0])
    result = {key: "" for key in KEYS}
    for i, (key, (pos, marker)) in enumerate(ordered):
        end = ordered[i + 1][1][0] if i + 1 < len(ordered) else len(text)
        result[key] = _clean(text[pos + len(marker):end])
    return result
