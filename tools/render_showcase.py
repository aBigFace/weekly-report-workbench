"""Render documentation screenshots using synthetic data only."""
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from flask import Flask, render_template
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

app = Flask(__name__, root_path=str(ROOT), static_folder="static", template_folder="templates")


@app.get("/")
def index():
    return render_template("index.html", csrf="demo", has_cookie=True)


PROJECT = {"name": "客户服务数字化项目", "code": "DEMO-001", "node": "功能开发",
           "responsible": "演示负责人", "manager": "演示经理", "manager_guid": "demo",
           "fields": {"节点名称": "功能开发"}}
CONTENTS = [
    "梳理客户服务流程，完成需求清单与页面原型评审。\n同步确认接口字段与验收范围。",
    "完成服务工单列表与详情页面开发。\n联调查询、筛选和分页功能。",
    "完善工单状态流转与异常提示。\n完成核心场景测试并修复问题。",
    "优化页面加载体验，补充接口超时处理。\n整理测试记录并同步项目进度。",
    "完成版本回归测试，整理交付说明与下周计划。",
]
DATES = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
AVATAR = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" rx="20" fill="#28735a"/><circle cx="20" cy="15" r="7" fill="#d3f1db"/><path d="M7 36c1-13 25-13 26 0" fill="#d3f1db"/></svg>'


def main():
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960}, device_scale_factor=1)

            def mock(route):
                path = route.request.url.split("/api/", 1)[1].split("?")[0]
                if "avatar" in path:
                    route.fulfill(content_type="image/svg+xml", body=AVATAR)
                    return
                data = {
                    "drafts": {"last_week": "2026-W51", "default_project": PROJECT,
                               "drafts": {"2026-W51": {"project": PROJECT, "rows": [
                                   {"date": d, "content": c, "hours": "8", "source": "wecom"}
                                   for d, c in zip(DATES, CONTENTS)]}}},
                    "profile": {"name": "演示用户", "position": "应用开发工程师", "has_avatar": True},
                    "wecom/status": {"configured": True},
                    "wecom/qr/check": {"authenticated": True},
                    "wecom/profile": {"name": "演示用户", "company": "示例团队", "has_avatar": True},
                    "wecom/import": {"rows": []},
                    "wecom/daily/template": {"questions": [
                        {"id": "1", "title": "今日工作", "type": 24, "required": True},
                        {"id": "2", "title": "明日计划", "type": 24, "required": True},
                        {"id": "3", "title": "其他事项", "type": 24, "required": False}],
                        "recipients": [{"vid": "demo", "name": "演示负责人"}]},
                }.get(path, {"ok": True})
                route.fulfill(json=data)

            page.route("**/api/**", mock)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_selector(".row .content")
            page.wait_for_function("document.querySelector('.content').value.length > 0")
            page.evaluate("""() => {
              const badge=document.createElement('div');
              badge.textContent='界面演示 · 示例数据';
              badge.style.cssText='position:fixed;bottom:12px;right:16px;background:#174d3b;color:white;padding:6px 12px;border-radius:20px;font:13px system-ui;z-index:999';
              document.body.append(badge);
            }""")
            out = ROOT / "docs" / "assets"
            out.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(out / "weekly.png"), animations="disabled")
            page.get_by_role("button", name="日报", exact=True).click()
            page.wait_for_selector("#daily-fields textarea")
            page.locator("#daily-fields textarea").nth(0).fill(CONTENTS[1])
            page.locator("#daily-fields textarea").nth(1).fill("继续完成工单状态流转测试。")
            page.screenshot(path=str(out / "daily.png"), animations="disabled")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
