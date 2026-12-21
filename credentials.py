"""Local credential storage, separate from report drafts."""
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "private"
FILE = ROOT / "credentials.json"


def load_cookie():
    if FILE.exists():
        with FILE.open(encoding="utf-8") as f:
            data = json.load(f)
        return str(data.get("cookie", ""))
    return os.environ.get("BEE_COOKIE", "")


def save_cookie(cookie):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT,
                                     prefix="credentials-", delete=False) as f:
        tmp = Path(f.name)
        try:
            os.chmod(tmp, 0o600)
            json.dump({"cookie": cookie}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(FILE)
    finally:
        tmp.unlink(missing_ok=True)
