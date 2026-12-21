"""Private local storage for the WeCom protocol session."""
from report_workbench.paths import PRIVATE
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlencode

ROOT = PRIVATE / "wecom-bridge"
SESSION = ROOT / "session.json"
# Existing template identifiers retain compatibility with the saved session.
FORM = "AKkAQwcBABIAH0AOwboABM9XWPZD1ySej_base"
TEMPLATE = "journal_1970325139047337_1688850994434037_163920518_1539230346"


def write_json(path, data):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def config_from_cookie(cookie):
    sid = next((part.split("=", 1)[1] for part in cookie.split("; ")
                if part.startswith("wedoc_sid=")), "")
    if not sid:
        return {}
    from report_workbench.integrations.wecom_reports import ENDPOINT
    query = urlencode({"f": "json", "flow_journaluuids": "placeholder", "form_id": FORM,
                       "sid": sid, "type": "11", "wedoc_xsrf": "1"})
    return {"cookie": cookie, "urls": [ENDPOINT + "?" + query], "template_id": TEMPLATE}


def saved_config():
    if not SESSION.exists():
        return {}
    cookie = json.loads(SESSION.read_text(encoding="utf-8")).get("cookie", "")
    return config_from_cookie(cookie)


def clear_session():
    from report_workbench.integrations.wecom_reports import FILE
    SESSION.unlink(missing_ok=True)
    FILE.unlink(missing_ok=True)
