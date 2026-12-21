import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from report_workbench import paths
from report_workbench.core import daily_drafts


class SharedStorageTest(unittest.TestCase):
    def test_migration_preserves_existing_and_does_not_restore_after_logout(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = Path(folder) / "legacy"
            shared = Path(folder) / "shared"
            legacy.mkdir()
            (legacy / "credentials.json").write_text('{"cookie":"old"}')
            (legacy / "wecom-bridge").mkdir()
            (legacy / "wecom-bridge/session.json").write_text('{"cookie":"wecom"}')
            with patch.object(paths, "PRIVATE", shared), patch.object(paths, "LEGACY_PRIVATE", legacy):
                paths.initialize_storage()
                credential = shared / "report_workbench.integrations.credentials.json"
                self.assertEqual(json.loads(credential.read_text())["cookie"], "old")
                self.assertEqual(stat.S_IMODE(credential.stat().st_mode), 0o600)
                self.assertTrue((shared / "wecom-bridge/session.json").exists())
                credential.unlink()
                paths.initialize_storage()
                self.assertFalse(credential.exists())
                self.assertTrue((legacy / "credentials.json").exists())

    def test_daily_draft_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(daily_drafts, "PRIVATE", Path(folder)):
            self.assertIsNone(daily_drafts.load("2026-12-21"))
            daily_drafts.save("2026-12-21", {"work": "sample"}, ["recipient"])
            self.assertEqual(daily_drafts.load("2026-12-21")["answers"], {"work": "sample"})
