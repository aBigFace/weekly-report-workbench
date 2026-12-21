"""Short-lived, loopback-only login page for the local MCP server."""
import argparse
import secrets
import threading
import webbrowser
from flask import Flask, abort, jsonify, redirect, render_template_string, request, Response
from werkzeug.serving import make_server
from report_workbench.integrations import credentials
from report_workbench.integrations import protocol_login
from report_workbench.integrations import wecom_qr
from report_workbench.paths import initialize_storage

PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>报告工作台登录</title><style>
*{box-sizing:border-box}[hidden]{display:none!important}
body{font:16px system-ui;background:#eff3ef;color:#20332b;display:grid;place-items:center;min-height:100vh;margin:0}
main{background:white;border:1px solid #d5e1d8;border-radius:22px;padding:30px;width:min(400px,calc(100vw - 32px));box-shadow:0 12px 36px #20332b0c}
input,button{width:100%;padding:12px;margin:7px 0;border:1px solid #cbd9cf;border-radius:10px;font:inherit}
button{background:#116653;color:white;cursor:pointer}button:focus-visible,input:focus-visible{outline:2px solid #116653;outline-offset:2px}
img{width:220px;max-width:100%;display:block;margin:auto}p{color:#52665a;line-height:1.6}h1{font-size:23px;margin:0}
.success{text-align:center}.check{display:grid;place-items:center;width:58px;height:58px;margin:0 auto 16px;border-radius:50%;background:#e0f2e7;color:#116653}
.check svg{width:30px;height:30px}.hint{font-size:13px;color:#52665a}
</style><main>
{% if done %}{% else %}<h1>{{ title }}</h1>
{% if kind == 'wecom' %}<p>使用企业微信扫码登录。</p>
<img id="qr" alt="企业微信登录二维码" hidden><button id="refresh">刷新二维码</button>
{% else %}<p>账号密码仅发送至内管系统。</p>
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
<input name="username" autocomplete="username" placeholder="内管系统账号" aria-label="内管系统账号" required>
<input name="password" type="password" autocomplete="current-password" placeholder="内管系统密码" aria-label="内管系统密码" required>
<button>登录内管系统</button></form>{% endif %}
<p id="status" role="status">{{ message }}</p>{% endif %}
</main>
<template id="success-template"><div class="success" role="status">
<div class="check" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none"><path d="m5 12 5 5L19 7" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
<h1>{{ '企业微信' if kind == 'wecom' else '内管系统' }}登录成功</h1>
<p>登录会话已保存在本机。请返回 Codex 或其他工具继续操作。</p>
<button type="button" id="close-window">关闭此页面</button>
<p class="hint" id="close-hint">若浏览器未自动关闭，请手动关闭此标签页。</p>
</div></template>
<script>
function showSuccess(){
 const main=document.querySelector('main');
 main.replaceChildren(document.querySelector('#success-template').content.cloneNode(true));
 document.querySelector('#close-window').onclick=()=>window.close();
}
{% if done %}showSuccess();{% elif kind == 'wecom' %}
const base=location.pathname, csrf={{ csrf|tojson }};
async function poll(){
 try{const r=await fetch(base+'status');const s=await r.json();
 if(s.phase==='done'){showSuccess();return;}
 document.querySelector('#status').textContent=s.message||s.phase;
 if(s.phase==='scan'){const img=document.querySelector('#qr');img.hidden=false;img.src=base+'image?v='+s.version;}
 }catch(e){} setTimeout(poll,1500);
}
document.querySelector('#refresh').onclick=async()=>{await fetch(base+'refresh',{method:'POST',headers:{'X-CSRF-Token':csrf}})};
poll();
{% endif %}</script></html>"""


def main():
    initialize_storage()
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["wecom", "platform"])
    kind = parser.parse_args().kind
    app = Flask(__name__, static_folder=None)
    secret = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    root = "/" + secret + "/"
    done = False

    @app.before_request
    def guard():
        if request.host != f"127.0.0.1:{server.server_port}":
            abort(403)
        if request.method == "POST":
            token = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
            if not secrets.compare_digest(token, csrf):
                abort(403)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.route(root, methods=["GET", "POST"])
    def login():
        nonlocal done
        message = "登录成功，可以关闭窗口并返回工具。" if done else ""
        if request.method == "POST" and kind == "platform":
            try:
                cookie = protocol_login.login(request.form.get("username"), request.form.get("password"))
                credentials.save_cookie(cookie)
                done = True
                threading.Timer(60, server.shutdown).start()
                return redirect(root)
            except (ValueError, OSError) as exc:
                message = str(exc)
        return render_template_string(PAGE, kind=kind, csrf=csrf, message=message,
                                      done=done, title="企业微信扫码登录" if kind == "wecom" else "登录内管系统")

    @app.get(root + "status")
    def status():
        state = wecom_qr.status()
        if state["phase"] == "done":
            threading.Timer(60, server.shutdown).start()
        return jsonify(state)

    @app.get(root + "image")
    def image():
        data = wecom_qr.image()
        return Response(data, mimetype="image/png") if data else ("", 404)

    @app.post(root + "refresh")
    def refresh():
        wecom_qr.stop()
        threading.Thread(target=wecom_qr.start, daemon=True).start()
        return jsonify(ok=True)

    server = make_server("127.0.0.1", 0, app, threaded=True)
    if kind == "wecom":
        wecom_qr.start()
    url = f"http://127.0.0.1:{server.server_port}{root}"
    timer = threading.Timer(360, server.shutdown)
    timer.daemon = True
    timer.start()
    threading.Thread(target=lambda: webbrowser.open(url, new=1), daemon=True).start()
    try:
        server.serve_forever()
    finally:
        wecom_qr.stop()
        server.server_close()


if __name__ == "__main__":
    main()
