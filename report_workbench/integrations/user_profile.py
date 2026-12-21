"""Extract display-only fields from the site's My Profile HTML fragment."""
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode
from html.parser import HTMLParser
from urllib.parse import urlsplit

import requests

BASE = "https://bee.ai-paas.com/SystemFrameWorkV3/"
PROFILE_URL = BASE + "Ajax/User/ViewUserInfo.aspx"


class ProfileParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.name = self.status = self.gender = self.position = self.avatar = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "img" and not self.avatar:
            src = attrs.get("src", "")
            path = urlsplit(src).path
            if re.fullmatch(r"UserUploadFiles/UserIcon/[A-Za-z0-9_-]+\.(?:png|jpg|jpeg|webp)", path, re.I):
                self.avatar = path
        if tag not in ("img", "br", "input", "hr", "meta", "link"):
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        text = data.strip()
        if not text or not self.stack:
            return
        tag, attrs = self.stack[-1]
        style = attrs.get("style", "").replace(" ", "").lower()
        if tag == "span" and "font-weight:bold" in style and not self.name:
            self.name = text
        elif tag == "div" and "position:absolute" in style and not self.status:
            self.status = text
        elif text.startswith("性别：") or text.startswith("性别:"):
            self.gender = text[3:].strip()
        elif text.startswith("岗位：") or text.startswith("岗位:"):
            self.position = text[3:].strip()


def system_request(url, cookie, method="GET"):
    # Keep the session cookie out of process arguments and logs.
    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    if "\n" in cookie or "\r" in cookie:
        raise ValueError("登录会话格式错误")
    config = ["url = " + quote(url), "request = " + method, "silent", "show-error",
              "max-time = 20", "header = " + quote("Cookie: " + cookie),
              "header = " + quote("X-Requested-With: XMLHttpRequest"),
              "write-out = " + quote("\n__PROFILE_STATUS__%{http_code}")]
    if method == "POST":
        config.append('data = ""')
    try:
        proc = subprocess.run(["/usr/bin/curl", "--config", "-"], input="\n".join(config).encode(),
                              capture_output=True, timeout=25, check=True)
        body, status = proc.stdout.rsplit(b"\n__PROFILE_STATUS__", 1)
        if int(status) != 200:
            raise ValueError("读取个人资料失败，请重新登录")
        return body
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法连接个人资料接口") from None


def profile_request(url, cookie, method="GET"):
    try:
        response = requests.request(method, url, headers={
            "Cookie": cookie, "X-Requested-With": "XMLHttpRequest"},
            timeout=20, allow_redirects=False)
        if response.status_code != 200:
            raise ValueError("读取个人资料失败，请重新登录")
        return response.content
    except requests.exceptions.SSLError:
        if sys.platform == "darwin" and Path("/usr/bin/curl").exists():
            return system_request(url, cookie, method)
        raise

def get_profile(cookie):
    if not cookie:
        raise ValueError("请先登录")
    try:
        import json
        raw = profile_request(PROFILE_URL + "?Version=1", cookie, "POST")
        result = json.loads(raw)
        if not isinstance(result, dict) or result.get("IsSuccess") is not True:
            raise ValueError("登录可能已过期，请重新登录")
        parser = ProfileParser()
        parser.feed(result.get("Result") or "")
        if not parser.name:
            raise ValueError("个人资料格式未知，请重新登录")
        return parser
    except requests.RequestException:
        raise ValueError("无法连接个人资料接口") from None
    except (TypeError, KeyError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith(("读取个人资料", "登录可能", "个人资料格式")):
            raise
        raise ValueError("个人资料响应格式错误") from None


def get_avatar(cookie):
    profile = get_profile(cookie)
    if not profile.avatar:
        raise ValueError("暂无头像")
    try:
        data = profile_request(BASE + profile.avatar, cookie)
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("头像文件过大")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            mime = "image/webp"
        else:
            raise ValueError("头像不可用")
        return data, mime
    except requests.RequestException:
        raise ValueError("头像读取失败") from None
