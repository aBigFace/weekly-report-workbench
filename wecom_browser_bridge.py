"""Local file-based requests to the dedicated interactive Playwright session."""
import json
import os
from pathlib import Path
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent / "private" / "wecom-bridge"


def write_json(path, data):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def request_reports(days):
    if not (ROOT / "alive").exists():
        raise ValueError("请先打开企业微信登录窗口")
    key = uuid.uuid4().hex
    job, result = ROOT / (key + ".job"), ROOT / (key + ".result")
    write_json(job, {"days": [d.isoformat() for d in days]})
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if result.exists():
                data = json.loads(result.read_text(encoding="utf-8"))
                if data.get("error"):
                    raise ValueError(data["error"])
                return data["rows"]
            time.sleep(.2)
        raise ValueError("浏览器未响应，请保持登录窗口打开后重试")
    finally:
        job.unlink(missing_ok=True)
        result.unlink(missing_ok=True)

SESSION = ROOT / "session.json"


def save_session(cookies):
    values = {c["name"]: c["value"] for c in cookies}
    if not values.get("wedoc_sid"):
        return
    write_json(SESSION, {"cookie": "; ".join(f"{k}={v}" for k, v in values.items())})


def saved_config():
    if not SESSION.exists():
        return {}
    cookie = json.loads(SESSION.read_text(encoding="utf-8")).get("cookie", "")
    sid = next((part.split("=", 1)[1] for part in cookie.split("; ")
                if part.startswith("wedoc_sid=")), "")
    if not sid:
        return {}
    from urllib.parse import urlencode
    from wecom_reports import ENDPOINT
    from open_wecom_browser import FORM, TEMPLATE
    query = urlencode({"f": "json", "flow_journaluuids": "placeholder", "form_id": FORM,
                       "sid": sid, "type": "11", "wedoc_xsrf": "1"})
    return {"cookie": cookie, "urls": [ENDPOINT + "?" + query], "template_id": TEMPLATE}
