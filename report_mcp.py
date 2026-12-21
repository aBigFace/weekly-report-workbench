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

from mcp.server.fastmcp import FastMCP
import requests
from report_workbench.integrations import credentials
from report_workbench.integrations import discover
from report_workbench.integrations import wecom_daily
from report_workbench.integrations import wecom_reports
from report_workbench.integrations import wecom_session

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
def login_status() -> dict:
    """检查本地保存的会话是否可用，不返回凭证。"""
    result = {"wecom": False, "platform": False}
    try:
        config = wecom_session.saved_config()
        if config:
            wecom_daily.read_template(config)
            result["wecom"] = True
    except (ValueError, KeyError, OSError, requests.RequestException):
        pass
    try:
        cookie = credentials.load_cookie()
        if cookie:
            from report_workbench.core.daily import identity
            identity(cookie)
            discover.discover(cookie)
            result["platform"] = True
    except (ValueError, KeyError, OSError, requests.RequestException):
        pass
    return result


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


def today():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


@mcp.tool()
def save_daily_draft(answers: dict[str, str], recipients: list[str]) -> dict:
    """将今天的日报草稿保存到本机，不提交。answers 的键为模板题目 ID。"""
    if not answers or any(len(v) > 20000 for v in answers.values()):
        raise ValueError("草稿内容为空或过长")
    folder = ROOT / "private" / "mcp-drafts"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = {"date": today(), "answers": answers, "recipients": recipients}
    fd, name = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(name, folder / (data["date"] + ".json"))
    finally:
        Path(name).unlink(missing_ok=True)
    return {"date": data["date"], "saved": True}


@mcp.tool()
def load_daily_draft() -> dict:
    """读取本机今天的日报草稿。"""
    file = ROOT / "private" / "mcp-drafts" / (today() + ".json")
    if not file.exists():
        return {"date": today(), "draft": None}
    return {"date": today(), "draft": json.loads(file.read_text(encoding="utf-8"))}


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
    mcp.run(transport="stdio")
