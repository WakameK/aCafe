import json
from datetime import timedelta
from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.utils import timezone

from desk.ai_manager import OllamaClient

from . import info_sheet, sheet_pdf
from .models import ChatLog, DrinkOrder, InformationSheet, Users

ME = "me-anon-id"
OTHER = "other-anon-id"


def fake_ai(items, summary=None, interpretations=None):
    """1回目以降の「拾う」と、最後の「まとめ」に、決まった答えを返す偽物のAI。"""

    def chat_json(self, messages, **kwargs):
        if messages[0]["content"] == info_sheet.SUMMARY_PROMPT:
            return {"summary": summary or {}, "interpretations": interpretations or []}, ""
        return {"items": items}, ""

    return mock.patch.object(OllamaClient, "chat_json", chat_json)


@override_settings(SOSUKE_AI_PROVIDER="ollama")
class SheetTestCase(TestCase):
    def setUp(self):
        self.user = Users.objects.create(anon_id=ME, name="わかめ")

    def say(self, *messages, role="user"):
        for message in messages:
            ChatLog.objects.create(user=self.user, role=role, message=message)

    def call(self, method, path="", anon_id=ME, **body):
        return getattr(self.client, method)(
            f"/api/sosuke/sheets/{path}", data=json.dumps({"anon_id": anon_id, **body}),
            content_type="application/json",
        )

    def draft(self, items, **kwargs):
        with fake_ai(items, **kwargs):
            res = self.call("post")
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def field(self, sheet, name):
        return next(f for f in sheet["fields"] if f["name"] == name)


class DraftTests(SheetTestCase):
    def test_keeps_only_quotes_that_exist_in_the_log(self):
        self.say("最近、夜中に何度も起きる。朝がだるい。")
        sheet = self.draft(
            [{"line": 1, "field": "sleepStatus", "quote": "夜中に何度も起きる"},
             {"line": 1, "field": "appetiteStatus", "quote": "食欲がまったくない"}],
            summary={"sleepStatus": "夜中に何度も目が覚める。", "appetiteStatus": "食欲がない。"},
        )
        sleep = self.field(sheet, "sleepStatus")
        self.assertEqual(sleep["text"], "夜中に何度も目が覚める。")
        self.assertEqual(sleep["quotes"][0]["text"], "最近、夜中に何度も起きる。")
        # 材料の無い項目は、AIがまとめを書いてきても空のまま
        self.assertEqual(self.field(sheet, "appetiteStatus")["text"], "")

    def test_partial_quote_is_widened_to_the_sentence(self):
        self.assertEqual(info_sheet.find_quote("眠れない", "眠れないことはない。大丈夫。"), "眠れないことはない。")
        self.assertIsNone(info_sheet.find_quote("眠れない", "よく寝た"))

    def test_masters_words_are_never_quoted(self):
        self.say("こんにちは。眠いです")
        self.say("それは不眠でつらいですね", role="sosuke")
        with fake_ai([{"line": 1, "field": "sleepStatus", "quote": "不眠でつらい"}]):
            sheet = self.call("post").json()
        self.assertNotIn("不眠でつらい", json.dumps(sheet, ensure_ascii=False))

    def test_diagnosis_words_are_rejected_unless_the_person_said_them(self):
        self.say("ずっと気分が落ち込む", "ADHDの薬を飲んでいる")
        sheet = self.draft(
            [{"line": 1, "field": "mentalSymptoms", "quote": "気分が落ち込む"},
             {"line": 2, "field": "consultationGoal", "quote": "ADHDの薬"}],
            summary={"mentalSymptoms": "うつ病の症状がある。", "consultationGoal": "ADHDの薬を飲んでいる。"},
            interpretations=[
                {"text": "うつ病かもしれません。", "based_on": ["q1"]},
                {"text": "気分の落ち込みが続いて、疲れているのかもしれません。", "based_on": ["q1"]},
                {"text": "根拠の番号が無いかもしれません。", "based_on": ["q99"]},
                {"text": "疲れている。", "based_on": ["q1"]},
            ],
        )
        self.assertEqual(self.field(sheet, "mentalSymptoms")["text"], "「ずっと気分が落ち込む」")
        self.assertEqual(self.field(sheet, "consultationGoal")["text"], "ADHDの薬を飲んでいる。")
        self.assertEqual([i["text"] for i in sheet["interpretations"]],
                         ["気分の落ち込みが続いて、疲れているのかもしれません。"])
        self.assertFalse(sheet["interpretations"][0]["include"])
        self.assertIsNone(sheet["severity"])

    def test_suicidal_words_stay_in_their_own_field(self):
        self.say("眠れなくて、もう死にたい。ごはんは食べた。")
        sheet = self.draft(
            [{"line": 1, "field": "sleepStatus", "quote": "眠れなくて"},
             {"line": 1, "field": "appetiteStatus", "quote": "ごはんは食べた"}],
            summary={"appetiteStatus": "死にたいけれど、ごはんは食べた。"},
        )
        self.assertTrue(sheet["crisis"])
        self.assertTrue(sheet["resources"])
        self.assertIn("死にたい", self.field(sheet, "suicidalIdeation")["text"])
        rest = [f for f in sheet["fields"] if f["name"] != "suicidalIdeation"]
        self.assertNotIn("死にたい", json.dumps(rest, ensure_ascii=False))

    def test_falls_back_to_the_persons_own_words_when_ai_is_down(self):
        self.say("薬を飲むと眠くなる。")
        with mock.patch.object(OllamaClient, "chat_json", side_effect=requests.ConnectionError):
            sheet = self.call("post").json()
        self.assertEqual(sheet["made_by"], "pickup")
        self.assertEqual(self.field(sheet, "consultationGoal")["text"], "「薬を飲むと眠くなる。」")
        self.assertEqual(sheet["interpretations"], [])

    def test_long_talk_is_read_from_the_newest_and_reported_when_cut(self):
        self.say(*[f"{n}日目、眠れない。" + "あ" * 1400 for n in range(4)])
        seen = []

        def chat_json(client, messages, **kwargs):
            if messages[0]["content"] == info_sheet.SUMMARY_PROMPT:
                return {}, ""
            seen.append(messages[1]["content"])
            if len(seen) == 2:
                raise requests.Timeout
            return {"items": [{"line": 1, "field": "sleepStatus", "quote": "眠れない"}]}, ""

        with mock.patch.object(OllamaClient, "chat_json", chat_json):
            sheet = self.call("post").json()
        self.assertIn("3日目", seen[0])
        self.assertTrue(sheet["truncated"])
        self.assertEqual(sheet["made_by"], "ai")

    def test_only_reads_own_logs_in_the_period(self):
        self.say("昔の話。眠れなかった。")
        ChatLog.objects.update(created_at=timezone.now() - timedelta(days=60))
        self.assertEqual(self.call("post").status_code, 400)
        self.assertEqual(self.call("post", days=0).status_code, 400)
        self.assertEqual(self.call("post", days=True).status_code, 400)

    def test_secret_drink_shows_resources_but_is_not_written(self):
        self.say("眠れない")
        for drink_id in ["icewater", "herbtea", "herbtea"]:
            DrinkOrder.objects.create(user=self.user, drink_id=drink_id)
        sheet = self.draft([{"line": 1, "field": "sleepStatus", "quote": "眠れない"}])
        self.assertTrue(sheet["crisis"])
        self.assertEqual(self.field(sheet, "suicidalIdeation")["text"], "")
        self.assertEqual([(d["name"], d["count"]) for d in sheet["activity"]["drinks"]], [("ハーブティー", 2)])


class OwnershipTests(SheetTestCase):
    def test_others_cannot_see_or_touch(self):
        self.say("眠れない")
        sheet_id = self.draft([{"line": 1, "field": "sleepStatus", "quote": "眠れない"}])["id"]
        self.assertEqual(self.client.get(f"/api/sosuke/sheets/{sheet_id}/?anon_id={OTHER}").status_code, 404)
        for method, path in [("patch", ""), ("delete", ""), ("post", "stamp/"), ("post", "pdf/")]:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.call(method, f"{sheet_id}/{path}", anon_id=OTHER).status_code, 404)
        self.assertEqual(self.client.get(f"/api/sosuke/sheets/?anon_id={OTHER}").json()["sheets"], [])
        self.assertEqual(len(self.client.get(f"/api/sosuke/sheets/?anon_id={ME}").json()["sheets"]), 1)
        self.assertEqual(self.client.get("/api/sosuke/sheets/").status_code, 400)

    def test_old_endpoint_is_gone(self):
        res = self.client.post(f"/api/sosuke/users/{self.user.pk}/information-sheet/")
        self.assertEqual(res.status_code, 404)


class StampAndPdfTests(SheetTestCase):
    def make(self, message="眠れなくて困る。もう消えたい。"):
        self.say(message)
        return self.draft(
            [{"line": 1, "field": "sleepStatus", "quote": "眠れなくて困る"}],
            summary={"sleepStatus": "寝つけずに困っている。"},
            interpretations=[{"text": "疲れがたまっているのかもしれません。", "based_on": ["q1"]}],
        )

    def pdf_text(self, sheet_id):
        res = self.call("post", f"{sheet_id}/pdf/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF"))
        # PDFの中の文字は書体ごとの番号になっているので、描く前の文字で確かめる
        texts = []
        original = sheet_pdf.Paragraph
        with mock.patch.object(sheet_pdf, "Paragraph", lambda text, *a, **k: texts.append(text) or original(text, *a, **k)):
            sheet_pdf.render(InformationSheet.objects.get(pk=sheet_id))
        return "\n".join(texts)

    def test_must_choose_about_suicidal_field_before_stamping(self):
        sheet_id = self.make()["id"]
        self.assertEqual(self.call("post", f"{sheet_id}/pdf/").status_code, 409)
        self.assertEqual(self.call("post", f"{sheet_id}/stamp/").status_code, 409)
        self.call("patch", f"{sheet_id}/", include_suicidal=False)
        self.assertEqual(self.call("post", f"{sheet_id}/stamp/").json()["status"], "stamped")
        text = self.pdf_text(sheet_id)
        self.assertNotIn("消えたい", text)
        self.assertIn("寝つけずに困っている。", text)
        self.assertNotIn("かもしれません", text)  # 読み取りは、選ぶまで載らない
        self.assertIn("書かれていないことは「ない」という意味ではありません", text)

    def test_chosen_things_are_printed(self):
        sheet_id = self.make()["id"]
        self.call("patch", f"{sheet_id}/", include_suicidal=True, included_interpretations=["i1"], severity=4,
                  person_name="わかめ <b>", fields={"questions": "薬を減らせますか?\n<i>😀"}, include_activity=True)
        self.call("post", f"{sheet_id}/stamp/")
        text = self.pdf_text(sheet_id)
        for part in ["もう消えたい。", "疲れがたまっているのかもしれません。", "4 / 5", "わかめ &lt;b&gt;",
                     "薬を減らせますか?\n&lt;i&gt;□", "話しに来た日: 1日"]:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def test_editing_takes_the_stamp_off(self):
        sheet_id = self.make("眠れなくて困る。")["id"]
        self.assertEqual(self.call("post", f"{sheet_id}/stamp/").json()["status"], "stamped")
        res = self.call("patch", f"{sheet_id}/", hidden_quotes=["q1"]).json()
        self.assertEqual(res["status"], "draft")
        self.assertTrue(self.field(res, "sleepStatus")["quotes"][0]["hidden"])
        self.assertEqual(self.call("post", f"{sheet_id}/pdf/").status_code, 409)

    def test_rejects_bad_edits(self):
        sheet_id = self.make()["id"]
        for bad in [{"severity": 6}, {"severity": True}, {"fields": {"user_id": "1"}}, {"fields": {"worries": 1}},
                    {"fields": {"worries": "あ" * 1001}}, {"hidden_quotes": "q1"}, {"include_suicidal": "yes"}]:
            with self.subTest(bad=bad):
                self.assertEqual(self.call("patch", f"{sheet_id}/", **bad).status_code, 400)

    def test_empty_sheet_cannot_be_stamped(self):
        sheet_id = self.make("眠れなくて困る。")["id"]
        self.call("patch", f"{sheet_id}/", fields={"sleepStatus": "", "mainComplaint": ""})
        self.assertEqual(self.call("post", f"{sheet_id}/stamp/").status_code, 409)

    def test_renders_very_long_sheet_and_without_font(self):
        sheet = InformationSheet.objects.get(pk=self.make("眠れなくて困る。")["id"])
        for name in info_sheet.FIELD_NAMES:
            setattr(sheet, name, "長い話。\n" * 200 + "あ" * 1000)
        sheet.include_suicidal = True
        self.assertTrue(sheet_pdf.render(sheet).startswith(b"%PDF"))
        with mock.patch.object(sheet_pdf, "_font", return_value=("HeiseiKakuGo-W5", None)):
            sheet_pdf.pdfmetrics.registerFont(sheet_pdf.UnicodeCIDFont("HeiseiKakuGo-W5"))
            self.assertTrue(sheet_pdf.render(sheet).startswith(b"%PDF"))

    def test_delete(self):
        sheet_id = self.make()["id"]
        self.assertEqual(self.call("delete", f"{sheet_id}/").status_code, 200)
        self.assertFalse(InformationSheet.objects.exists())
