"""
聡介に毎回渡す「いまの状況」: 世界観(prompts/world.md)と、いまの時刻・あいさつ。

- 世界観は prompts/world.md を毎回読む(書き換えたら次の発言から反映。再起動不要)。
  「---」の行があれば、それより下だけを渡す(上はメモ書き用)。
- 時刻は、来談者のブラウザの時計(client_time と tz_offset)があればそれを使う。
  無ければ SOSUKE_TIMEZONE(既定 Asia/Tokyo)の今の時刻。
- 天気は weather.py(お店のある街の天気。既定は気象庁。取れなければ渡さない)。
"""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .weather import current_weather, weather_note

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
WORLD_PATH = PROMPT_DIR / "world.md"

WEEKDAYS = "月火水木金土日"

# (この時刻から, 時間帯の呼び方, あいさつ)
TIME_BANDS = [
    (0, "深夜", "こんばんは"),
    (5, "早朝", "おはようございます"),
    (10, "昼", "こんにちは"),
    (16, "夕方", "こんにちは"),
    (18, "夜", "こんばんは"),
    (23, "深夜", "こんばんは"),
]


def load_world():
    """world.md の中身(--- より下)。無ければ空文字。"""
    try:
        text = WORLD_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    lines = text.splitlines()
    if "---" in (line.strip() for line in lines):
        idx = [line.strip() for line in lines].index("---")
        lines = lines[idx + 1:]
    return "\n".join(lines).strip()


def local_now(client_time=None, tz_offset=None):
    """
    来談者の手元の時刻。
    client_time: ブラウザの new Date().toISOString()(UTC)
    tz_offset:   ブラウザの -new Date().getTimezoneOffset()(分。日本なら 540)
    どちらかが変なら、サーバー側の SOSUKE_TIMEZONE の時刻にする。
    """
    try:
        offset = int(tz_offset)
        if not -14 * 60 <= offset <= 14 * 60:
            raise ValueError
        tz = timezone(timedelta(minutes=offset))
        if client_time:
            parsed = datetime.fromisoformat(str(client_time).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError
            # 手元の時計が大きくずれている(1日以上)なら信じない
            now = datetime.now(timezone.utc)
            if abs((parsed - now).total_seconds()) > 86400:
                raise ValueError
            return parsed.astimezone(tz)
        return datetime.now(tz)
    except (TypeError, ValueError):
        tz_name = os.environ.get("SOSUKE_TIMEZONE", "Asia/Tokyo")
        return datetime.now(ZoneInfo(tz_name))


def time_band(now):
    """(時間帯の呼び方, あいさつ)"""
    band = TIME_BANDS[0]
    for start, name, greeting in TIME_BANDS:
        if now.hour >= start:
            band = (start, name, greeting)
    return band[1], band[2]


def time_note(now):
    band, greeting = time_band(now)
    stamp = f"{now.month}月{now.day}日({WEEKDAYS[now.weekday()]}) {now.hour}時{now.minute:02d}分"
    return (
        f"いまは{stamp}、{band}です。"
        f"あいさつをするなら「{greeting}」。毎回あいさつする必要はなく、来たばかりのときや久しぶりのときだけでよい。"
        + ("夜遅い時間なので、眠れているかをさりげなく気にかけてもよい。" if band == "深夜" else "")
    )


def build_context(client_time=None, tz_offset=None):
    """system に足す「店の世界観」と「いまの時刻」。"""
    parts = []
    world = load_world()
    if world:
        parts.append("【この店の世界観】\n" + world)
    parts.append("【いまの時刻】\n" + time_note(local_now(client_time, tz_offset)))
    weather = weather_note(current_weather())
    if weather:
        parts.append("【外の天気】\n" + weather)
    return "\n\n".join(parts)
