import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from report_workbench.core import daily_schedule as schedule
from report_workbench.core import daily_drafts
from report_workbench.integrations import schedule_service, wecom_daily, wecom_reports


class DailyScheduleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for module in (schedule, daily_drafts):
            p = patch.object(module, "PRIVATE", self.root)
            p.start()
            self.addCleanup(p.stop)
        for name in ("ensure", "remove", "notify"):
            p = patch.object(schedule_service, name)
            p.start()
            self.addCleanup(p.stop)
        self.now = datetime(2026, 12, 21, 18, 0, tzinfo=schedule.CHINA)

    def test_validation_and_authorization(self):
        with self.assertRaises(ValueError):
            schedule.save("25:00", [1])
        with self.assertRaises(ValueError):
            schedule.save("18:00", [0])
        with self.assertRaises(ValueError):
            schedule.save("18:00", [1], "submit")
        result = schedule.save("18:00", [5, 1, 1])
        self.assertEqual(result["schedule"]["days"], [1, 5])
        self.assertIsNone(schedule.remove()["schedule"])

    def test_reminder_without_draft(self):
        schedule.save("18:00", [1])
        with patch.object(wecom_daily, "send_fields") as send:
            schedule.tick(self.now)
            send.assert_not_called()
        self.assertIn("草稿", schedule.get()["last_run"]["status"])

    def test_submit_once_and_skip_existing(self):
        schedule.save("18:00", [1], "submit", confirmed=True)
        daily_drafts.save("2026-12-21", {"q": "test"}, ["p"])
        with patch.object(wecom_daily, "prepare", return_value=({}, {}, {})), \
             patch.object(wecom_reports, "submitted_page", return_value={"rows": [], "next_cursor": None}), \
             patch.object(wecom_daily, "send_fields") as send, \
             patch.object(wecom_daily, "confirmed", return_value=True):
            schedule.tick(self.now)
            schedule.tick(self.now)
            self.assertEqual(send.call_count, 1)

    def test_existing_submission_is_skipped(self):
        schedule.save("18:00", [1], "submit", confirmed=True)
        daily_drafts.save("2026-12-21", {"q": "test"}, ["p"])
        with patch.object(wecom_daily, "prepare", return_value=({}, {}, {})), \
             patch.object(wecom_reports, "submitted_page", return_value={
                 "rows": [{"date": "2026-12-21"}], "next_cursor": None}), \
             patch.object(wecom_daily, "send_fields") as send:
            schedule.tick(self.now)
            send.assert_not_called()
        self.assertIn("跳过", schedule.get()["last_run"]["status"])

    def test_failure_is_not_retried(self):
        schedule.save("18:00", [1], "submit", confirmed=True)
        daily_drafts.save("2026-12-21", {"q": "test"}, ["p"])
        with patch.object(wecom_daily, "prepare", return_value=({}, {}, {})), \
             patch.object(wecom_reports, "submitted_page", return_value={"rows": [], "next_cursor": None}), \
             patch.object(wecom_daily, "send_fields", side_effect=OSError) as send:
            schedule.tick(self.now)
            schedule.tick(self.now)
            self.assertEqual(send.call_count, 1)
        self.assertIn("核查", schedule.get()["last_run"]["status"])

    def test_wrong_time_and_paused(self):
        schedule.save("18:01", [1])
        schedule.tick(self.now)
        schedule.save("18:00", [1], enabled=False)
        schedule.tick(self.now)
        self.assertIsNone(schedule.get()["last_run"])
