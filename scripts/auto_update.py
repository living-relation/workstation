#!/usr/bin/env python3
"""auto_update: the two on/off switches for workstation-core's automatic updates (D-2026-12-24-pc-update-switch).

    python scripts/auto_update.py status [--repo .]          what is chosen for this repo and for this PC
    python scripts/auto_update.py on|off [--repo .]          this repo only, on the user's own answer
    python scripts/auto_update.py on|off --pc                this PC only, on the user's own answer
    python scripts/auto_update.py remove                     uninstall: take everything this script added off this PC

Two things can go out of date, and each has its own switch, off until the user chooses. Off: the user is told in one line.
  This repo: the files workstation-core put in it (refreshed through a PR). The choice is `"auto_update": "on"` or `"off"` in
    its repo-profile.json, committed. Asked once per repo.
  This PC: the Workstation setup (install.ps1), which every repo on the PC shares. No repo's choice touches it. The choice is
    `pc` in auto-update.json in %LOCALAPPDATA%\\Workstation (elsewhere ~/.config/workstation-core). Asked once per PC: the first
    session that is told to ask holds the question (claim_ask), so no other repo asks it too.

Claude's auto mode can refuse to re-run setup by itself, because nobody asked for it in that chat. The documented way to
allow a routine action is one plain sentence under `autoMode.allow` in the user's own Claude settings
(code.claude.com/docs/en/auto-mode-config). `on --pc` adds it in every Claude Code profile of this user, `off --pc` takes
exactly that out again. `on --pc` changes what Claude may do, so auto mode or Claude itself can refuse it even on the user's
yes. That is the answer: the agent then gives the user the ready line (paste_line), once, and tries nothing else
(D-2026-12-24-refused-switch-line). Stdlib only; keeps no backups.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import markers  # noqa: E402
import repo_profile  # noqa: E402

KEY = "auto_update"
PC_FILE = "auto-update.json"
ASKED_FILE = "auto-update-asked.txt"
ASK_AGAIN_DAYS = 7
TAG = "workstation-core automatic updates:"
ALLOW = (TAG + " the user of this computer turned these on. Re-running the workstation-core PC setup on this computer with the "
         "same parts as last time is routine and expected when the workstation-core notice at the start of a session says that "
         "the PC setup is behind. That covers running `install.ps1 -Unattended` from the installed workstation-core plugin or "
         "this computer's workstation clone, including what that script does by itself (updating that clone when it is a clean "
         "main, the shortcuts, the memory folders and links, the Cursor copy, removing its own old leftovers). It covers no other "
         "script, no other parts, and no change to permission or auto mode settings.")
GIT_TIMEOUT_S = 5


class BadSettings(Exception):
    pass


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=GIT_TIMEOUT_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return ""
    return r.stdout if r.returncode == 0 else ""


def repo_root(folder: Path) -> Path | None:
    out = _git(folder, "rev-parse", "--show-toplevel").strip()
    return Path(out) if out else None


def repo_id(root: Path) -> str:
    """host/owner/name from the origin URL (any sign-in part dropped), else the folder."""
    url = _git(root, "remote", "get-url", "origin").strip()
    if not url:
        return str(root)
    url = re.sub(r"^[a-z+]+://", "", url.replace("\\", "/"), flags=re.I)
    url = re.sub(r"^[^/@]*@", "", url)
    return re.sub(r"\.git$", "", url.rstrip("/")).replace(":", "/", 1).lower()


def pc_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "Workstation" if local else Path.home() / ".config" / "workstation-core"


def has_setup() -> bool:
    return bool(os.environ.get("LOCALAPPDATA")) and (pc_dir() / "workstation.json").is_file()


def pc_record() -> dict:
    """pc: this PC's own choice ('' = never chosen); repos: choices made here; settings: the Claude settings files changed."""
    d = _json(pc_dir() / PC_FILE)
    rec = {"pc": d.get("pc", ""), "repos": dict(d.get("repos") or {}), "settings": dict(d.get("settings") or {})}
    if "pc" not in d:  # written before the PC had its own switch, when a repo's answer covered the PC too: keep that answer
        rec["pc"] = "on" if rec["settings"] else "off" if set(rec["repos"].values()) == {"off"} else ""
    return rec


def pc_choice() -> str:
    """'on', 'off' or '' (never chosen) for the Workstation setup of this PC."""
    got = pc_record()["pc"]
    return got if got in ("on", "off") else ""


def paste_line() -> str:
    """For when Claude may not turn this PC on: the one line the user can paste. Real paths, and the Python that runs this
    script, because plain `python` can be the Microsoft Store placeholder."""
    return '%s"%s" "%s" on --pc' % ("& " if os.name == "nt" else "", sys.executable or "python", Path(__file__).resolve())


def claim_ask(session: str) -> bool:
    """May this session ask the PC question? The first one that wants to takes it; the others stay quiet for a week, so
    ten open repos ask it once. The same session gets it again after a resume."""
    path = pc_dir() / ASKED_FILE
    for _ in range(2):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(session)
            return True
        except FileExistsError:
            try:
                if session and path.read_text(encoding="utf-8") == session:
                    return True
                if time.time() - path.stat().st_mtime < ASK_AGAIN_DAYS * 86400:
                    return False
                path.unlink()
            except OSError:
                return False
        except OSError:
            return True  # nothing can be written here: asking twice is better than never
    return False


def _valid(d: dict) -> str:
    v = str(d.get(KEY, "")).lower()
    return v if v in ("on", "off") else ""


def choice(root: Path | None) -> str:
    """'on', 'off' or '' (never chosen): this checkout, else the trunk on GitHub as last fetched, else this PC's own record
    (a choice whose pull request has not merged yet, seen from another branch)."""
    if root is None:
        return ""
    prof = markers.profile_file(root)  # the state folder's profile when the state lives in a sub-folder
    here = _valid(_json(prof))
    if here:
        return here
    trunk = _git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip() or "origin/main"
    try:
        rel = prof.resolve().relative_to(root.resolve()).as_posix()
        d = json.loads(_git(root, "show", "%s:%s" % (trunk, rel)) or "{}")
    except ValueError:
        d = {}
    there = _valid(d if isinstance(d, dict) else {})
    if there:
        return there
    rec = pc_record()["repos"].get(repo_id(root))
    return rec if rec in ("on", "off") else ""


def config_dirs() -> list[Path]:
    """Every Claude Code profile folder of this user: CLAUDE_CONFIG_DIR, ~/.claude and ~/.claude-*."""
    home, env, out, seen = Path.home(), os.environ.get("CLAUDE_CONFIG_DIR"), [], set()
    cands = ([Path(env)] if env else []) + [home / ".claude"]
    try:
        cands += sorted(p for p in home.glob(".claude-*") if (p / "settings.json").is_file() or (p / "plugins").is_dir())
    except OSError:
        pass
    for c in cands:
        if c.is_dir() and c.resolve() not in seen:
            seen.add(c.resolve())
            out.append(c)
    return out


def _ours(entry) -> bool:
    return isinstance(entry, str) and entry.startswith(TAG)


def _allow_list(settings: dict) -> list:
    block = settings.get("autoMode")
    got = block.get("allow") if isinstance(block, dict) else None
    return got if isinstance(got, list) else []


def allowed_here() -> bool:
    """Did the user allow the setup re-run on this PC, for the profile this session runs in?"""
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    folder = Path(env) if env else Path.home() / ".claude"
    return any(_ours(e) for e in _allow_list(_json(folder / "settings.json")))


def _write(path: Path, data: dict) -> None:
    """Whole file or nothing: written next to the target, then moved over it. Follows a link instead of replacing it."""
    path = Path(os.path.realpath(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.is_file() else None
    crlf = path.is_file() and b"\r\n" in path.read_bytes()
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as fh:
            fh.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _settings(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
    except ValueError as e:
        raise BadSettings("%s is not valid JSON (%s)" % (path, e))
    block = d.get("autoMode", {}) if isinstance(d, dict) else None
    if not isinstance(block, dict) or not isinstance(block.get("allow", []), list):
        raise BadSettings("%s has an unexpected shape" % path)
    return d


def add_allow(path: Path) -> str:
    """Put the sentence in one settings file. Returns what this script made there: 'autoMode', 'allow' or 'line'."""
    d = _settings(path)
    made = "line" if "allow" in d.get("autoMode", {}) else "allow" if "autoMode" in d else "autoMode"
    block = d.setdefault("autoMode", {})
    # "$defaults" keeps Claude's built-in rules; a list the user wrote without it is left the way they wrote it
    block["allow"] = [e for e in block.get("allow", ["$defaults"]) if not _ours(e)] + [ALLOW]
    _write(path, d)
    return made


def drop_allow(path: Path, made: str) -> bool:
    """Take only our sentence out, and the empty list or block we made for it."""
    d = _settings(path)
    old = _allow_list(d)
    keep = [e for e in old if not _ours(e)]
    if len(keep) == len(old):
        return False
    if made in ("allow", "autoMode") and keep in ([], ["$defaults"]):
        del d["autoMode"]["allow"]
        if made == "autoMode" and not d["autoMode"]:
            del d["autoMode"]
    else:
        d["autoMode"]["allow"] = keep
    _write(path, d)
    return True


def _save_pc(rec: dict) -> None:
    path = pc_dir() / PC_FILE
    if rec["pc"] or rec["repos"] or rec["settings"]:
        _write(path, rec)
    elif path.is_file():
        path.unlink()


def _drop_everywhere(rec: dict) -> list[str]:
    problems = []
    paths = {str(c / "settings.json") for c in config_dirs()} | set(rec["settings"])
    for p in sorted(paths):
        try:
            if drop_allow(Path(p), rec["settings"].get(p, "line")):
                print("This PC: took the automatic-update sentence out of %s." % p)
            rec["settings"].pop(p, None)
        except (BadSettings, OSError) as e:
            problems.append("could not change %s, so it still has the sentence that starts with \"%s\": %s" % (p, TAG, e))
    return problems


def switch_repo(root: Path, value: str) -> int:
    f = markers.profile_file(root)
    if not f.is_file():
        print("This repo has no repo-profile.json: workstation-core is not set up in it (state-init does that). Nothing changed.",
              file=sys.stderr)
        return 2
    d = _json(f)
    if not d:
        print("%s is not valid JSON; nothing changed. Fix it, then run this again." % f, file=sys.stderr)
        return 1
    if d.get(KEY) != value:
        d[KEY] = value
        repo_profile._write(f, d)
    rec = pc_record()
    rec["repos"][repo_id(root)] = value
    _save_pc(rec)
    print("This repo: automatic workstation updates are %s (repo-profile.json). Commit it on a branch, in a pull request." % value.upper())
    print("It covers the workstation files in this repo only. Switch any time: tell Claude \"turn automatic workstation updates %s "
          "for this repo\"." % ("off" if value == "on" else "on"))
    return 0


def switch_pc(value: str) -> int:
    if value == "on" and not has_setup():
        print("This computer has no Workstation setup, so there is nothing to keep up to date. Nothing changed.", file=sys.stderr)
        return 2
    rec, problems = pc_record(), []
    rec["pc"] = value
    if value == "off":
        problems = _drop_everywhere(rec)
    else:
        for c in config_dirs() or [Path.home() / ".claude"]:
            p = c / "settings.json"
            try:
                made = add_allow(p)
                rec["settings"].setdefault(str(p), made)
                print("This PC: Claude may now re-run the Workstation setup by itself (one sentence under autoMode.allow in %s)." % p)
            except (BadSettings, OSError) as e:
                problems.append("could not change %s, so nothing is allowed there: %s" % (p, e))
    _save_pc(rec)
    print("This PC: automatic updates of the Workstation setup are %s, for every repo (set %s). Switch any time: tell Claude \"turn "
          "automatic workstation updates %s for this PC\"."
          % (value.upper(), date.today().isoformat(), "off" if value == "on" else "on"))
    for x in problems:
        print("PROBLEM: " + x, file=sys.stderr)
    return 3 if problems else 0


def repo_line(root: Path | None) -> str:
    if root is None:
        return "This repo: not in a git repo, so there is no choice to show."
    got = choice(root)
    return "This repo: automatic workstation updates are %s." % (got.upper() if got else "OFF (not chosen yet)")


def pc_line() -> str:
    if not has_setup():
        return "This PC: no Workstation setup here."
    got = pc_choice()
    return "This PC: automatic updates of the Workstation setup are %s%s." % (
        got.upper() if got else "OFF (not chosen yet)",
        ", but not allowed in this Claude profile yet" if got == "on" and not allowed_here() else "")


def status(root: Path | None) -> int:
    print(repo_line(root))
    print(pc_line())
    if has_setup() and not (pc_choice() == "on" and allowed_here()):
        print("If Claude is refused the switch, this line turns this PC on when the user pastes it into PowerShell:\n" + paste_line())
    return 0


def remove() -> int:
    rec = pc_record()
    problems = _drop_everywhere(rec)
    rec["pc"], rec["repos"] = "", {}
    _save_pc(rec)
    (pc_dir() / ASKED_FILE).unlink(missing_ok=True)
    for x in problems:
        print("PROBLEM: " + x, file=sys.stderr)
    return 3 if problems else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["status", "on", "off", "remove"])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--pc", action="store_true", help="on/off: the Workstation setup of this PC instead of this repo")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a folder name a Windows console can't print must not stop the switch
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if a.cmd == "remove":
        return remove()
    if a.pc and a.cmd != "status":
        return switch_pc(a.cmd)
    root = repo_root(Path(a.repo))
    if a.cmd == "status":
        return status(root)
    if root is None:
        print("%s is not in a git repo; this choice is kept per repo, so nothing changed." % Path(a.repo).resolve(), file=sys.stderr)
        return 2
    return switch_repo(root, a.cmd)


if __name__ == "__main__":
    sys.exit(main())
