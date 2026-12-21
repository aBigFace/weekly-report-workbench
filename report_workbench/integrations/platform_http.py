"""HTTPS transport for the local platform integration."""
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

import requests


def request(method, url, *, params=None, data=None, headers=None, timeout=25):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "bee.ai-paas.com":
        raise ValueError("平台请求地址无效")
    # On macOS curl uses the system trust store. Choose transport before sending
    # so a failed response can never cause a second submission.
    if sys.platform != "darwin" or not Path("/usr/bin/curl").exists():
        return requests.request(method, url, params=params, data=data, headers=headers,
                                timeout=timeout, allow_redirects=False)
    prepared = requests.Request(method, url, params=params, data=data, headers=headers).prepare()
    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    options = ["url = " + quote(prepared.url), "request = " + quote(method),
               "silent", "show-error", "max-time = " + str(timeout),
               "write-out = " + quote("\n__PLATFORM_STATUS__%{http_code}")]
    for key, value in prepared.headers.items():
        if "\r" in value or "\n" in value:
            raise ValueError("平台请求头无效")
        options.append("header = " + quote(key + ": " + value))
    if prepared.body is not None:
        body = prepared.body.decode() if isinstance(prepared.body, bytes) else prepared.body
        options.append("data-binary = " + quote(body))
    elif method == "POST":
        options.append('data = ""')
    try:
        proc = subprocess.run(["/usr/bin/curl", "--config", "-"],
                              input="\n".join(options).encode(), capture_output=True,
                              timeout=timeout + 5, check=True)
        content, status = proc.stdout.rsplit(b"\n__PLATFORM_STATUS__", 1)
        response = requests.Response()
        response.status_code = int(status)
        response._content = content
        response.encoding = "utf-8"
        return response
    except (OSError, ValueError, subprocess.SubprocessError):
        raise requests.RequestException("平台 HTTPS 请求失败") from None
