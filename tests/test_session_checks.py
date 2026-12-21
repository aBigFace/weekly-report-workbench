import unittest
from unittest.mock import patch

import requests
from report_workbench.integrations import session_checks as checks


class SessionChecksTest(unittest.TestCase):
    def test_daily_never_checks_platform(self):
        with patch.object(checks, "check_wecom", return_value="valid"), \
                patch.object(checks, "check_platform") as platform:
            self.assertEqual(checks.check_report("daily"), {"wecom": "valid"})
            platform.assert_not_called()

    def test_weekly_checks_both(self):
        with patch.object(checks, "check_wecom", return_value="expired"), \
                patch.object(checks, "check_platform", return_value="valid"):
            self.assertEqual(checks.check_report("weekly"), {"wecom": "expired", "platform": "valid"})

    def test_network_failure_is_not_reported_as_logout(self):
        with patch.object(checks.wecom_session, "saved_config", return_value={"cookie": "test"}), \
                patch.object(checks.wecom_daily, "read_template", side_effect=requests.ConnectionError):
            self.assertEqual(checks.check_wecom(), "unavailable")

    def test_unknown_report_rejected(self):
        with self.assertRaises(ValueError):
            checks.check_report("other")
