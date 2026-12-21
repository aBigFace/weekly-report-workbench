"""Local daily schedule, shared by the workbench and MCP."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import re
import sqlite3

from report_workbench.paths import PRIVATE

CHINA = timezone(timedelta(hours=8))


@contextmanager
def database():
    PRIVATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(PRIVATE / "daily-schedule.sqlite3", timeout=15)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS schedule (id INTEGER PRIMARY KEY, time TEXT, days TEXT, mode TEXT, enabled INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS runs (date TEXT PRIMARY KEY, status TEXT)")
        yield db
        db.commit()
    finally:
        db.close()


def get():
    with database() as db:
        row = db.execute("SELECT time, days, mode, enabled FROM schedule WHERE id=1").fetchone()
        last = db.execute("SELECT date, status FROM runs ORDER BY date DESC LIMIT 1").fetchone()
    import json
    return {"schedule": {"time": row[0], "days": json.loads(row[1]), "mode": row[2],
                         "enabled": bool(row[3])} if row else None,
            "last_run": {"date": last[0], "status": last[1]} if last else None}


def save(time, days, mode="remind", enabled=True, confirmed=False):
    import json
    if not isinstance(time, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time):
        raise ValueError("时间格式应为 HH:MM")
    if not isinstance(days, list) or not days or any(type(d) is not int or not 1 <= d <= 7 for d in days):
        raise ValueError("日期应为 1 至 7，代表周一至周日")
    if mode not in ("remind", "submit") or type(enabled) is not bool:
        raise ValueError("任务设置无效")
    if mode == "submit" and enabled and confirmed is not True:
        raise ValueError("自动提交需要明确确认")
    if enabled:
        from report_workbench.integrations import schedule_service
        schedule_service.ensure()
    with database() as db:
        db.execute("INSERT OR REPLACE INTO schedule VALUES (1,?,?,?,?)",
                   (time, json.dumps(sorted(set(days))), mode, int(enabled)))
    return get()


def remove():
    with database() as db:
        db.execute("DELETE FROM schedule")
    from report_workbench.integrations import schedule_service
    schedule_service.remove()
    return get()


def tick(now=None):
    now = (now or datetime.now(CHINA)).astimezone(CHINA)
    config = get()["schedule"]
    if not config or not config["enabled"] or now.isoweekday() not in config["days"] or now.strftime("%H:%M") != config["time"]:
        return
    date = now.date().isoformat()
    with database() as db:
        cursor = db.execute("INSERT OR IGNORE INTO runs VALUES (?,?)", (date, "执行中，请核查结果"))
        if not cursor.rowcount:
            return
    status = "请填写今天的日报草稿"
    sending = False
    try:
        from report_workbench.core import daily_drafts
        from report_workbench.integrations import wecom_daily
        draft = daily_drafts.load(date)
        if draft and draft.get("answers"):
            fields, params, headers = wecom_daily.prepare(draft["answers"], draft.get("recipients", []))
            if config["mode"] == "submit":
                from report_workbench.integrations import wecom_reports, wecom_session
                cursor = 0
                already_submitted = False
                for _ in range(20):
                    page = wecom_reports.submitted_page(wecom_session.saved_config(), cursor, 50)
                    if any(row["date"] == date for row in page["rows"]):
                        already_submitted = True
                        break
                    if page["next_cursor"] is None or any(row["date"] < date for row in page["rows"]):
                        break
                    cursor = page["next_cursor"]
                else:
                    raise ValueError("无法核查当天提交记录")
                # Recheck authorization immediately before sending.
                if already_submitted:
                    status = "当天已有提交记录，已跳过"
                elif get()["schedule"] != config:
                    status = "任务设置已变更，未提交"
                else:
                    sending = True
                    response = wecom_daily.send_fields(fields, params, headers)
                    status = "企微已确认提交" if wecom_daily.confirmed(response) else "提交结果未确认，请先在企微核查"
            else:
                status = "草稿校验通过，请打开工作台确认提交"
    except Exception:
        status = ("提交结果未确认，请先在企微核查" if sending
                  else "登录或校验失败，未提交")
    with database() as db:
        db.execute("UPDATE runs SET status=? WHERE date=?", (status, date))
    if config["mode"] == "remind" or status != "企微已确认提交":
        from report_workbench.integrations.schedule_service import notify
        notify(status)
