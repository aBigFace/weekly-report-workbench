import hmac
import os
import secrets
import time
import json
from pathlib import Path
import requests

from flask import Flask, Response, jsonify, render_template, request

from report_workbench.core.weekly import iso_week_dates
from report_workbench.integrations.discover import project_list, discover
from report_workbench.core.daily import build_daily
from report_workbench.core.draft_store import load_state, update_state, clear_state
from report_workbench.integrations.credentials import load_cookie, save_cookie
from report_workbench.integrations.protocol_login import login as protocol_login
from report_workbench.integrations.user_profile import get_profile, get_avatar
from report_workbench.integrations import wecom_reports
from report_workbench.integrations import wecom_daily
from report_workbench.integrations import platform_http
from report_workbench.integrations import wecom_session
from report_workbench.integrations import wecom_qr
from report_workbench.integrations import session_checks
from report_workbench.core.weekly import FLOW, FORM, CHILD
from report_workbench.paths import initialize_storage
from report_workbench.core import daily_drafts
from report_workbench.core import daily_schedule
from datetime import datetime, timedelta, timezone

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
CSRF = secrets.token_urlsafe(32)
session_cookie = ""
pending = {}
daily_pending = {}


@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def api_error(error):
    if request.path.startswith("/api/"):
        return jsonify(error="工作台接口不可用，请重启本地服务并刷新页面"), error.code
    return error


@app.before_request
def protect_local_requests():
    global session_cookie
    if request.host.split(":")[0] not in {"localhost", "127.0.0.1", "[::1]"}:
        return jsonify(error="仅允许本机访问"), 403
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(token, CSRF):
            return jsonify(error="页面已失效，请刷新"), 403
    current_cookie = load_cookie()
    if current_cookie != session_cookie:
        session_cookie = current_cookie
        pending.clear()
        daily_pending.clear()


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
    view = request.args.get("view", "weekly")
    if view not in ("weekly", "daily"):
        view = "weekly"
    return render_template("index.html", csrf=CSRF, has_cookie=bool(session_cookie), view=view)


@app.get("/api/profile")
def profile_info():
    try:
        p = get_profile(session_cookie)
        return jsonify(name=p.name, status=p.status, gender=p.gender, position=p.position,
                       has_avatar=bool(p.avatar))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/account-status")
def account_status():
    return jsonify(authenticated=bool(session_cookie))


@app.get("/api/session-check")
def check_sessions():
    try:
        return jsonify(session_checks.check_report(request.args.get("report", "weekly")))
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
        daily_pending.clear()
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except OSError:
        return jsonify(error="登录成功但凭证保存失败，请检查文件权限"), 500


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
        daily_pending.clear()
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
        daily_pending.clear()
        return jsonify(ok=True)
    except OSError:
        return jsonify(error="清除 Cookie 失败，请检查后端文件权限"), 500


@app.get("/api/drafts")
def get_drafts():
    try:
        return jsonify(load_state())
    except (OSError, ValueError):
        return jsonify(error="读取草稿失败，请检查后端 JSON 文件"), 500


@app.route("/api/daily-schedule", methods=["GET", "POST"])
def daily_schedule_api():
    try:
        if request.method == "GET":
            return jsonify(daily_schedule.get())
        data = request.get_json(silent=True) or {}
        if data.get("delete") is True:
            return jsonify(daily_schedule.remove())
        return jsonify(daily_schedule.save(data.get("time"), data.get("days"),
                                           data.get("mode", "remind"), data.get("enabled", True),
                                           data.get("confirmed", False)))
    except (ValueError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.route("/api/daily-draft", methods=["GET", "POST"])
def daily_draft():
    date = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    try:
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            daily_drafts.save(date, data.get("answers"), data.get("recipients"))
            return jsonify(saved=True)
        return jsonify(date=date, draft=daily_drafts.load(date))
    except (ValueError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/wecom/qr/check")
def wecom_qr_check():
    return jsonify(authenticated=wecom_qr.valid_session())


@app.post("/api/wecom/qr/start")
def wecom_qr_start():
    wecom_qr.start()
    return jsonify(wecom_qr.status())


@app.get("/api/wecom/qr/status")
def wecom_qr_status():
    return jsonify(wecom_qr.status())


@app.get("/api/wecom/qr/image")
def wecom_qr_image():
    image = wecom_qr.image()
    return Response(image, mimetype="image/png") if image else Response(status=404)


@app.post("/api/wecom/qr/stop")
def wecom_qr_stop():
    wecom_qr.stop()
    return jsonify(ok=True)


@app.post("/api/wecom/logout")
def wecom_logout():
    try:
        wecom_qr.stop()
        wecom_session.clear_session()
        return jsonify(ok=True)
    except OSError:
        return jsonify(error="退出企业微信失败，请检查本地文件权限"), 500


@app.get("/api/wecom/status")
def wecom_status():
    try:
        config = wecom_session.saved_config() or wecom_reports.load_config()
        return jsonify(configured=bool(config.get("cookie") and config.get("urls")),
                       list_enabled=bool(config.get("template_id")),
                       count=len(config.get("urls", [])))
    except (OSError, ValueError):
        return jsonify(error="企业微信配置读取失败"), 500


@app.get("/api/wecom/profile")
def wecom_profile():
    try:
        profile = wecom_daily.wecom_identity()
        return jsonify(name=profile.get("name", ""), company=profile.get("company", ""),
                       has_avatar=bool(profile.get("avatar")))
    except (ValueError, OSError, KeyError, requests.RequestException) as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/wecom/profile/avatar")
def wecom_profile_avatar():
    try:
        data, mime = wecom_daily.wecom_avatar()
        return Response(data, mimetype=mime)
    except (ValueError, OSError, KeyError, requests.RequestException):
        return Response(status=404)


@app.get("/api/wecom/daily/template")
def wecom_daily_template():
    try:
        return jsonify(wecom_daily.public_template())
    except (ValueError, OSError, KeyError, requests.RequestException) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/session")
def save_wecom_session():
    cookie = str((request.get_json(silent=True) or {}).get("cookie", "")).strip()
    if not cookie or len(cookie) > 30000 or any(c in cookie for c in "\r\n"):
        return jsonify(error="请填写有效的单行企微 Cookie"), 400
    config = wecom_session.config_from_cookie(cookie)
    if not config:
        return jsonify(error="Cookie 缺少 wedoc_sid"), 400
    try:
        wecom_daily.read_template(config)
        wecom_session.write_json(wecom_session.SESSION, {"cookie": cookie})
        return jsonify(ok=True)
    except (ValueError, OSError, KeyError, requests.RequestException) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/daily")
def wecom_daily_submit():
    data = request.get_json(silent=True) or {}
    try:
        if data.get("submit") is True:
            token = data.get("token", "")
            item = daily_pending.pop(token, None)
            if not item or time.time() - item["time"] > 300:
                return jsonify(error="日报预览已过期或已使用，请重新检查"), 400
            try:
                response = wecom_daily.send_fields(item["fields"], item["params"], item["headers"])
            except requests.RequestException:
                return jsonify(error="提交结果未确认，请先在企微核查，勿重复提交"), 502
            return jsonify(confirmed=wecom_daily.confirmed(response), status=response.status_code)
        fields, params, headers = wecom_daily.prepare(data.get("answers"), data.get("recipients"))
        now = time.time()
        for key in list(daily_pending):
            if now - daily_pending[key]["time"] > 300:
                del daily_pending[key]
        token = secrets.token_urlsafe(24)
        daily_pending[token] = {"time": now, "fields": fields, "params": params, "headers": headers}
        return jsonify(token=token)
    except (ValueError, TypeError, KeyError, OSError, requests.RequestException) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/config")
def wecom_config():
    data = request.get_json(silent=True) or {}
    try:
        wecom_reports.save_config(data.get("cookie"), data.get("urls"), data.get("template_id"))
        return jsonify(ok=True)
    except (ValueError, TypeError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/logs")
def wecom_logs():
    data = request.get_json(silent=True) or {}
    try:
        config = wecom_session.saved_config() or wecom_reports.load_config()
        return jsonify(wecom_reports.submitted_page(config, data.get("cursor", 0)))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/logs/detail")
def wecom_log_detail():
    data = request.get_json(silent=True) or {}
    try:
        config = wecom_session.saved_config() or wecom_reports.load_config()
        return jsonify(wecom_reports.submitted_detail(config, data.get("id")))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/wecom/import")
def wecom_import():
    data = request.get_json(silent=True) or {}
    try:
        week_days = iso_week_dates(data.get("week", ""))
        days = {d.isoformat() for d in week_days}
        config = wecom_session.saved_config()
        if config:
            rows = wecom_reports.fetch_reports(week_days, config)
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
        checks = session_checks.check_report("weekly")
        if any(state != "valid" for state in checks.values()):
            return jsonify(error="周报需要有效的企业微信和内管系统会话，请检查登录状态", sessions=checks), 400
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
    initialize_storage()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8765")), debug=False)
