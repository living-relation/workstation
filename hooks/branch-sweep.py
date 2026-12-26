#!/usr/bin/env python3
"""branch-sweep: SessionStart. Deletes merged branches and old, clean worktrees by itself, and tells the agent
about leftovers that need the owner's yes (D-2026-12-18-branch-sweep). Claude Code runs it through hooks/run-py.sh.

    python hooks/branch-sweep.py                     < SessionStart payload   (the hook: returns at once)
    python hooks/branch-sweep.py run <repo>          (one background pass on that repo; the hook starts it)
    python hooks/branch-sweep.py run <repo> --dry-run   (print what it would do, change nothing)

The hook never waits on the network. For the session's repo (or, at a projects root, every repo one folder below
it and below its active/ folder) it (1) prints one note about the last pass when that note was not shown yet,
and (2) starts a detached background pass per repo, at most once every WORKSTATION_BRANCH_SWEEP_HOURS
(default 12) per repo.

A pass runs `git fetch --prune origin`, then reads the repo's pull requests with `gh api` (REST). It never
deletes a kept branch: the repo's default branch, base_branch and integration_branch from repo-profile.json,
any name or glob in its "keep_branches" list, and main, master, dev, develop, development, trunk, staging,
production, release/*, hotfix/*. Of the rest, a branch is DONE when:
  - its tip is the head of a merged pull request (GitHub pulls head.sha; covers squash merges), and no open
    pull request comes from it (D-2026-12-12-branch-delete-by-mode), or
  - (local branches only) its tip is already inside the base branch and it had no activity (reflog) for
    WORKSTATION_BRANCH_SWEEP_IDLE_DAYS (default 7) days, so a branch just made from the base is left alone.
In integration mode the integration branch is kept and feeder branches merged into it count as done.

Whose branches (D-2026-12-18-sweep-owners-trigger): a branch whose pull request was opened by anyone else is never
touched. The owners are repo-profile.json "branch_owners", WORKSTATION_BRANCH_OWNERS and
`git config --get-all workstation.branchOwners` (comma lists, all added together), or, when none is set, the
account gh is signed in as. With no owner known, nothing with a pull request is deleted. A local branch with no
pull request at all was made on this PC and counts as the owner's.
When (the same decision): branches are deleted only once MORE than "sweep_trigger" (repo-profile.json, default 2;
env WORKSTATION_BRANCH_SWEEP_TRIGGER) done branches are waiting; then all of them go. Worktrees are not counted.

Done remote branches are deleted on GitHub (gh api DELETE git/refs). Done local branches are deleted with git.
A worktree (never the main one, a locked one, or the one this session runs in) is removed with
`git worktree remove` (no --force) when its branch is done (or its detached HEAD is inside the base or is a merged pull request's head),
`git status` shows nothing to commit (untracked files count), it holds no non-empty TASK.md and no local file that git
ignores (D-2026-12-25-sweep-keeps-ignored-files), and nothing in it changed for WORKSTATION_BRANCH_SWEEP_IDLE_HOURS
(default 24) hours. An ignored file does not count when it can be rebuilt (REBUILDABLE), is empty, or has an identical
copy at the same place in the main worktree. Worktrees whose folder is gone are pruned.

A branch that two or more merged pull requests came from (D-2026-12-25-sweep-reused-by-mode): in a repo whose trunk
saves branch mode short-lived it is done like any other when its tip is a merged pull request's head AND inside the
base. In every other repo (integration, or no saved mode) it counts as long-lived and is only listed.
Right before a GitHub branch is deleted its tip is read again; a push since the plan leaves it alone.

Never deleted, only listed for the agent to raise with the owner: a branch with commits pushed after its pull
request merged, a reused branch as above, an old worktree of a done branch that still holds uncommitted
work, a TASK.md or local files git ignores.
A branch with no merged pull request, or with an open one, is left alone without a note.

Without gh (or gh not signed in) only the local inside-the-base test runs. Cloud sessions run it too
(D-2026-12-18-cloud-full-capability): a GitHub delete is tried with gh api, then with `git push origin --delete`; when
both are refused (the cloud network blocks branch deletes), the note tells the agent to delete it on the owner's PC
through Remote Desktop Commander. Fails open: any error is exit 0.
Files, in the repo's git folder (git rev-parse --git-common-dir)/workstation/: branch-sweep.json (last pass, and
whether its note was shown), branch-sweep.lock, branch-sweep.log (last 300 lines).
Off switch for the owner only: WORKSTATION_BRANCH_SWEEP=off, or `git config workstation.branchSweep off`, or
"branch_sweep": false in repo-profile.json.
"""
from __future__ import annotations

import filecmp
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

STATE_NAME = "branch-sweep.json"
LOCK_NAME = "branch-sweep.lock"
LOG_NAME = "branch-sweep.log"
LOCK_STALE_S = 30 * 60
LOG_KEEP = 300
GH_TIMEOUT = 30
MAX_PR_PAGES = 20
ALWAYS_KEEP = ["main", "master", "dev", "develop", "development", "trunk", "staging", "production",
               "release/*", "hotfix/*"]
# Ignored names a tool makes again by itself. Only names that mean nothing else: `out`, `bin` and logs are not here.
REBUILDABLE = ["node_modules", "__pycache__", "*.pyc", "*.pyo", ".venv", "venv", ".pytest_cache", ".mypy_cache",
               ".ruff_cache", ".tox", ".nox", ".eggs", "*.egg-info", ".ipynb_checkpoints", "build", "dist", "target", "obj",
               ".next", ".nuxt", ".svelte-kit", ".turbo", ".parcel-cache", ".cache", ".gradle", "coverage", "htmlcov",
               ".coverage", ".nyc_output", ".eslintcache", "*.tsbuildinfo", "next-env.d.ts", ".DS_Store", "Thumbs.db",
               "desktop.ini"]
IGNORED_WALK = 500  # files looked at inside one ignored folder; more than that counts as holding something


# ---------- small helpers ----------

def _now() -> float:
    return time.time()


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env_float(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ.get(name, str(default))))
    except ValueError:
        return default


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def git(cwd: Path, *args: str, timeout: int = 60) -> tuple[int, str]:
    try:
        proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                              creationflags=_no_window())
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return proc.returncode, (proc.stdout if proc.returncode == 0 else (proc.stderr or proc.stdout)).strip()


def gout(cwd: Path, *args: str) -> str | None:
    rc, out = git(cwd, *args)
    return out if rc == 0 else None


def _gh_cmd() -> list[str] | None:
    seam = os.environ.get("WORKSTATION_BRANCH_SWEEP_GH", "").strip()
    if seam:
        return [sys.executable, seam] if seam.lower().endswith(".py") else [seam]
    found = shutil.which("gh")
    return [found] if found else None


def gh_api(path: str, method: str = "GET"):
    """JSON from gh api, True for an empty 2xx answer, None on any failure."""
    cmd = _gh_cmd()
    if not cmd:
        return None
    args = cmd + ["api", "-H", "Accept: application/vnd.github+json"]
    if method != "GET":
        args += ["-X", method]
    try:
        # UTF-8 always: on Windows the default code page cannot read pull request titles with emoji.
        proc = subprocess.run(args + [path], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=GH_TIMEOUT, stdin=subprocess.DEVNULL, creationflags=_no_window())
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    if not (proc.stdout or "").strip():
        return True
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return None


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
    ok = re.compile(r"^[A-Za-z0-9_.-]+$")
    owner, repo = parts[-2], parts[-1]
    return (owner, repo) if ok.match(owner) and ok.match(repo) else None


def find_repos(cwd: Path) -> list[Path]:
    """The repo at cwd (its main worktree), or every repo one folder below cwd and below cwd/active."""
    common = gout(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        main = Path(common).parent if Path(common).name == ".git" else None
        top = gout(cwd, "rev-parse", "--show-toplevel")
        return [main if main and main.is_dir() else Path(top or cwd)]
    out = []
    for parent in (cwd, cwd / "active"):
        try:
            for child in sorted(parent.iterdir()):
                if child.is_dir() and (child / ".git").is_dir() and child not in out:
                    out.append(child)
        except OSError:
            pass
    return out


def state_folder(repo: Path) -> Path | None:
    common = gout(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return None
    f = Path(common) / "workstation"
    try:
        f.mkdir(exist_ok=True)
    except OSError:
        return None
    return f


def profile(repo: Path) -> dict:
    places = [repo]
    sub = os.environ.get("WORKSTATION_STATE_DIR") or gout(repo, "config", "--get", "workstation.stateDir")
    if sub and not Path(sub).is_absolute() and ".." not in Path(sub).parts:
        places.insert(0, repo / sub)
    for place in places:
        d = _json(place / "repo-profile.json")
        if d:
            return d
    return {}


def trunk_profile(repo: Path, base: str | None) -> dict:
    """repo-profile.json as the trunk on GitHub has it (an older working copy may miss a saved mode or a kept branch)."""
    if not base or not base.startswith("refs/remotes/origin/"):
        return {}
    places = ["repo-profile.json"]
    sub = os.environ.get("WORKSTATION_STATE_DIR") or gout(repo, "config", "--get", "workstation.stateDir")
    if sub and not Path(sub).is_absolute() and ".." not in Path(sub).parts:
        places.insert(0, Path(sub).as_posix().rstrip("/") + "/repo-profile.json")
    for place in places:
        try:
            d = json.loads(gout(repo, "show", "%s:%s" % (base, place)) or "")
        except ValueError:
            continue
        if isinstance(d, dict) and d:
            return d
    return {}


def disabled(repo: Path | None = None) -> bool:
    if os.environ.get("WORKSTATION_BRANCH_SWEEP", "").lower() == "off":
        return True
    if repo is None:
        return False
    if (gout(repo, "config", "--get", "workstation.branchSweep") or "").lower() in ("off", "false", "0", "no"):
        return True
    return profile(repo).get("branch_sweep") is False


# ---------- what is done ----------

def keep_patterns(repo: Path, prof: dict) -> list[str]:
    keep = list(ALWAYS_KEEP)
    for k in ("base_branch", "integration_branch"):
        if isinstance(prof.get(k), str) and prof[k]:
            keep.append(prof[k])
    extra = prof.get("keep_branches")
    if isinstance(extra, list):
        keep += [x for x in extra if isinstance(x, str) and x]
    head = gout(repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if head:
        keep.append(head.split("refs/remotes/origin/", 1)[-1])
    return keep


def _logins(value) -> set[str]:
    items = value if isinstance(value, list) else str(value or "").replace(";", ",").split(",")
    return {str(x).strip().lower() for x in items if str(x).strip()}


def owners(repo: Path, prof: dict) -> set[str]:
    """Accounts whose branches the sweep may delete (D-2026-12-18-sweep-owners-trigger)."""
    found = _logins(prof.get("branch_owners")) | _logins(os.environ.get("WORKSTATION_BRANCH_OWNERS"))
    for line in (gout(repo, "config", "--get-all", "workstation.branchOwners") or "").splitlines():
        found |= _logins(line)
    if not found:
        me = gh_api("user")
        if isinstance(me, dict) and me.get("login"):
            found.add(str(me["login"]).lower())
    return found


def trigger(prof: dict) -> int:
    raw = os.environ.get("WORKSTATION_BRANCH_SWEEP_TRIGGER", "").strip() or prof.get("sweep_trigger", 2)
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 2


def is_kept(name: str, keep: list[str]) -> bool:
    return any(name == k or fnmatch.fnmatchcase(name, k) for k in keep)


def base_ref(repo: Path, prof: dict) -> str | None:
    names = [prof.get("base_branch") or ""]
    head = gout(repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if head:
        names.append(head.split("refs/remotes/origin/", 1)[-1])
    names += ["main", "master"]
    for n in names:
        if n and gout(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + n):
            return "refs/remotes/origin/" + n
    for n in names:
        if n and gout(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + n):
            return "refs/heads/" + n
    return None


def inside(repo: Path, sha: str, ref: str | None) -> bool:
    if not ref or not sha:
        return False
    rc, _ = git(repo, "merge-base", "--is-ancestor", sha, ref)
    return rc == 0


def refs(repo: Path, prefix: str) -> dict[str, str]:
    out = gout(repo, "for-each-ref", "--format=%(refname)%09%(objectname)", prefix) or ""
    found = {}
    for line in out.splitlines():
        name, _, sha = line.partition("\t")
        short = name[len(prefix):].lstrip("/")
        if short and short != "HEAD" and sha:
            found[short] = sha
    return found


def same_repo(pr: dict, full: str) -> bool:
    """The pull request's head branch lives in the base repo, not in a fork. Told by repo id, so a renamed repo (GitHub
    answers under the new name, the clone's remote may still carry the old one) still counts as itself."""
    head = (pr.get("head") or {}).get("repo") or {}
    base = (pr.get("base") or {}).get("repo") or {}
    if not head:
        return False
    if head.get("id") is not None and base.get("id") is not None:
        return head["id"] == base["id"]
    name = str(base.get("full_name") or full or "").lower()
    return bool(name) and str(head.get("full_name") or "").lower() == name


def pull_requests(owner: str, name: str) -> dict[str, list[dict]] | None:
    """head branch -> [{state, merged, sha, number, author}] for pull requests from this repo (not forks)."""
    out: dict[str, list[dict]] = {}
    full = "%s/%s" % (owner, name)
    for state in ("open", "closed"):
        for page in range(1, MAX_PR_PAGES + 1):
            data = gh_api("repos/%s/pulls?state=%s&per_page=100&page=%d" % (full, state, page))
            if not isinstance(data, list):
                return None  # a partial list could hide an open pull request
            for pr in data:
                head = pr.get("head") or {}
                if not same_repo(pr, full):
                    continue
                out.setdefault(head.get("ref") or "", []).append({
                    "state": pr.get("state"), "merged": bool(pr.get("merged_at")), "sha": head.get("sha"),
                    "number": pr.get("number"),
                    "author": str((pr.get("user") or {}).get("login") or "").lower()})
            if len(data) < 100:
                break
    return out


def pr_verdict(prs: dict[str, list[dict]] | None, branch: str, sha: str, short_lived: bool = False,
               in_base: bool = False) -> str:
    """done | later (commits after its merge) | reused (two or more merged pull requests) | open | none.

    short_lived: the trunk saves that mode, where a reused name is still a branch to delete after its merge; it then
    needs its tip inside the base too (in_base)."""
    rows = (prs or {}).get(branch) or []
    if any(r["state"] == "open" for r in rows):
        return "open"
    merged = [r for r in rows if r["merged"]]
    at_head = any(r["sha"] == sha for r in merged)
    if len(merged) >= 2 and (not short_lived or (at_head and not in_base)):
        return "reused"  # outside short-lived mode a branch that keeps landing work is a long-lived one
    if at_head:
        return "done"
    return "later" if merged else "none"


def others_pr(prs: dict[str, list[dict]] | None, branch: str, mine: set[str]) -> bool:
    """True when a pull request from this branch was opened by an account that is not one of the owners."""
    return any(r.get("author", "") not in mine for r in (prs or {}).get(branch) or [])


def idle_s(repo: Path, branch: str) -> float:
    """Seconds since the last reflog entry of a local branch (or its commit when it has no reflog)."""
    t = gout(repo, "log", "-g", "-1", "--format=%ct", "refs/heads/" + branch)
    if not t:
        t = gout(repo, "log", "-1", "--format=%ct", "refs/heads/" + branch)
    try:
        return _now() - float(t)
    except (TypeError, ValueError):
        return 0.0


def worktrees(repo: Path) -> list[dict]:
    out, cur = [], {}
    for line in (gout(repo, "worktree", "list", "--porcelain") or "").splitlines() + [""]:
        if not line:
            if cur:
                out.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "HEAD":
            cur["sha"] = val
        elif key == "branch":
            cur["branch"] = val[len("refs/heads/"):] if val.startswith("refs/heads/") else val
        elif key in ("locked", "prunable", "detached", "bare"):
            cur[key] = True
    return out


def newest_change(path: Path, limit: int = 4000) -> float:
    """Newest mtime of the worktree's own git files and of its tracked-file folders (bounded walk)."""
    best = 0.0
    try:
        gd = path / ".git"
        cands = [path]
        if gd.is_file():
            txt = gd.read_text(encoding="utf-8", errors="replace").strip()
            if txt.startswith("gitdir:"):
                real = Path(txt[7:].strip())
                real = real if real.is_absolute() else (path / real)
                # Not the index: a plain `git status` (this sweep's own, or an editor's) rewrites it.
                cands += [real / "HEAD", real / "logs" / "HEAD"]
        for c in cands:
            if c.exists():
                best = max(best, c.stat().st_mtime)
        n = 0
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "__pycache__")]
            for f in files:
                n += 1
                if n > limit:
                    return best
                try:
                    best = max(best, os.stat(os.path.join(root, f)).st_mtime)
                except OSError:
                    pass
    except OSError:
        pass
    return best


def rebuildable(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, k) for k in REBUILDABLE)


def only_copy(path: Path, twin: Path) -> bool:
    """True when removing this ignored file would lose something: not empty, and no identical copy at twin."""
    try:
        if path.is_symlink():
            return not (twin.is_symlink() and os.readlink(path) == os.readlink(twin))
        if path.stat().st_size == 0:
            return False
        return not (twin.is_file() and filecmp.cmp(path, twin, shallow=False))
    except OSError:
        return True  # can't tell: keep it


def ignored_only_here(path: Path, main: Path) -> list[str] | None:
    """Files and folders git ignores in this worktree that exist nowhere else and that no tool makes again; None when git
    can't say."""
    # matching: an ignored folder is named once and not walked by git, so node_modules costs nothing.
    out = gout(path, "status", "--porcelain", "-z", "--untracked-files=normal", "--ignored=matching")
    if out is None:
        return None
    held = []

    def made_by_a_tool(rel: str) -> bool:
        """The entry itself has a rebuildable name, or it lies in such a folder and git tracks nothing in there (a .venv
        that ignores its own content). A tracked source folder that happens to be called build does not count."""
        parts = rel.split("/")
        return rebuildable(parts[-1]) or any(
            rebuildable(part) and gout(path, "ls-files", "--", ":(literal)" + "/".join(parts[:i + 1])) == ""
            for i, part in enumerate(parts[:-1]))

    for row in out.split("\0"):
        if not row.startswith("!! "):
            continue
        rel = row[3:].rstrip("/")
        if made_by_a_tool(rel):
            continue
        here = path / rel
        if here.is_symlink() or not here.is_dir():
            if only_copy(here, main / rel):
                held.append(rel)
            continue
        seen, lost = 0, False
        errors: list = []
        for root, dirs, files in os.walk(here, onerror=errors.append):
            links = [d for d in dirs if os.path.islink(os.path.join(root, d))]
            dirs[:] = [d for d in dirs if d not in links and not rebuildable(d)]
            for f in files + links:
                seen += 1
                if seen > IGNORED_WALK or (not rebuildable(f) and only_copy(
                        Path(root) / f, main / Path(root).relative_to(path) / f)):
                    lost = True
                    break
            if lost:
                break
        if lost or errors:
            held.append(rel + "/")
    return held


def same_path(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except OSError:
        return False


def plan(repo: Path, session_cwd: Path | None = None, prs="auto") -> dict:
    """What a pass would do: {delete_remote, delete_local, remove_worktrees, prune, ask, notes}."""
    prof = profile(repo)
    keep = keep_patterns(repo, prof)
    base = base_ref(repo, prof)
    trunk = trunk_profile(repo, base)
    keep += [k for k in keep_patterns(repo, trunk) if k not in keep]
    short = trunk.get("branch_mode") == "short-lived"
    slug = parse_slug(gout(repo, "remote", "get-url", "origin"))
    notes: list[str] = []
    if prs == "auto":
        prs = pull_requests(*slug) if slug else None
        if prs is None:
            notes.append("GitHub pull requests not read (no gh, not signed in, or no GitHub origin): "
                         "squash-merged branches were not checked")
    mine = owners(repo, prof) if prs else set()
    idle_days = _env_float("WORKSTATION_BRANCH_SWEEP_IDLE_DAYS", 7)
    idle_hours = _env_float("WORKSTATION_BRANCH_SWEEP_IDLE_HOURS", 24)
    remote = refs(repo, "refs/remotes/origin")
    local = refs(repo, "refs/heads")
    wts = worktrees(repo)
    res = {"delete_remote": [], "delete_local": [], "remove_worktrees": [], "prune": False, "ask": [],
           "notes": notes}

    def verdict(branch: str, sha: str) -> str:
        return pr_verdict(prs, branch, sha, short, short and inside(repo, sha, base))

    done_local: set[str] = set()
    for b, sha in sorted(remote.items()):
        if is_kept(b, keep) or others_pr(prs, b, mine):
            continue
        v = verdict(b, sha)
        if v == "done":
            res["delete_remote"].append({"branch": b, "sha": sha})
        elif v == "later":
            res["ask"].append("branch %s: its pull request merged, but commits were pushed to it after" % b)
        elif v == "reused":
            why = ("several pull requests merged from it, but its last commit is not inside the base (a squash "
                   "merge?)" if short else "several pull requests merged from it, so it looks long-lived")
            res["ask"].append("branch %s: %s; add it to keep_branches in repo-profile.json, or delete it on the "
                              "owner's yes" % (b, why))
    for b, sha in sorted(local.items()):
        if is_kept(b, keep) or others_pr(prs, b, mine):
            continue
        v = verdict(b, sha)
        if v in ("open", "reused"):
            continue
        # "later" here is only the local copy: an older tip already in the base has nothing to lose.
        if v == "done" or (inside(repo, sha, base) and idle_s(repo, b) >= idle_days * 86400):
            done_local.add(b)
    for w in wts[1:]:
        path = Path(w.get("path", ""))
        if w.get("prunable") or not path.is_dir():
            res["prune"] = True
            continue
        if w.get("locked") or w.get("bare"):
            continue
        if session_cwd and (same_path(path, session_cwd) or str(session_cwd.resolve()).startswith(
                str(path.resolve()) + os.sep)):
            continue
        b = w.get("branch")
        if b:
            if is_kept(b, keep) or others_pr(prs, b, mine):
                continue
            v = verdict(b, w.get("sha", ""))
            branch_done = b in done_local or v == "done" or (
                v not in ("open", "reused") and inside(repo, w.get("sha", ""), base))
        else:
            sha = w.get("sha", "")
            branch_done = inside(repo, sha, base) or any(
                r["merged"] and r["sha"] == sha for rows in (prs or {}).values() for r in rows)
        if not branch_done:
            continue
        if _now() - newest_change(path) < idle_hours * 3600:
            continue
        # normal is git's default, but a repo or PC can turn untracked files off (status.showUntrackedFiles)
        dirty = gout(path, "status", "--porcelain", "--untracked-files=normal")
        task = path / "TASK.md"
        has_task = task.is_file() and task.stat().st_size > 0
        if dirty is None:
            continue
        if dirty or has_task:
            why = "uncommitted work" if dirty else "a TASK.md"
            res["ask"].append("worktree %s (branch %s, merged) still holds %s" % (path, b or "detached", why))
            continue
        local_files = ignored_only_here(path, Path(wts[0].get("path", "")))
        if local_files is None:
            continue
        if local_files:
            more = " (+%d more)" % (len(local_files) - 5) if len(local_files) > 5 else ""
            res["ask"].append("worktree %s (branch %s, merged) still holds local files that git ignores and that are "
                              "nowhere else: %s%s" % (path, b or "detached", ", ".join(local_files[:5]), more))
            continue
        res["remove_worktrees"].append({"path": str(path), "branch": b or ""})
        w["removing"] = True
        if b and b in local:
            done_local.add(b)
    # Branches still checked out somewhere stay. (Compare worktrees, not path strings: git prints C:/ paths
    # with forward slashes on Windows.)
    stay = {w.get("branch") for w in wts[:1]} | {
        w.get("branch") for w in wts[1:] if w.get("branch") and not w.get("removing")}
    for b in sorted(done_local):
        if b not in stay:
            sha = local[b]
            res["delete_local"].append({"branch": b, "sha": sha, "inside": inside(repo, sha, base)})
    waiting = {x["branch"] for x in res["delete_remote"]} | {x["branch"] for x in res["delete_local"]}
    limit = trigger(prof)
    if waiting and len(waiting) <= limit:
        res["delete_remote"], res["delete_local"] = [], []
        notes.append("%d merged branch(es) left for now: cleanup starts when more than %d are waiting"
                     % (len(waiting), limit))
    return res


# ---------- doing it ----------

def apply(repo: Path, p: dict) -> list[str]:
    slug = parse_slug(gout(repo, "remote", "get-url", "origin"))
    done: list[str] = []
    for w in p["remove_worktrees"]:
        rc, out = git(repo, "worktree", "remove", w["path"])
        done.append(("removed worktree %s" % w["path"]) if rc == 0 else
                    "FAILED to remove worktree %s: %s" % (w["path"], out[:200]))
    if p["prune"]:
        git(repo, "worktree", "prune")
        done.append("pruned worktree records whose folder is gone")
    for b in p["delete_local"]:
        # -D: plan() proved it is done (its tip is inside the remote base or is a merged pull request's head).
        # Plain -d compares with the local HEAD or upstream instead, and refused branches already on origin's base.
        rc, out = git(repo, "branch", "-D", b["branch"])
        done.append(("deleted local branch %s (was %s)" % (b["branch"], b["sha"][:7])) if rc == 0 else
                    "FAILED to delete local branch %s: %s" % (b["branch"], out[:200]))
    for b in p["delete_remote"]:
        if not slug:
            break
        rc, now = git(repo, "ls-remote", "origin", "refs/heads/" + b["branch"])
        if rc == 0 and now.split("\t")[0] != b["sha"]:
            done.append("left GitHub branch %s: %s" % (b["branch"], "new commits were just pushed to it" if now else
                                                       "it is already gone"))
            continue
        ok = gh_api("repos/%s/%s/git/refs/heads/%s" % (slug[0], slug[1], b["branch"]), method="DELETE")
        if not ok:  # another route: git's own credentials (a cloud network may refuse both)
            ok = git(repo, "push", "--quiet", "origin", "--delete", b["branch"], timeout=60)[0] == 0
        done.append(("deleted GitHub branch %s (was %s)" % (b["branch"], b["sha"][:7])) if ok else
                    "FAILED to delete GitHub branch %s (GitHub refused it here)" % b["branch"])
    if p["delete_remote"]:
        git(repo, "fetch", "--prune", "--quiet", "origin")
    return done


def _log(folder: Path, lines: list[str]) -> None:
    p = folder / LOG_NAME
    try:
        old = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
        stamp = _iso(_now())
        p.write_text("\n".join((old + ["%s %s" % (stamp, ln) for ln in lines])[-LOG_KEEP:]) + "\n",
                     encoding="utf-8")
    except OSError:
        pass


def _lock(folder: Path) -> bool:
    p = folder / LOCK_NAME
    try:
        if p.exists() and _now() - p.stat().st_mtime < LOCK_STALE_S:
            return False
        if p.exists():
            p.unlink()
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except OSError:
        return False


def background_pass(repo: Path, session_cwd: Path | None = None, dry_run: bool = False, prs="auto") -> dict:
    if not dry_run:
        git(repo, "fetch", "--prune", "--quiet", "origin", timeout=120)
    p = plan(repo, session_cwd, prs)
    if dry_run:
        for w in p["remove_worktrees"]:
            print("would remove worktree %s (branch %s)" % (w["path"], w["branch"] or "detached"))
        if p["prune"]:
            print("would prune worktree records whose folder is gone")
        for b in p["delete_local"]:
            print("would delete local branch %s (%s)" % (b["branch"], b["sha"][:7]))
        for b in p["delete_remote"]:
            print("would delete GitHub branch %s (%s)" % (b["branch"], b["sha"][:7]))
        for a in p["ask"]:
            print("needs the owner's yes: " + a)
        for n in p["notes"]:
            print("note: " + n)
        if not (p["remove_worktrees"] or p["prune"] or p["delete_local"] or p["delete_remote"] or p["ask"]):
            print("nothing to clean")
        return p
    folder = state_folder(repo)
    done = apply(repo, p)
    state = {"last_run": _iso(_now()), "repo": str(repo), "done": done, "ask": p["ask"], "notes": p["notes"],
             "reported": not (done or p["ask"])}
    if folder:
        _log(folder, done + ["ask: " + a for a in p["ask"]] + ["note: " + n for n in p["notes"]] or ["nothing to clean"])
        try:
            (folder / STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass
    return state


# ---------- the hook ----------

def pending_note(repo: Path) -> str:
    folder = state_folder(repo)
    if not folder:
        return ""
    p = folder / STATE_NAME
    s = _json(p)
    if s.get("reported") or not (s.get("done") or s.get("ask")):
        return ""
    lines = ["Branch sweep in %s (%s):" % (Path(s.get("repo") or repo).name, s.get("last_run", "?"))]
    lines += ["- " + d for d in s.get("done") or []]
    refused = [d.split("FAILED to delete GitHub branch ", 1)[1].split(" ", 1)[0]
               for d in s.get("done") or [] if d.startswith("FAILED to delete GitHub branch ")]
    if refused:
        lines.append("GitHub refused those deletes from this machine. Delete them from the owner's PC through Remote "
                     "Desktop Commander (D-2026-12-18-cloud-full-capability): `git -C <the PC's clone> push origin "
                     "--delete <branch>` for %s, or `python <workstation>/hooks/branch-sweep.py run <the PC's clone>`."
                     % ", ".join(refused))
    if s.get("ask"):
        lines.append("Needs the owner's yes before anything is deleted (raise it with them as an ID'd question; "
                     "never delete these without a yes):")
        lines += ["- " + a for a in s["ask"]]
    s["reported"] = True
    try:
        p.write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return "\n".join(lines)


def due(repo: Path) -> bool:
    folder = state_folder(repo)
    if not folder:
        return False
    try:
        lock = folder / LOCK_NAME
        if lock.exists() and _now() - lock.stat().st_mtime < LOCK_STALE_S:
            return False
        st = folder / STATE_NAME
        hours = _env_float("WORKSTATION_BRANCH_SWEEP_HOURS", 12)
        if st.is_file() and _now() - st.stat().st_mtime < hours * 3600:
            return False
    except OSError:
        return False
    return True


def spawn_background(repo: Path, session_cwd: Path) -> None:
    cmd = [sys.executable, str(Path(__file__).resolve()), "run", str(repo), "--session-cwd", str(session_cwd)]
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                "close_fds": True, "cwd": str(repo)}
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
    payload = {}
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}
    cwd = Path(payload.get("cwd") or os.getcwd()) if isinstance(payload, dict) else Path(os.getcwd())
    notes = []
    for repo in find_repos(cwd):
        if disabled(repo):
            continue
        note = pending_note(repo)
        if note:
            notes.append(note)
        if due(repo):
            try:
                spawn_background(repo, cwd)
            except Exception:
                pass
    if notes:
        text = "\n".join(notes)
        sys.stdout.write(json.dumps({"systemMessage": text, "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "branch-sweep (already shown to the user):\n" + text}}) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if disabled():
        return 0
    try:
        if argv[:1] == ["run"]:
            repo = Path(argv[1]) if len(argv) > 1 and not argv[1].startswith("--") else Path.cwd()
            found = find_repos(repo)
            if len(found) != 1:
                print("not a git repo: %s" % repo) if "--dry-run" in argv else None
                return 0
            repo = found[0]
            sc = None
            if "--session-cwd" in argv:
                i = argv.index("--session-cwd")
                sc = Path(argv[i + 1]) if i + 1 < len(argv) else None
            if disabled(repo):
                return 0
            if "--dry-run" in argv:
                background_pass(repo, sc, dry_run=True)
                return 0
            folder = state_folder(repo)
            if not folder or not _lock(folder):
                return 0
            try:
                background_pass(repo, sc)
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
