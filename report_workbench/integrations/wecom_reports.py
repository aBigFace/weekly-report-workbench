"""Read the captured WeCom journal-detail endpoint using a supplied session."""
from report_workbench.paths import PRIVATE
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
import re
import subprocess
import sys

import requests

ROOT = PRIVATE
FILE = ROOT / "wecom-session.json"
ENDPOINT = "https://doc.weixin.qq.com/formcol/answer_page"
LIST_ENDPOINT = "https://doc.weixin.qq.com/wework/journal/get_journal_list"
CN = timezone(timedelta(hours=8))


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignore += 1
        elif not self.ignore and tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.ignore:
            self.ignore -= 1
        elif not self.ignore and tag in ("p", "div", "li") and self.parts:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignore:
            self.parts.append(data)


def plain_text(value):
    parser = TextParser()
    parser.feed(str(value or ""))
    return "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())


def normalize_url(value):
    """Accept only the captured read endpoint, with a fixed destination."""
    parts = urlsplit(str(value).strip())
    if parts.scheme != "https" or parts.netloc != "doc.weixin.qq.com" or parts.path != "/formcol/answer_page":
        raise ValueError("请使用 doc.weixin.qq.com 的 answer_page 查询地址")
    query = parse_qs(parts.query)
    keys = ("f", "flow_journaluuids", "form_id", "sid", "type", "wedoc_xsrf")
    if any(len(query.get(k, [])) != 1 or not query[k][0] for k in keys):
        raise ValueError("日志地址缺少查询参数")
    if query["f"][0] != "json" or query["type"][0] != "11":
        raise ValueError("仅支持已抓包的 JSON 日志详情请求")
    return ENDPOINT + "?" + urlencode({k: query[k][0] for k in keys})


def load_config():
    if not FILE.exists():
        return {}
    return json.loads(FILE.read_text(encoding="utf-8"))


def save_config(cookie, urls, template_id=None):
    old = load_config()
    cookie = str(cookie or old.get("cookie", "")).strip()
    if not cookie or any(c in cookie for c in "\r\n") or "wedoc_sid=" not in cookie:
        raise ValueError("请填写包含 wedoc_sid 的单行 Cookie")
    urls = urls or old.get("urls", [])
    if not isinstance(urls, list) or not 1 <= len(urls) <= 50:
        raise ValueError("请填写 1 至 50 个日志详情查询地址")
    urls = list(dict.fromkeys(normalize_url(u) for u in urls))
    template_id = str(template_id or old.get("template_id", "")).strip()
    if template_id and not re.fullmatch(r"journal_[A-Za-z0-9_]+", template_id):
        raise ValueError("模板 ID 格式错误")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=ROOT, prefix="wecom-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"cookie": cookie, "urls": urls, "template_id": template_id}, f, ensure_ascii=False)
        os.replace(name, FILE)
    finally:
        Path(name).unlink(missing_ok=True)


def parse_response(data, include_details=False):
    if not isinstance(data, dict) or data.get("head", {}).get("ret") != 0:
        raise ValueError("企业微信接口返回失败，请检查登录态")
    body = data.get("body") or {}
    if not body.get("has_login"):
        raise ValueError("企业微信登录已失效，请更新 Cookie")
    questions = {q.get("question_id"): q.get("title", "") for q in
                 (body.get("form", {}).get("question", {}).get("items") or [])}
    results = []
    for reply in body.get("answer_replys") or []:
        entry = reply.get("jouranl_entry") or {}
        stamp = entry.get("template_period_time_start") or entry.get("createtime") or reply.get("ctime")
        if not isinstance(stamp, (int, float)) or stamp <= 0:
            continue
        day = datetime.fromtimestamp(stamp, CN).date().isoformat()
        answers = []
        fields = []
        for item in (reply.get("form_reply") or {}).get("items") or []:
            title = questions.get(item.get("question_id"), "")
            rich = item.get("rich_text_reply") or {}
            text = plain_text(rich.get("text_reply") or item.get("text_reply"))
            if text and title:
                fields.append({"title": title, "content": text})
            if text and title in ("今日工作", "今日完成工作", "今日工作内容", "工作内容"):
                answers.append(text)
        if answers or (include_details and fields):
            row = {"date": day, "content": "\n".join(answers)}
            if include_details:
                row["fields"] = fields
            results.append(row)
    return results


def post_read(url, *, headers, timeout, json=None, params=None, **kwargs):
    """Use macOS system TLS verification if Python's CA bundle cannot validate."""
    kwargs.pop("allow_redirects", None)
    try:
        return requests.post(url, headers=headers, timeout=timeout, json=json,
                             params=params, allow_redirects=False, **kwargs)
    except requests.exceptions.SSLError:
        if sys.platform != "darwin" or not Path("/usr/bin/curl").exists():
            raise
    import json as json_module
    if params:
        url += ("&" if "?" in url else "?") + urlencode(params)
    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    lines = ["url = " + quote(url), "request = POST", "silent", "show-error",
             "max-time = " + str(timeout),
             "write-out = " + quote("\n__WECOM_HTTP_STATUS__%{http_code}")]
    for key, value in headers.items():
        lines.append("header = " + quote(key + ": " + value))
    if json is not None:
        lines.append('header = "Content-Type: application/json"')
        lines.append("data-binary = " + quote(json_module.dumps(json, ensure_ascii=False)))
    elif kwargs.get("data") is not None:
        lines.append('data = ""')
    try:
        proc = subprocess.run(["/usr/bin/curl", "--config", "-"], input="\n".join(lines).encode(),
                              capture_output=True, timeout=timeout + 5, check=True)
        body, status = proc.stdout.rsplit(b"\n__WECOM_HTTP_STATUS__", 1)
        response = requests.Response()
        response.status_code = int(status)
        response._content = body
        return response
    except (OSError, subprocess.SubprocessError, ValueError):
        raise requests.RequestException("系统 HTTPS 请求失败") from None


def fetch_reports(week_days=None, config=None, include_details=False):
    config = config or load_config()
    if not config.get("cookie") or not config.get("urls"):
        raise ValueError("请先配置企业微信 Cookie 和日志详情地址")
    urls = config["urls"]
    headers = {"Cookie": config["cookie"], "Origin": "https://doc.weixin.qq.com",
               "Referer": "https://doc.weixin.qq.com/journal/create",
               "User-Agent": "wxwork/5.0.13 WeComCEF/138.0.53",
               "X-Requested-With": "XMLHttpRequest"}
    if config.get("template_id") and week_days:
        query = parse_qs(urlsplit(normalize_url(urls[0])).query)
        sid = query["sid"][0]
        params = {"sid": sid, "wedoc_xsrf": "1"}
        start = int(datetime.combine(week_days[0], datetime.min.time(), CN).timestamp())
        end = int(datetime.combine(week_days[-1] + timedelta(days=1), datetime.min.time(), CN).timestamp()) - 1
        cursor, seen, uuids = 0, set(), []
        try:
            for _ in range(100):
                payload = {"lastjournal_id": cursor, "direction": 1, "limit": 20,
                           "isconditionquery": True, "querydetail": {
                               "submission_type": 1, "template_id": config["template_id"],
                               "starttime": start, "endtime": end}}
                response = post_read(LIST_ENDPOINT, params=params, json=payload, headers=headers,
                                         timeout=20, allow_redirects=False)
                if response.status_code != 200:
                    raise ValueError("企业微信列表登录态失效或无权限，请更新 Cookie")
                data = response.json()
                if data.get("errcode") != 0:
                    raise ValueError("企业微信列表查询失败，请检查模板和登录态")
                entries = data.get("entrys") or []
                for entry in entries:
                    uid = entry.get("journaluuid")
                    if uid and uid not in uuids:
                        uuids.append(uid)
                if data.get("endflag") == 1 or not entries or ("endflag" not in data and len(entries) < 20):
                    break
                next_cursor = entries[-1].get("journalid")
                if not next_cursor or next_cursor in seen:
                    raise ValueError("企业微信分页游标未推进，请稍后重试")
                seen.add(next_cursor)
                cursor = next_cursor
            else:
                raise ValueError("企业微信列表分页超过限制")
            urls = [ENDPOINT + "?" + urlencode({"f": "json", "form_id": query["form_id"][0],
                    "flow_journaluuids": uid, "type": "11", **params}) for uid in uuids]
        except requests.RequestException:
            raise ValueError("无法连接企业微信列表") from None
    results = []
    for url in urls:
        url = normalize_url(url)
        try:
            response = post_read(url, data=b"", headers=headers, timeout=20, allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("企业微信接口请求失败，请检查登录态")
            results.extend(parse_response(response.json(), include_details=include_details))
        except requests.RequestException:
            raise ValueError("无法连接企业微信，请检查网络") from None
        except json.JSONDecodeError:
            raise ValueError("企业微信未返回 JSON，请更新登录态") from None
    return results


def journal_connection(config):
    if not config.get("cookie") or not config.get("urls") or not config.get("template_id"):
        raise ValueError("请先登录企业微信")
    query = parse_qs(urlsplit(normalize_url(config["urls"][0])).query)
    headers = {"Cookie": config["cookie"], "Origin": "https://doc.weixin.qq.com",
               "Referer": "https://doc.weixin.qq.com/journal/create",
               "X-Requested-With": "XMLHttpRequest"}
    return query, headers


def submitted_page(config, cursor=0, limit=20):
    """Read the same unfiltered-by-date submitted list used by the journal UI."""
    query, headers = journal_connection(config)
    if not isinstance(cursor, int) or cursor < 0:
        raise ValueError("分页游标无效")
    payload = {"lastjournal_id": cursor, "direction": 1, "limit": limit,
               "isconditionquery": True, "querydetail": {
                   "submission_type": 1, "template_id": config["template_id"]}}
    try:
        response = post_read(LIST_ENDPOINT, params={"sid": query["sid"][0], "wedoc_xsrf": "1"},
                             headers=headers, timeout=20, json=payload)
        if response.status_code != 200:
            raise ValueError("企微日志列表请求失败，请检查登录状态")
        data = response.json()
        if data.get("errcode") != 0:
            raise ValueError("企微日志列表读取失败，请检查登录状态")
        entries = data.get("entrys") or []
        rows = []
        for entry in entries:
            stamp = entry.get("createtime")
            uid = entry.get("journaluuid")
            if not isinstance(stamp, (int, float)) or not uid:
                continue
            dt = datetime.fromtimestamp(stamp, CN)
            rows.append({"id": uid, "date": dt.date().isoformat(), "time": dt.strftime("%H:%M")})
        end = data.get("endflag") == 1 or not entries
        next_cursor = entries[-1].get("journalid") if entries else None
        if not end and (not isinstance(next_cursor, int) or next_cursor == cursor):
            raise ValueError("企微分页游标未推进")
        return {"rows": rows, "next_cursor": None if end else next_cursor}
    except requests.RequestException:
        raise ValueError("无法连接企业微信日志列表") from None


def submitted_detail(config, uid):
    if not isinstance(uid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,200}", uid):
        raise ValueError("日志标识无效")
    query, headers = journal_connection(config)
    url = ENDPOINT + "?" + urlencode({"f": "json", "form_id": query["form_id"][0],
          "flow_journaluuids": uid, "sid": query["sid"][0], "type": "11", "wedoc_xsrf": "1"})
    try:
        response = post_read(url, data=b"", headers=headers, timeout=20)
        if response.status_code != 200:
            raise ValueError("企微日志详情读取失败")
        data = response.json()
        rows = parse_response(data, include_details=True)
        recipients = []
        for reply in (data.get("body") or {}).get("answer_replys") or []:
            info = {str(person.get("vid")): person.get("name", "")
                    for person in reply.get("read_info") or [] if isinstance(person, dict)}
            ids = (reply.get("jouranl_entry") or {}).get("reportvids") or []
            for vid in ids:
                person = {"id": str(vid), "name": info.get(str(vid), "")}
                if person not in recipients:
                    recipients.append(person)
        identity = {}
        for reply in (data.get("body") or {}).get("answer_replys") or []:
            if reply.get("reply_name") or reply.get("user_name"):
                identity = {"name": reply.get("user_name") or reply.get("reply_name"),
                            "avatar": reply.get("avatar") or "",
                            "company": reply.get("corp_name") or ""}
                break
        return {"rows": rows, "recipients": recipients, "identity": identity}
    except requests.RequestException:
        raise ValueError("无法连接企业微信日志详情") from None
