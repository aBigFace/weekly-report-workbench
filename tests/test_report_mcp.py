import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

try:
    import report_mcp as server
except ModuleNotFoundError:
    server = None


@unittest.skipIf(server is None, "需要 MCP SDK")
class ReportMcpTests(unittest.TestCase):
    def tearDown(self):
        server._previews.clear()

    def test_open_workbench_validates_view_and_launches(self):
        with patch.object(server.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.assertIn("日报", server.open_workbench("daily"))
            self.assertEqual(popen.call_args.args[0][-2:], ["--view", "daily"])
            with self.assertRaises(ValueError):
                server.open_workbench("other")
            popen.assert_called_once()

    def test_draft_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(server.daily_drafts, "PRIVATE", Path(folder)):
            self.assertIsNone(server.load_daily_draft()["draft"])
            server.save_daily_draft({"1": "今日工作"}, ["recipient"])
            self.assertEqual(server.load_daily_draft()["draft"]["answers"]["1"], "今日工作")

    def test_submit_requires_confirmation_and_token_is_single_use(self):
        with patch.object(server, "require_wecom"), patch.object(server.wecom_daily, "prepare",
                return_value=({}, {}, {})), patch.object(server.wecom_daily, "send_fields") as send, \
                patch.object(server.wecom_daily, "confirmed", return_value=True):
            send.return_value = Mock(status_code=200)
            token = server.preview_daily({"1": "完成开发"}, ["a"])["preview_token"]
            with self.assertRaises(ValueError):
                server.submit_daily(token)
            send.assert_not_called()
            self.assertTrue(server.submit_daily(token, True)["confirmed"])
            with self.assertRaises(ValueError):
                server.submit_daily(token, True)
            send.assert_called_once()

    def test_missing_session_opens_login(self):
        with patch.object(server.wecom_session, "saved_config", return_value={}), \
                patch.object(server, "open_login", return_value="请登录") as login:
            with self.assertRaisesRegex(ValueError, "请登录"):
                server.require_wecom()
            login.assert_called_once_with("wecom")


if __name__ == "__main__":
    unittest.main()
