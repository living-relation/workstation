#!/usr/bin/env python3
"""pr-ci-guard: an agent owns its open PR until it merges (D-2026-12-08-pr-ci-guard).

Claude Code runs it through hooks/run-py.sh; Cursor runs it with python directly.

    python hooks/pr-ci-guard.py stop    < Stop payload        (Claude Stop, Cursor stop)
    python hooks/pr-ci-guard.py merge   < PreToolUse payload  (Claude PreToolUse on Bash and the GitHub MCP merge tool)

stop: for each git repo at the session's cwd (or, when the cwd is not a repo, every repo one folder below it, with
  no cap) and every worktree of those repos, finds the open PR whose head branch is checked out there, adds the PRs
  this session opened itself (read from its transcript and subagent transcripts, so PRs in other repos count), and
  blocks the turn from ending when one of them has a problem. A checked-out branch alone does not make a PR the
  session's (D-2026-12-23-guard-own-prs-only): a projects root holds the clones and worktrees of every other
  session too. The PR of a checked-out branch counts only when
  - this session pushed to that branch: its transcript shows a `git push` whose output or command names the branch
    (and, below a folder of many repos, the repo: the push output's "To <url>" line, the folder the command ran in
    or names), a push that names no branch while the session sits in that one repo on that branch, or a GitHub
    push tool call (push_files, create_or_update_file) for it; or
  - the session runs in a cloud container (CLAUDE_CODE_REMOTE=true or a claude.ai project session), whose clones
    are fresh and its own; or
  - nothing can be read (no transcript, an unreadable one, Cursor) and the session sits in that one repo on that
    branch. Other worktrees and the repos below a folder of many repos never count on a guess.
  The shared PR of an integration-mode repo follows the same test: it counts for a session that pushed to that repo.
  Problems that block:
  - a check run or commit status on the PR head failed (failure, timed_out, cancelled, startup_failure,
    action_required, error),
  - the PR has a merge conflict with its base,
  - the base branch moved since the PR head was tested (compare behind_by > 0): the green checks ran on an
    older base, so another PR merging first can hide a failure.
  - a PR this session opened has merged, but its branch is still on GitHub with nothing pushed since the merge
    (short-lived cleanup, pr-closeout step 7; kept and integration branches never count; D-2026-12-22-closeout-check).
  Pending checks never block (the PR subscription or a check-in wakes the agent when they finish).
  A draft, or a PR marked do not merge (title or label: do not merge, DNM, WIP), cannot merge as it stands, so a
  moved base is not yet a problem for it and never blocks the stop (its failed checks and conflicts still do, and
  a merge call is still judged in full).
  Two softer holds, each asked once per PR and only for PRs this session opened (D-2026-12-22-merge-when-green):
  - every check has passed on the current base, GitHub shows the merge as clean and the repo's saved profile lets
    the agent merge (autopilot trust rung 3), yet the PR is still open: merge it, never wait for the owner's yes.
    A draft, the shared integration PR and a repo with no clone under the session's cwd never count.
  - the PR is open and the session's transcript shows no call that watches it (subscribe_pr_activity or a
    scheduled check-in that names the PR, or set_monitor): start watching it (D-2026-12-16-pr-watch).
  A claude.ai project session (CLAUDE_CODE_PROJECTS_SESSION=1) keeps no transcript on disk, so there the guard
  cannot read which PRs the session opened. Its clones under the cwd are its own, so the PR of each checked-out
  branch counts as the session's own for these two holds and for the merged-branch hold, and watch calls are
  noted as they are made (the merge hook also runs on them) in the guard's own per-session record
  (D-2026-12-22-guard-own-record).
  Loop limit: each problem (repo, PR, head sha, problem, behind count) blocks at most
  WORKSTATION_PR_GUARD_MAX_BLOCKS times (default 3) per session. After that the stop is let through
  with one systemMessage, so a problem the agent cannot fix (needs the owner) never loops the session.
merge: blocks (exit 2) a PR merge call while that PR has failing or pending checks, a conflict, or a base
  that moved since its checks ran. A workflow run on the PR head that has not finished counts as pending even
  before its jobs show up as checks (a queued workflow has none yet). It also blocks when no check has started on the PR head while the base's
  newest commit has checks (CI never ran), and names any check still unfinished after
  WORKSTATION_PR_GUARD_STUCK_MINUTES (default 60) as stuck: a check that never runs or never finishes is a
  problem to investigate, never a reason to merge (D-2026-12-18-merge-after-all-checks). Recognised: `gh api -X PUT .../pulls/<n>/merge`,
  turning on auto-merge (`gh api -X PUT .../pulls/<n>/ccr/auto_merge`, which merges the moment GitHub's required checks
  pass, and a repo can require none), `gh pr merge`, and the
  GitHub MCP merge_pull_request tool.
  The same hook also runs before a watch call (subscribe_pr_activity, set_monitor, send_later, create_trigger,
  ScheduleWakeup, CronCreate). It never blocks one: it only notes the call in the session's record, so the
  stop scan can tell a watched PR from an unwatched one where there is no transcript (D-2026-12-22-guard-own-record).

Branch mode (repo-profile.json at the repo root, or in the state folder named by git config workstation.stateDir /
env WORKSTATION_STATE_DIR; D-2026-12-08-branch-modes): in integration mode every session in that repo shares the
one batched PR from the integration branch, so stop also checks that PR whatever branch is checked out, and merge
blocks a squash or rebase merge of it (it must be a merge commit, so the branch can be refreshed by fast-forward).

GitHub is read with `gh api` (REST only; GraphQL is blocked in cloud sessions). Read-only: it never pushes,
comments or re-runs anything. Fails open: no gh, no network, an unreachable repo (for example a repo the
session's token cannot see) or any error means exit 0 with no output.
Time budget: the stop scan stops starting new GitHub lookups after WORKSTATION_PR_GUARD_BUDGET seconds (default
40, under the hook's 60 s timeout), and each lookup's own timeout is cut to what is left, so a projects root with
many repos or a slow GitHub never hangs the session.
Off switch for the owner only: WORKSTATION_PR_GUARD=off. Test seam: WORKSTATION_PR_GUARD_GH (a gh
command; a path ending in .py runs with this Python).
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

BAD_CONCLUSIONS = {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}
BAD_STATUSES = {"failure", "error"}
TRUNKS = {"main", "master"}
GH_TIMEOUT = 15
MAX_SESSION_PRS = 10  # newest PRs the session opened; a merged one still costs one read
_deadline: float | None = None  # set in stop mode only; merge mode reads everything
# at a command position only, so a command that merely quotes "gh pr create" does not claim a PR
_AT_COMMAND = r"(?:^|[;&|\n(=]\s*)\s*"
PR_CREATE = re.compile(_AT_COMMAND + r"gh\s+pr\s+create\b|" + _AT_COMMAND +
                       r"gh\s+api\b(?=.*\brepos/[^\s/'\"]+/[^\s/'\"]+/pulls(?:[\s'\"?]|$))"
                       r"(?=.*(?:-X\s*['\"]?POST\b|--method[\s=]+['\"]?POST\b|\s-[fF]\s+['\"]?title=))", re.DOTALL)
PR_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)")


def _gh_cmd() -> list[str] | None:
    seam = os.environ.get("WORKSTATION_PR_GUARD_GH", "").strip()
    if seam:
        return [sys.executable, seam] if seam.lower().endswith(".py") else [seam]
    found = shutil.which("gh")
    return [found] if found else None


def gh_api(path: str):
    cmd = _gh_cmd()
    if not cmd:
        return None
    timeout = GH_TIMEOUT
    if _deadline is not None:
        timeout = min(timeout, _deadline - time.monotonic())
        if timeout <= 0:
            return None
    try:
        proc = subprocess.run(
            cmd + ["api", "-H", "Accept: application/vnd.github+json", path],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout or "null")
    except ValueError:
        return None


def git(cwd: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def parse_slug(url: str | None) -> tuple[str, str] | None:
    """owner/repo from a remote URL: https, ssh (git@host:owner/repo) or a proxy URL ending in /owner/repo."""
    if not url:
        return None
    url = url.strip()
    if url.endswith(".git"):
        url = url[:-4]
    m = re.match(r"^[\w.-]+@[\w.-]+:(.+)$", url)
    path = m.group(1) if m else re.sub(r"^[a-zA-Z][\w+.-]*://[^/]*/", "", url)
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[-2], parts[-1]
    ok = re.compile(r"^[A-Za-z0-9_.-]+$")
    return (owner, repo) if ok.match(owner) and ok.match(repo) else None


def find_repos(cwd: Path) -> list[Path]:
    """The repo at cwd, or every repo one folder below it, and below its active/ folder when cwd is the projects
    root (no cap: a projects root can hold dozens)."""
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top:
        return [Path(top)]
    out = []
    for parent in (cwd, cwd / "active"):
        try:
            for child in sorted(parent.iterdir()):
                if child.is_dir() and (child / ".git").exists() and child not in out:
                    out.append(child)
        except OSError:
            pass
    return out


def worktree_branches(repo_dir: Path) -> list[str]:
    """Branches checked out in the repo and in each of its worktrees (git worktree list), in that order."""
    out = []
    listing = git(repo_dir, "worktree", "list", "--porcelain")
    for line in (listing or "").splitlines():
        if line.startswith("branch refs/heads/"):
            out.append(line[len("branch refs/heads/"):])
    if not listing:
        branch = git(repo_dir, "rev-parse", "--abbrev-ref", "HEAD")
        if branch and branch != "HEAD":
            out.append(branch)
    return out


def session_prs(transcript: str | None) -> list[tuple[str, str, int]]:
    """PRs this session opened: URLs in the results of its own create-PR calls."""
    if not transcript:
        return []
    main_file = Path(transcript)
    out: list[tuple[str, str, int]] = []
    for path in [main_file, *sorted(main_file.with_suffix("").glob("subagents/**/*.jsonl"))]:
        calls = set()
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if '"tool_use"' not in line and not (calls and '"tool_result"' in line):
                        continue
                    try:
                        content = json.loads(line)["message"]["content"]
                    except (ValueError, KeyError, TypeError):
                        continue
                    for block in content if isinstance(content, list) else []:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "tool_use":
                            command = str((block.get("input") or {}).get("command") or "")
                            if str(block.get("name") or "").endswith("create_pull_request") or PR_CREATE.search(command):
                                calls.add(block.get("id"))
                        elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                            for m in PR_URL.finditer(json.dumps(block.get("content"))):
                                pr = (m.group(1), m.group(2), int(m.group(3)))
                                if pr not in out:
                                    out.append(pr)
        except OSError:
            continue
    return out


PUSH_CALL = re.compile(_AT_COMMAND + r"git(?:\s+-[cC]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+--[\w-]+(?:=\S+)?)*\s+push\b")
PUSH_TOOL = re.compile(r"(?:push_files|create_or_update_file)$")
PUSHED_REF = re.compile(r"(?:\[new branch\]|[0-9a-f]{6,40}\.{2,3}[0-9a-f]{6,40})\s+\S+\s+->\s+(\S+)")
PUSHED_TO = re.compile(r"\bTo\s+(\S+)")


def result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(part.get("text") or "") if isinstance(part, dict) else str(part) for part in content)
    return ""


def session_pushes(payload: dict) -> list[dict] | None:
    """The pushes this session made, read from its transcript and subagent transcripts: one entry per `git push`
    call (its command, the folder it ran in when the transcript records one, and the (owner/repo, branch) pairs
    its output shows as pushed) or GitHub push tool call. None when that cannot be told (no transcript, Cursor,
    an unreadable file): the caller then falls back and never asks on a guess."""
    transcript = payload.get("transcript_path")
    if not transcript or is_cursor(payload):
        return None
    main_file = Path(transcript)
    out: list[dict] = []
    for path in [main_file, *sorted(main_file.with_suffix("").glob("subagents/**/*.jsonl"))]:
        calls: dict = {}
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if '"tool_use"' not in line and not (calls and '"tool_result"' in line):
                        continue
                    try:
                        entry = json.loads(line)
                        content = entry["message"]["content"]
                    except (ValueError, KeyError, TypeError):
                        continue
                    for block in content if isinstance(content, list) else []:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "tool_use":
                            data = block.get("input") if isinstance(block.get("input"), dict) else {}
                            command = str(data.get("command") or "")
                            if PUSH_TOOL.search(str(block.get("name") or "")) and data.get("branch"):
                                slug = f"{data.get('owner') or ''}/{data.get('repo') or ''}".lower()
                                out.append({"command": "", "cwd": "", "refs": [(slug, str(data["branch"]))]})
                            elif command and PUSH_CALL.search(command):
                                calls[block.get("id")] = {"command": command, "cwd": str(entry.get("cwd") or ""),
                                                          "refs": []}
                                out.append(calls[block.get("id")])
                        elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                            text = result_text(block.get("content"))
                            for m in PUSHED_REF.finditer(text):
                                to = None
                                for t in PUSHED_TO.finditer(text, 0, m.start()):
                                    to = t
                                slug = parse_slug(to.group(1)) if to else None
                                calls[block["tool_use_id"]]["refs"].append(
                                    ("/".join(slug).lower() if slug else "", m.group(1)))
        except OSError:
            if path == main_file:
                return None
    return out


def same_dir_key(path: str) -> str:
    """A folder path in one comparable form: links and Windows short names (RUNNER~1) resolved, forward slashes,
    lower case. git prints the long real path while a session can record the short or linked one."""
    if not path:
        return ""
    try:
        path = os.path.realpath(path)
    except (OSError, ValueError):
        pass
    return path.replace("\\", "/").rstrip("/").lower()


def worktree_dirs(repo_dir: Path) -> list[str]:
    """The repo's folder and the folder of each of its worktrees, each as a same_dir_key."""
    out = [str(repo_dir)]
    for line in (git(repo_dir, "worktree", "list", "--porcelain") or "").splitlines():
        if line.startswith("worktree "):
            out.append(line[len("worktree "):])
    return list(dict.fromkeys(same_dir_key(x) for x in out if x))


def push_in_repo(push: dict, slug: str, dirs: list[str], single: bool) -> bool:
    """Did this push go to this repo? A push whose output names its repo ("To <url>") is judged by that. One that
    does not is judged by where it ran: in a session that sits in this one repo (single) it is this repo's; below
    a folder of many repos the command must have run in, or name, one of the repo's folders."""
    slugs = {s for s, _ in push["refs"] if s}
    if slugs:
        return slug in slugs
    if single:
        return True
    cwd = same_dir_key(push["cwd"])
    text = push["command"].replace("\\", "/").lower()
    return any(cwd == d or cwd.startswith(d + "/") for d in dirs) or any(
        re.search(rf"(?<![\w.-]){re.escape(d.rsplit('/', 1)[-1])}(?![\w.-])", text) for d in dirs)


def pushed_to(pushes: list[dict], owner: str, repo: str, head: str | None, dirs: list[str], single: bool,
              here: bool = False) -> bool:
    """True when one of the session's pushes went to this branch of this repo (head None: to any branch of it):
    the push output or the command names the branch, or the push names no branch and the session sits on it (here)."""
    slug = f"{owner}/{repo}".lower()
    named = re.compile(rf"(?<![\w./-]){re.escape(head)}(?![\w./-])") if head else None
    for push in pushes:
        if not push_in_repo(push, slug, dirs, single):
            continue
        if head is None or any(branch == head for _, branch in push["refs"]) or named.search(push["command"]):
            return True
        if here and not push["refs"]:
            return True  # a bare `git push` from the branch the session sits on
    return False


def cloud_session() -> bool:
    """A Claude Code cloud container (the web app, or a claude.ai project session): its clones are fresh and its own."""
    return project_session() or os.environ.get("CLAUDE_CODE_REMOTE", "").strip().lower() == "true"


WATCH_TOOL = re.compile(r"(?:subscribe_pr_activity|set_monitor|send_later|create_trigger|ScheduleWakeup|CronCreate)$")


def session_watches(transcript: str | None, owner: str, repo: str, number: int) -> bool:
    """True when this session's transcript holds a call that watches the PR: set_monitor (the desktop app binds
    the PR first, so its input need not name it), or a subscription or scheduled check-in whose input names the
    PR's number. No transcript, or one that cannot be read: True, so the guard never asks on a guess. In a
    claude.ai project session the transcript holds no tool calls, so the guard's own record decides."""
    if not transcript:
        return not project_session()
    names = re.compile(rf"(?<![\w.]){number}(?![\w.])")
    main_file = Path(transcript)
    for path in [main_file, *sorted(main_file.with_suffix("").glob("subagents/**/*.jsonl"))]:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if '"tool_use"' not in line:
                        continue
                    try:
                        content = json.loads(line)["message"]["content"]
                    except (ValueError, KeyError, TypeError):
                        continue
                    for block in content if isinstance(content, list) else []:
                        if not isinstance(block, dict) or block.get("type") != "tool_use":
                            continue
                        name = str(block.get("name") or "")
                        if not WATCH_TOOL.search(name):
                            continue
                        if name.endswith("set_monitor") or names.search(json.dumps(block.get("input"))):
                            return True
        except OSError:
            if path == main_file:
                return not project_session()
    return False


def project_session() -> bool:
    """A claude.ai project session (main chat or thread): a cloud container that keeps no transcript on disk."""
    return os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") == "1"


def note_watch(payload: dict) -> bool:
    """PreToolUse on a watch tool: note it in the session's record (set_monitor as '*', else the numbers its input
    names), so a session with no transcript can still show that it watches its PR. True when the call was one."""
    name = str(payload.get("tool_name") or "")
    if not WATCH_TOOL.search(name):
        return False
    path = counts_path(str(payload.get("session_id") or payload.get("conversation_id") or ""))
    data = load_counts(path)
    marks = set(data.get("watched") or [])
    if name.endswith("set_monitor"):
        marks.add("*")
    else:
        marks.update(re.findall(r"(?<![\w.])\d{1,7}(?![\w.])", json.dumps(payload.get("tool_input")))[:40])
    data["watched"] = sorted(marks)
    save_counts(path, data)
    return True


def noted_watch(session: str, number: int) -> bool:
    marks = load_counts(counts_path(session)).get("watched") or []
    return "*" in marks or str(number) in marks


def latest_merged_pr(owner: str, repo: str, branch: str) -> int | None:
    """The newest closed PR from this branch, when it merged."""
    prs = gh_api(f"repos/{owner}/{repo}/pulls?state=closed&head={owner}:{quote(branch, safe='')}"
                 "&sort=updated&direction=desc&per_page=1")
    if isinstance(prs, list) and prs and prs[0].get("merged_at"):
        return int(prs[0].get("number"))
    return None


def soft_holds(info: dict, home: Path | None, payload: dict) -> None:
    """Marks an open PR with nothing wrong as ready (green, clean, the repo lets the agent merge) or unwatched."""
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    owner, repo, number = info["owner"], info["repo"], info["number"]
    if home is not None and ready_to_merge(info):
        home_prof = branch_profile(home)
        shared = home_prof.get("mode") == "integration" and home_prof.get("integration_branch") == info["head_ref"]
        info["ready"] = not shared and trust_rung(home) >= 3
    if not info.get("ready") and not noted_watch(session, number) \
            and not session_watches(payload.get("transcript_path"), owner, repo, number):
        info["unwatched"] = True


def repo_dir_for(cwd: Path, owner: str, repo: str) -> Path | None:
    """The clone of owner/repo at or one folder below the session's cwd, or None."""
    for repo_dir in find_repos(cwd):
        slug = parse_slug(git(repo_dir, "remote", "get-url", "origin"))
        if slug and (slug[0].lower(), slug[1].lower()) == (owner.lower(), repo.lower()):
            return repo_dir
    return None


def trust_rung(repo_dir: Path) -> int:
    """autopilot.trust_rung from the repo's saved profile (the live one when state_paths.py loads), 0 when unknown.
    3 = the agent merges its own PR once every check passes (D-2026-12-18-merge-without-asking)."""
    data = None
    tools = Path(__file__).resolve().parent.parent / "scripts" / "state"
    if (tools / "state_paths.py").is_file():
        sys.path.insert(0, str(tools))
        try:
            import state_paths  # noqa: E402
            data = state_paths.live_profile(str(repo_dir))["profile"]
        except Exception:  # noqa: BLE001 - fall back to the working copy
            data = None
        finally:
            sys.path.pop(0)
    if not isinstance(data, dict):
        places = [repo_dir]
        sub = os.environ.get("WORKSTATION_STATE_DIR") or git(repo_dir, "config", "--get", "workstation.stateDir")
        if sub:
            places.insert(0, repo_dir / sub)
        for place in places:
            try:
                data = json.loads((place / "repo-profile.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                break
    try:
        return int(((data if isinstance(data, dict) else {}).get("autopilot") or {}).get("trust_rung") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def branch_profile(repo_dir: Path) -> dict:
    """The saved branch mode: {"mode", "integration_branch", "base_branch"} or {}. The live one when state_paths.py
    loads (a mode saved on the trunk after this branch started wins, D-2026-12-22-live-branch-mode)."""
    tools = Path(__file__).resolve().parent.parent / "scripts" / "state"
    if (tools / "state_paths.py").is_file():
        sys.path.insert(0, str(tools))
        try:
            import state_paths  # noqa: E402
            data = state_paths.live_profile(str(repo_dir))["profile"]
            if isinstance(data, dict) and data.get("branch_mode") in ("integration", "short-lived"):
                return {"mode": data["branch_mode"], "integration_branch": data.get("integration_branch") or "",
                        "base_branch": data.get("base_branch") or ""}
            return {}
        except Exception:  # noqa: BLE001 - fall back to the working copy
            pass
        finally:
            sys.path.pop(0)
    places = [repo_dir]
    sub = os.environ.get("WORKSTATION_STATE_DIR") or git(repo_dir, "config", "--get", "workstation.stateDir")
    if sub:
        places.insert(0, repo_dir / sub)
    for place in places:
        try:
            data = json.loads((place / "repo-profile.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("branch_mode") in ("integration", "short-lived"):
            return {"mode": data["branch_mode"], "integration_branch": data.get("integration_branch") or "",
                    "base_branch": data.get("base_branch") or ""}
    return {}


def keep_branches(repo_dir: Path) -> set[str]:
    """keep_branches from repo-profile.json (repo root or state folder): branches cleanup never deletes."""
    places = [repo_dir]
    sub = os.environ.get("WORKSTATION_STATE_DIR") or git(repo_dir, "config", "--get", "workstation.stateDir")
    if sub:
        places.insert(0, repo_dir / sub)
    for place in places:
        try:
            data = json.loads((place / "repo-profile.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("keep_branches"), list):
            return {str(b) for b in data["keep_branches"]}
    return set()


def _age_minutes(stamp: str | None) -> float:
    try:
        t = datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return 0.0
    return (datetime.now(timezone.utc) - t).total_seconds() / 60


def check_state(owner: str, repo: str, sha: str) -> tuple[list[str], list[str]]:
    return check_details(owner, repo, sha)[:2]


def check_details(owner: str, repo: str, sha: str) -> tuple[list[str], list[str], list[str], int]:
    """failing, pending, stuck (pending past the stuck limit), and how many checks and statuses exist at all."""
    failing, pending, stuck = [], [], []
    try:
        limit = float(os.environ.get("WORKSTATION_PR_GUARD_STUCK_MINUTES", "60"))
    except ValueError:
        limit = 60.0
    runs = gh_api(f"repos/{owner}/{repo}/commits/{sha}/check-runs?per_page=100")
    status = gh_api(f"repos/{owner}/{repo}/commits/{sha}/status")
    total = len((runs or {}).get("check_runs", []) or []) + len((status or {}).get("statuses", []) or [])
    for run in (runs or {}).get("check_runs", []) or []:
        name = run.get("name") or "check"
        if run.get("status") != "completed":
            pending.append(name)
            if _age_minutes(run.get("started_at")) > limit:
                stuck.append(name)
        elif (run.get("conclusion") or "") in BAD_CONCLUSIONS:
            failing.append(f"{name} ({run.get('conclusion')})")
    for st in (status or {}).get("statuses", []) or []:
        name = st.get("context") or "status"
        if st.get("state") in BAD_STATUSES:
            failing.append(f"{name} ({st.get('state')})")
        elif st.get("state") == "pending":
            pending.append(name)
            if _age_minutes(st.get("created_at")) > limit:
                stuck.append(name)
    # A workflow that is queued has no check runs yet, so its jobs are invisible above and the PR can read as all
    # green while tests have not started (D-2026-12-22-merge-when-green). Any unfinished workflow run on this
    # commit counts as pending, and as stuck past the same limit.
    flows = gh_api(f"repos/{owner}/{repo}/actions/runs?head_sha={sha}&per_page=100")
    for flow in (flows or {}).get("workflow_runs", []) or [] if isinstance(flows, dict) else []:
        if flow.get("status") != "completed":
            name = f"workflow {flow.get('name') or 'run'} ({flow.get('status') or 'not started'})"
            pending.append(name)
            if _age_minutes(flow.get("created_at")) > limit:
                stuck.append(name)
    return failing, pending, stuck, total


def base_has_checks(owner: str, repo: str, base: str) -> bool:
    """True when the base branch's newest commit has any check run or commit status (the repo runs CI)."""
    ref = quote(base, safe="")
    runs = gh_api(f"repos/{owner}/{repo}/commits/{ref}/check-runs?per_page=1")
    if (runs or {}).get("total_count") or (runs or {}).get("check_runs"):
        return True
    status = gh_api(f"repos/{owner}/{repo}/commits/{ref}/status")
    return bool((status or {}).get("statuses"))


def inspect_pr(owner: str, repo: str, number: int) -> dict | None:
    pr = gh_api(f"repos/{owner}/{repo}/pulls/{number}")
    if not isinstance(pr, dict) or pr.get("state") != "open":
        return None
    if pr.get("mergeable") is None:  # GitHub computes it on first read
        time.sleep(float(os.environ.get("WORKSTATION_PR_GUARD_RETRY_SECONDS", "2")))
        pr = gh_api(f"repos/{owner}/{repo}/pulls/{number}") or pr
    head = (pr.get("head") or {}).get("sha") or ""
    base = (pr.get("base") or {}).get("ref") or ""
    if not head or not base:
        return None
    failing, pending, stuck, total = check_details(owner, repo, head)
    cmp = gh_api(f"repos/{owner}/{repo}/compare/{quote(base, safe='/')}...{head}")
    behind = int((cmp or {}).get("behind_by") or 0)
    conflict = pr.get("mergeable") is False or pr.get("mergeable_state") == "dirty"
    return {
        "owner": owner, "repo": repo, "number": number, "url": pr.get("html_url") or "",
        "head_sha": head, "head_ref": (pr.get("head") or {}).get("ref") or "", "base": base,
        "failing": failing, "pending": pending, "stuck": stuck, "total": total, "no_checks": False,
        "conflict": conflict, "behind": behind,
        "merge_state": pr.get("mergeable_state") or "", "draft": bool(pr.get("draft")),
        "parked": bool(pr.get("draft")) or bool(DO_NOT_MERGE.search(" | ".join(
            [str(pr.get("title") or ""), *(str((label or {}).get("name") or "") for label in pr.get("labels") or []
                                            if isinstance(label, dict))]))),
    }


DO_NOT_MERGE = re.compile(r"(?i)\bdo[\s_-]*n[o']t[\s_-]*merge\b|\bdon'?t[\s_-]*merge\b|\bdnm\b|\bwip\b")


def for_stop(info: dict | None) -> dict | None:
    """Stop scan only: a draft or a PR marked do not merge cannot merge as it stands, so a base that moved is not
    yet a problem to fix. The merge guard still judges such a PR in full."""
    if info and info.get("parked"):
        info["behind"] = 0
    return info


def open_pr_for_branch(owner: str, repo: str, branch: str) -> int | None:
    prs = gh_api(f"repos/{owner}/{repo}/pulls?state=open&head={owner}:{quote(branch, safe='')}&per_page=5")
    if isinstance(prs, list) and prs:
        return int(prs[0].get("number"))
    return None


KEPT_BRANCHES = re.compile(r"^(main|master|dev|develop|development|trunk|staging|production)$|^(release|hotfix)/")


def same_repo(pr: dict, slug: str) -> bool:
    """The PR's head branch lives in the base repo, not in a fork. Told by repo id, so a renamed repo (GitHub answers
    under the new name, the clone's remote may still carry the old one) still counts as itself; by name otherwise."""
    head = (pr.get("head") or {}).get("repo") or {}
    base = (pr.get("base") or {}).get("repo") or {}
    if not head:
        return False
    if head.get("id") is not None and base.get("id") is not None:
        return head["id"] == base["id"]
    name = str(base.get("full_name") or slug or "").lower()
    return bool(name) and str(head.get("full_name") or "").lower() == name


def merged_leftover(owner: str, repo: str, number: int, keep: set[str]) -> dict | None:
    """A merged PR whose head branch is still on GitHub at the merged head (nothing pushed since): delete it."""
    pr = gh_api(f"repos/{owner}/{repo}/pulls/{number}")
    if not isinstance(pr, dict) or not pr.get("merged_at"):
        return None
    head = pr.get("head") or {}
    ref, sha = head.get("ref") or "", head.get("sha") or ""
    if not ref or not sha or KEPT_BRANCHES.search(ref) or any(k and fnmatch.fnmatchcase(ref, k) for k in keep):
        return None
    if not same_repo(pr, f"{owner}/{repo}"):
        return None  # a fork's branch is not ours to delete
    live = gh_api(f"repos/{owner}/{repo}/git/ref/heads/{quote(ref, safe='/')}")
    if not isinstance(live, dict) or ((live.get("object") or {}).get("sha") or "") != sha:
        return None  # gone, unreadable, or reused with new commits
    return {
        "owner": owner, "repo": repo, "number": number, "url": pr.get("html_url") or "",
        "head_sha": sha, "head_ref": ref, "base": (pr.get("base") or {}).get("ref") or "",
        "failing": [], "pending": [], "stuck": [], "total": 0, "no_checks": False,
        "conflict": False, "behind": 0, "leftover": ref,
    }


def fix_lines(info: dict, for_merge: bool = False) -> list[str]:
    o, r, n, base = info["owner"], info["repo"], info["number"], info["base"]
    where = f"{o}/{r} PR #{n} ({info['head_ref']} -> {base}) {info['url']}".rstrip()
    lines = [f"- {where}"]
    if info["failing"]:
        lines.append(f"  * Failing checks: {', '.join(info['failing'])}. Read the failed job's log "
                     f"(gh api repos/{o}/{r}/commits/{info['head_sha']}/check-runs, then the run's jobs and logs), "
                     "fix the cause and push. A slow or flaky test is a bug to fix (for example a time limit "
                     "that is too tight), not a reason to re-run until green. Re-run alone only when the log "
                     "shows a GitHub or network outage.")
    if info.get("leftover"):
        ref = info["leftover"]
        lines.append(f"  * Merged, but its branch {ref} is still on GitHub with nothing new since the merge. Run "
                     f"pr-closeout's after-merge steps: delete it on GitHub (gh api -X DELETE repos/{o}/{r}/git/refs/"
                     f"heads/{ref}) and in your clone (git branch -D {ref}). In a cloud session GitHub refuses the "
                     f"delete (403): delete it on the owner's PC through Remote Desktop Commander (git -C <the PC's "
                     f"clone> push origin --delete {ref}). Starting the next piece of work on it? Push that first; "
                     "a branch with new commits does not count.")
    if info.get("ready"):
        lines.append("  * Every check has passed on the current base and GitHub shows nothing blocking the merge, but "
                     "it is still open. Merge it now, the way this repo merges, then finish pr-closeout (delete or "
                     "keep the branch by the repo's branch mode, run the close-out check). Never wait for the owner's "
                     "yes (D-2026-12-18-merge-without-asking). Asked once: if something outside GitHub holds it (a "
                     "merge order, a check on the owner's PC still to run, the owner said wait), say so in your reply "
                     "with the PR link.")
    if info.get("unwatched"):
        lines.append("  * You opened this PR and nothing in this session watches it, so a check that fails after your "
                     "reply would wake nobody (D-2026-12-16-pr-watch). Start watching it now: subscribe_pr_activity "
                     "(cloud session or project thread), set_monitor with auto_fix true (desktop app), or a scheduled "
                     f"check-in that names PR #{n} where neither exists. Asked once.")
    if info["conflict"]:
        lines.append(f"  * Merge conflict with {base}: git fetch origin {base} && git merge origin/{base}, "
                     "resolve, run the tests, push.")
    elif info["behind"] > 0 and info.get("integration"):
        lines.append(f"  * {base} moved {info['behind']} commit(s) since this integration PR was tested. Refresh the "
                     f"integration branch: git fetch origin {base} && git merge origin/{base} (a merge, never a rebase "
                     "or force-push), run the tests, push. CI re-runs; fix anything it finds.")
    elif info["behind"] > 0:
        lines.append(f"  * {base} moved {info['behind']} commit(s) since this PR was tested, so its green checks "
                     f"ran on an older base. Update it: gh api -X PUT repos/{o}/{r}/pulls/{n}/update-branch "
                     f"(then git pull --ff-only), or git fetch origin {base} && git merge origin/{base} and push. "
                     "CI re-runs on the new result; fix anything it finds.")
    if for_merge and info["pending"] and not info["failing"]:
        lines.append(f"  * Checks still running: {', '.join(info['pending'][:8])}. Wait for them to finish green.")
    if for_merge and info.get("stuck"):
        lines.append(f"  * Not finished after a long wait: {', '.join(info['stuck'][:8])}. A check that never finishes "
                     "is a problem to investigate (a stuck runner, a job waiting for approval, a hang), never a "
                     "reason to merge (D-2026-12-18-merge-after-all-checks).")
    if for_merge and info.get("no_checks"):
        lines.append(f"  * No check has started on this PR head, though {base} runs checks. CI never ran: find out "
                     "why (workflow file, path filters, Actions turned off, a run waiting for approval) and get it "
                     "to run and pass before merging (D-2026-12-18-merge-after-all-checks).")
    return lines


def blocking(info: dict) -> bool:
    return bool(info["failing"] or info["conflict"] or info["behind"] > 0 or info.get("leftover"))


def ready_to_merge(info: dict) -> bool:
    """Every check finished and passed on the current base, and GitHub itself shows the merge as clean (no required
    review or check outstanding). A repo with no checks at all never counts: that is for the merge guard to judge."""
    return bool(info["total"] > 0 and not info["failing"] and not info["pending"] and not info["stuck"]
                and not info["conflict"] and info["behind"] == 0 and not info.get("draft")
                and not info.get("parked") and info.get("merge_state") == "clean")


def soft(info: dict) -> bool:
    """A hold that is asked once and never repeated: green and unmerged, or opened and not watched."""
    return bool(info.get("ready") or info.get("unwatched")) and not blocking(info)


def problem_key(info: dict) -> str:
    kinds = "+".join(k for k, on in (("failing", info["failing"]), ("conflict", info["conflict"]),
                                       ("behind", info["behind"] > 0), ("leftover", info.get("leftover")),
                                       ("ready", info.get("ready")), ("unwatched", info.get("unwatched"))) if on)
    if kinds == "unwatched":  # once per PR, not once per push
        return f"{info['owner']}/{info['repo']}#{info['number']}:unwatched"
    return f"{info['owner']}/{info['repo']}#{info['number']}@{info['head_sha']}:{kinds}:{info['behind']}"


def counts_path(session: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session or "nosession")[:80]
    root = Path(os.environ.get("WORKSTATION_PR_GUARD_STATE_DIR") or Path(tempfile.gettempdir()) / "workstation-pr-guard")
    return root / f"{safe}.json"


def load_counts(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_counts(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def is_cursor(payload: dict) -> bool:
    return bool(os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload)


def disabled() -> bool:
    return os.environ.get("WORKSTATION_PR_GUARD", "").strip().lower() in {"off", "0", "false", "no"}


def run_stop(payload: dict) -> int:
    cwd = Path(payload.get("cwd") or os.getcwd())
    found = []
    global _deadline
    deadline = _deadline = time.monotonic() + float(os.environ.get("WORKSTATION_PR_GUARD_BUDGET", "40") or 40)
    seen = set()
    for owner, repo, number in reversed(session_prs(payload.get("transcript_path"))[-MAX_SESSION_PRS:]):  # newest first
        if time.monotonic() > deadline:
            break
        seen.add((owner.lower(), repo.lower(), number))
        info = for_stop(inspect_pr(owner, repo, number))
        prof = branch_profile(cwd)
        if info is None and time.monotonic() <= deadline:  # not open: merged with its branch left behind?
            info = merged_leftover(owner, repo, number, {prof.get("integration_branch") or ""} | keep_branches(cwd))
        if info and blocking(info):
            info["integration"] = prof.get("mode") == "integration" and prof.get("integration_branch") == info["head_ref"]
            found.append(info)
        elif info and not info.get("leftover"):  # open and nothing wrong: is it done, and is anyone watching?
            soft_holds(info, repo_dir_for(cwd, owner, repo), payload)
            if soft(info):
                found.append(info)
    repos = find_repos(cwd)
    single = bool(git(cwd, "rev-parse", "--show-toplevel"))  # the session sits in one repo, not above many
    sits_on = (git(cwd, "rev-parse", "--abbrev-ref", "HEAD") or "") if single else ""
    pushes = None if cloud_session() else session_pushes(payload)
    for repo_dir in repos:
        if time.monotonic() > deadline:
            break
        slug = parse_slug(git(repo_dir, "remote", "get-url", "origin"))
        if not slug:
            continue
        heads = []
        for branch in worktree_branches(repo_dir):
            if branch not in TRUNKS and branch not in heads:
                heads.append(branch)
        prof = branch_profile(repo_dir)
        shared = prof.get("integration_branch") if prof.get("mode") == "integration" else None
        if shared and shared not in heads:
            heads.append(shared)  # the shared batched PR is for every session that works in this repo to keep green
        # A checked-out branch does not make its PR this session's: other sessions' clones and worktrees sit in the
        # same folders. Keep the branches this session pushed to (D-2026-12-23-guard-own-prs-only).
        if cloud_session():
            pass  # a cloud container's clones are fresh and its own
        elif pushes is None:  # cannot tell (no transcript, Cursor): only where the session itself sits
            heads = [h for h in heads if single and h in (sits_on, shared)]
        else:
            dirs = worktree_dirs(repo_dir)
            heads = [h for h in heads
                     if pushed_to(pushes, slug[0], slug[1], h, dirs, single, here=h == sits_on)
                     or (h == shared and pushed_to(pushes, slug[0], slug[1], None, dirs, single))]
        for head in heads:
            if time.monotonic() > deadline:
                break
            number = open_pr_for_branch(slug[0], slug[1], head)
            own = project_session() and head != prof.get("integration_branch")
            if number is None and own and time.monotonic() <= deadline:  # merged, branch left behind?
                merged = latest_merged_pr(slug[0], slug[1], head)
                if merged is not None and (slug[0].lower(), slug[1].lower(), merged) not in seen:
                    seen.add((slug[0].lower(), slug[1].lower(), merged))
                    info = merged_leftover(slug[0], slug[1], merged,
                                           {prof.get("integration_branch") or ""} | keep_branches(repo_dir))
                    if info:
                        found.append(info)
            if number is None or (slug[0].lower(), slug[1].lower(), number) in seen:
                continue
            seen.add((slug[0].lower(), slug[1].lower(), number))
            info = for_stop(inspect_pr(slug[0], slug[1], number))
            if info and blocking(info):
                info["integration"] = head == prof.get("integration_branch")
                found.append(info)
            elif info and own:
                soft_holds(info, repo_dir, payload)
                if soft(info):
                    found.append(info)
    if not found:
        return 0
    max_blocks = int(os.environ.get("WORKSTATION_PR_GUARD_MAX_BLOCKS", "3") or 3)
    path = counts_path(str(payload.get("session_id") or payload.get("conversation_id") or ""))
    counts = load_counts(path)
    block, spent = [], []
    for info in found:
        key = problem_key(info)
        if counts.get(key, 0) < (1 if soft(info) else max_blocks):
            counts[key] = counts.get(key, 0) + 1
            block.append(info)
        elif not soft(info) and not counts.get(key + ":warned"):
            counts[key + ":warned"] = 1
            spent.append(info)
    save_counts(path, counts)
    if block:
        if all(i.get("leftover") for i in block):
            lines = ["pr-ci-guard: you merged this PR, but its close-out is not finished. Finish it before you end "
                     "your turn (D-2026-12-22-closeout-check):"]
        elif all(soft(i) for i in block):
            lines = ["pr-ci-guard: you own this PR until it merges and its branch is cleaned up. One thing is left "
                     "before you end your turn (D-2026-12-22-merge-when-green):"]
        else:
            lines = ["pr-ci-guard: you own this PR until it merges and its branch is cleaned up, and it is not done "
                     "as it stands. Fix it before you end your turn (D-2026-12-08-pr-ci-guard):"]
        for info in block:
            lines.extend(fix_lines(info))
        if not all(soft(i) for i in block):
            lines.append("If you truly cannot fix it now (it needs the owner's decision or access you lack), say so "
                         f"plainly in your reply with the PR link; this guard stops asking after {max_blocks} tries "
                         "per problem.")
        msg = "\n".join(lines)
        out = {"followup_message": msg} if is_cursor(payload) else {"decision": "block", "reason": msg}
        print(json.dumps(out))
        return 0
    if not spent:
        return 0
    names = ", ".join(f"{i['owner']}/{i['repo']} #{i['number']}" for i in spent)
    if not is_cursor(payload):
        print(json.dumps({"systemMessage": f"pr-ci-guard: {names} still has failing checks, a conflict, a stale "
                                           f"base or a merged branch left behind after {max_blocks} tries. The "
                                           "agent should say why in its reply."}))
    return 0


MERGE_API = re.compile(r"repos/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pulls/(\d+)/(?:merge|(?:ccr/)?auto_merge)(?![\w/-])")
# The same merge call with the PR number in a shell variable ($N, ${N}, $(...)): the guard cannot look the PR up,
# so it blocks and asks for the number written out (D-2026-12-22-merge-guard-gaps).
MERGE_API_UNRESOLVED = re.compile(r"repos/[^/\s]+/[^/\s]+/pulls/\$[({]?\w*[)}]?[^/\s]*/(?:merge|(?:ccr/)?auto_merge)(?![\w/-])")
PUT_FLAG = re.compile(r"(?:-X\s*|--method[=\s]+)['\"]?PUT\b", re.IGNORECASE)


SQUASH_OR_REBASE = re.compile(r"merge_method[=\s'\"]+(squash|rebase)|--(squash|rebase)\b", re.IGNORECASE)


def merge_style(payload: dict) -> str:
    ti = payload.get("tool_input") or {}
    if str(payload.get("tool_name") or "").endswith("merge_pull_request"):
        return str(ti.get("merge_method") or ti.get("mergeMethod") or "merge").lower()
    m = SQUASH_OR_REBASE.search(str(ti.get("command") or ""))
    return (m.group(1) or m.group(2)).lower() if m else "merge"


def merge_targets(payload: dict) -> list[tuple[str, str, int | None]]:
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    if tool.endswith("merge_pull_request"):
        try:
            return [(str(ti["owner"]), str(ti["repo"]), int(ti.get("pullNumber") or ti.get("pull_number")))]
        except (KeyError, TypeError, ValueError):
            return []
    cmd = str(ti.get("command") or "")
    # Judge what each command in the line runs, so the words inside a commit message or a search do not count.
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import shell_words

    out: list[tuple[str, str, int | None]] = []
    for c in shell_words.commands(cmd, shell_words.shell_kind(tool)):
        words = [c.name, *c.args]
        if c.name in ("gh", "curl", "invoke-restmethod", "irm", "invoke-webrequest", "iwr"):
            text = " ".join(words)
            if PUT_FLAG.search(text) or re.search(r"(?i)\s-method\s+PUT\b", text):
                out.extend((m.group(1), m.group(2), int(m.group(3))) for m in MERGE_API.finditer(text))
                if MERGE_API_UNRESOLVED.search(text):
                    out.append(("?", "?", None))
        if c.name != "gh":
            continue
        repo, rest, args = None, [], iter(c.args)
        for word in args:
            if word in ("-R", "--repo"):
                repo = next(args, "")
            elif word.startswith("--repo=") or (word.startswith("-R") and len(word) > 2):
                repo = word.split("=", 1)[1] if word.startswith("--") else word[2:].lstrip("=")
            else:
                rest.append(word)
        if rest[:2] != ["pr", "merge"]:
            continue
        number = next((int(w.lstrip("#")) for w in rest[2:] if re.fullmatch(r"#?\d+", w)), None)
        owner_repo = (repo or "").split("/")[-2:]
        if len(owner_repo) == 2:
            out.append((owner_repo[0], owner_repo[1], number))
        else:
            out.append(("", "", number))
    return out


def run_merge(payload: dict) -> int:
    targets = merge_targets(payload)
    if not targets:
        return 0
    cwd = Path(payload.get("cwd") or os.getcwd())
    problems, styles = [], []
    unresolved = [t for t in targets if t[0] == "?"]
    targets = [t for t in targets if t[0] != "?"]
    if unresolved:
        styles.append("- The PR number in this merge call is a shell variable, so the merge guard cannot check that "
                      "PR's checks. Write the number out (one merge call per PR, for example "
                      "gh api -X PUT repos/<owner>/<repo>/pulls/<number>/merge) and send it again "
                      "(D-2026-12-22-merge-guard-gaps).")
    for owner, repo, number in targets:
        if not owner:
            slug = parse_slug(git(cwd, "remote", "get-url", "origin"))
            if not slug:
                continue
            owner, repo = slug
        if number is None:
            branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
            number = open_pr_for_branch(owner, repo, branch) if branch and branch != "HEAD" else None
            if number is None:
                continue
        info = inspect_pr(owner, repo, number)
        if not info:
            continue
        prof = branch_profile(cwd) if parse_slug(git(cwd, "remote", "get-url", "origin")) == (owner, repo) else {}
        integration = prof.get("mode") == "integration" and info["head_ref"] == prof.get("integration_branch")
        info["integration"] = integration
        style = merge_style(payload)
        if integration and style in ("squash", "rebase"):
            styles.append(f"- {owner}/{repo} PR #{number} is the integration PR (branch {info['head_ref']}). Merge it "
                          f"with a merge commit (merge_method=merge), not {style}, so the integration branch can be "
                          f"refreshed from {info['base']} by fast-forward and is never deleted (D-2026-12-08-branch-modes).")
        if not info["total"] and base_has_checks(owner, repo, info["base"]):
            info["no_checks"] = True
        if blocking(info) or info["pending"] or info["no_checks"]:
            problems.append(info)
    if not problems and not styles:
        return 0
    lines = ["pr-ci-guard: merge blocked. Merge only when every check on the PR head passed, there is no "
             "conflict, and the checks ran on the current base (D-2026-12-08-pr-ci-guard):"] if problems else [
             "pr-ci-guard: merge blocked:"]
    for info in problems:
        lines.extend(fix_lines(info, for_merge=True))
    lines.extend(styles)
    sys.stderr.write("\n".join(lines) + "\n")
    return 2


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "stop"
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except (OSError, ValueError):
        payload = {}
    if disabled() or not _gh_cmd():
        return 0
    try:
        if mode == "merge":
            if note_watch(payload):
                return 0
            return run_merge(payload)
        return run_stop(payload)
    except Exception:  # fail open: a guard bug must never trap a session
        return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
