"""Open a dedicated Chrome session and read reports through its logged-in context."""
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import wecom_browser_bridge as bridge
from wecom_reports import ENDPOINT, LIST_ENDPOINT, parse_response

URL = "https://doc.weixin.qq.com/journal/create?docid=c2_AKkAQwcBABIAH0AOwboABMCNhiSs2Japj_fork"
PROFILE = Path(__file__).resolve().parent / "private" / "wecom-browser"
TEMPLATE = "journal_1970325139047337_1688850994434037_163920518_1539230346"
FORM = "AKkAQwcBABIAH0AOwboABM9XWPZD1ySej_base"
CN = timezone(timedelta(hours=8))


def read_reports(context, page, days):
    cookies = context.cookies(["https://doc.weixin.qq.com"])
    sid = next((c["value"] for c in cookies if c["name"] == "wedoc_sid"), None)
    if not sid:
        raise ValueError("尚未检测到企微登录，请先在 Chrome 中完成登录")
    parsed = [date.fromisoformat(d) for d in days]
    if not parsed:
        return []
    start = int(datetime.combine(min(parsed), time.min, CN).timestamp())
    end = int(datetime.combine(max(parsed) + timedelta(days=1), time.min, CN).timestamp()) - 1
    params = urlencode({"sid": sid, "wedoc_xsrf": "1"})
    headers = {"Origin": "https://doc.weixin.qq.com", "Referer": page.url if page.url.startswith("https://doc.weixin.qq.com/") else URL}
    cursor, seen, ids = 0, set(), []
    for _ in range(100):
        response = context.request.post(LIST_ENDPOINT + "?" + params, headers=headers, data={
            "lastjournal_id": cursor, "direction": 1, "limit": 20, "isconditionquery": True,
            "querydetail": {"submission_type": 1, "template_id": TEMPLATE, "starttime": start, "endtime": end}})
        if not response.ok:
            raise ValueError("企微列表请求失败，请检查登录状态")
        data = response.json()
        if data.get("errcode") != 0:
            raise ValueError("企微列表查询失败，请检查登录状态和模板")
        entries = data.get("entrys") or []
        for entry in entries:
            uid = entry.get("journaluuid")
            if uid and uid not in ids:
                ids.append(uid)
        if data.get("endflag") == 1 or not entries or ("endflag" not in data and len(entries) < 20):
            break
        cursor = entries[-1].get("journalid")
        if not cursor or cursor in seen:
            raise ValueError("企微列表分页异常")
        seen.add(cursor)
    else:
        raise ValueError("企微列表分页超过限制")
    rows = []
    for uid in ids:
        query = urlencode({"f": "json", "flow_journaluuids": uid, "form_id": FORM,
                           "sid": sid, "type": "11", "wedoc_xsrf": "1"})
        response = context.request.post(ENDPOINT + "?" + query, headers=headers)
        if not response.ok:
            raise ValueError("企微日报详情读取失败")
        rows.extend(parse_response(response.json()))
    return [r for r in rows if r["date"] in days]


def main():
    from playwright.sync_api import sync_playwright
    PROFILE.mkdir(mode=0o700, parents=True, exist_ok=True)
    bridge.ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    alive = bridge.ROOT / "alive"
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(PROFILE), channel="chrome", headless=False, no_viewport=True)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            alive.touch(mode=0o600)
            last_cookies = None
            while context.pages:
                page = context.pages[0]
                page.wait_for_timeout(300)
                cookies = context.cookies(["https://doc.weixin.qq.com"])
                if cookies != last_cookies:
                    bridge.save_session(cookies)
                    last_cookies = cookies
                for job in bridge.ROOT.glob("*.job"):
                    result = job.with_suffix(".result")
                    try:
                        days = json.loads(job.read_text(encoding="utf-8"))["days"]
                        bridge.write_json(result, {"rows": read_reports(context, page, days)})
                    except ValueError as exc:
                        bridge.write_json(result, {"error": str(exc)})
                    except Exception:
                        bridge.write_json(result, {"error": "企微请求失败，请检查登录状态后重试"})
                    finally:
                        job.unlink(missing_ok=True)
        finally:
            alive.unlink(missing_ok=True)
            from playwright.sync_api import Error
            try:
                context.close()
            except Error:
                pass


if __name__ == "__main__":
    main()
