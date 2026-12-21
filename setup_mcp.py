"""Install a portable MCP environment and print client configuration."""
import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent


def client_config_path(client):
    home = Path.home()
    if client == "cursor":
        return home / ".cursor" / "mcp.json"
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    if client == "claude":
        return base / "Claude" / "claude_desktop_config.json"
    return base / "Code" / "User" / "mcp.json"


def install_json(client, server):
    path = client_config_path(client)
    key = "servers" if client == "vscode" else "mcpServers"
    config = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(config, dict) or not isinstance(config.get(key, {}), dict):
        raise ValueError("客户端配置格式无效，已保留原文件：" + str(path))
    config.setdefault(key, {})["weekly-report"] = server
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(path.name + ".weekly-report.bak")
        if not backup.exists():
            shutil.copy2(path, backup)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    print("已写入客户端配置：" + str(path), file=sys.stderr)


def install_client(client, python, script):
    if client == "codex":
        cli = shutil.which("codex")
        if not cli:
            raise SystemExit("未找到 Codex CLI。请先安装 Codex，或使用输出的配置手动添加。")
        existing = subprocess.run([cli, "mcp", "get", "weekly-report"], capture_output=True)
        if existing.returncode == 0:
            print("Codex 已存在 weekly-report，保留原配置。可先运行 codex mcp remove weekly-report 后重装。", file=sys.stderr)
            return
        subprocess.run([cli, "mcp", "add", "weekly-report", "--", str(python), str(script)], check=True)
    else:
        server = {"command": str(python), "args": [str(script)]}
        if client == "vscode":
            server["type"] = "stdio"
        install_json(client, server)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", choices=["codex", "claude", "cursor", "vscode"], default="codex")
    parser.add_argument("--config-only", action="store_true")
    parser.add_argument("--install", action="store_true", help="写入所选客户端的本机配置")
    updates = parser.add_mutually_exclusive_group()
    updates.add_argument("--enable-auto-update", action="store_true", help="启用后台自动更新")
    updates.add_argument("--disable-auto-update", action="store_true", help="暂停后台自动更新")
    updates.add_argument("--rollback", action="store_true", help="回退上一版本并暂停更新")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        raise SystemExit("MCP 需要 Python 3.10 或更新版本。")
    from report_workbench import updater
    if args.rollback:
        updater.rollback()
        print("已回退并暂停自动更新，请重启 MCP 客户端。", file=sys.stderr)
        return
    if args.enable_auto_update or args.disable_auto_update:
        updater.set_enabled(args.enable_auto_update)
        print("自动更新已" + ("启用" if args.enable_auto_update else "暂停"), file=sys.stderr)
        if not args.install:
            return
    elif args.install and not updater.SETTINGS.exists():
        updater.set_enabled(True)
        print("已启用 MCP 后台自动更新，可用 --disable-auto-update 暂停。", file=sys.stderr)
    env = ROOT / ".venv-mcp"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not args.config_only:
        if not python.exists():
            venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(env)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements-mcp.txt")],
                       check=True, stdout=sys.stderr)
    if not python.exists():
        raise SystemExit("请先运行 python setup_mcp.py 安装依赖。")
    script = ROOT / "report_mcp.py"
    if args.install:
        install_client(args.client, python, script)
        print("请重新加载客户端以启用 MCP。", file=sys.stderr)
        return
    script = str(script)
    if args.client == "codex":
        print("[mcp_servers.weekly-report]")
        print("command = " + json.dumps(str(python), ensure_ascii=False))
        print("args = " + json.dumps([script], ensure_ascii=False))
    else:
        server = {"command": str(python), "args": [script]}
        if args.client == "vscode":
            server["type"] = "stdio"
        key = "servers" if args.client == "vscode" else "mcpServers"
        print(json.dumps({key: {"weekly-report": server}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
