"""Protocol-only WeCom journal composition and submission."""
import html
import json
from urllib.parse import parse_qs, urlencode, urlsplit
from pathlib import Path
import subprocess
import sys

import requests
from report_workbench.integrations import wecom_session as bridge
from report_workbench.integrations import wecom_reports as reports

HOST = "https://doc.weixin.qq.com"
COMBINE = HOST + "/journal/get_template_combine_info"
TEMPLATE = HOST + "/wework/journal/wwdoc/api/tpl_info"
SUBMIT = HOST + "/formcol/answer_page"


def connection():
    config = bridge.saved_config()
    if not config:
        raise ValueError("请先保存有效的企业微信登录会话")
    query = parse_qs(urlsplit(config["urls"][0]).query)
    return config, {"sid": query["sid"][0], "wedoc_xsrf": "1"}, {
        "Cookie": config["cookie"], "Origin": HOST,
        "Referer": HOST + "/journal/create", "X-Requested-With": "XMLHttpRequest"}


def read_template(config=None):
    if config is None:
        config, params, headers = connection()
    else:
        query = parse_qs(urlsplit(config["urls"][0]).query)
        params = {"sid": query["sid"][0], "wedoc_xsrf": "1"}
        headers = {"Cookie": config["cookie"], "Origin": HOST, "Referer": HOST + "/journal/create",
                   "X-Requested-With": "XMLHttpRequest"}
    query = parse_qs(urlsplit(config["urls"][0]).query)
    response = reports.post_read(COMBINE, params=params, headers=headers, timeout=20, json={
        "form_id": query["form_id"][0], "fetch_journal_list": False,
        "is_answer_from_share": False, "is_answer_from_workplace": False,
        "is_only_view": False, "is_pre_create": False})
    if response.status_code != 200:
        raise ValueError("企微模板读取失败，请检查登录会话")
    data = response.json()
    if data.get("head", {}).get("ret") != 0:
        raise ValueError("企微模板登录状态已失效")
    body = data.get("body") or {}
    info = body.get("form_info") or {}
    questions = (info.get("question") or {}).get("items") or []
    if not body.get("base_form_id") or not body.get("template_id") or not questions:
        raise ValueError("企微模板结构不完整")
    response = read_template_info(body["template_id"], params, headers)
    if response.get("errcode") != 0:
        raise ValueError("企微收件人配置读取失败")
    meta = response.get("meta_info") or {}
    managers = response.get("appro") or []
    others = [] if meta.get("mngreporter_change") == 1 else response.get("notify_appro") or []
    return {"base_form_id": body["base_form_id"], "template_id": body["template_id"],
            "questions": questions, "managers": managers, "reporters": others,
            "rooms": response.get("roomlist") or []}


def read_template_info(template_id, params, headers):
    url = TEMPLATE + "?" + urlencode({**params, "tempid": template_id})
    response = get_read(url, headers)
    if response.status_code != 200:
        raise ValueError("企微收件人配置读取失败")
    data = response.json().get("data") or {}
    for key in ("appro", "notify_appro", "roomlist", "meta_info"):
        if isinstance(data.get(key), str):
            data[key] = json.loads(data[key])
    return data


def get_read(url, headers):
    if urlsplit(url).netloc != "doc.weixin.qq.com":
        raise ValueError("企微地址无效")
    if sys.platform != "darwin" or not Path("/usr/bin/curl").exists():
        return requests.get(url, headers=headers, timeout=20, allow_redirects=False)
    def quote(v):
        return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    options = ["url = " + quote(url), "silent", "show-error", "max-time = 20",
               "write-out = " + quote("\n__WECOM_STATUS__%{http_code}")]
    options.extend("header = " + quote(k + ": " + v) for k, v in headers.items())
    try:
        p = subprocess.run(["/usr/bin/curl", "--config", "-"], input="\n".join(options).encode(),
                           capture_output=True, timeout=25, check=True)
        body, status = p.stdout.rsplit(b"\n__WECOM_STATUS__", 1)
        r = requests.Response()
        r.status_code, r._content = int(status), body
        return r
    except (OSError, ValueError, subprocess.SubprocessError):
        raise requests.RequestException("企微 HTTPS 请求失败") from None


def public_template():
    t = read_template()
    return {"questions": [{"id": str(q["question_id"]), "title": q.get("title", ""),
                            "type": q.get("reply_type"), "required": bool(q.get("must_reply"))}
                           for q in t["questions"]],
            "recipients": [{"vid": str(p["vid"]), "name": p.get("name", "")}
                           for p in t["managers"] + t["reporters"] if p.get("vid")]}


def build_fields(template, answers, selected):
    if not isinstance(answers, dict) or not isinstance(selected, list):
        raise ValueError("日报内容格式错误")
    allowed = {str(q["question_id"]): q for q in template["questions"]}
    items = []
    for key, value in answers.items():
        if key not in allowed or allowed[key].get("reply_type") != 24:
            raise ValueError("日报题目不支持当前输入")
        if not isinstance(value, str) or len(value) > 20000:
            raise ValueError("日报内容格式或长度无效")
        if value.strip():
            rich = "".join("<p>" + html.escape(line) + "</p>" for line in value.strip().splitlines())
            items.append({"question_id": allowed[key]["question_id"],
                          "rich_text_reply": {"text_reply": rich}, "reply_type": 24,
                          "qdata_sub_type": "", "valid_qdata_sub_type": True})
    for key, q in allowed.items():
        if q.get("must_reply") and not any(str(i["question_id"]) == key for i in items):
            raise ValueError("请填写" + q.get("title", "必填题目"))
    if not items:
        raise ValueError("请填写日报内容")
    chosen = {str(v) for v in selected}
    managers = [{"vid": p["vid"]} for p in template["managers"] if str(p.get("vid")) in chosen]
    reporters = [{"vid": p["vid"]} for p in template["reporters"] if str(p.get("vid")) in chosen
                 and str(p.get("vid")) not in {str(m["vid"]) for m in managers}]
    if not managers and not reporters:
        raise ValueError("请选择汇报对象")
    if chosen != {str(p["vid"]) for p in managers + reporters}:
        raise ValueError("汇报对象已变化，请刷新模板")
    dumps = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    base, tid = template["base_form_id"], template["template_id"]
    return {"form_id": base, "form_reply": dumps({"items": items}), "type": "8",
            "check_setting": dumps({"can_anonymous": 2}), "use_anonymous": "false",
            "submit_again": "true", "wwjournal_data": dumps({"entry": {
                "mngreporter": managers, "reporter": reporters, "templateid": tid,
                "doc_info": {"type": 2, "form_id": base, "template_id": tid}}}), "f": "json"}


def send_fields(fields, params, headers):
    """Send exactly once. A network failure leaves the result unconfirmed."""
    url = SUBMIT + "?" + urlencode(params)
    if sys.platform == "darwin" and Path("/usr/bin/curl").exists():
        def quote(v):
            return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
        options = ["url = " + quote(url), "silent", "show-error", "max-time = 30",
                   "write-out = " + quote("\n__WECOM_STATUS__%{http_code}")]
        options.extend("header = " + quote(k + ": " + v) for k, v in headers.items())
        # form-string keeps user text literal, including leading @ characters.
        options.extend("form-string = " + quote(k + "=" + v) for k, v in fields.items())
        try:
            p = subprocess.run(["/usr/bin/curl", "--config", "-"], input="\n".join(options).encode(),
                               capture_output=True, timeout=35, check=True)
            body, status = p.stdout.rsplit(b"\n__WECOM_STATUS__", 1)
            r = requests.Response()
            r.status_code, r._content = int(status), body
            return r
        except (OSError, ValueError, subprocess.SubprocessError):
            raise requests.RequestException("提交结果未确认") from None
    return requests.post(url, headers=headers, files=[(k, (None, v)) for k, v in fields.items()],
                         timeout=30, allow_redirects=False)


_identity_cache = {}


def wecom_identity():
    import hashlib
    import time
    config = bridge.saved_config()
    if not config:
        raise ValueError("请先登录企业微信")
    key = hashlib.sha256(config["cookie"].encode()).hexdigest()
    cached = _identity_cache.get(key)
    if cached and time.monotonic() - cached[0] < 300:
        return cached[1]
    page = reports.submitted_page(config, limit=1)
    if not page["rows"]:
        raise ValueError("暂无已提交日志，无法从日志读取个人资料")
    identity = reports.submitted_detail(config, page["rows"][0]["id"])["identity"]
    if not identity.get("name"):
        raise ValueError("企微未返回个人资料")
    avatar = urlsplit(identity.get("avatar") or "")
    if avatar.scheme != "https" or avatar.hostname not in {"wework.qpic.cn", "wework.qlogo.cn", "wx.qlogo.cn"}:
        identity["avatar"] = ""
    _identity_cache.clear()
    _identity_cache[key] = (time.monotonic(), identity)
    return identity


def wecom_avatar():
    url = wecom_identity().get("avatar")
    if not url:
        raise ValueError("暂无企微头像")
    try:
        response = requests.get(url, timeout=15, allow_redirects=False, stream=True)
        if response.status_code != 200:
            raise ValueError("头像读取失败")
        mime = response.headers.get("Content-Type", "").split(";")[0].lower()
        if mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
            raise ValueError("头像格式不支持")
        data = bytearray()
        with response:
            for chunk in response.iter_content(16384):
                data.extend(chunk)
                if len(data) > 2 * 1024 * 1024:
                    raise ValueError("头像文件过大")
        return bytes(data), mime
    except requests.RequestException:
        raise ValueError("无法读取企微头像") from None


def prepare(answers, recipients):
    config, params, headers = connection()
    return build_fields(read_template(config), answers, recipients), params, headers


def confirmed(response):
    if response.status_code != 200:
        return False
    try:
        data = response.json()
        return data.get("head", {}).get("ret") == 0 and bool(
            (data.get("body") or {}).get("answer_replys") or
            (data.get("body") or {}).get("answer_id"))
    except (ValueError, AttributeError):
        return False
