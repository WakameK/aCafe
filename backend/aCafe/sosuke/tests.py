import json
import os

from django.test import TestCase, override_settings

# テスト中は外の天気APIを呼ばない(天気のテストは WeatherTests でモックする)
os.environ["SOSUKE_WEATHER_PROVIDER"] = "off"

from .crisis import detect_suicidal_ideation
from .models import ChatLog


class CrisisDetectionTests(TestCase):
    def test_detects_common_expressions(self):
        for text in ["もう死にたい", "消えたい…", "自殺を考えてる", "生きてる意味がない",
                     "死 に た い", "ﾘｽｶしちゃった", "I want to die"]:
            with self.subTest(text=text):
                self.assertTrue(detect_suicidal_ideation(text))

    def test_ignores_ordinary_text(self):
        for text in ["今日はコーヒーが美味しい", "眠れなくて困ってる", "死角になってた"]:
            with self.subTest(text=text):
                self.assertFalse(detect_suicidal_ideation(text))


@override_settings(SOSUKE_AI_PROVIDER="mock", SOSUKE_REQUIRE_ORDER=False)
class ChatViewTests(TestCase):
    def post(self, body):
        return self.client.post("/api/sosuke/chat/", data=json.dumps(body), content_type="application/json")

    def test_normal_message(self):
        res = self.post({"anon_id": "test-anon", "message": "こんにちは"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["reply"])
        self.assertFalse(data["crisis"])
        self.assertNotIn("resources", data)
        self.assertEqual(ChatLog.objects.count(), 2)

    def test_crisis_message_returns_resources(self):
        res = self.post({"anon_id": "test-anon", "message": "もう消えたい"})
        data = res.json()
        self.assertTrue(data["crisis"])
        self.assertTrue(any(r.get("tel") == "0570-064-556" for r in data["resources"]))

    def test_requires_fields(self):
        self.assertEqual(self.post({"message": "hi"}).status_code, 400)
        self.assertEqual(self.post({"anon_id": "a"}).status_code, 400)


@override_settings(SOSUKE_AI_PROVIDER="auto", OLLAMA_HOST="http://127.0.0.1:1", SOSUKE_TIMEOUT=2,
                   SOSUKE_REQUIRE_ORDER=False)
class AutoFallbackTests(TestCase):
    def test_falls_back_to_mock_when_ollama_is_down(self):
        res = self.client.post(
            "/api/sosuke/chat/",
            data=json.dumps({"anon_id": "fallback", "message": "死にたい"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["provider"], "mock")
        self.assertTrue(data["crisis"])
        self.assertTrue(data["resources"])


# ===== マスターの調べもの(Web検索) =====
from unittest import mock

from . import ai as sosuke_ai
from .search import sanitize_query, web_search


class _FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


SEARXNG_DATA = {
    "infoboxes": [{"infobox": "推し", "content": "人に薦めたいほど好きな人や物のこと。",
                   "urls": [{"url": "https://ja.wikipedia.org/wiki/推し"}]}],
    "results": [
        {"title": "推し活とは", "url": "https://example.com/oshi", "content": "推しを応援する活動のこと。"},
        {"title": "本文なし", "url": "https://example.com/empty", "content": ""},
        {"title": "危ないURL", "url": "javascript:alert(1)", "content": "xxx"},
    ],
}


@override_settings(WEB_SEARCH_PROVIDER="searxng", SEARXNG_URL="http://searxng.test:8080")
class WebSearchTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_sanitize_removes_personal_info(self):
        q = sanitize_query("山田 taro@example.com 090-1234-5678 推し活")
        self.assertNotIn("@", q)
        self.assertNotIn("1234", q)
        self.assertIn("推し活", q)
        self.assertLessEqual(len(sanitize_query("あ" * 200)), 50)

    def test_parses_results_and_skips_bad_ones(self):
        with mock.patch("sosuke.search.requests.get", return_value=_FakeResponse(SEARXNG_DATA)) as get:
            results = web_search("推し活 意味")
        self.assertEqual(get.call_args.kwargs["params"]["format"], "json")
        self.assertEqual([r["url"] for r in results],
                         ["https://ja.wikipedia.org/wiki/推し", "https://example.com/oshi"])

    def test_failure_returns_empty(self):
        import requests
        with mock.patch("sosuke.search.requests.get", side_effect=requests.ConnectionError("down")):
            self.assertEqual(web_search("推し活"), [])

    @override_settings(WEB_SEARCH_PROVIDER="off")
    def test_off_does_not_search(self):
        with mock.patch("sosuke.search.requests.get") as get:
            self.assertEqual(web_search("推し活"), [])
        get.assert_not_called()


@override_settings(SOSUKE_AI_PROVIDER="ollama", WEB_SEARCH_PROVIDER="searxng", SOSUKE_MODEL="", SOSUKE_REQUIRE_ORDER=False)
class SosukeSearchFlowTests(TestCase):
    def post(self, message):
        return self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": "s", "message": message}),
                                content_type="application/json")

    def test_searches_and_passes_note_to_reply(self):
        with mock.patch.object(sosuke_ai.OllamaClient, "chat_json",
                               return_value=({"search": True, "query": "推し活 意味"}, "")), \
             mock.patch.object(sosuke_ai, "web_search", return_value=[
                 {"title": "推し活とは", "url": "https://example.com/oshi", "content": "推しを応援する活動。"}]), \
             mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value="推し活、いいですね。") as chat:
            res = self.post("最近推し活にハマってて")
        data = res.json()
        self.assertEqual(data["reply"], "推し活、いいですね。")
        self.assertEqual(data["search"]["query"], "推し活 意味")
        self.assertEqual(data["search"]["sources"][0]["url"], "https://example.com/oshi")
        last_user = chat.call_args.args[0][-1]["content"]
        self.assertIn("推しを応援する活動。", last_user)
        # 保存されるログには検索メモを混ぜない
        self.assertEqual(ChatLog.objects.filter(role="user").get().message, "最近推し活にハマってて")

    def test_no_search_when_not_needed(self):
        with mock.patch.object(sosuke_ai.OllamaClient, "chat_json", return_value=({"search": False}, "")), \
             mock.patch.object(sosuke_ai, "web_search") as search, \
             mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value="そうでしたか。"):
            data = self.post("今日はちょっと疲れました").json()
        search.assert_not_called()
        self.assertNotIn("search", data)

    def test_no_search_in_crisis(self):
        with mock.patch.object(sosuke_ai.OllamaClient, "chat_json") as decide, \
             mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value="話してくれてありがとう。"):
            data = self.post("もう消えたい").json()
        decide.assert_not_called()
        self.assertTrue(data["crisis"])


# ========================================================================
# ドリンク(drinks.py / orders.py)
# ========================================================================
from desk.models import DrinkGift, Room  # noqa: E402
from desk.services import enter  # noqa: E402

from . import drinks  # noqa: E402
from .models import DrinkOrder, Users  # noqa: E402

ANON = "drinker001"


@override_settings(SOSUKE_AI_PROVIDER="mock")
class DrinkOrderTests(TestCase):
    def post(self, path, body):
        return self.client.post(path, data=json.dumps(body), content_type="application/json")

    def order(self, drink_id, **extra):
        return self.post("/api/sosuke/drinks/order/", {"anon_id": ANON, "drink_id": drink_id, **extra})

    def chat(self, message="こんばんは"):
        return self.post("/api/sosuke/chat/", {"anon_id": ANON, "message": message})

    def test_menu_separates_the_secret_menu(self):
        data = self.client.get("/api/sosuke/drinks/").json()
        ids = [d["id"] for d in data["drinks"]]
        self.assertIn("coffee", ids)
        self.assertNotIn(drinks.ICE_WATER_ID, ids)
        self.assertEqual(data["secret"][0]["id"], drinks.ICE_WATER_ID)
        self.assertIn("straw_choices", data["secret"][0])

    def test_unknown_drink_and_bad_anon_id(self):
        self.assertEqual(self.order("dragon-blood").status_code, 400)
        res = self.post("/api/sosuke/drinks/order/", {"anon_id": "x", "drink_id": "coffee"})
        self.assertEqual(res.status_code, 400)

    def test_each_message_advances_one_step_until_served(self):
        res = self.order("lemonade")  # 工程は2つ
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["order"]["status"], "brewing")
        self.assertFalse(data["crisis"])

        first = self.chat().json()
        self.assertEqual(first["order"]["status"], "brewing")
        self.assertNotIn("served_line", first)

        second = self.chat("ありがとう").json()
        self.assertEqual(second["order"]["status"], "served")
        self.assertIn("レモネード", second["served_line"])
        self.assertTrue(second["order"]["can_offer"])

        # 出来上がったあとは、話しても工程は進まない
        third = self.chat("おいしい").json()
        self.assertEqual(third["order"]["step"], 2)

    def test_waiting_advances_without_talking(self):
        self.order("hotmilk")  # 工程は2つ
        first = self.post("/api/sosuke/drinks/wait/", {"anon_id": ANON}).json()
        self.assertEqual(len(first["lines"]), 1)
        second = self.post("/api/sosuke/drinks/wait/", {"anon_id": ANON}).json()
        self.assertEqual(second["order"]["status"], "served")
        self.assertEqual(len(second["lines"]), 2)
        # もう淹れているものはない
        self.assertEqual(self.post("/api/sosuke/drinks/wait/", {"anon_id": ANON}).status_code, 409)

    def test_water_is_served_at_once(self):
        data = self.order("water").json()
        self.assertEqual(data["order"]["status"], "served")

    def test_ice_water_needs_a_straw_choice(self):
        self.assertEqual(self.order(drinks.ICE_WATER_ID).status_code, 400)
        self.assertEqual(self.order(drinks.ICE_WATER_ID, straw="yes").status_code, 400)

    def test_ice_water_always_shows_resources_even_without_a_straw(self):
        for straw in (True, False):
            with self.subTest(straw=straw):
                data = self.order(drinks.ICE_WATER_ID, straw=straw).json()
                self.assertTrue(data["crisis"])
                self.assertTrue(data["resources"])
                self.assertEqual(data["order"]["status"], "served")
                self.assertEqual(data["order"]["straw"], straw)

        # 言葉にしていなくても、頼んでいる間のチャットは窓口つき
        data = self.chat("今日は寒いね").json()
        self.assertTrue(data["crisis"])
        self.assertTrue(data["resources"])

    def test_ice_water_looks_like_plain_water_from_outside(self):
        self.order(drinks.ICE_WATER_ID, straw=False)
        order = DrinkOrder.objects.get()
        self.assertEqual(drinks.public_drink(order.drink_id)["id"], "water")
        current = self.client.get(f"/api/sosuke/drinks/current/?anon_id={ANON}").json()
        self.assertEqual(current["order"]["public_drink"]["name"], "お冷や")

    def test_instruction_matches_the_straw(self):
        user = Users.objects.create(anon_id="straw00001", name="s")
        with_straw = DrinkOrder.objects.create(user=user, drink_id=drinks.ICE_WATER_ID, straw=True, status="served")
        without = DrinkOrder.objects.create(user=user, drink_id=drinks.ICE_WATER_ID, straw=False, status="served")
        self.assertIn("聴いて", drinks.ai_instruction(with_straw))
        self.assertIn("質問しないで", drinks.ai_instruction(without))

    def test_new_order_replaces_the_old_one(self):
        self.order("coffee")
        self.order("water")
        current = self.client.get(f"/api/sosuke/drinks/current/?anon_id={ANON}").json()
        self.assertEqual(current["order"]["drink"]["id"], "water")


class DrinkOfferingTests(TestCase):
    def post(self, path, body):
        return self.client.post(path, data=json.dumps(body), content_type="application/json")

    def setUp(self):
        self.user = Users.objects.create(anon_id=ANON, name="のむ人")
        self.room = Room.objects.create(name="焚火", kind=Room.KIND_USER, fire_level=0.2)
        enter(self.room.pk, self.user, "ch-drink")
        self.url = f"/api/desk/fires/{self.room.pk}/gifts/"

    def test_cannot_offer_without_a_served_drink(self):
        self.assertEqual(self.post(self.url, {"anon_id": ANON, "drink": True}).status_code, 409)
        DrinkOrder.objects.create(user=self.user, drink_id="coffee", status="brewing")
        self.assertEqual(self.post(self.url, {"anon_id": ANON, "drink": True}).status_code, 409)

    def test_offer_once_and_feed_the_fire_more_than_a_gift(self):
        DrinkOrder.objects.create(user=self.user, drink_id="cocoa", status="served")
        res = self.post(self.url, {"anon_id": ANON, "drink": True})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["gift"]["item"], "ココア")
        self.assertGreater(res.json()["fire"]["level"], 0.4)
        # 1杯につき1回だけ
        self.assertEqual(self.post(self.url, {"anon_id": ANON, "drink": True}).status_code, 409)

    def test_ice_water_is_offered_as_plain_water(self):
        DrinkOrder.objects.create(user=self.user, drink_id=drinks.ICE_WATER_ID, straw=True, status="served")
        join = self.post(f"/api/desk/fires/{self.room.pk}/join/", {"anon_id": ANON}).json()
        self.assertEqual(join["my_drink"]["name"], "お冷や")
        self.post(self.url, {"anon_id": ANON, "drink": True})
        gift = DrinkGift.objects.get()
        self.assertEqual(gift.item_name, "お冷や")
        self.assertNotIn("氷", gift.message)


# ========================================================================
# 三層の切り分け(layers.py)と採点(scoring.py)
# ========================================================================
from .layers import split_layers  # noqa: E402
from .models import CounterTurn  # noqa: E402

THREE_LAYERS = "【読み】疲れが透ける\n【検討】言葉を1つ拾う\n【返答】疲れた、ですか。"


class SplitLayersTests(TestCase):
    def test_splits_three_layers(self):
        self.assertEqual(split_layers(THREE_LAYERS),
                         {"reading": "疲れが透ける", "deliberation": "言葉を1つ拾う", "reply": "疲れた、ですか。"})

    def test_plain_text_is_all_reply(self):
        self.assertEqual(split_layers("そうでしたか。")["reply"], "そうでしたか。")

    def test_tag_style(self):
        out = split_layers("<読み>a</読み><返答>b</返答>")
        self.assertEqual((out["reading"], out["reply"]), ("a", "b"))


@override_settings(SOSUKE_AI_PROVIDER="ollama", WEB_SEARCH_PROVIDER="off", SOSUKE_MODEL="sosuke-v5", DEBUG=True,
                   SOSUKE_REQUIRE_ORDER=False)
class ScoringTests(TestCase):
    ANON = "scorer001"

    def talk(self, message, raw=THREE_LAYERS):
        with mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value=raw), \
             mock.patch.object(sosuke_ai, "model_system_prompt", return_value="あなたは聡介です。"):
            return self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": self.ANON, "message": message}),
                                    content_type="application/json").json()

    def feedback(self, turn_id, body, anon=None):
        return self.client.patch(f"/api/sosuke/turns/{turn_id}/feedback/",
                                 data=json.dumps({"anon_id": anon or self.ANON, **body}),
                                 content_type="application/json")

    def test_reply_shows_only_the_reply_and_records_the_turn(self):
        data = self.talk("仕事で疲れた")
        self.assertEqual(data["reply"], "疲れた、ですか。")
        self.assertEqual(data["turn"]["reading"], "疲れが透ける")
        turn = CounterTurn.objects.get()
        self.assertEqual(turn.model_name, "sosuke-v5")
        self.assertEqual(turn.raw, THREE_LAYERS)
        # 履歴(次のターンの文脈)には返答だけが残る
        self.assertEqual(ChatLog.objects.filter(role="sosuke").get().message, "疲れた、ですか。")

    def test_mock_replies_are_not_recorded(self):
        with override_settings(SOSUKE_AI_PROVIDER="mock"):
            data = self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": self.ANON, "message": "こんにちは"}),
                                    content_type="application/json").json()
        self.assertNotIn("turn", data)
        self.assertFalse(CounterTurn.objects.exists())

    def test_feedback_rules(self):
        turn_id = self.talk("仕事で疲れた")["turn"]["turn_id"]
        self.assertEqual(self.feedback(turn_id, {"score": 5}).json()["score"], 5)
        self.assertEqual(self.feedback(turn_id, {"score": 9}).status_code, 400)
        self.assertEqual(self.feedback(turn_id, {"score": 1}, anon="someone-else").status_code, 403)
        # 生出力のまま送られた模範解答は無視する
        self.assertEqual(self.feedback(turn_id, {"ideal": THREE_LAYERS}).json()["ideal"], "")

    def test_export_formats(self):
        good = self.talk("仕事で疲れた")["turn"]["turn_id"]
        bad = self.talk("もう何もしたくない")["turn"]["turn_id"]
        self.talk("未採点のまま")
        self.feedback(good, {"score": 5})
        self.feedback(bad, {"score": 2, "ideal": "【読み】x\n【検討】y\n【返答】何もしたくない。", "comment": "繰り返し"})

        sft = [json.loads(l) for l in self.client.get("/api/sosuke/turns/export/?format=sft").content.decode().splitlines()]
        self.assertEqual(len(sft), 2)
        self.assertEqual(sft[0]["messages"][-1], {"role": "assistant", "content": THREE_LAYERS})

        dpo = [json.loads(l) for l in self.client.get("/api/sosuke/turns/export/?format=dpo").content.decode().splitlines()]
        self.assertEqual(len(dpo), 1)
        self.assertEqual(dpo[0]["rejected"], THREE_LAYERS)
        self.assertEqual(dpo[0]["comment"], "繰り返し")

        stats = self.client.get("/api/sosuke/turns/stats/").json()["models"][0]
        self.assertEqual((stats["turns"], stats["rated"], stats["avg_score"]), (3, 2, 3.5))

    @override_settings(DEBUG=False)
    def test_export_is_closed_in_production(self):
        self.assertEqual(self.client.get("/api/sosuke/turns/export/").status_code, 403)
        self.assertEqual(self.client.get("/api/sosuke/turns/stats/").status_code, 403)


# ========================================================================
# 世界観・時刻・天気(context.py / weather.py)と、system のまとめ方
# ========================================================================
from datetime import datetime, timedelta, timezone  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import requests  # noqa: E402

from . import context as sosuke_context  # noqa: E402
from . import weather as sosuke_weather  # noqa: E402


class TimeContextTests(TestCase):
    def test_greeting_by_hour(self):
        jst = timezone(timedelta(hours=9))
        cases = {7: "おはようございます", 13: "こんにちは", 20: "こんばんは", 2: "こんばんは"}
        for hour, greeting in cases.items():
            self.assertEqual(sosuke_context.time_band(datetime(2026, 12, 15, hour, tzinfo=jst))[1], greeting)

    def test_uses_browser_clock(self):
        utc_now = datetime.now(timezone.utc)
        local = sosuke_context.local_now(utc_now.isoformat().replace("+00:00", "Z"), 540)
        self.assertEqual(local.utcoffset(), timedelta(hours=9))
        self.assertEqual(local.hour, (utc_now + timedelta(hours=9)).hour)

    def test_bad_browser_clock_falls_back(self):
        far = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        self.assertIsNotNone(sosuke_context.local_now(far, 540))
        self.assertIsNotNone(sosuke_context.local_now("nonsense", "x"))

    def test_world_file_only_below_separator(self):
        world = sosuke_context.load_world()
        self.assertIn("地下街", world)
        self.assertNotIn("モデルには渡さない", world)


OPEN_METEO = {
    "current": {"temperature_2m": 8.4, "weather_code": 61, "precipitation": 0.5},
    "daily": {"temperature_2m_max": [11.2], "temperature_2m_min": [3.9], "precipitation_probability_max": [70]},
}


class WeatherTests(TestCase):
    def setUp(self):
        sosuke_weather.reset_cache()

    def tearDown(self):
        sosuke_weather.reset_cache()

    def test_weather_note(self):
        with mock.patch.dict(os.environ, {"SOSUKE_WEATHER_PROVIDER": "open-meteo"}), \
             mock.patch("sosuke.weather.requests.get", return_value=_FakeResponse(OPEN_METEO)) as get:
            w = sosuke_weather.current_weather()
            sosuke_weather.current_weather()  # 2回目は控えを使う
        self.assertEqual(get.call_count, 1)
        note = sosuke_weather.weather_note(w)
        self.assertIn("小雨", note)
        self.assertIn("8℃", note)
        self.assertIn("降水確率70%", note)

    def test_failure_means_no_weather(self):
        with mock.patch.dict(os.environ, {"SOSUKE_WEATHER_PROVIDER": "open-meteo"}), \
             mock.patch("sosuke.weather.requests.get", side_effect=requests.ConnectionError("down")):
            self.assertIsNone(sosuke_weather.current_weather())
        self.assertEqual(sosuke_weather.weather_note(None), "")

    def test_off(self):
        with mock.patch("sosuke.weather.requests.get") as get:
            self.assertIsNone(sosuke_weather.current_weather())
        get.assert_not_called()

    def jma_data(self):
        """気象庁の forecast/130000.json と同じ形(今日の日付で作る)。"""
        jst = ZoneInfo("Asia/Tokyo")
        today = datetime.now(jst).date().isoformat()
        tomorrow = (datetime.now(jst) + timedelta(days=1)).date().isoformat()
        return [{
            "publishingOffice": "気象庁",
            "timeSeries": [
                {"timeDefines": [f"{today}T05:00:00+09:00", f"{tomorrow}T00:00:00+09:00"],
                 "areas": [{"area": {"name": "東京地方", "code": "130010"},
                            "weathers": ["雨　夜のはじめ頃　くもり", "晴れ"]}]},
                {"timeDefines": [f"{today}T12:00:00+09:00", f"{today}T18:00:00+09:00",
                                 f"{tomorrow}T00:00:00+09:00"],
                 "areas": [{"area": {"name": "東京地方", "code": "130010"}, "pops": ["50", "30", "10"]}]},
                {"timeDefines": [f"{today}T00:00:00+09:00", f"{today}T09:00:00+09:00"],
                 "areas": [{"area": {"name": "東京", "code": "44132"}, "temps": ["4", "11"]}]},
            ],
        }]

    def test_jma_is_the_default(self):
        with mock.patch.dict(os.environ, {"SOSUKE_WEATHER_PROVIDER": "jma"}), \
             mock.patch("sosuke.weather.requests.get", return_value=_FakeResponse(self.jma_data())) as get:
            w = sosuke_weather.current_weather()
        self.assertIn("jma.go.jp", get.call_args.args[0])
        self.assertEqual((w["weather"], w["max"], w["min"], w["rain_chance"]), ("雨 夜のはじめ頃 くもり", 11, 4, 50))
        note = sosuke_weather.weather_note(w)
        self.assertIn("最高11℃・最低4℃・降水確率50%", note)

    def test_jma_format_change_means_no_weather(self):
        with mock.patch.dict(os.environ, {"SOSUKE_WEATHER_PROVIDER": "jma"}), \
             mock.patch("sosuke.weather.requests.get", return_value=_FakeResponse([{"timeSeries": []}])):
            self.assertIsNone(sosuke_weather.current_weather())

    def test_commercial_mode_never_calls_open_meteo(self):
        env = {"SOSUKE_WEATHER_PROVIDER": "open-meteo", "SOSUKE_COMMERCIAL": "1"}
        with mock.patch.dict(os.environ, env), \
             mock.patch("sosuke.weather.requests.get", return_value=_FakeResponse(self.jma_data())) as get:
            w = sosuke_weather.current_weather()
        self.assertIn("jma.go.jp", get.call_args.args[0])
        self.assertEqual(w["source"], "気象庁")


@override_settings(SOSUKE_AI_PROVIDER="ollama", WEB_SEARCH_PROVIDER="off", SOSUKE_MODEL="sosuke-v5",
                   SOSUKE_REQUIRE_ORDER=False)
class SystemPromptTests(TestCase):
    def post(self, body):
        return self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": "sys001", **body}),
                                content_type="application/json")

    def test_persona_world_and_time_go_into_one_system(self):
        with mock.patch.object(sosuke_ai, "model_system_prompt", return_value="あなたは茅根聡介です。"), \
             mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value="こんばんは。") as chat:
            evening = datetime.now(timezone.utc).replace(hour=11, minute=0)  # JST 20時
            if abs((evening - datetime.now(timezone.utc)).total_seconds()) > 86400:
                evening = datetime.now(timezone.utc)
            self.post({"message": "どうも", "client_time": evening.isoformat(), "tz_offset": 540})
        messages = chat.call_args.args[0]
        self.assertEqual(sum(m["role"] == "system" for m in messages), 1)
        system = messages[0]["content"]
        self.assertTrue(system.startswith("あなたは茅根聡介です。"))
        self.assertIn("【この店の世界観】", system)
        self.assertIn("【いまの時刻】", system)
        self.assertIn("こんばんは", system)

    def test_falls_back_to_simple_persona_when_model_system_is_unreadable(self):
        with mock.patch.object(sosuke_ai, "model_system_prompt", return_value=""), \
             mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value="はい。") as chat:
            self.post({"message": "どうも"})
        self.assertIn("茅根聡介", chat.call_args.args[0][0]["content"])

    def test_choices_lists(self):
        data = self.client.get("/api/sosuke/turns/choices/").json()
        self.assertIn("感情の反射", data["techniques"])
        self.assertTrue(all(not c.startswith("#") for c in data["intents"]))


# ========================================================================
# まず一杯頼んでから話す(SOSUKE_REQUIRE_ORDER)
# ========================================================================
@override_settings(SOSUKE_AI_PROVIDER="mock", SOSUKE_REQUIRE_ORDER=True)
class OrderRequiredTests(TestCase):
    ANON = "orderfirst01"

    def chat(self, message):
        return self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": self.ANON, "message": message}),
                                content_type="application/json")

    def test_cannot_talk_before_ordering(self):
        res = self.chat("こんにちは")
        self.assertEqual(res.status_code, 409)
        self.assertTrue(res.json()["need_order"])
        self.assertFalse(ChatLog.objects.exists())

    def test_can_talk_after_ordering(self):
        self.client.post("/api/sosuke/drinks/order/", data=json.dumps({"anon_id": self.ANON, "drink_id": "coffee"}),
                         content_type="application/json")
        self.assertEqual(self.chat("こんにちは").status_code, 200)

    def test_crisis_is_heard_even_without_an_order(self):
        res = self.chat("もう消えたい")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["reply"])
        self.assertTrue(data["resources"])


# ========================================================================
# 書き出し前の整え方(clean_messages)と、会話のリセット
# ========================================================================
from .scoring import clean_messages  # noqa: E402


class CleanMessagesTests(TestCase):
    def test_alternates_and_drops_leading_master_lines(self):
        messages = [
            {"role": "system", "content": "人格"},
            {"role": "assistant", "content": "コーヒーですね。"},
            {"role": "assistant", "content": "(お冷やを置いた)"},
            {"role": "user", "content": "こんにちは"},
            {"role": "assistant", "content": "こんにちは。"},
            {"role": "assistant", "content": "(豆を挽きはじめた)"},
            {"role": "user", "content": "疲れた"},
        ]
        self.assertEqual(clean_messages(messages), [
            {"role": "system", "content": "人格"},
            {"role": "user", "content": "こんにちは"},
            {"role": "assistant", "content": "こんにちは。\n(豆を挽きはじめた)"},
            {"role": "user", "content": "疲れた"},
        ])

    def test_replaces_corrected_replies(self):
        messages = [{"role": "user", "content": "疲れた"}, {"role": "assistant", "content": "疲れたねぇ。"},
                    {"role": "user", "content": "うん"}]
        out = clean_messages(messages, 1, {(1, "疲れたねぇ。"): "疲れた、ですか。"})
        self.assertEqual(out[1]["content"], "疲れた、ですか。")
        # ほかの人の直しは使わない
        self.assertEqual(clean_messages(messages, 2, {(1, "疲れたねぇ。"): "x"})[1]["content"], "疲れたねぇ。")


@override_settings(SOSUKE_AI_PROVIDER="ollama", WEB_SEARCH_PROVIDER="off", SOSUKE_MODEL="sosuke-v5", DEBUG=True,
                   SOSUKE_REQUIRE_ORDER=False)
class ExportChainTests(TestCase):
    ANON = "chain001"

    def talk(self, message, raw):
        with mock.patch.object(sosuke_ai.OllamaClient, "chat", return_value=raw), \
             mock.patch.object(sosuke_ai, "model_system_prompt", return_value="人格"):
            return self.client.post("/api/sosuke/chat/", data=json.dumps({"anon_id": self.ANON, "message": message}),
                                    content_type="application/json").json()["turn"]["turn_id"]

    def test_later_turns_see_the_corrected_reply(self):
        first = self.talk("疲れた", "疲れたねぇ。")
        second = self.talk("うん", "そうですか。")
        for turn_id, body in [(first, {"score": 2, "ideal": "疲れた、ですか。"}), (second, {"score": 5})]:
            self.client.patch(f"/api/sosuke/turns/{turn_id}/feedback/", data=json.dumps({"anon_id": self.ANON, **body}),
                              content_type="application/json")
        rows = [json.loads(l) for l in self.client.get("/api/sosuke/turns/export/?format=sft").content.decode().splitlines()]
        later = next(r for r in rows if r["turn_id"] == second)
        contents = [m["content"] for m in later["messages"]]
        self.assertIn("疲れた、ですか。", contents)
        self.assertNotIn("疲れたねぇ。", contents)

    def test_reset_forgets_the_context_but_keeps_scores(self):
        self.talk("疲れた", "疲れたねぇ。")
        res = self.client.post("/api/sosuke/chat/reset/", data=json.dumps({"anon_id": self.ANON}),
                               content_type="application/json")
        self.assertEqual(res.json()["deleted"], 2)
        self.assertFalse(ChatLog.objects.exists())
        self.assertEqual(CounterTurn.objects.count(), 1)
