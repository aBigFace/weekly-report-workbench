import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from report_workbench import updater


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "updates"
        self.patches = [
            patch.object(updater, "UPDATE_DIR", self.folder),
            patch.object(updater, "SETTINGS", self.folder / "settings.json"),
            patch.object(updater, "ACTIVE", self.folder / "active.json"),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def ready(self, sha):
        release = self.folder / "releases" / sha
        release.mkdir(parents=True)
        (release / "ready").touch()
        (release / "report_mcp.py").touch()
        python = updater.python_in(release)
        python.parent.mkdir(parents=True)
        python.touch()
        return release

    def test_failed_update_keeps_previous_release(self):
        old = "a" * 40
        release = self.ready(old)
        updater.write_json(updater.ACTIVE, {"sha": old})
        updater.set_enabled(True)
        (self.folder / "repository.git").mkdir()
        with patch.object(updater, "run_git", side_effect=[b"", ("b" * 40).encode()]), \
                patch.object(updater, "install_release", side_effect=subprocess.CalledProcessError(1, "pip")):
            updater.update()
        self.assertEqual(updater.active_release(), release)
        self.assertEqual(updater.read_json(self.folder / "status.json")["state"], "failed")
        self.assertFalse((self.folder / "worker.lock").exists())

    def test_rollback_pauses_updates(self):
        first, second = "a" * 40, "b" * 40
        release = self.ready(first)
        self.ready(second)
        updater.write_json(updater.ACTIVE, {"sha": second, "previous": first})
        updater.set_enabled(True)
        updater.rollback()
        self.assertFalse(updater.enabled())
        self.assertEqual(updater.active_release(), release)

    def test_invalid_pointer_is_ignored(self):
        updater.write_json(updater.ACTIVE, {"sha": "../../other"})
        self.assertIsNone(updater.active_release())
