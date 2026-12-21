"""Short-lived, loopback-only login page for the local MCP server."""
import argparse
import secrets
import threading
import webbrowser
from flask import Flask, abort, jsonify, render_template_string, request, Response
from werkzeug.serving import make_server
import credentials
import protocol_login
import wecom_qr

PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>报告工作台登录</title><style>
body{font:16px system-ui;background:#eff3ef;color:#20332b;display:grid;place-items:center;min-height:95vh}
main{background:white;border:1px solid #d5e1d8;border-radius:20px;padding:28px;width:min(340px,80vw)}
input,button{box-sizing:border-box;width:100%;padding:12px;margin:7px 0;border:1px solid #cbd9cf;border-radius:10px;font:inherit}
button{background:#116653;color:white;cursor:pointer}img{width:220px;max-width:100%;display:block;margin:auto}
p{color:#52665a}h1{font-size:22px}
</style><main><h1>{{ title }}</h1>
{% if kind == 'wecom' %}<p>使用企业微信扫码登录，完成后返回工具。</p>
<img id="qr" hidden><button id="refresh">刷新二维码</button>
{% else %}<p>账号密码仅发送至内管系统。</p>
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
<input name="username" autocomplete="username" placeholder="内管系统账号" required>
<input name="password" type="password" autocomplete="current-password" placeholder="内管系统密码" required>
<button>登录内管系统</button></form>{% endif %}
<p id="status" role="status">{{ message }}</p></main>
{% if kind == 'wecom' %}<script>
const base=location.pathname, csrf={{ csrf|tojson }};
async function poll(){
 try{const r=await fetch(base+'status');const s=await r.json();
 document.querySelector('#status').textContent=s.message||s.phase;
 if(s.phase==='scan'){const img=document.querySelector('#qr');img.hidden=false;img.src=base+'image?v='+s.version;}
 if(s.phase==='done'){document.querySelector('#qr').hidden=true;return;}
 }catch(e){} setTimeout(poll,1500);
}
document.querySelector('#refresh').onclick=async()=>{await fetch(base+'refresh',{method:'POST',headers:{'X-CSRF-Token':csrf}})};
poll();
</script>{% endif %}</html>"""


def main():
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
                threading.Timer(5, server.shutdown).start()
                message = "登录成功，可以关闭窗口并返回工具。"
            except (ValueError, OSError) as exc:
                message = str(exc)
        return render_template_string(PAGE, kind=kind, csrf=csrf, message=message,
                                      title="企业微信扫码登录" if kind == "wecom" else "登录内管系统")

    @app.get(root + "status")
    def status():
        state = wecom_qr.status()
        if state["phase"] == "done":
            threading.Timer(5, server.shutdown).start()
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
    threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    try:
        server.serve_forever()
    finally:
        wecom_qr.stop()
        server.server_close()


if __name__ == "__main__":
    main()
