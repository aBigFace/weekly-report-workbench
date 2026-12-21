"""Daily drafts shared by MCP and the local web workbench."""
import json
import os
import tempfile

from report_workbench.paths import PRIVATE


def load(date):
    path = PRIVATE / "mcp-drafts" / (date + ".json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save(date, answers, recipients):
    if (not isinstance(answers, dict) or len(answers) > 100
            or any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 20000
                   for k, v in answers.items())
            or not isinstance(recipients, list) or len(recipients) > 200
            or any(not isinstance(v, str) or len(v) > 200 for v in recipients)):
        raise ValueError("草稿格式错误或内容过长")
    folder = PRIVATE / "mcp-drafts"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"date": date, "answers": answers, "recipients": recipients}, f, ensure_ascii=False)
        os.replace(name, folder / (date + ".json"))
    finally:
        if os.path.exists(name):
            os.unlink(name)
