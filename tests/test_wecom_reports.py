import unittest
from datetime import date
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlsplit
from report_workbench.integrations import wecom_reports
from report_workbench.integrations.wecom_reports import normalize_url, parse_response, plain_text


class WeComReportsTest(unittest.TestCase):
    def test_only_captured_endpoint(self):
        url = ("https://doc.weixin.qq.com/formcol/answer_page?f=json&flow_journaluuids=x"
               "&form_id=y&sid=z&type=11&wedoc_xsrf=1")
        self.assertIn("flow_journaluuids=x", normalize_url(url))
        for invalid in (url.replace("doc.weixin.qq.com", "example.com"),
                        url.replace("type=11", "type=12")):
            with self.assertRaises(ValueError):
                normalize_url(invalid)

    def test_rich_text_and_date(self):
        data = {"head": {"ret": 0}, "body": {"has_login": True,
            "form": {"question": {"items": [
                {"question_id": 1, "title": "今日工作"},
                {"question_id": 2, "title": "明日计划"}]}},
            "answer_replys": [{"jouranl_entry": {"template_period_time_start": 1797213600},
                "form_reply": {"items": [
                    {"question_id": 1, "rich_text_reply": {"text_reply": "<p>开发</p><p>测试<br>完成</p>"}},
                    {"question_id": 2, "rich_text_reply": {"text_reply": "明天"}}]}}]}}
        self.assertEqual(parse_response(data), [{"date": "2026-12-14", "content": "开发\n测试\n完成"}])
        self.assertEqual(plain_text("<script>bad</script>正常"), "正常")

    def test_log_details_include_other_fields(self):
        data = {"head": {"ret": 0}, "body": {"has_login": True,
            "form": {"question": {"items": [{"question_id": 1, "title": "今日工作"},
                                            {"question_id": 2, "title": "明日计划"}]}},
            "answer_replys": [{"ctime": 1797213600, "form_reply": {"items": [
                {"question_id": 1, "text_reply": "开发"},
                {"question_id": 2, "text_reply": "测试"}]}}]}}
        row = parse_response(data, include_details=True)[0]
        self.assertEqual(row["content"], "开发")
        self.assertEqual(row["fields"][1], {"title": "明日计划", "content": "测试"})

    def test_expired_session(self):
        with self.assertRaises(ValueError):
            parse_response({"head": {"ret": 0}, "body": {"has_login": False}})

    @patch("report_workbench.integrations.wecom_reports.requests.post")
    @patch("report_workbench.integrations.wecom_reports.load_config")
    def test_week_list_pagination_and_details(self, config, post):
        config.return_value = {"cookie": "wedoc_sid=test", "template_id": "journal_test",
            "urls": ["https://doc.weixin.qq.com/formcol/answer_page?f=json&flow_journaluuids=old"
                     "&form_id=form_base&sid=test&type=11&wedoc_xsrf=1"]}
        def response(data):
            return Mock(status_code=200, json=Mock(return_value=data))
        detail = {"head": {"ret": 0}, "body": {"has_login": True,
            "form": {"question": {"items": [{"question_id": 1, "title": "今日工作"}]}},
            "answer_replys": [{"jouranl_entry": {"template_period_time_start": 1797213600},
                "form_reply": {"items": [{"question_id": 1,
                    "rich_text_reply": {"text_reply": "<p>完成工作</p>"}}]}}]}}
        post.side_effect = [
            response({"errcode": 0, "endflag": 0, "entrys": [{"journalid": 12, "journaluuid": "a"}]}),
            response({"errcode": 0, "endflag": 1, "entrys": [{"journalid": 11, "journaluuid": "b"}]}),
            response(detail), response(detail)]
        days = [date(2026, 12, i) for i in range(14, 19)]
        self.assertEqual(len(wecom_reports.fetch_reports(days)), 2)
        self.assertEqual(post.call_args_list[1].kwargs["json"]["lastjournal_id"], 12)
        self.assertEqual(post.call_args_list[0].kwargs["params"]["wedoc_xsrf"], "1")
        query = parse_qs(urlsplit(post.call_args_list[2].args[0]).query)
        self.assertEqual(query["flow_journaluuids"], ["a"])
