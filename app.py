import hmac
import os
import secrets
import time
import webbrowser
import json
import subprocess
import sys
from pathlib import Path
import requests

from flask import Flask, Response, jsonify, render_template, request

from weekly import iso_week_dates
from discover import project_list, discover
from daily import build_daily
from draft_store import load_state, update_state, clear_state
from credentials import load_cookie, save_cookie
from protocol_login import login as protocol_login
from user_profile import get_profile, get_avatar
import wecom_reports
import platform_http
import wecom_browser_bridge
from weekly import FLOW, FORM, CHILD

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
CSRF = secrets.token_urlsafe(32)
session_cookie = load_cookie()
pending = {}
wecom_browser_process = None


@app.before_request
def protect_local_requests():
    if request.host.split(":")[0] not in {"localhost", "127.0.0.1", "[::1]"}:
        return jsonify(error="仅允许本机访问"), 403
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(token, CSRF):
            return jsonify(error="页面已失效，请刷新"), 403


@app.after_request
def secure_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/health")
def health():
    return Response("weekly-report-local", mimetype="text/plain")


@app.get("/")
def index():
    return render_template("index.html", csrf=CSRF, has_cookie=bool(session_cookie))


@app.get("/api/profile")
def profile_info():
    try:
        p = get_profile(session_cookie)
        return jsonify(name=p.name, status=p.status, gender=p.gender, position=p.position,
                       has_avatar=bool(p.avatar))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/profile/avatar")
def profile_avatar():
    try:
        data, mime = get_avatar(session_cookie)
        return Response(data, mimetype=mime)
    except ValueError:
        return Response(status=404)


@app.post("/api/account-login")
def account_login():
    global session_cookie
    data = request.get_json(silent=True) or {}
    try:
        cookie = protocol_login(data.get("username"), data.get("password"))
        save_cookie(cookie)
        session_cookie = cookie
        pending.clear()
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except OSError:
        return jsonify(error="登录成功但凭证保存失败，请检查文件权限"), 500


LOGIN_URL = "https://bee.ai-paas.com/SystemFrameWorkV3/Service.8b4d068a-ff2b-4261-8809-2e64fa68d33e.aspx"


@app.post("/api/open-login")
def open_login():
    try:
        if not webbrowser.open_new_tab(LOGIN_URL):
            return jsonify(error="系统默认浏览器未能打开，请手动访问登录地址"), 500
        return jsonify(ok=True)
    except (OSError, webbrowser.Error):
        return jsonify(error="无法启动默认浏览器，请手动访问登录地址"), 500


@app.post("/api/config")
def configure():
    global session_cookie
    data = request.get_json(silent=True) or {}
    try:
        cookie = data.get("cookie", "").strip()
        if not cookie or "\r" in cookie or "\n" in cookie:
            raise ValueError("请输入单行 Cookie")
        save_cookie(cookie)
        pending.clear()
        session_cookie = cookie
        return jsonify(ok=True, has_cookie=True)
    except (ValueError, TypeError):
        return jsonify(error="请输入单行 Cookie"), 400
    except OSError:
        return jsonify(error="Cookie 保存失败，请检查后端文件权限"), 500


@app.post("/api/config/clear")
def clear_config():
    global session_cookie
    try:
        save_cookie("")
        session_cookie = ""
        pending.clear()
        return jsonify(ok=True)
    except OSError:
        return jsonify(error="清除 Cookie 失败，请检查后端文件权限"), 500


@app.get("/api/drafts")
def get_drafts():
    try:
        return jsonify(load_state())
    except (OSError, ValueError):
        return jsonify(error="读取草稿失败，请检查后端 JSON 文件"), 500


@app.get("/api/wecom/status")
def wecom_status():
    try:
        config = wecom_browser_bridge.saved_config() or wecom_reports.load_config()
        return jsonify(configured=bool((wecom_browser_bridge.ROOT / "alive").exists() or (config.get("cookie") and config.get("urls"))),
                       list_enabled=bool(config.get("template_id")),
                       count=len(config.get("urls", [])))
    except (OSError, ValueError):
        return jsonify(error="企业微信配置读取失败"), 500


@app.post("/api/wecom/open-browser")
def open_wecom_browser():
    global wecom_browser_process
    if wecom_browser_process and wecom_browser_process.poll() is None:
        return jsonify(ok=True, already_open=True)
    try:
        import importlib.util
        if importlib.util.find_spec("playwright") is None:
            return jsonify(error="缺少 Playwright，请重新运行启动脚本安装依赖"), 400
        script = Path(__file__).resolve().with_name("open_wecom_browser.py")
        wecom_browser_process = subprocess.Popen([sys.executable, str(script)])
        return jsonify(ok=True)
    except OSError:
        return jsonify(error="无法启动浏览器，请检查本机 Chrome 安装"), 500


@app.post("/api/wecom/config")
def wecom_config():
    data = request.get_json(silent=True) or {}
    try:
        wecom_reports.save_config(data.get("cookie"), data.get("urls"), data.get("template_id"))
        return jsonify(ok=True)
    except (ValueError, TypeError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/import")
def wecom_import():
    data = request.get_json(silent=True) or {}
    try:
        week_days = iso_week_dates(data.get("week", ""))
        days = {d.isoformat() for d in week_days}
        config = wecom_browser_bridge.saved_config()
        if config:
            rows = wecom_reports.fetch_reports(week_days, config)
        elif (wecom_browser_bridge.ROOT / "alive").exists():
            rows = wecom_browser_bridge.request_reports(week_days)
        else:
            rows = wecom_reports.fetch_reports(week_days)
        return jsonify(rows=[r for r in rows if r["date"] in days])
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/drafts")
def save_drafts():
    data = request.get_json(silent=True) or {}
    try:
        update_state(data.get("action"), data.get("week"), data.get("draft"),
                     data.get("updated", 0))
        return jsonify(ok=True)
    except (OSError, ValueError, TypeError):
        return jsonify(error="保存草稿失败，请检查数据和后端文件权限"), 400


@app.post("/api/drafts/clear")
def clear_drafts():
    try:
        clear_state()
        return jsonify(ok=True)
    except OSError:
        return jsonify(error="清除草稿失败，请检查文件权限"), 500


@app.post("/api/projects")
def projects():
    if not session_cookie:
        return jsonify(error="请先保存登录 Cookie"), 400
    data = request.get_json(silent=True) or {}
    try:
        page = max(0, min(1000, int(data.get("page", 0))))
        keyword = str(data.get("keyword", ""))[:100]
        return jsonify(project_list(session_cookie, page, keyword))
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/report")
def report():
    data = request.get_json(silent=True) or {}
    try:
        if not session_cookie:
            raise ValueError("请先保存登录 Cookie")
        if data.get("submit") is True:
            token = data.get("token", "")
            item = pending.pop(token, None)
            if not item or time.time() - item["time"] > 300:
                raise ValueError("预览已过期或已使用，请重新检查")
            try:
                response = platform_http.request("POST", item["url"], data=item["payload"], headers={
                    "Cookie": session_cookie, "X-Requested-With": "XMLHttpRequest",
                    "Origin": "https://bee.ai-paas.com",
                    "Referer": "https://bee.ai-paas.com/SystemFrameWorkV3/",
                }, timeout=30)
            except requests.RequestException:
                return jsonify(error="提交结果未确认，请先到平台核查，勿重复提交"), 502
            try:
                result = response.json()
            except ValueError:
                result = {}
            success = response.status_code == 200 and isinstance(result, dict) and (
                result.get("IsSuccess") is True or result.get("Success") is True)
            return jsonify(confirmed=success, status=response.status_code)
        template = discover(session_cookie)
        payload = build_daily(template, session_cookie, data.get("week", ""), data.get("entries"))
        flow = json.loads(payload[FLOW])
        token = secrets.token_urlsafe(24)
        now = time.time()
        for key in list(pending):
            if now - pending[key]["time"] > 300:
                del pending[key]
        pending[token] = {"time": now, "url": template["url"], "payload": payload}
        return jsonify(ok=True, token=token, flow=flow["WorkFlowType"],
                       guid=flow["WorkFlowGUID"], count=len(data["entries"]),
                       form=json.loads(payload[FORM]), children=json.loads(payload[CHILD]),
                       step=payload["WorkFlowInstance_SubmitWorkFlowStep"])
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return jsonify(error=str(exc)), 400


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8765")), debug=False)
