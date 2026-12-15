"""
お店のある街の、いまの天気(Open-Meteo。APIキー不要)。

来談者の居場所は聞かない。天気は「お店の外」のものとして、決めた場所(既定は東京)を見る。
  SOSUKE_WEATHER_PROVIDER  open-meteo(既定) / off(天気を渡さない)
  SOSUKE_WEATHER_PLACE     画面やAIに伝える地名(既定 "東京")
  SOSUKE_WEATHER_LAT / LON 緯度・経度(既定 35.6812 / 139.7671 = 東京駅あたり)
天気は30分ごとに取り直す。取れなかったら天気なしで返事をする(会話は止めない)。

注意: Open-Meteo の無料APIは非商用向け。サービスとしてお金をもらうようになったら、
商用プランにするか、ほかの天気APIに差し替えること。
"""
import logging
import os
import time

import requests

logger = logging.getLogger(__name__)

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 30 * 60
FAILURE_RETRY_SECONDS = 5 * 60  # 取れなかったときは、少し間をあけてから取り直す

# WMO の天気コード → 日本語
WEATHER_CODES = {
    0: "快晴",
    1: "晴れ",
    2: "晴れときどき曇り",
    3: "曇り",
    45: "霧",
    48: "霧(霧氷)",
    51: "弱い霧雨",
    53: "霧雨",
    55: "強い霧雨",
    56: "冷たい霧雨",
    57: "強い冷たい霧雨",
    61: "小雨",
    63: "雨",
    65: "強い雨",
    66: "冷たい雨",
    67: "強い冷たい雨",
    71: "小雪",
    73: "雪",
    75: "大雪",
    77: "霧雪",
    80: "にわか雨",
    81: "強いにわか雨",
    82: "激しいにわか雨",
    85: "にわか雪",
    86: "強いにわか雪",
    95: "雷雨",
    96: "雷雨(ひょう)",
    97: "激しい雷雨",
    99: "雷雨(大きなひょう)",
}

# value: 最後に取れた天気 / fetched_at: 取れた時刻 / tried_at: 最後に取りに行った時刻
_cache = {"value": None, "fetched_at": None, "tried_at": None}
STALE_LIMIT_SECONDS = 2 * 3600  # 取れなくなっても、2時間以内の天気なら使い続ける


def _config():
    return {
        "provider": os.environ.get("SOSUKE_WEATHER_PROVIDER", "open-meteo"),
        "place": os.environ.get("SOSUKE_WEATHER_PLACE", "東京"),
        "lat": float(os.environ.get("SOSUKE_WEATHER_LAT", "35.6812")),
        "lon": float(os.environ.get("SOSUKE_WEATHER_LON", "139.7671")),
        "tz": os.environ.get("SOSUKE_TIMEZONE", "Asia/Tokyo"),
    }


def _fetch(conf):
    resp = requests.get(
        API_URL,
        params={
            "latitude": conf["lat"],
            "longitude": conf["lon"],
            "current": "temperature_2m,weather_code,precipitation",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": conf["tz"],
            "forecast_days": 1,
        },
        timeout=5,
    )
    resp.raise_for_status()
    data = resp.json()
    current = data["current"]
    daily = data.get("daily", {})

    def first(key):
        values = daily.get(key) or []
        return values[0] if values else None

    return {
        "place": conf["place"],
        "weather": WEATHER_CODES.get(int(current["weather_code"]), "不明"),
        "temperature": round(float(current["temperature_2m"])),
        "precipitation": float(current.get("precipitation") or 0),
        "max": first("temperature_2m_max"),
        "min": first("temperature_2m_min"),
        "rain_chance": first("precipitation_probability_max"),
    }


def _usable_cached(now):
    fetched = _cache["fetched_at"]
    if fetched is not None and now - fetched < STALE_LIMIT_SECONDS:
        return _cache["value"]
    return None


def current_weather():
    """いまの天気の dict。取れなければ None。"""
    conf = _config()
    if conf["provider"] == "off":
        return None
    now = time.monotonic()
    fetched = _cache["fetched_at"]
    if fetched is not None and now - fetched < CACHE_SECONDS:
        return _cache["value"]
    tried = _cache["tried_at"]
    if tried is not None and now - tried < FAILURE_RETRY_SECONDS:
        # 少し前に取りに行って失敗したばかり
        return _usable_cached(now)

    _cache["tried_at"] = now
    try:
        value = _fetch(conf)
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        logger.info("天気を取れませんでした(天気なしで続けます): %s", exc)
        return _usable_cached(now)
    _cache.update(value=value, fetched_at=now)
    return value


def reset_cache():
    """テスト用。"""
    _cache.update(value=None, fetched_at=None, tried_at=None)


def weather_note(w):
    """AI に渡す1〜2文。"""
    if not w:
        return ""
    text = f"お店の外({w['place']})はいま{w['weather']}、{w['temperature']}℃くらい。"
    if w.get("max") is not None and w.get("min") is not None:
        text += f"今日の最高{round(w['max'])}℃・最低{round(w['min'])}℃"
        if w.get("rain_chance") is not None:
            text += f"、降水確率{int(w['rain_chance'])}%"
        text += "。"
    text += (
        "地下のお店なので、来た人は外の天気を連れてくる。"
        "天気の話は、あいさつや気づかいに軽く添える程度にし、毎回は言わない。"
    )
    return text
