import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from report_workbench.core import draft_store


class WeeklyGenerationTest(unittest.TestCase):
    def test_fills_only_empty_days_and_preserves_projects(self):
        days = [f"2026-12-{n}" for n in range(14, 19)]
        project = {"name": "示例项目"}
        with tempfile.TemporaryDirectory() as folder, patch.object(draft_store, "ROOT", Path(folder)), \
                patch.object(draft_store, "FILE", Path(folder) / "weekly.json"):
            draft_store.update_state("save", "2026-W51", {"project": project, "rows": [
                {"date": days[0], "content": "手动填写", "project": project},
                {"date": days[1], "content": "", "skip_wecom": True},
            ]}, 1)
            reports = [{"date": days[i], "content": "企微内容"} for i in (0, 1, 2, 2)]
            result = draft_store.fill_week_from_wecom("2026-W51", days, reports)
            rows = result["draft"]["rows"]
            self.assertEqual(result["filled_days"], 1)
            self.assertEqual(rows[0]["content"], "手动填写")
            self.assertEqual(rows[0]["project"], project)
            self.assertEqual(rows[1]["content"], "")
            self.assertEqual(rows[2]["content"], "企微内容")
            self.assertEqual(rows[2]["source"], "wecom")
            self.assertEqual(len(draft_store.load_state()["drafts"]["2026-W51"]["rows"]), 5)
