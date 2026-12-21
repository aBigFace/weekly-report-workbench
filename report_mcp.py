"""Local MCP tools for the report workbench. Run with Python over stdio."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
import tempfile

if __name__ == "__main__":
    from report_workbench.updater import bootstrap
    bootstrap()

from mcp.server.fastmcp import FastMCP
import requests
from report_workbench.integrations import credentials
from report_workbench.integrations import discover
from report_workbench.integrations import wecom_daily
from report_workbench.integrations import wecom_reports
from report_workbench.integrations import wecom_session
from report_workbench.integrations import session_checks
from report_workbench.paths import PRIVATE, initialize_storage
from report_workbench.core import daily_drafts
from report_workbench.core import daily_schedule
from report_workbench.core import draft_store
from report_workbench.core.weekly import iso_week_dates

mcp = FastMCP("weekly-report-workbench")
ROOT = Path(__file__).resolve().parent
_login_processes = {}
_previews = {}


def open_login(kind):
    previous = _login_processes.get(kind)
    if previous is None or previous.poll() is not None:
        _login_processes[kind] = subprocess.Popen(
            [sys.executable, str(ROOT / "mcp_login.py"), kind],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=(os.name != "nt"))
    name = "企业微信扫码" if kind == "wecom" else "内管系统账号密码"
    return f"请在本机浏览器完成{name}登录，然后重新调用此工具。"


@mcp.tool()
def open_workbench(view: str = "weekly") -> str:
    """打开本地网页工作台。view 为 daily（日报）或 weekly（周报）。"""
    if view not in ("daily", "weekly"):
        raise ValueError("view 仅支持 daily 或 weekly")
    launcher = ROOT / "launch.py"
    process = subprocess.Popen(
        [sys.executable, str(launcher), "--view", view], cwd=ROOT,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=(os.name != "nt"))
    try:
        code = process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        code = None
    if code not in (None, 0):
        raise ValueError("工作台启动失败，请在项目目录运行 python launch.py 查看错误")
    return "已请求打开本地" + ("日报" if view == "daily" else "周报") + "工作台。"


def require_wecom():
    config = wecom_session.saved_config()
    if not config:
        raise ValueError(open_login("wecom"))
    try:
        wecom_daily.read_template(config)
    except (ValueError, KeyError):
        raise ValueError(open_login("wecom")) from None
    return config


@mcp.tool()
def login(service: str = "wecom") -> str:
    """打开本地登录窗口。service 为 wecom（扫码）或 platform（内管账号密码）。"""
    if service not in ("wecom", "platform"):
        raise ValueError("service 仅支持 wecom 或 platform")
    return open_login(service)


@mcp.tool()
def login_status(report_type: str = "weekly") -> dict:
    """验证报告所需会话。daily 仅检查企微，weekly 检查企微和内管。"""
    states = session_checks.check_report(report_type)
    return {name: state == "valid" for name, state in states.items()}


@mcp.tool()
def get_daily_schedule() -> dict:
    """查看本机日报定时任务和最近执行状态。"""
    return daily_schedule.get()


@mcp.tool()
def set_daily_schedule(time: str, days: list[int], mode: str = "remind",
                       enabled: bool = True, confirmed: bool = False) -> dict:
    """设置本机日报定时任务。时间为中国时区 HH:MM，days 为周一至周日 1 至 7。
    remind 提醒核对草稿，submit 自动提交当天已保存草稿。
    仅在用户明确授权自动提交后传 confirmed=True。"""
    return daily_schedule.save(time, days, mode, enabled, confirmed)


@mcp.tool()
def delete_daily_schedule() -> dict:
    """删除本机日报定时任务，保留日报草稿及执行记录。"""
    return daily_schedule.remove()


@mcp.tool()
def daily_template() -> dict:
    """读取企业微信日报题目和默认汇报对象，供撰写日报。"""
    require_wecom()
    return wecom_daily.public_template()


@mcp.tool()
def list_daily_logs(cursor: int = 0, limit: int = 20) -> dict:
    """读取已提交日报列表。用 next_cursor 翻页，0 为首页。"""
    if not 1 <= limit <= 50:
        raise ValueError("limit 须为 1 至 50")
    return wecom_reports.submitted_page(require_wecom(), cursor, limit)


@mcp.tool()
def daily_log_detail(log_id: str) -> dict:
    """读取一条已提交日报的内容及汇报对象。"""
    return wecom_reports.submitted_detail(require_wecom(), log_id)


@mcp.tool()
def search_projects(keyword: str = "", page: int = 0) -> dict:
    """查询内管系统项目。page 从 0 开始。"""
    states = session_checks.check_report("weekly")
    for service, state in states.items():
        if state in ("missing", "expired"):
            raise ValueError(open_login(service))
        if state == "unavailable":
            raise ValueError(("企业微信" if service == "wecom" else "内管系统") + "连接失败，请稍后重试")
    cookie = credentials.load_cookie()
    if not cookie:
        raise ValueError(open_login("platform"))
    if page < 0 or page > 1000:
        raise ValueError("页码无效")
    try:
        return discover.project_list(cookie, page, keyword[:100])
    except ValueError as exc:
        if "登录" in str(exc) or "Cookie" in str(exc):
            raise ValueError(open_login("platform")) from None
        raise


@mcp.tool()
def generate_weekly_draft(week: str = "") -> dict:
    """从企微已提交日报生成周报草稿，默认中国时区本周。保留已有内容，不提交。"""
    if not week:
        year, number, _ = datetime.now(timezone(timedelta(hours=8))).date().isocalendar()
        week = f"{year}-W{number:02d}"
    days = iso_week_dates(week)
    states = session_checks.check_report("weekly")
    for service, state in states.items():
        if state in ("missing", "expired"):
            raise ValueError(open_login(service))
        if state != "valid":
            raise ValueError(("企业微信" if service == "wecom" else "内管系统") + "连接失败，请稍后重试")
    config = wecom_session.saved_config()
    reports = wecom_reports.fetch_reports(days, config)
    result = draft_store.fill_week_from_wecom(week, [day.isoformat() for day in days], reports)
    result["message"] = "已保存周报草稿。请核对内容并选择项目，尚未提交。"
    return result


def today():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


@mcp.tool()
def save_daily_draft(answers: dict[str, str], recipients: list[str]) -> dict:
    """将今天的日报草稿保存到本机，不提交。answers 的键为模板题目 ID。"""
    if not answers or any(len(v) > 20000 for v in answers.values()):
        raise ValueError("草稿内容为空或过长")
    date = today()
    daily_drafts.save(date, answers, recipients)
    return {"date": date, "saved": True}


@mcp.tool()
def load_daily_draft() -> dict:
    """读取本机今天的日报草稿。"""
    date = today()
    return {"date": date, "draft": daily_drafts.load(date)}


@mcp.tool()
def preview_daily(answers: dict[str, str], recipients: list[str]) -> dict:
    """校验并预览日报。answers 使用模板题目 ID，recipients 使用汇报对象 vid。不会提交。"""
    require_wecom()
    fields, params, headers = wecom_daily.prepare(answers, recipients)
    now = time.time()
    for key in list(_previews):
        if now - _previews[key][0] > 300:
            del _previews[key]
    token = secrets.token_urlsafe(24)
    _previews[token] = (now, fields, params, headers)
    return {"preview_token": token, "answers": answers, "recipients": recipients,
            "message": "校验通过，尚未提交。请让用户确认后再提交。"}


@mcp.tool()
def submit_daily(preview_token: str, confirmed: bool = False) -> dict:
    """仅在用户明确确认预览内容后调用。提交结果不确定时请先核查企微。"""
    if not confirmed:
        raise ValueError("需要用户明确确认后才能提交")
    require_wecom()
    item = _previews.pop(preview_token, None)
    if not item or time.time() - item[0] > 300:
        raise ValueError("预览已过期或已使用，请重新预览")
    _, fields, params, headers = item
    try:
        response = wecom_daily.send_fields(fields, params, headers)
    except requests.RequestException:
        raise ValueError("提交结果未确认，请先在企微核查，勿重复提交") from None
    return {"confirmed": wecom_daily.confirmed(response), "status": response.status_code,
            "message": "请在企业微信核查提交记录，未确认时勿重复提交。"}


if __name__ == "__main__":
    initialize_storage()
    mcp.run(transport="stdio")
