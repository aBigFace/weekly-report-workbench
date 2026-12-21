"""Register a per-user minute timer with the operating system."""
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys

LABEL = "com.report-workbench.daily-schedule"
RUNNER = Path(__file__).resolve().parents[2] / "schedule_runner.py"


def run(args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, check=True, timeout=30, **kwargs)


def ensure():
    command = [sys.executable, str(RUNNER)]
    try:
        if sys.platform == "darwin":
            path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
            data = plistlib.dumps({"Label": LABEL, "ProgramArguments": command,
                                   "StartInterval": 60, "RunAtLoad": True,
                                   "StandardOutPath": "/dev/null", "StandardErrorPath": "/dev/null"})
            domain = "gui/" + str(os.getuid())
            if path.exists() and path.read_bytes() == data:
                loaded = subprocess.run(["/bin/launchctl", "print", domain + "/" + LABEL],
                                         capture_output=True, timeout=30)
                if loaded.returncode:
                    run(["/bin/launchctl", "bootstrap", domain, str(path)])
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["/bin/launchctl", "bootout", domain + "/" + LABEL],
                           capture_output=True, timeout=30)
            path.write_bytes(data)
            run(["/bin/launchctl", "bootstrap", domain, str(path)])
        elif os.name == "nt":
            windowless = Path(sys.executable).with_name("pythonw.exe")
            if windowless.exists():
                command[0] = str(windowless)
            run(["schtasks", "/Create", "/TN", LABEL, "/SC", "MINUTE", "/MO", "1",
                 "/TR", subprocess.list2cmdline(command), "/F"])
        else:
            if not shutil.which("crontab"):
                raise ValueError("系统未安装 crontab，无法启用定时任务")
            existing = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=30)
            if existing.returncode and "no crontab" not in existing.stderr.lower():
                raise ValueError("无法读取现有 crontab")
            marker = "# " + LABEL
            lines = [line for line in existing.stdout.splitlines() if not line.endswith(marker)]
            cmd = shlex.join(command).replace("%", r"\%")
            lines.append("* * * * * " + cmd + " " + marker)
            run(["crontab", "-"], input="\n".join(lines) + "\n")
    except (OSError, subprocess.SubprocessError):
        raise ValueError("系统定时服务注册失败，请检查本机权限") from None


def remove():
    try:
        if sys.platform == "darwin":
            path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
            if path.exists():
                subprocess.run(["/bin/launchctl", "bootout", "gui/" + str(os.getuid()) + "/" + LABEL],
                               capture_output=True, timeout=30)
                path.unlink()
        elif os.name == "nt":
            subprocess.run(["schtasks", "/Delete", "/TN", LABEL, "/F"], capture_output=True, timeout=30)
        elif shutil.which("crontab"):
            existing = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=30)
            if existing.returncode == 0:
                lines = [line for line in existing.stdout.splitlines() if not line.endswith("# " + LABEL)]
                run(["crontab", "-"], input="\n".join(lines) + "\n" if lines else "")
    except (OSError, subprocess.SubprocessError):
        raise ValueError("系统定时服务移除失败") from None


def notify(message):
    try:
        if sys.platform == "darwin":
            script = 'display notification "' + message.replace('"', '') + '" with title "日报工作台"'
            subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, timeout=10)
        elif os.name != "nt" and shutil.which("notify-send"):
            subprocess.run(["notify-send", "日报工作台", message], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass
