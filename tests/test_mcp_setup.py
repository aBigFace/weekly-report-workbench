import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import setup_mcp


class SetupTests(unittest.TestCase):
    def test_json_merge_preserves_existing_and_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mcp.json"
            original = {"mcpServers": {"existing": {"command": "example"}}}
            path.write_text(json.dumps(original), encoding="utf-8")
            with patch.object(setup_mcp, "client_config_path", return_value=path):
                setup_mcp.install_json("cursor", {"command": "python"})
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("existing", data["mcpServers"])
            self.assertEqual(data["mcpServers"]["weekly-report"]["command"], "python")
            self.assertEqual(json.loads(path.with_name("mcp.json.weekly-report.bak").read_text()), original)

    def test_invalid_config_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mcp.json"
            path.write_text("invalid", encoding="utf-8")
            with patch.object(setup_mcp, "client_config_path", return_value=path):
                with self.assertRaises(ValueError):
                    setup_mcp.install_json("cursor", {"command": "python"})
            self.assertEqual(path.read_text(), "invalid")


if __name__ == "__main__":
    unittest.main()
