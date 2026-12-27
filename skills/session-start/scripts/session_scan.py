#!/usr/bin/env python3
"""Session-start scan: the fixed, read-only checks of the session-start skill in one run. Stdlib only.

It reports; it never edits, commits, pushes, deletes, releases a lock or starts a sign-in, and never prints
secrets. Each check runs on its own: a check that cannot run says "not checked: <why>" and the rest go on.

Checks (session-start steps 1.2, 1.4, 1.6 and 1.7, step 2, step 3):
  state     state folder and which STATE file applies (state_paths.py: trunk -> STATE.md, branch ->
            STATE-<slug>.md, else falls back to STATE.md); its Updated: date and Last_Verified_SHA; the notes store
  decisions which decisions file to read in full and which only by entry, from the "Read when" column of AGENTS.md's
            role table (a split log, D-2026-12-24-split-decision-log), and each entry of a by-entry file with no
            line that starts with its ID in the file read in full. Nothing is printed for a repo with one decisions file
  branches  state_manager.py branches --show (every branch's STATE-<slug>.md) with each '(carried 2)'+ line,
            and state_manager.py verify (flags a top-level STATE-*.md on the trunk)
  profile   repo_profile.py branch-mode / cleanup / autopilot exit codes (2 = not set up yet; rung 1 = raise to 3), shared-files (off = the
            repo keeps no shared files: offer it none)
  stop      signs the last session stopped early: lock files left in the repo (and git's own *.lock files);
            changed files and commits newer than the STATE file; the newest Claude Code transcript's last entry
            (final reply, tool call, tool result, plan, synthetic message, usage-limit stop); plans in the Claude
            plans folder newer than STATE that name this repo; state_lint.py --repo exit code
  git       worktrees, branches not merged into the default branch (local and remote), open PRs by me (gh,
            only when it is installed and signed in). By hand: git worktree list; git branch --no-merged main;
            git branch -r --no-merged origin/main; gh pr list --author @me --state open
The plugin scripts it runs sit in the plugin folder (env CLAUDE_PLUGIN_ROOT, else three levels above this file):
scripts/state/state_paths.py, scripts/state/state_manager.py, scripts/state/state_lint.py, scripts/repo_profile.py.
Transcripts: <claude home>/projects/<repo path, each non-alphanumeric character as '-'>/*.jsonl (last 256 KB read).
Locks: untracked *.lock / *.lck files in the repo (package-manager lock files and VERIFIED.lock excluded) and
git's own <git dir>/*.lock.

Usage: session_scan.py [--repo DIR] [--json] [--fetch] [--no-gh] [--max N] [--claude-home DIR] [--session-id ID]
  --fetch        let state_manager.py branches run 'git fetch --prune' first (read-only for files; updates
                 remote-tracking refs). Default: no fetch.
  --claude-home  Claude config folder (default: env CLAUDE_CONFIG_DIR, else ~/.claude)
  --session-id   this session's id, so its own transcript is skipped (default: env CLAUDE_CODE_SESSION_ID or
                 CLAUDE_SESSION_ID; without one, a transcript written in the last 60 seconds is skipped)
Exit: 0 = no sign the last session stopped early, 1 = at least one sign, 2 = usage error or DIR missing.
Diagnostics go to stderr. Lists are capped at --max items (default 8) with "+N more".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIMEOUT = 60
GH_TIMEOUT = 25
TAIL_BYTES = 256 * 1024
WALK_LIMIT = 20000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache",
             "dist", "build", "archives", ".tools", ".worktrees", "worktrees"}
# Package-manager and deliverable files that end in .lock but are not session locks.
NOT_LOCKS = {"uv.lock", "poetry.lock", "cargo.lock", "gemfile.lock", "composer.lock", "yarn.lock", "pipfile.lock",
             "flake.lock", "pdm.lock", "bun.lock", "mix.lock", "pubspec.lock", "podfile.lock", "verified.lock"}
LIMIT_TEXT = re.compile(r"hit (?:your|the)\b.{0,60}\blimit|usage limit|limit (?:reached|will reset)|resets? at",
                        re.I | re.S)
SECRETISH = re.compile(r"(?:token|secret|passw|apikey|api_key|bearer|ghp_|gho_|github_pat_|sk-[a-z0-9])", re.I)
CARRIED = re.compile(r"\(carried\s+(\d+)\)", re.I)
TRUNKS = ("main", "master", "trunk")


def log(msg: str) -> None:
    print("session_scan: " + msg, file=sys.stderr)


def configure_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def plugin_root() -> Path:
    """The plugin folder: env CLAUDE_PLUGIN_ROOT when it holds scripts/state, else three levels above this file."""
    env = (os.environ.get("CLAUDE_PLUGIN_ROOT") or "").strip()
    if env and "${" not in env and (Path(env) / "scripts" / "state" / "state_paths.py").is_file():
        return Path(env)
    return HERE.parents[2]


def run(cmd: list[str], cwd: Path | None = None, timeout: int = TIMEOUT) -> tuple[int | None, str, str]:
    """(exit code or None when it could not run, stdout, stderr), read as UTF-8 with errors replaced."""
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return None, "", "%s not found" % cmd[0]
    except subprocess.TimeoutExpired:
        return None, "", "timed out after %ss" % timeout
    except OSError as exc:
        return None, "", str(exc)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def git(repo: Path, *args: str) -> str | None:
    code, out, _ = run(["git", "-C", str(repo), *args])
    return out if code == 0 else None


def norm(path: str | Path) -> str:
    """A path with forward slashes (C:\\x and C:/x read the same)."""
    return str(path).replace("\\", "/")


def cap(items: list, limit: int) -> dict:
    return {"items": items[:limit], "more": max(0, len(items) - limit), "total": len(items)}


def not_checked(why: str) -> dict:
    return {"checked": False, "why": why}


def first_line(text: str, width: int = 160) -> str:
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    return line if len(line) <= width else line[: width - 3] + "..."


# ---------------------------------------------------------------- state (steps 1.4, 1.6, 1.7)

def load_state_paths(root: Path):
    sys.path.insert(0, str(root / "scripts" / "state"))
    try:
        import state_paths  # noqa: WPS433
        return state_paths
    finally:
        sys.path.pop(0)


def check_state(repo: Path, root: Path, branch_override: str | None) -> dict:
    try:
        sp = load_state_paths(root)
    except Exception as exc:  # noqa: BLE001
        return not_checked("state_paths.py not loaded (%s)" % exc)
    info = sp.resolve(str(repo), branch_override)
    folder = info.get("state_dir")
    out = {"checked": True, "state_dir": folder, "branch": info.get("branch"), "project": info.get("project"),
           "store": info.get("store"), "store_reachable": info.get("store_reachable"),
           "notes_index": norm(Path(info["notes_dir"]) / "INDEX.md") if info.get("notes_dir") else None}
    if not folder:
        out["why"] = "not a git repo (no state folder from git); a no-git folder keeps STATE.md at its root"
        folder = str(repo)
    want = Path(info["state_file"]) if info.get("state_file") else Path(folder) / "STATE.md"
    chosen, fallback = want, False
    if not want.is_file() and want.name != "STATE.md":
        chosen, fallback = Path(folder) / "STATE.md", True
    out.update({"wanted_file": norm(want), "state_file": norm(chosen) if chosen.is_file() else None,
                "fallback": fallback, "state_ready": bool(info.get("state_ready"))})
    if chosen.is_file():
        text = chosen.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^Updated:\s*(\d{4}-\d{2}-\d{2})", text, re.M)
        out["updated"] = m.group(1) if m else None
        m = re.search(r"^Last_Verified_SHA:\s*(\S+)", text, re.M)
        out["last_verified_sha"] = m.group(1) if m else None
        carried = [ln.strip() for ln in text.splitlines() if (c := CARRIED.search(ln)) and int(c.group(1)) >= 2]
        out["carried"] = carried
    return out


DECISION_ID = r"(?:D|ADR)-?\d[\w-]*\w|(?:D|ADR)-?\d"
ID_HEADING = re.compile(r"^#{1,6}\s+(?:\*\*|`)?(?:\d{4}-\d{2}-\d{2}[:\s]+)?(%s)" % DECISION_ID, re.M)
ID_BULLET = re.compile(r"^[-*]\s+(?:\*\*|`)?(?:\d{4}-\d{2}-\d{2}[:\s]+)?(%s)" % DECISION_ID, re.M)

ID_LINE = re.compile(r"^[\W_]*(?:\d{4}-\d{2}-\d{2}[:|\s]+)?(%s)" % DECISION_ID, re.M)  # a mention elsewhere is not a line of its own


def decision_rows(agents_text: str) -> list[tuple[list[str], bool]]:
    """(paths, by entry) of each decisions row of the role table. Only a "Read when" that speaks of entries and not
    of every session makes a file by-entry, so an unclear row is read in full."""
    rows = []
    for line in agents_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) < 3 or not re.match(r"\W*decisions?\b", cells[0], re.I):
            continue
        paths = [re.sub(r"<[^>]*>", "*", p) for p in re.findall(r"`([^`]+\.md)`", cells[1])]
        when = cells[2].lower()
        by_entry = bool(re.search(r"\bentr(?:y|ies)\b", when)) and "every session" not in when
        if paths:
            rows.append((paths, by_entry))
    return rows


def check_decisions(base: Path, limit: int) -> dict:
    agents = base / "AGENTS.md"
    if not agents.is_file():
        return not_checked("no AGENTS.md")
    rows = decision_rows(agents.read_text(encoding="utf-8", errors="replace"))
    full, by_entry, missing = [], [], []
    for paths, entry_only in rows:
        for name in paths:
            found = sorted(base.glob(name)) if not name.startswith(("/", "~")) else []
            if not found and "*" not in name:
                missing.append(name)
            (by_entry if entry_only else full).extend(p for p in found if p not in full + by_entry)
    res = {"checked": True, "split": bool(by_entry or (missing and any(e for _, e in rows))),
           "read_in_full": [norm(p.relative_to(base)) for p in full],
           "by_entry": [], "missing": missing}
    if by_entry and not full:  # never skip every decisions file
        res["read_in_full"] = [norm(p.relative_to(base)) for p in by_entry]
        res["note"] = "no decisions file is marked 'every session' in the role table: read these in full"
        return res
    lines = {i for p in full for i in ID_LINE.findall(p.read_text(encoding="utf-8", errors="replace"))}
    for p in by_entry:
        text = p.read_text(encoding="utf-8", errors="replace")
        ids = list(dict.fromkeys(ID_HEADING.findall(text) or ID_BULLET.findall(text)))
        lost = [i for i in ids if i not in lines]
        res["by_entry"].append({"file": norm(p.relative_to(base)), "entries": len(ids), "unlisted": cap(lost, limit)})
    return res


def check_branches(repo: Path, root: Path, fetch: bool, limit: int) -> dict:
    script = root / "scripts" / "state" / "state_manager.py"
    if not script.is_file():
        return not_checked("state_manager.py not found in the plugin")
    cmd = [sys.executable, str(script), "branches", "--show", "--repo", str(repo)]
    if not fetch:
        cmd.append("--no-fetch")
    code, out, err = run(cmd, timeout=120)
    if code is None:
        return not_checked("state_manager.py branches: " + err)
    res: dict = {"checked": True, "exit": code}
    pointer = next((ln for ln in out.splitlines() if ln.startswith("- Branch_States:")), "")
    res["branch_states_line"] = pointer.strip()
    files, flags, current = [], [], None
    for ln in out.splitlines():
        m = re.match(r"^==> (\S+)", ln)
        if m:
            current = m.group(1)
            files.append(ln[4:].strip())
            continue
        c = CARRIED.search(ln)
        if c and int(c.group(1)) >= 2:
            flags.append("%s: %s" % (current or "?", ln.strip()[:160]))
    res["files"] = cap(files, limit)
    res["carried_2"] = cap(flags, limit)
    if code != 0:
        res["note"] = first_line(err or out)
    vcode, vout, verr = run([sys.executable, str(script), "verify", "--repo", str(repo)], timeout=120)
    if vcode is None:
        res["verify"] = not_checked(verr)
    else:
        lines = [ln.strip() for ln in (vout + "\n" + verr).splitlines() if ln.strip()]
        res["verify"] = {"checked": True, "exit": vcode, "lines": cap(lines, limit)}
    return res


def check_profile(state_dir: str | None, root: Path) -> dict:
    script = root / "scripts" / "repo_profile.py"
    if not script.is_file():
        return not_checked("repo_profile.py not found in the plugin")
    if not state_dir:
        return not_checked("no state folder")
    res: dict = {"checked": True}
    meaning = {
        "branch-mode": {0: "set", 2: "not chosen yet: ask the owner once (state-init step 1c), save it in a PR"},
        "cleanup": {0: "set", 2: "no branch clean-up options yet: add them (--default) in the next PR"},
        "autopilot": {0: "set", 2: "no autopilot block yet: add the shipped default (--default) in the next PR"},
        "shared-files": {0: "set"},
    }
    for sub in ("branch-mode", "cleanup", "autopilot", "shared-files"):
        code, out, err = run([sys.executable, str(script), sub, "--repo", state_dir])
        if code is None:
            res[sub] = not_checked(err)
            continue
        entry = {"exit": code, "text": first_line(out or err), "meaning": meaning[sub].get(code, "error")}
        if sub == "autopilot" and code == 0:
            m = re.search(r"trust rung (\d+)", out)
            entry["rung"] = int(m.group(1)) if m else None
            if entry["rung"] == 1:
                entry["meaning"] = "rung 1 (old default): raise to 3 in the next PR unless the repo's rules say the owner merges"
        res[sub] = entry
    live_mode_note(res, state_dir, root)
    return res


def live_mode_note(res: dict, state_dir: str, root: Path) -> None:
    """When the trunk saved a branch mode after this branch started, that one binds (D-2026-12-22-live-branch-mode)."""
    try:
        sp = load_state_paths(root)
        live = sp.live_profile(state_dir, folder=state_dir)
    except Exception:  # noqa: BLE001 - the plain branch-mode line stands
        return
    if live.get("source") == "this checkout":
        return
    mode = live.get("mode") or "not set"
    meaning = ("set on the trunk after this branch started; this branch's copy is older: work in the trunk's mode"
               if live.get("mode") else "not chosen yet on the trunk either")
    res["branch-mode"] = {"exit": 0 if live.get("mode") else 2, "meaning": meaning,
                          "text": "branch mode: %s (live, from %s)" % (mode, live["source"])}


# ---------------------------------------------------------------- stop signs (step 2)

def state_time(repo: Path, state_file: str | None, updated: str | None) -> tuple[float | None, str]:
    """When STATE was last written: its mtime when it has uncommitted changes, else its last commit, else Updated."""
    if state_file:
        p = Path(state_file)
        dirty = git(repo, "status", "--porcelain", "--", str(p))
        if dirty and dirty.strip():
            return p.stat().st_mtime, "STATE file time (uncommitted)"
        ct = git(repo, "log", "-1", "--format=%ct", "--", str(p))
        if ct and ct.strip().isdigit():
            return float(ct.strip()), "STATE file's last commit"
    if updated:
        try:
            return dt.datetime.strptime(updated, "%Y-%m-%d").timestamp(), "STATE Updated: date"
        except ValueError:
            pass
    return None, "no STATE time"


def check_locks(repo: Path, limit: int) -> dict:
    top = git(repo, "rev-parse", "--show-toplevel")
    base = Path(top.strip()) if top else repo
    tracked_out = git(base, "ls-files", "-z")
    tracked = set(tracked_out.split("\0")) if tracked_out else set()
    found, seen, partial = [], 0, False
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            seen += 1
            low = name.lower()
            if not (low.endswith(".lock") or low.endswith(".lck")) or low in NOT_LOCKS:
                continue
            full = Path(dirpath) / name
            rel = norm(full.relative_to(base))
            if rel in tracked:
                continue
            found.append(describe_lock(full, rel))
        if seen > WALK_LIMIT:
            partial = True
            break
    gitdir = git(repo, "rev-parse", "--absolute-git-dir")
    if gitdir:
        gd = Path(gitdir.strip())
        for p in sorted(gd.glob("*.lock")):
            found.append(describe_lock(p, ".git/" + p.name))
    res = {"checked": True, "locks": cap(found, limit)}
    if partial:
        res["note"] = "stopped after %d files; the rest of the repo was not scanned for locks" % WALK_LIMIT
    return res


def describe_lock(path: Path, rel: str) -> str:
    try:
        st = path.stat()
        age = int((time.time() - st.st_mtime) // 60)
        holder = ""
        if st.st_size <= 4096:
            text = first_line(path.read_bytes().decode("utf-8", "replace"), 80)
            if text and text.isprintable() and not SECRETISH.search(text):
                holder = ", holder: " + text
        return "%s (%d min old%s)" % (rel, age, holder)
    except OSError:
        return rel


def check_newer(repo: Path, since: float | None, since_what: str, state_file: str | None, limit: int) -> dict:
    if since is None:
        return not_checked("no STATE file or date to compare with")
    out = git(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    if out is None:
        return not_checked("git status failed")
    top = Path((git(repo, "rev-parse", "--show-toplevel") or str(repo)).strip())
    skip = norm(Path(state_file).resolve()) if state_file else ""
    changed = []
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        status, rel = entry[:2], entry[3:]
        if status[0] in "RC":
            i += 1  # the rename source follows
        p = top / rel
        if norm(p.resolve()) == skip:
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            mtime = None  # deleted: counts as changed
        if mtime is None or mtime > since + 1:
            changed.append("%s %s" % (status.strip() or "?", rel))
    res = {"checked": True, "since": dt.datetime.fromtimestamp(since).isoformat(timespec="minutes"),
           "since_from": since_what, "files": cap(changed, limit)}
    commits: list[str] = []
    if state_file:
        sha = git(repo, "log", "-1", "--format=%H", "--", state_file)
        if sha and sha.strip():
            log_out = git(repo, "log", "--no-merges", "--format=%h %s", "%s..HEAD" % sha.strip()) or ""
            commits = [ln for ln in log_out.splitlines() if ln.strip()]
    res["commits_after_state"] = cap(commits, limit)
    return res


def claude_home(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    env = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(env) if env else Path.home() / ".claude"


def project_dir_names(paths: list[str]) -> set[str]:
    """Claude Code names a project folder after its path with every non-alphanumeric character as '-'."""
    return {re.sub(r"[^A-Za-z0-9]", "-", norm(p).rstrip("/")).lower() for p in paths if p}


def read_tail(path: Path) -> list[str]:
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - TAIL_BYTES))
        data = handle.read()
    lines = data.decode("utf-8", "replace").splitlines()
    return lines[1:] if size > TAIL_BYTES else lines


def classify(entry: dict) -> tuple[str, bool]:
    """(kind, sure usage-limit stop) for one transcript entry of type user or assistant."""
    msg = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    content = msg.get("content")
    parts = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
    types = [p.get("type") for p in parts if isinstance(p, dict)]
    text = " ".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("type") == "text")
    if entry.get("type") == "assistant":
        if msg.get("model") == "<synthetic>":
            if LIMIT_TEXT.search(text):
                return "usage-limit stop", True
            return "synthetic message (not from the model)", False
        uses = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_use"]
        if uses:
            if any(u.get("name") == "ExitPlanMode" for u in uses):
                return "plan", False
            return "tool call", False
        return "final reply", False
    if "tool_result" in types:
        return "tool result", False
    return "user message with no reply", False


def check_transcript(home: Path, repo_paths: list[str], session_id: str | None) -> dict:
    projects = home / "projects"
    if not projects.is_dir():
        return not_checked("no Claude Code transcripts folder (%s)" % norm(projects))
    wanted = project_dir_names(repo_paths)
    dirs = [d for d in projects.iterdir() if d.is_dir() and d.name.lower() in wanted]
    if not dirs:
        return not_checked("no transcripts for this repo under %s" % norm(projects))
    files = [f for d in dirs for f in d.glob("*.jsonl") if f.is_file()]
    skipped = None
    if session_id:
        files = [f for f in files if f.stem != session_id]
    else:
        recent = [f for f in files if time.time() - f.stat().st_mtime < 60]
        if recent:
            skipped = "skipped %d transcript(s) written in the last minute (likely this session)" % len(recent)
            files = [f for f in files if f not in recent]
    if not files:
        return not_checked("no earlier transcript for this repo")
    newest = max(files, key=lambda f: f.stat().st_mtime)
    res: dict = {"checked": True, "file": norm(newest),
                 "modified": dt.datetime.fromtimestamp(newest.stat().st_mtime).isoformat(timespec="minutes")}
    if skipped:
        res["note"] = skipped
    try:
        lines = read_tail(newest)
    except OSError as exc:
        return not_checked("transcript not readable (%s)" % exc)
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("type") not in ("user", "assistant") or entry.get("isMeta"):
            continue
        kind, limit_stop = classify(entry)
        res.update({"last_entry": kind, "usage_limit_stop": limit_stop, "final_reply": kind == "final reply"})
        return res
    res.update({"last_entry": "none found in the last %d KB" % (TAIL_BYTES // 1024), "final_reply": None,
                "usage_limit_stop": False})
    return res


def check_plans(home: Path, since: float | None, repo_paths: list[str], name: str | None, limit: int) -> dict:
    plans = home / "plans"
    if not plans.is_dir():
        return not_checked("no plans folder (%s)" % norm(plans))
    if since is None:
        return not_checked("no STATE time to compare with")
    needles = {norm(p).lower() for p in repo_paths if p}
    word = re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(name), re.I) if name else None
    hits = []
    for plan in sorted(plans.glob("*.md")):
        try:
            if plan.stat().st_mtime <= since:
                continue
            text = plan.read_bytes()[:200_000].decode("utf-8", "replace")
        except OSError:
            continue
        flat = norm(text).lower()
        if any(n in flat for n in needles) or (word and word.search(text)):
            hits.append(norm(plan))
    return {"checked": True, "plans": cap(hits, limit)}


def check_lint(repo: Path, root: Path, state_dir: str | None) -> dict:
    script = root / "scripts" / "state" / "state_lint.py"
    if not script.is_file():
        return not_checked("state_lint.py not found in the plugin")
    code, out, err = run([sys.executable, str(script), "--repo", state_dir or str(repo)])
    if code is None:
        return not_checked(err)
    lines = [ln.strip() for ln in (out + "\n" + err).splitlines() if ln.strip()]
    return {"checked": True, "exit": code, "lines": lines[:8]}


# ---------------------------------------------------------------- git (step 3)

def default_branch(repo: Path) -> str | None:
    head = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head and head.strip():
        return head.strip().split("/", 1)[1]
    for name in TRUNKS:
        if git(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + name) is not None:
            return name
    for name in TRUNKS:
        if git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + name) is not None:
            return name
    return None


def check_git(repo: Path, use_gh: bool, limit: int) -> dict:
    if git(repo, "rev-parse", "--git-dir") is None:
        return not_checked("not a git repo")
    res: dict = {"checked": True}
    wt = git(repo, "worktree", "list", "--porcelain") or ""
    trees, cur = [], {}
    for ln in wt.splitlines() + [""]:
        if not ln.strip():
            if cur:
                trees.append("%s [%s]" % (norm(cur.get("worktree", "?")),
                                          cur.get("branch", "detached").replace("refs/heads/", "")))
            cur = {}
            continue
        key, _, val = ln.partition(" ")
        cur[key] = val or True
    res["worktrees"] = cap(trees, limit)
    base = default_branch(repo)
    res["default_branch"] = base
    if base:
        local = git(repo, "branch", "--no-merged", base) or ""
        res["unmerged_local"] = cap([b.strip(" *+") for b in local.splitlines() if b.strip()], limit)
        if git(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + base) is not None:
            remote = git(repo, "branch", "-r", "--no-merged", "origin/" + base) or ""
            res["unmerged_remote"] = cap([b.strip() for b in remote.splitlines()
                                          if b.strip() and "->" not in b], limit)
        else:
            res["unmerged_remote"] = not_checked("no origin/%s" % base)
    else:
        res["unmerged_local"] = res["unmerged_remote"] = not_checked("no default branch found")
    res["open_prs"] = check_prs(repo, use_gh, limit)
    return res


def check_prs(repo: Path, use_gh: bool, limit: int) -> dict:
    if not use_gh:
        return not_checked("skipped (--no-gh)")
    gh = shutil.which("gh")
    if not gh:
        return not_checked("gh is not installed")
    code, _, _ = run([gh, "auth", "status"], cwd=repo, timeout=GH_TIMEOUT)
    if code != 0:
        return not_checked("gh is not signed in (no sign-in started)")
    code, out, err = run([gh, "pr", "list", "--author", "@me", "--state", "open", "--limit", "50",
                          "--json", "number,title,headRefName,isDraft"], cwd=repo, timeout=GH_TIMEOUT)
    if code != 0:
        return not_checked("gh pr list failed: " + first_line(err, 120))
    try:
        prs = json.loads(out or "[]")
    except ValueError:
        return not_checked("gh pr list gave no JSON")
    items = ["#%s %s [%s]%s" % (p.get("number"), str(p.get("title"))[:80], p.get("headRefName"),
                                " (draft)" if p.get("isDraft") else "") for p in prs]
    return {"checked": True, "prs": cap(items, limit)}


# ---------------------------------------------------------------- run and print

def check_session_starts(name: str | None) -> dict:
    """The last noted session-start runs (the coordinator guard notes each Skill call for session-start), so "when
    did it last run?" has an answer. This run is noted when the skill is called, so it may be the newest line."""
    import tempfile
    named = os.environ.get("WORKSTATION_SESSION_STARTS")
    shared = Path(os.environ.get("WORKSTATION_SHARED_FILES") or "/mnt/project-files")
    folder = shared / "status-board" if shared.is_dir() else Path(tempfile.gettempdir()) / "workstation-coordinator"
    path = Path(named) if named else folder / "ws-session-starts.json"
    try:
        runs = [r for r in json.loads(path.read_text(encoding="utf-8")).get("runs", []) if isinstance(r, dict)]
    except (OSError, ValueError, AttributeError):
        return {"checked": True, "file": norm(path), "runs": []}
    here = [r for r in runs if not r.get("repos") or name in r.get("repos", [])]
    main = [r for r in runs if r.get("who") == "main chat"]
    return {"checked": True, "file": norm(path), "runs": here[-3:], "main_chat": main[-1:]}


def safe(name: str, fn, *args) -> dict:
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - one failing check never stops the scan
        log("%s check failed: %s: %s" % (name, type(exc).__name__, exc))
        return not_checked("%s: %s" % (type(exc).__name__, exc))


def scan(repo: Path, fetch: bool = False, use_gh: bool = True, limit: int = 8, home: Path | None = None,
         session_id: str | None = None, root: Path | None = None) -> dict:
    root = root or plugin_root()
    home = home or claude_home(None)
    top = (git(repo, "rev-parse", "--show-toplevel") or "").strip()
    common = (git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir") or "").strip()
    main_root = str(Path(common).parent) if common.lower().endswith("/.git") or common.lower().endswith("\\.git") else ""
    repo_paths = [p for p in {norm(repo.resolve()), norm(top), norm(main_root)} if p]
    name = Path(main_root or top or repo.resolve()).name or None
    report: dict = {"repo": norm(top or repo.resolve()), "plugin_root": norm(root)}
    state = safe("state", check_state, repo, root, None)
    report["state"] = state
    report["decisions"] = safe("decisions", check_decisions, Path(state.get("state_dir") or repo), limit)
    report["branches"] = safe("branches", check_branches, repo, root, fetch, limit)
    report["profile"] = safe("profile", check_profile, state.get("state_dir") or str(repo), root)
    since, since_what = _state_time_safe(repo, state)
    stop = {
        "locks": safe("locks", check_locks, repo, limit),
        "newer_than_state": safe("newer", check_newer, repo, since, since_what, state.get("state_file"), limit),
        "transcript": safe("transcript", check_transcript, home, repo_paths, session_id),
        "plans": safe("plans", check_plans, home, since, repo_paths, name, limit),
        "lint": safe("lint", check_lint, repo, root, state.get("state_dir")),
    }
    report["stop"] = stop
    report["signs"] = stop_signs(stop)
    report["git"] = safe("git", check_git, repo, use_gh, limit)
    report["session_starts"] = safe("session_starts", check_session_starts, name)
    return report


def _state_time_safe(repo: Path, state: dict) -> tuple[float | None, str]:
    try:
        return state_time(repo, state.get("state_file"), state.get("updated"))
    except Exception as exc:  # noqa: BLE001
        log("state time: %s" % exc)
        return None, "not known"


def stop_signs(stop: dict) -> list[str]:
    signs = []
    locks = stop["locks"].get("locks") if stop["locks"].get("checked") else None
    if locks and locks["total"]:
        signs.append("a lock is still held: %s" % ", ".join(locks["items"][:3]))
    newer = stop["newer_than_state"]
    if newer.get("checked"):
        n_files, n_commits = newer["files"]["total"], newer["commits_after_state"]["total"]
        if n_files or n_commits:
            signs.append("outputs newer than STATE: %d changed file(s), %d commit(s) after STATE" % (n_files, n_commits))
    tr = stop["transcript"]
    if tr.get("checked") and tr.get("final_reply") is False:
        if tr.get("usage_limit_stop"):
            signs.append("sure usage-limit stop: the last transcript entry is a synthetic limit message")
        else:
            signs.append("last transcript entry isn't a final reply: %s" % tr.get("last_entry"))
    plans = stop["plans"].get("plans") if stop["plans"].get("checked") else None
    if plans and plans["total"]:
        signs.append("unapproved plan newer than STATE: %s" % ", ".join(plans["items"][:3]))
    lint = stop["lint"]
    if lint.get("checked") and lint.get("exit") == 2:
        signs.append("STATE fails the lint (state_lint.py exit 2)")
    return signs


def fmt_list(block, indent: str = "    ") -> list[str]:
    if not isinstance(block, dict):
        return []
    if not block.get("checked", True) and "why" in block:
        return [indent + "not checked: " + block["why"]]
    lines = [indent + str(i) for i in block.get("items", [])]
    if block.get("more"):
        lines.append(indent + "+%d more" % block["more"])
    return lines


def nc(block: dict) -> str | None:
    return None if block.get("checked") else "not checked: " + str(block.get("why"))


def human_decisions(d: dict) -> list[str]:
    if not d.get("split"):
        return []
    out = ["Decisions (split log)", "  read in full: " + (", ".join(d["read_in_full"]) or "none")]
    if d.get("note"):
        out.append("  " + d["note"])
    for f in d["by_entry"]:
        if not f["entries"]:
            out.append("  by entry: %s (no decision IDs found, so not checked: look by hand that the file read in "
                       "full mentions each entry)" % f["file"])
            continue
        out.append("  by entry: %s (%d entries, open those your work touches)" % (f["file"], f["entries"]))
        if f["unlisted"]["total"]:
            out.append("  no line in the file read in full, so read these too and add the line: %d"
                       % f["unlisted"]["total"])
            out += fmt_list(f["unlisted"])
    out += ["  missing: " + m for m in d["missing"]]
    return out


def human(r: dict) -> str:
    out = ["session-scan: %s" % r["repo"]]
    s = r["state"]
    out.append("State")
    if nc(s):
        out.append("  " + nc(s))
    else:
        f = s.get("state_file") or "missing (wanted %s)" % s.get("wanted_file")
        out.append("  folder: %s  branch: %s" % (s.get("state_dir"), s.get("branch") or "none"))
        out.append("  file: %s%s" % (f, "  (fallback: branch file not there yet)" if s.get("fallback") else ""))
        if s.get("state_file"):
            out.append("  Updated: %s  Last_Verified_SHA: %s" % (s.get("updated"), s.get("last_verified_sha")))
            out += ["  carried 2+: " + ln[:140] for ln in s.get("carried", [])[:3]]
        out.append("  notes store: %s (%s)" % ("reachable" if s.get("store_reachable") else "unreachable",
                                               s.get("notes_index") or s.get("store")))
    out += human_decisions(r["decisions"])
    b = r["branches"]
    out.append("Branch states")
    if nc(b):
        out.append("  " + nc(b))
    else:
        out.append("  %s (exit %s)" % (b.get("branch_states_line") or "no Branch_States line", b["exit"]))
        if b.get("note"):
            out.append("  note: " + b["note"])
        if b["carried_2"]["total"]:
            out.append("  carried 2+ (must graduate):")
            out += fmt_list(b["carried_2"])
        v = b.get("verify", {})
        if v.get("checked"):
            out.append("  verify: exit %s%s" % (v["exit"], "" if v["exit"] == 0 else ":"))
            if v["exit"] != 0:
                out += fmt_list(v["lines"])
        else:
            out.append("  verify " + (nc(v) or ""))
    p = r["profile"]
    out.append("Profile")
    if nc(p):
        out.append("  " + nc(p))
    else:
        for sub in ("branch-mode", "cleanup", "autopilot", "shared-files"):
            e = p.get(sub, {})
            if "exit" in e:
                out.append("  %s: exit %s, %s | %s" % (sub, e["exit"], e["meaning"], e["text"]))
            else:
                out.append("  %s: %s" % (sub, nc(e)))
    st = r["stop"]
    out.append("Stopped early? %s" % ("yes: %d sign(s)" % len(r["signs"]) if r["signs"] else "no sign found"))
    out += ["  - " + sign for sign in r["signs"]]
    if st["locks"].get("checked"):
        out += fmt_list(st["locks"]["locks"]) if st["locks"]["locks"]["total"] else []
        if st["locks"].get("note"):
            out.append("    note: " + st["locks"]["note"])
    nw = st["newer_than_state"]
    if nw.get("checked") and (nw["files"]["total"] or nw["commits_after_state"]["total"]):
        out.append("  newer than STATE (%s, %s):" % (nw["since"], nw["since_from"]))
        out += fmt_list(nw["files"]) + fmt_list(nw["commits_after_state"])
    tr = st["transcript"]
    if tr.get("checked"):
        out.append("  transcript: last entry %s (%s, %s)" % (tr.get("last_entry"), tr["file"], tr["modified"]))
        if tr.get("note"):
            out.append("    note: " + tr["note"])
    lint = st["lint"]
    if lint.get("checked"):
        out.append("  state lint: exit %s" % lint["exit"])
        if lint["exit"] != 0:
            out += ["    " + ln for ln in lint["lines"]]
    for key, label in (("locks", "locks"), ("newer_than_state", "newer files"), ("transcript", "transcript"),
                       ("plans", "plans"), ("lint", "lint")):
        if not st[key].get("checked"):
            out.append("  %s %s" % (label, nc(st[key])))
    g = r["git"]
    out.append("Git")
    if nc(g):
        out.append("  " + nc(g))
    else:
        out.append("  default branch: %s" % (g.get("default_branch") or "not found"))
        for key, label in (("worktrees", "worktrees"), ("unmerged_local", "unmerged local branches"),
                           ("unmerged_remote", "unmerged remote branches")):
            block = g[key]
            if block.get("checked") is False:
                out.append("  %s: %s" % (label, nc(block)))
            else:
                out.append("  %s: %d" % (label, block["total"]))
                out += fmt_list(block)
        prs = g["open_prs"]
        if prs.get("checked"):
            out.append("  open PRs by me: %d" % prs["prs"]["total"])
            out += fmt_list(prs["prs"])
        else:
            out.append("  open PRs by me: " + nc(prs))
    st = r.get("session_starts") or {}
    out.append("Session-start runs noted (UTC, newest last; %s)" % (st.get("file") or "not checked"))
    out += ["  %s  %s  %s" % (x.get("at"), x.get("who"), ", ".join(x.get("repos") or []) or "no checkout")
            for x in st.get("runs") or []] or ["  none noted for this repo"]
    out += ["  main chat, last: %s" % x.get("at") for x in st.get("main_chat") or []]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    configure_output()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 = no sign the last session stopped early; 1 = at least one sign; 2 = usage error or "
               "the folder does not exist. Never edits, commits, pushes, deletes or signs in.")
    parser.add_argument("--repo", default=".", help="the repo or project folder (default: current folder)")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    parser.add_argument("--fetch", action="store_true", help="let the branch-states check run git fetch --prune")
    parser.add_argument("--no-gh", action="store_true", help="skip the open-PR check")
    parser.add_argument("--max", type=int, default=8, help="items shown per list (default 8)")
    parser.add_argument("--claude-home", help="Claude config folder (default: CLAUDE_CONFIG_DIR or ~/.claude)")
    parser.add_argument("--session-id", help="this session's id, so its own transcript is skipped")
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    if not repo.is_dir():
        log("folder not found: %s" % args.repo)
        return 2
    sid = args.session_id or os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CLAUDE_SESSION_ID")
    report = scan(repo, fetch=args.fetch, use_gh=not args.no_gh, limit=max(1, args.max),
                  home=claude_home(args.claude_home), session_id=sid or None)
    print(json.dumps(report, indent=2) if args.json else human(report))
    return 1 if report["signs"] else 0


if __name__ == "__main__":
    sys.exit(main())
