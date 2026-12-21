"""Cross-platform bootstrap for the local weekly report application."""
import hashlib
import argparse
import importlib.metadata
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent


def check_python():
    if sys.version_info < (3, 9):
        raise RuntimeError("需要 Python 3.9 或更新版本。建议安装 Python 3.12。")


def runtime_ready():
    try:
        import flask
        import requests
        import playwright
        from importlib.metadata import version
        flask_version = tuple(int(p) for p in version("flask").split(".")[:2])
        requests_version = tuple(int(p) for p in version("requests").split(".")[:2])
        return (3, 0) <= flask_version < (4, 0) and (2, 31) <= requests_version < (3, 0)
    except (ImportError, importlib.metadata.PackageNotFoundError, ValueError):
        return False


def environment_python():
    folder = ROOT / (".venv-windows" if os.name == "nt" else ".venv-macos")
    executable = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if folder.exists() and not executable.exists():
        raise RuntimeError(f"虚拟环境已损坏，请将 {folder.name} 改名后重新启动。")
    if not executable.exists():
        print("正在创建项目虚拟环境……", flush=True)
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(folder)
    subprocess.run([str(executable), "-c",
                    "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)"], check=True)
    return folder, executable


def install_dependencies(folder, executable):
    requirements = ROOT / "requirements.txt"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker = folder / ".requirements-sha256"
    ready = marker.exists() and marker.read_text(encoding="utf-8").strip() == digest
    if ready:
        ready = subprocess.run([str(executable), "-c", "import flask, requests, playwright"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not ready:
        print("正在安装项目依赖，首次启动可能需要联网……", flush=True)
        subprocess.run([str(executable), "-m", "pip", "install", "-r", str(requirements)], check=True)
        marker.write_text(digest, encoding="utf-8")
    else:
        print("依赖已就绪。", flush=True)


def is_our_server(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
            return response.read(100) == b"weekly-report-local"
    except (OSError, urllib.error.URLError):
        return False


def port_available(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--view", choices=["weekly", "daily"], default="weekly")
    args = parser.parse_args()
    check_python()
    os.chdir(ROOT)
    port = int(os.environ.get("PORT", "8765"))
    if not 1 <= port <= 65535:
        raise RuntimeError("PORT 必须是 1 至 65535 的端口号。")
    url = f"http://127.0.0.1:{port}/?view={args.view}"
    if not port_available(port):
        if is_our_server(port):
            print(f"周报服务已运行，正在打开 {url}", flush=True)
            webbrowser.open(url)
            return
        raise RuntimeError(f"端口 {port} 已被其他程序占用。关闭该程序或设置 PORT 后重试。")
    if runtime_ready():
        print("当前 Python 已有兼容依赖，直接使用。", flush=True)
        executable = Path(sys.executable)
    else:
        folder, executable = environment_python()
        install_dependencies(folder, executable)
    print(f"正在启动周报服务：{url}\n关闭此窗口或按 Ctrl+C 可停止服务。", flush=True)

    child = subprocess.Popen([str(executable), str(ROOT / "app.py")], cwd=ROOT)
    def open_when_ready():
        for _ in range(120):
            if child.poll() is not None:
                return
            if is_our_server(port):
                webbrowser.open(url)
                return
            time.sleep(0.25)
        print(f"请手动打开 {url}", flush=True)

    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        code = child.wait()
    except KeyboardInterrupt:
        child.terminate()
        child.wait()
        return
    if code:
        raise RuntimeError(f"服务启动失败，退出码 {code}。请查看上方日志。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"启动失败：{exc}", file=sys.stderr, flush=True)
        sys.exit(1)
