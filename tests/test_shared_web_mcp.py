import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as web
from report_workbench.integrations import credentials
from report_workbench.core import daily_drafts

try:
    import report_mcp as mcp
except ModuleNotFoundError:
    mcp = None


@unittest.skipIf(mcp is None, "需要 MCP SDK")
class SharedWebMcpTest(unittest.TestCase):
    def test_web_reads_login_written_outside_web(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(credentials, "ROOT", root), patch.object(
                    credentials, "FILE", root / "credentials.json"):
                client = web.app.test_client()
                self.assertFalse(client.get("/api/account-status").json["authenticated"])
                credentials.save_cookie("test=session")
                self.assertTrue(client.get("/api/account-status").json["authenticated"])
                credentials.save_cookie("")
                self.assertFalse(client.get("/api/account-status").json["authenticated"])

    def test_draft_moves_both_directions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(daily_drafts, "PRIVATE", Path(folder)):
            client = web.app.test_client()
            headers = {"X-CSRF-Token": web.CSRF}
            mcp.save_daily_draft({"work": "MCP draft"}, ["person"])
            self.assertEqual(client.get("/api/daily-draft").json["draft"]["answers"]["work"], "MCP draft")
            response = client.post("/api/daily-draft", json={
                "answers": {"work": "Web draft"}, "recipients": ["person"]}, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(mcp.load_daily_draft()["draft"]["answers"]["work"], "Web draft")
