"""Local, user-initiated WeCom QR login. Report requests remain HTTP based."""
import threading
import time
from urllib.parse import urlsplit

import requests
from report_workbench.integrations import wecom_daily
from report_workbench.integrations import wecom_session

LOGIN_URL = "https://doc.weixin.qq.com/journal/create?docid=c2_AKkAQwcBABIAH0AOwboABMCNhiSs2Japj_fork"
_lock = threading.Lock()
_stop = threading.Event()
_state = {"phase": "idle", "message": "", "image": None, "version": 0}
_worker = None


def status():
    with _lock:
        return {k: v for k, v in _state.items() if k != "image"}


def image():
    with _lock:
        return _state["image"]


def update(**values):
    with _lock:
        _state.update(values)


def valid_session():
    try:
        config = wecom_session.saved_config()
        if not config:
            return False
        wecom_daily.read_template(config)
        return True
    except (OSError, ValueError, KeyError, requests.RequestException):
        return False


def start():
    global _worker
    with _lock:
        previous = _worker
    if previous and previous.is_alive() and _stop.is_set():
        previous.join(timeout=50)
    with _lock:
        if _worker and _worker.is_alive():
            return
        _stop.clear()
        _state.update(phase="starting", message="正在加载企业微信二维码…", image=None, version=0)
        _worker = threading.Thread(target=_run, daemon=True)
        _worker.start()


def stop():
    _stop.set()


def _run():
    try:
        from playwright.sync_api import sync_playwright, Error as BrowserError
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            try:
                context = browser.new_context(viewport={"width": 1280, "height": 900})
                page = context.new_page()
                page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=45000)
                deadline = time.monotonic() + 240
                last_image = last_check = 0
                switched = False
                while not _stop.is_set() and time.monotonic() < deadline:
                    now = time.monotonic()
                    for frame in page.frames:
                        if urlsplit(frame.url).hostname != "login.work.weixin.qq.com":
                            continue
                        try:
                            switch = frame.locator('[title="切换扫码登录"]')
                            if not switched and switch.count():
                                switch.first.click(timeout=3000)
                                switched = True
                                break
                            if now - last_image > 3:
                                qr = frame.locator("img.wwLogin_qrcode_img")
                                if not qr.count() or not qr.first.is_visible():
                                    continue
                                picture = qr.first.screenshot(timeout=4000)
                                with _lock:
                                    _state.update(phase="scan", message="请使用企业微信扫描二维码",
                                                  image=picture, version=_state["version"] + 1)
                                last_image = now
                        except BrowserError:
                            continue
                    if now - last_check > 4:
                        last_check = now
                        cookies = context.cookies(["https://doc.weixin.qq.com"])
                        if any(c["name"] == "wedoc_sid" and c["value"] for c in cookies):
                            cookie = "; ".join(c["name"] + "=" + c["value"] for c in cookies)
                            config = wecom_session.config_from_cookie(cookie)
                            try:
                                wecom_daily.read_template(config)
                            except (ValueError, KeyError, requests.RequestException):
                                pass
                            else:
                                if _stop.is_set():
                                    return
                                wecom_session.write_json(wecom_session.SESSION, {"cookie": cookie})
                                update(phase="done", message="企业微信登录成功", image=None)
                                return
                    page.wait_for_timeout(500)
                update(phase="expired" if not _stop.is_set() else "stopped",
                       message="扫码已结束，请重新登录", image=None)
            finally:
                browser.close()
    except Exception as exc:
        message = ("请安装 Google Chrome 后重试" if "distribution" in str(exc).lower()
                   or isinstance(exc, ImportError) else "二维码加载失败，请检查网络后重试")
        update(phase="error", message=message, image=None)
