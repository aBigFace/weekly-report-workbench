"""Sign in through the site's observed AJAX login endpoint."""
from report_workbench.paths import PRIVATE
import time
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlencode
import requests

from report_workbench.core.daily import identity

BASE = "https://bee.ai-paas.com/SystemFrameWorkV3"
PAGE = BASE + "/Service.8b4d068a-ff2b-4261-8809-2e64fa68d33e.aspx"
LOGIN = BASE + "/Ajax/User/Login.aspx"


def system_login(username, password):
    """Use macOS system TLS trust when Python cannot validate the site's chain."""
    private = PRIVATE
    private.mkdir(mode=0o700, exist_ok=True)
    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    with tempfile.TemporaryDirectory(dir=private) as folder:
        jar = Path(folder) / "cookies"
        jar.touch(mode=0o600)
        common = ["silent", "show-error", "max-time = 30", "cookie = " + quote(jar),
                  "cookie-jar = " + quote(jar),
                  "write-out = " + quote("\n__HTTP_STATUS__%{http_code}")]
        def call(options):
            try:
                proc = subprocess.run(["/usr/bin/curl", "--config", "-"],
                                      input="\n".join(common + options).encode(),
                                      capture_output=True, timeout=35, check=True)
                body, status = proc.stdout.rsplit(b"\n__HTTP_STATUS__", 1)
                return body, int(status)
            except (OSError, ValueError, subprocess.SubprocessError):
                raise ValueError("无法连接登录服务，请检查网络或证书") from None
        _, status = call(["url = " + quote(PAGE)])
        if status >= 400:
            raise ValueError("登录页面访问失败")
        body, status = call(["url = " + quote(LOGIN + "?" + urlencode({
            "action": "SubmitLoginAccount", "Version": str(time.time())})),
            "request = POST", "header = " + quote("X-Requested-With: XMLHttpRequest"),
            "header = " + quote("Referer: " + PAGE),
            "header = " + quote("Origin: https://bee.ai-paas.com"),
            "data = " + quote(urlencode({"SubSystemCode": "System-CRM",
                "LoginUsername": username, "LoginPassword": password}))])
        import json
        try:
            result = json.loads(body)
        except ValueError:
            raise ValueError("登录接口响应格式异常") from None
        if status != 200 or not isinstance(result, dict) or result.get("IsSuccess") is not True:
            raise ValueError("登录失败，请核对账号密码或在原系统检查账号状态")
        def read_cookies():
            values = {}
            for line in jar.read_text(encoding="utf-8").splitlines():
                parts = line.split("\t")
                if len(parts) == 7 and parts[0].removeprefix("#HttpOnly_").lstrip(".") == "bee.ai-paas.com":
                    values[parts[5]] = parts[6]
            return values
        values = read_cookies()
        if not all(values.get(k) for k in ("ASP.NET_SessionId", "UserInfo")):
            call(["url = " + quote(PAGE)])
            values = read_cookies()
        if not all(values.get(k) for k in ("ASP.NET_SessionId", "UserInfo")):
            raise ValueError("登录响应缺少本站会话 Cookie")
        cookie = "; ".join(k + "=" + values[k] for k in ("ASP.NET_SessionId", "UserInfo"))
        identity(cookie)
        return cookie


def login(username, password):
    if not isinstance(username, str) or not isinstance(password, str) or not username.strip() or not password:
        raise ValueError("请输入账号和密码")
    if len(username) > 256 or len(password) > 1024:
        raise ValueError("账号或密码长度无效")
    try:
        with requests.Session() as session:
            try:
                session.get(PAGE, timeout=25, allow_redirects=False).raise_for_status()
            except requests.exceptions.SSLError:
                if sys.platform == "darwin" and Path("/usr/bin/curl").exists():
                    return system_login(username.strip(), password)
                raise
            response = session.post(LOGIN, params={"action": "SubmitLoginAccount", "Version": str(time.time())},
                                    data={"SubSystemCode": "System-CRM", "LoginUsername": username.strip(),
                                          "LoginPassword": password},
                                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": PAGE,
                                             "Origin": "https://bee.ai-paas.com"},
                                    timeout=30, allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("登录接口返回异常，请核查账号状态")
            try:
                result = response.json()
            except ValueError:
                raise ValueError("登录接口响应格式异常") from None
            if not isinstance(result, dict) or result.get("IsSuccess") is not True:
                raise ValueError("登录失败，请核对账号密码或在原系统检查账号状态")
            # The login response may issue session cookies during the landing page load.
            if not any(c.name == "UserInfo" for c in session.cookies):
                session.get(PAGE, timeout=25, allow_redirects=False).raise_for_status()
            values = {c.name: c.value for c in session.cookies
                      if c.domain.lstrip(".") == "bee.ai-paas.com"
                      and c.name in ("ASP.NET_SessionId", "UserInfo")}
            if not all(values.get(k) for k in ("ASP.NET_SessionId", "UserInfo")):
                raise ValueError("登录响应缺少本站会话 Cookie")
            cookie = "; ".join(k + "=" + values[k] for k in ("ASP.NET_SessionId", "UserInfo"))
            identity(cookie)
            return cookie
    except requests.RequestException:
        raise ValueError("无法连接登录服务，请稍后重试") from None
