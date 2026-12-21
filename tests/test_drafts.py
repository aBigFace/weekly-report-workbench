import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from report_workbench.core import draft_store


class DraftStoreTest(unittest.TestCase):
    def test_save_restore_delete(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "private"
            with patch.object(draft_store, "ROOT", root), patch.object(draft_store, "FILE", root / "weekly-drafts.json"):
                draft = {"rows": [{"date": "2026-12-21", "content": "开发", "hours": "8"}],
                         "project": {"name": "项目", "code": "P1"}}
                draft_store.update_state("save", "2026-W52", draft, 10)
                self.assertEqual(draft_store.load_state()["drafts"]["2026-W52"]["rows"][0]["content"], "开发")
                draft_store.update_state("save", "2026-W52", {"rows": [], "project": None}, 9)
                self.assertEqual(len(draft_store.load_state()["drafts"]["2026-W52"]["rows"]), 1)
                draft_store.update_state("delete", "2026-W52")
                self.assertNotIn("2026-W52", draft_store.load_state()["drafts"])

    def test_invalid_week(self):
        with self.assertRaises(ValueError):
            draft_store.update_state("select", "../bad")
