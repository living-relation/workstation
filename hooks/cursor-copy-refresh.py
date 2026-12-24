#!/usr/bin/env python3
"""cursor-copy-refresh: Cursor sessionStart. Keeps this plugin's Cursor copy (~/.cursor/plugins/local/workstation-core)
current with main by itself (D-2026-12-18-cursor-copy-refresh).

    python hooks/cursor-copy-refresh.py                       < sessionStart payload  (the hook: returns at once)
    python hooks/cursor-copy-refresh.py run --dest <copy>                             (the background pass)
    python hooks/cursor-copy-refresh.py run --dest <copy> --dry-run                   (say what it would do)

In Cursor the hook acts only when it runs from a Cursor local copy (its folder sits under .cursor/plugins/local). Claude
Code runs it at session start too and it then starts the same pass for this PC's Cursor copy, silently: chats on a Cursor
worker load the copy but run no plugin hooks, so they never refresh it. It never makes a copy that is not there. It never waits on the network: it (1) passes on one note when the last pass refreshed the copy or failed
and that note was not passed on yet, and (2) starts a detached background pass, at most once every
WORKSTATION_CURSOR_REFRESH_MINUTES (default 30) per PC.

The pass reads main's newest commit (`git ls-remote <repository> HEAD`, the repository named in
.claude-plugin/plugin.json) and the commit the copy was made from (`.source-commit` in the copy; none counts as
stale). When they differ it shallow-clones main into %LOCALAPPDATA%\\Workstation\\cursor-refresh-tmp, replaces each
top-level item of the copy with the clone's (the same skip list as install-plugins.ps1: .git, .venv, .tools,
local.toml), removes top-level items main no longer has, writes `.source-commit`, and deletes the temp clone.
It touches only this plugin's own copy: no other plugin, no Cursor settings, nothing outside that folder and the
temp folder.

Silent and does nothing without %LOCALAPPDATA%\\Workstation (cloud, or a PC where install.ps1 never ran) or without
git on PATH. Fails open: any error is exit 0. Files in %LOCALAPPDATA%\\Workstation: cursor-copy-refresh.json (last
pass, note shown or not), .lock, .log (last 300 lines). Off switch for the owner only: WORKSTATION_CURSOR_REFRESH=off.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SKIP = {".git", ".venv", ".tools", ".worktrees", "local.toml", ".source-commit"}  # same names as cursor-copy-lib.ps1
STAMP = ".source-commit"
STATE_NAME = "cursor-copy-refresh.json"
LOCK_NAME = "cursor-copy-refresh.lock"
LOG_NAME = "cursor-copy-refresh.log"
TMP_NAME = "cursor-refresh-tmp"
LOCK_STALE_S = 30 * 60
GIT_TIMEOUT_S = 180
LOG_KEEP = 300


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))  # a BOM (Windows PowerShell 5.1 writes one) is fine
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def ws_folder() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    f = Path(local) / "Workstation" if local else None
    return f if f and f.is_dir() else None


def interval_s() -> float:
    try:
        return max(1.0, float(os.environ.get("WORKSTATION_CURSOR_REFRESH_MINUTES", "30"))) * 60
    except ValueError:
        return 30 * 60


def is_cursor_copy(root: Path) -> bool:
    parts = [p.lower() for p in root.resolve().parts]
    return len(parts) >= 3 and parts[-3:-1] == ["plugins", "local"] and ".cursor" in parts[:-3] \
        and not (root / ".git").exists()


def repository(root: Path) -> str:
    return str(_json(root / ".claude-plugin" / "plugin.json").get("repository") or "")


def home_copy() -> Path | None:
    """This PC's Cursor copy, when it has one. Never makes one."""
    dest = Path.home() / ".cursor" / "plugins" / "local" / "workstation-core"
    return dest if (dest / ".cursor-plugin" / "plugin.json").is_file() and is_cursor_copy(dest) else None


def remote_head(url: str) -> str:
    try:
        r = subprocess.run(["git", "ls-remote", url, "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                           creationflags=_no_window())
        out = r.stdout.split()
        return out[0] if r.returncode == 0 and out else ""
    except Exception:
        return ""


def copy_commit(dest: Path) -> str:
    try:
        return (dest / STAMP).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _rm(path: Path) -> None:
    def onerr(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, onerror=onerr)
    elif path.exists() or path.is_symlink():
        try:
            path.unlink()
        except OSError:
            os.chmod(path, stat.S_IWRITE)
            path.unlink()


def clone(url: str, into: Path) -> str:
    if into.exists():
        _rm(into)
    r = subprocess.run(["git", "clone", "-q", "--depth", "1", url, str(into)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=GIT_TIMEOUT_S, creationflags=_no_window())
    if r.returncode != 0:
        raise RuntimeError("git clone failed: " + " ".join((r.stderr or "").split())[:200])
    return subprocess.run(["git", "-C", str(into), "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=30, creationflags=_no_window()).stdout.strip()


def _no_worktrees(folder: str, names: list[str]) -> list[str]:
    # Nested skip from cursor-copy-lib.ps1 (Get-WsCursorCopySkipNested): .claude/worktrees.
    return ["worktrees"] if Path(folder).name == ".claude" else []


def sync(src: Path, dest: Path, commit: str) -> int:
    """Make dest's top level match src's (minus SKIP); return how many top-level items changed hands."""
    if dest.resolve() == src.resolve() or src.resolve() in dest.resolve().parents:
        raise RuntimeError("refusing to copy the plugin into its own folder")
    dest.mkdir(parents=True, exist_ok=True)
    keep = {p.name for p in src.iterdir() if p.name not in SKIP}
    n = 0
    for old in dest.iterdir():
        if old.name not in SKIP and old.name not in keep:
            _rm(old)
            n += 1
    for name in sorted(keep):
        s, d = src / name, dest / name
        if d.exists() or d.is_symlink():
            _rm(d)
        if s.is_dir():
            shutil.copytree(s, d, ignore=shutil.ignore_patterns() if name != ".claude" else _no_worktrees)
        else:
            shutil.copy2(s, d)
        n += 1
    (dest / STAMP).write_text(commit + "\n", encoding="utf-8")
    return n


def _log(folder: Path, line: str) -> None:
    p = folder / LOG_NAME
    try:
        old = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
        p.write_text("\n".join((old + ["%s %s" % (_iso(), line)])[-LOG_KEEP:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def background_pass(folder: Path, dest: Path, dry_run: bool = False, head_of=remote_head, clone_to=clone) -> dict:
    url = repository(dest)
    want = head_of(url) if url else ""
    have = copy_commit(dest)
    if not want:
        result = {"status": "skipped", "detail": "could not read main's newest commit (offline?)"}
    elif want == have:
        result = {"status": "current", "detail": want[:7]}
    elif dry_run:
        print("would refresh %s: %s -> %s" % (dest, have[:7] or "unknown", want[:7]))
        return {"status": "would-refresh"}
    else:
        tmp = folder / TMP_NAME
        try:
            got = clone_to(url, tmp)
            sync(tmp, dest, got or want)
            result = {"status": "refreshed", "detail": "%s -> %s" % (have[:7] or "unknown", (got or want)[:7])}
        except Exception as exc:  # noqa: BLE001
            result = {"status": "failed", "detail": str(exc)[:300]}
        finally:
            if tmp.exists():
                _rm(tmp)
    if dry_run:
        print("nothing to refresh (%s)" % result["detail"])
        return result
    state = dict(result, last_run=_iso(), dest=str(dest), reported=result["status"] not in ("refreshed", "failed"))
    _log(folder, "%s %s %s" % (result["status"].upper(), dest, result["detail"]))
    try:
        (folder / STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return state


def pending_note(folder: Path) -> str:
    p = folder / STATE_NAME
    s = _json(p)
    if not s or s.get("reported") or s.get("status") not in ("refreshed", "failed"):
        return ""
    if s["status"] == "refreshed":
        note = ("The workstation-core Cursor copy was refreshed from main in the background (%s, %s). Tell the user "
                "once: reload the Cursor window (Developer: Reload Window) to load the new skills, rules and hooks."
                % (s.get("detail", ""), s.get("last_run", "")))
    else:
        note = ("The background refresh of the workstation-core Cursor copy failed (%s). Tell the user once; the log "
                "is %s. Manual fix: run install-plugins.cmd from the workstation clone." % (s.get("detail", ""),
                                                                                             folder / LOG_NAME))
    s["reported"] = True
    try:
        p.write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return note


def due(folder: Path) -> bool:
    now = time.time()
    try:
        lock = folder / LOCK_NAME
        if lock.exists() and now - lock.stat().st_mtime < LOCK_STALE_S:
            return False
        st = folder / STATE_NAME
        return not (st.is_file() and now - st.stat().st_mtime < interval_s())
    except OSError:
        return False


def _lock(folder: Path) -> bool:
    p = folder / LOCK_NAME
    try:
        if p.exists() and time.time() - p.stat().st_mtime < LOCK_STALE_S:
            return False
        if p.exists():
            p.unlink()
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except OSError:
        return False


def spawn_background(folder: Path, dest: Path) -> None:
    # Run the pass from a copy of this script in the Workstation folder: the pass replaces the plugin copy it
    # would otherwise be running from.
    runner = folder / "cursor-copy-refresh-run.py"
    shutil.copy2(Path(__file__).resolve(), runner)
    cmd = [sys.executable, str(runner), "run", "--dest", str(dest)]
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                "close_fds": True, "cwd": str(folder)}
    if os.name == "nt":
        # One hidden console for the pass and everything it starts. Never DETACHED_PROCESS: with no console at all,
        # Windows opens a visible terminal window for each console program the pass runs (D-2026-12-23-no-window-jobs).
        flags = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kw)  # + CREATE_BREAKAWAY_FROM_JOB
            return
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kw)
            return
    subprocess.Popen(cmd, start_new_session=True, **kw)


def hook() -> int:
    try:
        sys.stdin.read() if not sys.stdin.isatty() else ""
    except Exception:
        pass
    folder = ws_folder()
    if folder is None or not shutil.which("git"):
        return 0
    if not is_cursor_copy(PLUGIN):  # Claude Code: refresh this PC's Cursor copy, say nothing here
        dest = home_copy()
        if dest is not None and due(folder):
            spawn_background(folder, dest)
        return 0
    run_now = due(folder)  # before pending_note, which rewrites the state file and so resets its age
    note = pending_note(folder)
    if run_now:
        try:
            spawn_background(folder, PLUGIN)
        except Exception:
            pass
    if note:
        sys.stdout.write(json.dumps({"additional_context": note}) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if os.environ.get("WORKSTATION_CURSOR_REFRESH", "").lower() == "off":
        return 0
    try:
        if argv[:1] == ["run"]:
            folder = ws_folder()
            if folder is None or "--dest" not in argv:
                return 0
            dest = Path(argv[argv.index("--dest") + 1])
            if not is_cursor_copy(dest):
                return 0
            if "--dry-run" in argv:
                background_pass(folder, dest, dry_run=True)
                return 0
            if not _lock(folder):
                return 0
            try:
                background_pass(folder, dest)
            finally:
                try:
                    (folder / LOCK_NAME).unlink()
                except OSError:
                    pass
            return 0
        return hook()
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
