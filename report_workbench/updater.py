"""Background, staged updates for the MCP runtime. Never writes to stdout."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import venv

from report_workbench.paths import PRIVATE, ROOT

REPOSITORY = "https://github.com/aBigFace/weekly-report-workbench.git"
BRANCH = "main"
UPDATE_DIR = PRIVATE / "updates"
SETTINGS = UPDATE_DIR / "settings.json"
ACTIVE = UPDATE_DIR / "active.json"
SHA = re.compile(r"^[0-9a-f]{40}$")


def write_json(path, value):
    import tempfile
    path.parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def set_enabled(enabled):
    write_json(SETTINGS, {"enabled": bool(enabled)})


def enabled():
    return read_json(SETTINGS).get("enabled") is True


def python_in(release):
    return release / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def active_release():
    sha = read_json(ACTIVE).get("sha", "")
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        return None
    release = UPDATE_DIR / "releases" / sha
    if (release / "ready").is_file() and (release / "report_mcp.py").is_file() and python_in(release).is_file():
        return release
    return None


def bootstrap():
    """Use the last ready release immediately and check for updates in background."""
    if os.environ.get("REPORT_WORKBENCH_MANAGED") == "1":
        return
    release = active_release()
    if enabled():
        try:
            subprocess.Popen([sys.executable, "-m", "report_workbench.updater"], cwd=ROOT,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=os.name != "nt",
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except OSError:
            pass
    if release:
        env = dict(os.environ, REPORT_WORKBENCH_MANAGED="1")
        executable = str(python_in(release))
        try:
            os.execve(executable, [executable, str(release / "report_mcp.py")], env)
        except OSError:
            # The source installation remains a usable fallback.
            return


def rollback():
    """Restore the previous ready release and pause updates."""
    previous = read_json(ACTIVE).get("previous")
    set_enabled(False)
    if isinstance(previous, str) and SHA.fullmatch(previous):
        release = UPDATE_DIR / "releases" / previous
        if (release / "ready").is_file() and python_in(release).is_file():
            write_json(ACTIVE, {"sha": previous, "previous": None})
            return
    ACTIVE.unlink(missing_ok=True)


def run_git(args, timeout=20):
    return subprocess.run(["git", *map(str, args)], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout).stdout


def install_release(cache, sha, release):
    """Extract only regular tracked files and build a separate environment."""
    import io
    import tarfile
    archive = run_git(["--git-dir", cache, "archive", sha])
    release.mkdir(parents=True, exist_ok=False)
    try:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for entry in tar:
                name = Path(entry.name)
                if name.is_absolute() or ".." in name.parts or not (entry.isfile() or entry.isdir()):
                    raise ValueError("Unsupported archive entry")
                target = release / name
                if entry.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(entry) as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    target.chmod(entry.mode & 0o777)
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(release / ".venv")
        python = str(python_in(release))
        subprocess.run([python, "-m", "pip", "install", "-r", str(release / "requirements-mcp.txt")],
                       cwd=release, check=True, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([python, "-c", "import report_mcp"], cwd=release, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        (release / "ready").touch()
    except BaseException:
        shutil.rmtree(release, ignore_errors=True)
        raise


def update():
    if not enabled():
        return
    UPDATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = UPDATE_DIR / "worker.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        # Recover an abandoned worker after a crash.
        if time.time() - lock.stat().st_mtime < 1800:
            return
        try:
            lock.rmdir()
            lock.mkdir()
        except OSError:
            return
    try:
        cache = UPDATE_DIR / "repository.git"
        if not cache.exists():
            run_git(["init", "--bare", cache])
        run_git(["--git-dir", cache, "fetch", "--depth=1", REPOSITORY, BRANCH], timeout=30)
        sha = run_git(["--git-dir", cache, "rev-parse", "FETCH_HEAD"]).decode().strip()
        if not SHA.fullmatch(sha):
            raise ValueError("Invalid revision")
        current = active_release()
        if current and current.name == sha:
            return
        release = UPDATE_DIR / "releases" / sha
        if release.exists() and not (release / "ready").is_file():
            shutil.rmtree(release)
        if not release.exists():
            install_release(cache, sha, release)
        if not python_in(release).is_file() or not (release / "ready").is_file():
            raise ValueError("Incomplete release")
        if not enabled():
            return
        write_json(ACTIVE, {"sha": sha, "previous": current.name if current else None})
        write_json(UPDATE_DIR / "status.json", {"state": "ready", "sha": sha})
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        write_json(UPDATE_DIR / "status.json", {"state": "failed", "error": type(exc).__name__})
    finally:
        lock.rmdir()


if __name__ == "__main__":
    update()
