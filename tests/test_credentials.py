import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from report_workbench.integrations import credentials


class CredentialTest(unittest.TestCase):
    def test_persist_and_clear(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "private"
            file = root / "report_workbench.integrations.credentials.json"
            with patch.object(credentials, "ROOT", root), patch.object(credentials, "FILE", file):
                credentials.save_cookie("session=test")
                self.assertEqual(credentials.load_cookie(), "session=test")
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
                credentials.save_cookie("")
                self.assertEqual(credentials.load_cookie(), "")
