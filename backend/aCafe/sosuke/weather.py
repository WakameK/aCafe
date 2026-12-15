"""
お店のある街の、いまの天気。

来談者の居場所は聞かない。天気は「お店の外」のものとして、決めた場所(既定は東京)を見る。
天気は30分ごとに取り直す。取れなかったら天気なしで返事をする(会話は止めない)。

■ どこから取るか(SOSUKE_WEATHER_PROVIDER)
  jma         気象庁の天気予報(既定)。キー不要。出典(気象庁)を書けば商用でも使える。
              ただし気象庁サイトの表示用データなので、形が予告なく変わることがある
              → 読めなかったら天気なしで続ける。
  open-meteo  Open-Meteo。キー不要で「いまの気温」まで取れるが、無料APIは非商用向け。
  off         天気を渡さない。

■ 商用化したときの安全装置
  SOSUKE_COMMERCIAL=1 にすると、open-meteo を指定していても使わず、気象庁に切り替える。
  (お金をもらうようになったら、この1つを立てれば非商用のAPIを呼ばなくなる)

■ 場所
  SOSUKE_WEATHER_PLACE       AIに伝える地名(既定 "東京")
  SOSUKE_WEATHER_JMA_OFFICE  気象庁の府県予報区コード(既定 130000 = 東京都)
  SOSUKE_WEATHER_JMA_AREA    天気・降水確率を見る一次細分区域(既定 130010 = 東京地方)
  SOSUKE_WEATHER_JMA_POINT   気温を見る地点(既定 44132 = 東京)
  SOSUKE_WEATHER_LAT / LON   open-meteo 用の緯度・経度(既定 35.6812 / 139.7671)
  コードは https://www.jma.go.jp/bosai/common/const/area.json で調べられる。
"""
import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

logger = logging.getLogger(__name__)

CACHE_SECONDS = 30 * 60
FAILURE_RETRY_SECONDS = 5 * 60  # 取れなかったときは、少し間をあけてから取り直す
STALE_LIMIT_SECONDS = 2 * 3600  # 取れなくなっても、2時間以内の天気なら使い続ける

JMA_URL = "https://www.jma.go.jp/bosai/forecast/data/forecast/{office}.json"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# 非商用でしか使えない取り先
NON_COMMERCIAL_PROVIDERS = {"open-meteo"}

# WMO の天気コード → 日本語(open-meteo 用)
WEATHER_CODES = {
    0: "快晴", 1: "晴れ", 2: "晴れときどき曇り", 3: "曇り",
    45: "霧", 48: "霧(霧氷)",
    51: "弱い霧雨", 53: "霧雨", 55: "強い霧雨", 56: "冷たい霧雨", 57: "強い冷たい霧雨",
    61: "小雨", 63: "雨", 65: "強い雨", 66: "冷たい雨", 67: "強い冷たい雨",
    71: "小雪", 73: "雪", 75: "大雪", 77: "霧雪",
    80: "にわか雨", 81: "強いにわか雨", 82: "激しいにわか雨", 85: "にわか雪", 86: "強いにわか雪",
    95: "雷雨", 96: "雷雨(ひょう)", 97: "激しい雷雨", 99: "雷雨(大きなひょう)",
}

# value: 最後に取れた天気 / fetched_at: 取れた時刻 / tried_at: 最後に取りに行った時刻 / provider: どこから取ったか
_cache = {"value": None, "fetched_at": None, "tried_at": None, "provider": None}


def _truthy(name):
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _config():
    return {
        "provider": os.environ.get("SOSUKE_WEATHER_PROVIDER", "jma").strip().lower(),
        "commercial": _truthy("SOSUKE_COMMERCIAL"),
        "place": os.environ.get("SOSUKE_WEATHER_PLACE", "東京"),
        "jma_office": os.environ.get("SOSUKE_WEATHER_JMA_OFFICE", "130000"),
        "jma_area": os.environ.get("SOSUKE_WEATHER_JMA_AREA", "130010"),
        "jma_point": os.environ.get("SOSUKE_WEATHER_JMA_POINT", "44132"),
        "lat": float(os.environ.get("SOSUKE_WEATHER_LAT", "35.6812")),
        "lon": float(os.environ.get("SOSUKE_WEATHER_LON", "139.7671")),
        "tz": os.environ.get("SOSUKE_TIMEZONE", "Asia/Tokyo"),
    }


def effective_provider(conf=None):
    """実際に使う取り先。商用モードでは非商用のAPIを使わない。"""
    conf = conf or _config()
    provider = conf["provider"]
    if conf["commercial"] and provider in NON_COMMERCIAL_PROVIDERS:
        logger.warning("SOSUKE_COMMERCIAL=1 なので %s は使わず、気象庁の天気に切り替えます", provider)
        return "jma"
    return provider


# ------------------------------------------------------------
# 気象庁
# ------------------------------------------------------------
def _find_area(series, code):
    for area in series.get("areas", []):
        if area.get("area", {}).get("code") == code:
            return area
    return None


def _fetch_jma(conf):
    resp = requests.get(JMA_URL.format(office=conf["jma_office"]), timeout=5)
    resp.raise_for_status()
    report = resp.json()[0]  # [0] が今日〜明後日の詳しい予報
    series = report["timeSeries"]
    today = datetime.now(ZoneInfo(conf["tz"])).date()

    def times_today(ts):
        return [i for i, t in enumerate(ts.get("timeDefines", []))
                if datetime.fromisoformat(t).date() == today]

    # 天気: いちばん近い時間帯の天気文
    weather_area = _find_area(series[0], conf["jma_area"])
    if weather_area is None:
        raise KeyError(f"area {conf['jma_area']} not found")
    weather = " ".join(weather_area["weathers"][0].replace("　", " ").split())

    # 降水確率: 今日の残りの時間帯のいちばん高い値
    rain_chance = None
    if len(series) > 1:
        pop_area = _find_area(series[1], conf["jma_area"])
        if pop_area:
            pops = [int(pop_area["pops"][i]) for i in times_today(series[1])
                    if i < len(pop_area["pops"]) and str(pop_area["pops"][i]).isdigit()]
            rain_chance = max(pops) if pops else None

    # 気温: 今日の 0時=最低、9時=最高(発表時刻によっては今日の分が無いので、その時は渡さない)
    t_max = t_min = None
    if len(series) > 2:
        temp_area = _find_area(series[2], conf["jma_point"])
        if temp_area:
            for i in times_today(series[2]):
                value = temp_area["temps"][i] if i < len(temp_area["temps"]) else ""
                if not str(value).lstrip("-").isdigit():
                    continue
                hour = datetime.fromisoformat(series[2]["timeDefines"][i]).hour
                if hour == 0:
                    t_min = int(value)
                elif hour == 9:
                    t_max = int(value)
            if t_min is not None and t_min == t_max:
                t_min = None  # 朝の発表では最高気温が2つ並ぶことがある

    return {
        "place": conf["place"], "weather": weather, "temperature": None,
        "max": t_max, "min": t_min, "rain_chance": rain_chance, "source": "気象庁",
    }


# ------------------------------------------------------------
# Open-Meteo(非商用)
# ------------------------------------------------------------
def _fetch_open_meteo(conf):
    resp = requests.get(
        OPEN_METEO_URL,
        params={
            "latitude": conf["lat"], "longitude": conf["lon"],
            "current": "temperature_2m,weather_code,precipitation",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": conf["tz"], "forecast_days": 1,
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

    def rounded(v):
        return round(v) if v is not None else None

    return {
        "place": conf["place"],
        "weather": WEATHER_CODES.get(int(current["weather_code"]), "不明"),
        "temperature": round(float(current["temperature_2m"])),
        "max": rounded(first("temperature_2m_max")),
        "min": rounded(first("temperature_2m_min")),
        "rain_chance": first("precipitation_probability_max"),
        "source": "Open-Meteo",
    }


FETCHERS = {"jma": _fetch_jma, "open-meteo": _fetch_open_meteo}


# ------------------------------------------------------------
# 取りに行く(30分の控え付き)
# ------------------------------------------------------------
def _usable_cached(now):
    fetched = _cache["fetched_at"]
    if fetched is not None and now - fetched < STALE_LIMIT_SECONDS:
        return _cache["value"]
    return None


def current_weather():
    """いまの天気の dict。取れなければ None。"""
    conf = _config()
    provider = effective_provider(conf)
    fetcher = FETCHERS.get(provider)
    if fetcher is None:  # off や知らない名前
        return None

    # 取り先を切り替えたら、前の取り先の控えは使わない
    if _cache["provider"] != provider:
        reset_cache()
        _cache["provider"] = provider

    now = time.monotonic()
    fetched = _cache["fetched_at"]
    if fetched is not None and now - fetched < CACHE_SECONDS:
        return _cache["value"]
    tried = _cache["tried_at"]
    if tried is not None and now - tried < FAILURE_RETRY_SECONDS:
        return _usable_cached(now)  # 少し前に取りに行って失敗したばかり

    _cache["tried_at"] = now
    try:
        value = fetcher(conf)
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
        logger.info("天気を取れませんでした(天気なしで続けます): %s", exc)
        return _usable_cached(now)
    _cache.update(value=value, fetched_at=now)
    return value


def reset_cache():
    _cache.update(value=None, fetched_at=None, tried_at=None, provider=None)


def weather_note(w):
    """AI に渡す1〜2文。"""
    if not w:
        return ""
    text = f"お店の外({w['place']})はいま{w['weather']}"
    if w.get("temperature") is not None:
        text += f"、{w['temperature']}℃くらい"
    text += "。"
    details = []
    if w.get("max") is not None:
        details.append(f"最高{w['max']}℃")
    if w.get("min") is not None:
        details.append(f"最低{w['min']}℃")
    if w.get("rain_chance") is not None:
        details.append(f"降水確率{int(w['rain_chance'])}%")
    if details:
        text += "今日は" + "・".join(details) + "。"
    text += (
        "地下のお店なので、来た人は外の天気を連れてくる。"
        "天気の話は、あいさつや気づかいに軽く添える程度にし、毎回は言わない。"
    )
    return text
