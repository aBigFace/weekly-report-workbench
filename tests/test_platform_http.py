import unittest
from unittest.mock import patch
from report_workbench.integrations import platform_http


class PlatformHttpTest(unittest.TestCase):
    def test_reject_other_hosts(self):
        with self.assertRaises(ValueError):
            platform_http.request("POST", "https://example.com/", data={"x": "1"})

    @patch("report_workbench.integrations.platform_http.sys.platform", "darwin")
    @patch("report_workbench.integrations.platform_http.subprocess.run")
    def test_system_transport_encodes_form_once(self, run):
        from subprocess import CompletedProcess
        run.return_value = CompletedProcess([], 0, b'{"ok":true}\n__PLATFORM_STATUS__200')
        response = platform_http.request("POST", "https://bee.ai-paas.com/test",
                                         data={"项目": "测试"}, headers={"Cookie": "test=value"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(run.call_count, 1)
        self.assertNotIn("test=value", str(run.call_args.args[0]))
        self.assertIn(b"%E9", run.call_args.kwargs["input"])
