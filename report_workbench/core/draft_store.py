"""Atomic local JSON storage for weekly drafts. No login credentials are stored."""
from report_workbench.paths import PRIVATE
import json
import re
import tempfile
import threading
from pathlib import Path

ROOT = PRIVATE
FILE = ROOT / "weekly-drafts.json"
LOCK = threading.RLock()
WEEK = re.compile(r"^\d{4}-W\d{2}$")


def read_state():
    if not FILE.exists():
        return {"last_week": "", "default_project": None, "drafts": {}}
    with FILE.open(encoding="utf-8") as f:
        return json.load(f)


def load_state():
    with LOCK:
        return read_state()


def clear_state():
    with LOCK:
        FILE.unlink(missing_ok=True)


def update_state(action, week, draft=None, updated=0):
    if not isinstance(week, str) or not WEEK.fullmatch(week):
        raise ValueError("周次格式错误")
    if action not in ("save", "delete", "select"):
        raise ValueError("操作无效")
    if action == "save":
        if not isinstance(draft, dict) or not isinstance(draft.get("rows"), list):
            raise ValueError("草稿格式错误")
        if len(draft["rows"]) > 100:
            raise ValueError("明细最多 100 条")
        draft = {"rows": [
            {**{k: str(row.get(k, ""))[:10000] for k in ("date", "content", "hours")},
             "source": "wecom" if row.get("source") == "wecom" else "",
             "skip_wecom": row.get("skip_wecom") is True,
             "project": row.get("project") if isinstance(row.get("project"), dict) else None}
            for row in draft["rows"] if isinstance(row, dict)
        ], "project": draft.get("project") if isinstance(draft.get("project"), dict) else None,
            "updated": int(updated)}
    with LOCK:
        state = read_state()
        if action == "save":
            old = state["drafts"].get(week, {})
            if int(updated) < old.get("updated", 0):
                return
            state["drafts"][week] = draft
            state["default_project"] = draft["project"]
        elif action == "delete":
            state["drafts"].pop(week, None)
        state["last_week"] = week
        ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT,
                                         prefix="draft-", delete=False) as f:
            tmp = Path(f.name)
            try:
                json.dump(state, f, ensure_ascii=False, indent=2)
                f.flush()
            except Exception:
                tmp.unlink(missing_ok=True)
                raise
        try:
            tmp.replace(FILE)
        finally:
            tmp.unlink(missing_ok=True)


def fill_week_from_wecom(week, days, reports):
    """Fill empty daily rows only. Existing text and project selections survive."""
    import time
    if len(days) != 5:
        raise ValueError("需要五个工作日")
    by_date = {}
    for report in reports:
        day = report.get("date")
        content = str(report.get("content") or "").strip()
        if day in days and content and content not in by_date.setdefault(day, []):
            by_date[day].append(content)
    with LOCK:
        state = read_state()
        existing = state["drafts"].get(week, {})
        rows = [dict(row) for row in existing.get("rows", [])]
        project = existing.get("project") or state.get("default_project")
        filled = 0
        for day in days:
            matches = [row for row in rows if row.get("date") == day]
            if not matches:
                row = {"date": day, "content": "", "hours": "8", "project": None}
                rows.append(row)
                matches = [row]
            if day not in by_date or any(str(row.get("content") or "").strip() for row in matches):
                continue
            row = next((r for r in matches if not r.get("skip_wecom")), None)
            if row is None:
                continue
            content = "\n\n".join(by_date[day])
            if len(content) > 10000:
                raise ValueError("单日内容超过草稿长度限制，请先精简")
            row.update(content=content, source="wecom")
            filled += 1
        rows.sort(key=lambda row: row.get("date", ""))
        updated = max(int(time.time() * 1000), existing.get("updated", 0) + 1)
        draft = {"rows": rows, "project": project}
        update_state("save", week, draft, updated)
        return {"week": week, "filled_days": filled, "draft": draft,
                "days_without_logs": [day for day in days if day not in by_date]}
