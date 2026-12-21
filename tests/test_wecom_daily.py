import json
import unittest

from report_workbench.integrations.wecom_daily import build_fields


class WecomDailyTest(unittest.TestCase):
    def setUp(self):
        self.template = {"base_form_id": "base", "template_id": "template",
                         "questions": [{"question_id": 1, "title": "今日工作", "reply_type": 24}],
                         "managers": [{"vid": 10}], "reporters": [{"vid": 20}]}

    def test_build_escapes_and_preserves_recipients(self):
        fields = build_fields(self.template, {"1": "A < B\n第二行"}, ["10", "20"])
        item = json.loads(fields["form_reply"])["items"][0]
        self.assertIn("&lt;", item["rich_text_reply"]["text_reply"])
        self.assertEqual(fields["type"], "8")
        entry = json.loads(fields["wwjournal_data"])["entry"]
        self.assertEqual(entry["mngreporter"], [{"vid": 10}])
        self.assertEqual(entry["reporter"], [{"vid": 20}])

    def test_rejects_unknown_recipient_and_empty_content(self):
        for answers, recipients in [({"1": "内容"}, ["30"]), ({"1": ""}, ["10"])]:
            with self.assertRaises(ValueError):
                build_fields(self.template, answers, recipients)

