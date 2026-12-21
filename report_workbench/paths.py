"""Shared local data paths for the web workbench and MCP."""
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
LEGACY_PRIVATE = ROOT / "private"


def data_directory():
    override = os.environ.get("REPORT_WORKBENCH_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "report-workbench"


PRIVATE = data_directory()


def initialize_storage():
    """Copy legacy local files once, without overwriting shared data."""
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = PRIVATE / ".legacy-migration-v1"
    if marker.exists() or PRIVATE.resolve() == LEGACY_PRIVATE.resolve():
        return
    files = {
        "report_workbench.integrations.credentials.json": "report_workbench.integrations.credentials.json",
        "credentials.json": "report_workbench.integrations.credentials.json",
        "wecom-bridge/session.json": "wecom-bridge/session.json",
        "wecom-session.json": "wecom-session.json",
        "weekly-drafts.json": "weekly-drafts.json",
    }
    for source in (LEGACY_PRIVATE / "report_workbench.integrations.credentials.json",
                   LEGACY_PRIVATE / "credentials.json"):
        target = PRIVATE / "report_workbench.integrations.credentials.json"
        if source.exists() and not target.exists():
            _copy_private(source, target)
    for source_name, target_name in files.items():
        if source_name == "credentials.json":
            continue
        source, target = LEGACY_PRIVATE / source_name, PRIVATE / target_name
        if source.is_file() and not target.exists():
            _copy_private(source, target)
    drafts = LEGACY_PRIVATE / "mcp-drafts"
    if drafts.is_dir():
        for source in drafts.glob("*.json"):
            target = PRIVATE / "mcp-drafts" / source.name
            if not target.exists():
                _copy_private(source, target)
    marker.touch(mode=0o600, exist_ok=True)


def _copy_private(source, target):
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as out, source.open("rb") as src:
            shutil.copyfileobj(src, out)
        try:
            os.link(name, target)
        except FileExistsError:
            pass
    finally:
        Path(name).unlink(missing_ok=True)
