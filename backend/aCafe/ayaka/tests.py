import json
from unittest import mock

import requests

from django.test import TestCase, override_settings

from desk.models import Message, Room
from sosuke.models import ChatLog, Users

from . import sculpture as atelier
from .models import Fragment, ListeningMark, Sculpture

FEELINGS = {
    "emotions": {"sadness": 0.8, "anger": 0.1, "anxiety": 0.4, "loneliness": 0.6, "joy": 0.0, "calm": 0.1},
    "arousal": 0.3,
    "intensity": 0.7,
    "title": "沈んでいく灯り",
    "note": "静かに重たい色でした。",
}


def run_inline(func, *args):
    func(*args)


def make_user(anon_id="anon-a", name="A"):
    return Users.objects.create(anon_id=anon_id, name=name)


def make_sculpture(owner, status=Sculpture.STATUS_DISPLAYED, **kwargs):
    defaults = dict(
        owner=owner,
        source=Sculpture.SOURCE_SOSUKE,
        status=status,
        params=atelier.build_params(FEELINGS["emotions"], 0.3, 0.7),
        seed=42,
        ayaka_title="沈んでいく灯り",
        title="沈んでいく灯り",
        note="メモ",
    )
    defaults.update(kwargs)
    return Sculpture.objects.create(**defaults)


@mock.patch.dict("os.environ", {"ATELIER_AUTO_LISTEN": "false"})
class ParamsTests(TestCase):
    def test_build_params_clamps_and_picks_dominant(self):
        params = atelier.build_params({"sadness": 3, "joy": -1, "anger": "x"}, arousal=9, intensity=None)
        self.assertEqual(params["emotions"]["sadness"], 1.0)
        self.assertEqual(params["emotions"]["joy"], 0.0)
        self.assertEqual(params["emotions"]["anger"], 0.0)
        self.assertEqual(params["dominant"], "sadness")
        self.assertEqual(params["arousal"], 1.0)
        self.assertEqual(params["palette"][0], atelier.EMOTION_COLORS["sadness"])

    def test_empty_emotions_become_calm(self):
        params = atelier.build_params(None)
        self.assertEqual(params["dominant"], "calm")


@mock.patch.dict("os.environ", {"ATELIER_AUTO_LISTEN": "false"})
@mock.patch("ayaka.sculpture.OllamaClient")
class ListenTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.other = make_user("anon-b", "B")

    def _say_to_master(self, n, user=None):
        for i in range(n):
            ChatLog.objects.create(user=user or self.user, role="user", message=f"つらい話 {i}")

    def test_uses_only_own_words_and_moves_bookmark(self, client_cls):
        client_cls.return_value.chat_json.return_value = (FEELINGS, "")
        self._say_to_master(3)
        self._say_to_master(2, user=self.other)
        ChatLog.objects.create(user=self.user, role="sosuke", message="マスターの返事")

        s = atelier.listen_and_craft(self.user, Sculpture.SOURCE_SOSUKE)

        prompt = client_cls.return_value.chat_json.call_args[0][0][0]["content"]
        self.assertIn("つらい話 0", prompt)
        self.assertNotIn("マスターの返事", prompt)
        self.assertEqual(prompt.count("つらい話"), 3)  # 他の人の2件は混ざらない
        self.assertEqual(s.title, "沈んでいく灯り")
        self.assertEqual(s.status, Sculpture.STATUS_DISPLAYED)
        # 同じ発言からはもう作らない
        self.assertIsNone(atelier.listen_and_craft(self.user, Sculpture.SOURCE_SOSUKE))

    def test_desk_uses_only_own_human_messages(self, client_cls):
        client_cls.return_value.chat_json.return_value = (FEELINGS, "")
        room = Room.objects.create(name="r")
        Message.objects.create(room=room, user=self.user, content="自分の言葉")
        Message.objects.create(room=room, user=self.other, content="他人の言葉")
        texts, _ = atelier.collect_new_messages(self.user, Sculpture.SOURCE_DESK)
        self.assertEqual(texts, ["自分の言葉"])

    def test_llm_failure_keeps_bookmark(self, client_cls):
        client_cls.return_value.chat_json.return_value = ({}, "broken")
        self._say_to_master(3)
        self.assertIsNone(atelier.listen_and_craft(self.user, Sculpture.SOURCE_SOSUKE))
        self.assertFalse(ListeningMark.objects.exists())

    def test_listen_api_reports_reason(self, client_cls):
        client_cls.return_value.chat_json.side_effect = requests.exceptions.ConnectionError
        self._say_to_master(3)
        res = self.client.post("/api/atelier/listen/", json.dumps({"anon_id": "anon-a"}), content_type="application/json")
        self.assertEqual(res.status_code, 502)
        self.assertIn("つながりません", res.json()["reason"])
        self.assertFalse(ListeningMark.objects.exists())  # 失敗したら、しおりは進めない

    def test_listen_api(self, client_cls):
        client_cls.return_value.chat_json.return_value = (FEELINGS, "")
        res = self.client.post("/api/atelier/listen/", json.dumps({"anon_id": "anon-a"}), content_type="application/json")
        self.assertEqual(res.status_code, 409)
        self._say_to_master(3)
        res = self.client.post("/api/atelier/listen/", json.dumps({"anon_id": "anon-a"}), content_type="application/json")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.json()["is_mine"])


@mock.patch("ayaka.sculpture.run_in_background", run_inline)
@mock.patch("ayaka.sculpture.OllamaClient")
class AutoListenTests(TestCase):
    @mock.patch.dict("os.environ", {"ATELIER_AUTO_LISTEN": "true"})
    def test_crafts_after_threshold(self, client_cls):
        client_cls.return_value.chat_json.return_value = (FEELINGS, "")
        user = make_user()
        for i in range(atelier.LISTEN_THRESHOLD - 1):
            ChatLog.objects.create(user=user, role="user", message=f"m{i}")
        self.assertFalse(Sculpture.objects.exists())
        ChatLog.objects.create(user=user, role="user", message="last")
        self.assertEqual(Sculpture.objects.filter(owner=user).count(), 1)


@mock.patch.dict("os.environ", {"ATELIER_AUTO_LISTEN": "false"})
class GalleryApiTests(TestCase):
    def setUp(self):
        self.owner = make_user()
        self.other = make_user("anon-b", "B")
        self.shown = make_sculpture(self.owner, alias="あの日の帰り道")
        self.stored = make_sculpture(self.owner, status=Sculpture.STATUS_STORED)

    def test_gallery_hides_private_fields(self):
        data = self.client.get("/api/atelier/gallery/?anon_id=anon-b").json()
        self.assertEqual([s["id"] for s in data["sculptures"]], [self.shown.pk])
        item = data["sculptures"][0]
        self.assertFalse(item["is_mine"])
        for key in ("alias", "note", "source", "ayaka_title"):
            self.assertNotIn(key, item)

    def test_owner_sees_alias(self):
        item = self.client.get("/api/atelier/gallery/?anon_id=anon-a").json()["sculptures"][0]
        self.assertTrue(item["is_mine"])
        self.assertEqual(item["alias"], "あの日の帰り道")

    def test_storage_only_for_owner(self):
        self.assertEqual(len(self.client.get("/api/atelier/storage/?anon_id=anon-a").json()["sculptures"]), 1)
        self.assertEqual(self.client.get("/api/atelier/storage/?anon_id=anon-b").json()["sculptures"], [])
        self.assertEqual(self.client.get(f"/api/atelier/sculptures/{self.stored.pk}/?anon_id=anon-b").status_code, 404)

    def test_rename_and_move(self):
        url = f"/api/atelier/sculptures/{self.shown.pk}/"
        res = self.client.post(url, json.dumps({"anon_id": "anon-b", "title": "x"}), content_type="application/json")
        self.assertEqual(res.status_code, 403)
        res = self.client.post(
            url, json.dumps({"anon_id": "anon-a", "title": "新しい名前", "status": "stored"}), content_type="application/json"
        )
        self.assertEqual(res.json()["title"], "新しい名前")
        self.assertEqual(res.json()["status"], "stored")
        res = self.client.post(url, json.dumps({"anon_id": "anon-a", "title": ""}), content_type="application/json")
        self.assertEqual(res.json()["title"], "沈んでいく灯り")  # 空にしたら原題に戻る


@mock.patch.dict("os.environ", {"ATELIER_AUTO_LISTEN": "false"})
@mock.patch("ayaka.sculpture.run_in_background", run_inline)
@mock.patch("ayaka.sculpture.OllamaClient")
class BreakAndFuseTests(TestCase):
    def setUp(self):
        self.owner = make_user()

    def _break(self, s, keep=True, anon_id="anon-a"):
        return self.client.post(
            f"/api/atelier/sculptures/{s.pk}/break/",
            json.dumps({"anon_id": anon_id, "keep_fragment": keep}),
            content_type="application/json",
        )

    def test_break_leaves_anonymous_fragment(self, client_cls):
        s = make_sculpture(self.owner, alias="秘密の名前")
        self.assertEqual(self._break(s, anon_id="anon-x").status_code, 403)
        res = self._break(s)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Sculpture.objects.filter(pk=s.pk).exists())
        frag = Fragment.objects.get()
        self.assertEqual(frag.emotion, "sadness")
        self.assertNotIn("秘密", json.dumps(frag.shape, ensure_ascii=False))

    def test_burn_without_fragment(self, client_cls):
        s = make_sculpture(self.owner)
        self._break(s, keep=False)
        self.assertFalse(Fragment.objects.exists())

    def test_full_tank_becomes_new_sculpture(self, client_cls):
        client_cls.return_value.chat_json.return_value = ({"title": "誰かたちの灯り", "note": "混ぜました"}, "")
        for _ in range(atelier.TANK_CAPACITY):
            res = self._break(make_sculpture(self.owner))
        self.assertTrue(res.json()["fusing"])
        self.assertFalse(Fragment.objects.exists())
        fused = Sculpture.objects.get(source=Sculpture.SOURCE_FUSED)
        self.assertIsNone(fused.owner)
        self.assertEqual(fused.fragment_count, atelier.TANK_CAPACITY)
        self.assertEqual(len(fused.params["strata"]), atelier.TANK_CAPACITY)
        # 誰のものでもないので壊せない
        self.assertEqual(self._break(fused).status_code, 403)
        item = self.client.get("/api/atelier/gallery/").json()["sculptures"][0]
        self.assertEqual(item["note"], "混ぜました")

    def test_fused_title_fallback_when_llm_down(self, client_cls):
        client_cls.return_value.chat_json.side_effect = ConnectionError
        for _ in range(atelier.TANK_CAPACITY):
            Fragment.objects.create(emotion="joy", color="#f2b33d", shape={})
        fused = atelier.fuse_if_full()
        self.assertIn(fused.title, atelier.FALLBACK_FUSED_TITLES)
