#!/usr/bin/env python3
"""Resolve the repo's live-state folder, the per-branch STATE file and the notes store. Stdlib only.

Live state lives in the repo (decision 2026-11-22): the state folder holds STATE.md (trunk),
STATE-<branch slug>.md (a branch, committed on that branch), BACKLOG.md and archives/. A repo is
migrated when its state folder has STATE.md. The memory store keeps notes only (preferences, machine
facts, gotchas); its project folder (<store>/<project>/INDEX.md) is the notes folder.

Store root (notes), first match wins:
  1. env WORKSTATION_MEMORY_STORE
  2. storePath in ~/.claude/hooks/memory-link-guard.config.json
  3. the target of the autoMemoryDirectory junction/link named in ~/.claude/settings.json
  4. ~/Projects/_claude/Claude Projects/Working Memory/memory
Project = the main repo's folder name, slugged (a worktree uses its main repo).
State folder = this worktree's root (git rev-parse --show-toplevel), or a subfolder of it named by
  env WORKSTATION_STATE_DIR, else git config workstation.stateDir (a relative path inside the repo,
  e.g. docs/my_module, for a shared repo whose root belongs to someone else; D-2026-12-02-state-subfolder).
  An absolute path or one with '..' is ignored with a note.
Branch file = STATE.md on a trunk branch (or detached), else STATE-<branch slug>.md.
Trunk = main, master or trunk, plus the repo's own trunk when it is another name (for example a shared
  repo whose working trunk is `dev`): env WORKSTATION_TRUNK, else git config workstation.trunk, else
  `base_branch` in repo-profile.json at the worktree root (D-2026-12-12-state-fresh-gate).

Branch mode (D-2026-12-22-live-branch-mode) = the newest saved `branch_mode` in repo-profile.json: this checkout's
  copy, unless the remote trunk saved a different one that this branch has not changed since it split off
  (a branch that started before the owner's change carries the old answer). --fetch refreshes the trunk first.
  --modes also covers a folder that holds several clones (a cloud or project session's start folder).

Usage: state_paths.py [--repo DIR] [--branch B] [--json] [--fetch]
       state_paths.py --modes [--repo DIR] [--fetch] [--json]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ENV_STORE = "WORKSTATION_MEMORY_STORE"
ENV_STATE_DIR = "WORKSTATION_STATE_DIR"
GIT_STATE_DIR = "workstation.stateDir"
ENV_TRUNK = "WORKSTATION_TRUNK"
GIT_TRUNK = "workstation.trunk"
REPO_PROFILE = "repo-profile.json"
TRUNK_BRANCHES = ("main", "master", "trunk")
DEFAULT_STORE_PARTS = ("Projects", "_claude", "Claude Projects", "Working Memory", "memory")
ROOT_STATE = "STATE.md"
BACKLOG = "BACKLOG.md"
ARCHIVES = "archives"


def configure_output():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _expand(raw, home):
    text = os.path.expandvars(str(raw).strip())
    if text.startswith("~"):
        text = str(home) + text[1:]
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return Path(text)


def _is_link_candidate(link):
    if link.is_symlink():
        return True
    isjunction = getattr(os.path, "isjunction", None)
    if isjunction is not None:
        return isjunction(link)
    return link.is_dir()


def _link_target(link):
    try:
        if not _is_link_candidate(link):
            return None
        target = os.readlink(link)
        if target.startswith("\\\\?\\"):
            target = target[4:]
        target_path = Path(target)
        if not target_path.is_absolute():
            target_path = link.parent / target_path
        return target_path
    except (OSError, ValueError):
        return None


def find_store(env=None, home=None):
    env = os.environ if env is None else env
    home = Path(home) if home else Path.home()
    override = env.get(ENV_STORE, "").strip()
    if override:
        return _expand(override, home)
    config = _read_json(home / ".claude" / "hooks" / "memory-link-guard.config.json")
    if str(config.get("storePath") or "").strip():
        return _expand(config["storePath"], home)
    settings = _read_json(home / ".claude" / "settings.json")
    if str(settings.get("autoMemoryDirectory") or "").strip():
        link = _expand(settings["autoMemoryDirectory"], home)
        target = _link_target(link)
        if target is not None:
            return target
        # autoMemoryDirectory set straight to a custom store (a plain folder) while the default store does
        # not exist: that folder is the store (same rule as memory-link-guard.ps1).
        default = home.joinpath(*DEFAULT_STORE_PARTS)
        if not default.exists() and link.is_dir():
            return link
    return home.joinpath(*DEFAULT_STORE_PARTS)


def _git(repo, *args):
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _main_root_from_dotgit(repo):
    dotgit = Path(repo) / ".git"
    if dotgit.is_dir():
        return Path(repo)
    if dotgit.is_file():
        first = dotgit.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
        gitdir = first[0].split(":", 1)[1].strip() if first and ":" in first[0] else ""
        parts = Path(gitdir.replace("\\", "/")).parts
        lowered = [p.lower() for p in parts]
        for index in range(len(lowered) - 1):
            if lowered[index] == ".git" and lowered[index + 1] == "worktrees":
                return Path(*parts[:index])
    return None


def main_repo_root(repo):
    repo = Path(repo).resolve()
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        common_path = Path(common)
        if common_path.name.lower() == ".git":
            return common_path.parent
        return common_path.with_name(re.sub(r"\.git$", "", common_path.name, flags=re.I))
    return _main_root_from_dotgit(repo)


def project_name(repo):
    root = main_repo_root(repo)
    return slugify(root.name) if root else None


def current_branch(repo):
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return None if not branch or branch == "HEAD" else branch


def repo_trunks(repo, env=None):
    """The repo's own trunk names besides main/master/trunk: env WORKSTATION_TRUNK, else git config
    workstation.trunk, else base_branch in repo-profile.json at the worktree root. Empty when none."""
    env = os.environ if env is None else env
    named = (env.get(ENV_TRUNK) or "").strip()
    if not named and repo is not None:
        named = (_git(repo, "config", "--get", GIT_TRUNK) or "").strip()
        if not named:
            top = _git(repo, "rev-parse", "--show-toplevel")
            if top:
                base = _read_json(Path(top) / REPO_PROFILE).get("base_branch")
                named = base.strip() if isinstance(base, str) else ""
    return {name for name in re.split(r"[\s,]+", named) if name}


def is_trunk(branch, repo=None, env=None):
    """True for a trunk branch (or none, detached). With repo, the repo's own trunk counts too."""
    if not branch or branch in TRUNK_BRANCHES:
        return True
    return repo is not None and branch in repo_trunks(repo, env=env)


def branch_state_name(branch, repo=None, env=None):
    if is_trunk(branch, repo=repo, env=env):
        return ROOT_STATE
    return "STATE-%s.md" % slugify(branch)


def notes_dir(store, project):
    """The project's notes folder in the memory store (INDEX.md and notes; no live state)."""
    return Path(store) / project


def store_reachable(store):
    return Path(store).is_dir()


def state_subdir(repo, env=None):
    """The state folder relative to the worktree root, as a POSIX path ('' = the root itself).

    env WORKSTATION_STATE_DIR wins, then git config workstation.stateDir. A value that is absolute or
    leaves the repo ('..') is ignored with a note, so the root is used.
    """
    env = os.environ if env is None else env
    raw = (env.get(ENV_STATE_DIR) or "").strip() or (_git(repo, "config", "--get", GIT_STATE_DIR) or "").strip()
    if not raw:
        return ""
    text = raw.replace("\\", "/")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if text.startswith("/") or re.match(r"^[A-Za-z]:", text) or ".." in parts:
        print("state_paths: NOTE: ignoring state folder %r (must be a relative path inside the repo)" % raw,
              file=sys.stderr)
        return ""
    return "/".join(parts)


def state_dir(repo, env=None):
    """Where STATE.md, STATE-<slug>.md, BACKLOG.md and archives/ live: the worktree root or its state subfolder."""
    top = _git(repo, "rev-parse", "--show-toplevel")
    if not top:
        return None
    sub = state_subdir(repo, env=env)
    return (Path(top) / sub).resolve() if sub else Path(top).resolve()


def repo_migrated(folder):
    return bool(folder) and (Path(folder) / ROOT_STATE).is_file()


BRANCH_MODES = ("integration", "short-lived", "no-git")


def saved_profile(folder):
    """(profile found, saved branch mode or None) from repo-profile.json in the state folder (D-2026-12-08-branch-modes)."""
    if not folder:
        return False, None
    path = Path(folder) / REPO_PROFILE
    if not path.is_file():
        return False, None
    mode = _read_json(path).get("branch_mode")
    return True, (mode if mode in BRANCH_MODES else None)


def mode_line(mode, note=""):
    """The per-repo mode rule every session start prints (D-2026-12-18-mode-footer, D-2026-12-22-live-branch-mode)."""
    shown = mode or "not set"
    text = ("Branch mode for this repo: %s. It is saved once per repo in repo-profile.json and binds every session, "
            "thread and agent here; never work in another mode, and change it only on the owner's explicit word "
            "(repo_profile.py branch-mode --replace). End every reply to the owner with a last line `Mode: %s`."
            % (shown, shown))
    if note:
        text += " " + note
    if not mode:
        text += (" Until the owner picks (the state-init step 1c question), work as short-lived and remind them "
                 "they can set it any time.")
    return text


# ---------- the live branch mode (D-2026-12-22-live-branch-mode) ----------
# The owner changes a repo's mode in a pull request to its trunk. A branch (or a long-running session's clone)
# that started earlier still carries the old repo-profile.json, so its own copy is not the answer: the newest
# saved mode on the remote trunk wins, unless this branch changed the mode itself since it split off.

MODE_FETCH_EVERY = 600      # seconds between trunk fetches per clone (fetch=True)
MODE_FETCH_TIMEOUT = 6      # seconds one fetch may take
MODE_FETCH_STAMP = "mode-fetch.json"
MAX_FOLDER_REPOS = 6        # a parent folder holding more set-up clones than this is a projects root: no modes


def _mode_of(data):
    value = data.get("branch_mode") if isinstance(data, dict) else None
    return value if value in BRANCH_MODES else None


def _json_at(repo, rev, rel):
    """repo-profile.json at a commit: a dict ({} when unreadable), or None when the file is not there."""
    raw = _git(repo, "show", "%s:%s" % (rev, rel))
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _trunk_refs(repo, local):
    """Remote-tracking trunk refs that may hold a newer saved mode, in order: origin/<integration_branch>,
    origin/<base_branch>, origin's default branch, then origin/main, master, trunk. Only refs that exist."""
    have = set((_git(repo, "for-each-ref", "--format=%(refname:short)", "refs/remotes/origin") or "").split())
    names = []
    for key in ("integration_branch", "base_branch"):
        value = local.get(key) if isinstance(local, dict) else None
        if isinstance(value, str) and value.strip():
            names.append(value.strip())
    head = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD") or ""
    if head.startswith("origin/"):
        names.append(head[len("origin/"):])
    names += list(TRUNK_BRANCHES)
    refs = []
    for name in names:
        ref = "origin/" + name
        if ref in have and ref not in refs:
            refs.append(ref)
    return refs


def _fetch_trunks(repo, refs, every=None):
    """Refresh the trunk refs from origin, at most once per `every` seconds per clone. True when it fetched."""
    every = MODE_FETCH_EVERY if every is None else every
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return False
    folder = Path(common) / "workstation"
    stamp = folder / MODE_FETCH_STAMP
    try:
        if stamp.is_file() and time.time() - stamp.stat().st_mtime < every:
            return False
        folder.mkdir(parents=True, exist_ok=True)
        stamp.write_text(json.dumps({"fetched": int(time.time())}) + "\n", encoding="utf-8")
    except OSError:
        return False
    names = [ref.split("/", 1)[1] for ref in refs] or ["main"]
    specs = ["+refs/heads/%s:refs/remotes/origin/%s" % (name, name) for name in names]
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    try:
        result = subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", "--no-tags", "origin", *specs],
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=MODE_FETCH_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def live_profile(repo, folder=None, fetch=False, env=None):
    """The saved branch mode that binds this clone now.

    Returns {"has_profile", "mode", "source", "profile", "note"}: "profile" is the winning repo-profile.json,
    "source" is "this checkout" or the remote trunk ref it came from, and "note" says why a trunk won.
    This checkout's own file wins unless a remote trunk saved a different mode that this branch has not changed
    since it split off from that trunk. With fetch, the trunks are fetched first (at most every 10 minutes).
    """
    if folder is None:
        folder = state_dir(repo, env=env) or Path(repo).resolve()
    folder = Path(folder)
    local_file = folder / REPO_PROFILE
    local = _read_json(local_file) if local_file.is_file() else None
    local_mode = _mode_of(local or {})
    result = {"has_profile": local is not None, "mode": local_mode, "source": "this checkout",
              "profile": local or {}, "note": ""}
    top = _git(repo, "rev-parse", "--show-toplevel")
    if not top:
        return result
    try:
        rel = folder.resolve().relative_to(Path(top).resolve()).as_posix()
    except ValueError:
        return result
    rel = REPO_PROFILE if rel in ("", ".") else rel + "/" + REPO_PROFILE
    refs = _trunk_refs(repo, local or {})
    if fetch and _fetch_trunks(repo, refs):
        refs = _trunk_refs(repo, local or {})
    best = None
    for ref in refs:
        remote = _json_at(repo, ref, rel)
        if remote is None or _mode_of(remote) == local_mode:
            continue
        base = _git(repo, "merge-base", "HEAD", ref)
        if base and _mode_of(_json_at(repo, base, rel) or {}) != local_mode:
            continue  # this branch (or an unsaved edit here) changed the mode itself: its answer stands
        when = _git(repo, "log", "-1", "--format=%ct", ref, "--", rel) or "0"
        when = int(when) if when.isdigit() else 0
        if best is None or when > best[0]:
            best = (when, ref, remote)
    if best:
        _, ref, remote = best
        mode = _mode_of(remote)
        result.update(has_profile=True, mode=mode, source=ref, profile=remote,
                      note=("This branch's own repo-profile.json says %s, but %s saved %s after this branch "
                            "started; the trunk's answer wins." % (local_mode or "not set", ref, mode or "not set")))
    return result


def folder_modes(path, fetch=False, env=None):
    """[(name, live_profile)] for the set-up repo holding path, else for the set-up clones one level below it.

    A cloud or claude.ai project session often starts in the folder that holds several clones (for example
    /home/user), not inside one; each clone with a repo-profile.json (here or on its trunk) counts. A folder with
    more than MAX_FOLDER_REPOS of them is a projects root, not a session's repos: empty.
    """
    path = Path(path).resolve()
    if _git(path, "rev-parse", "--show-toplevel") or (path / REPO_PROFILE).is_file():
        info = live_profile(path, fetch=fetch, env=env)
        top = _git(path, "rev-parse", "--show-toplevel")
        name = (main_repo_root(path) or Path(top or path)).name
        return [(name, info)] if info["has_profile"] else []
    try:
        children = sorted(c for c in path.iterdir() if c.is_dir() and not c.name.startswith(".")
                          and (c / ".git").exists())
    except OSError:
        return []
    out = []
    for child in children:
        info = live_profile(child, fetch=fetch, env=env)
        if info["has_profile"]:
            out.append((child.name, info))
            if len(out) > MAX_FOLDER_REPOS:
                return []
    return out


def mode_footer(entries):
    """The last line every reply to the owner ends with: `Mode: <mode>` when the repos agree, else
    `Mode: <repo> <mode> · <repo> <mode>`. Empty when there is no set-up repo."""
    pairs = [(name, info.get("mode") or "not set") for name, info in entries]
    if not pairs:
        return ""
    if len({mode for _, mode in pairs}) == 1:
        return "Mode: " + pairs[0][1]
    return "Mode: " + " · ".join("%s %s" % pair for pair in pairs)


def folder_mode_text(entries):
    """The mode rule for a session that starts in a folder holding several set-up clones."""
    footer = mode_footer(entries)
    if not footer:
        return ""
    listed = ", ".join("%s %s" % (name, info.get("mode") or "not set") for name, info in entries)
    notes = " ".join("%s: %s" % (name, info["note"]) for name, info in entries if info.get("note"))
    text = ("Branch modes of the repos in this folder (each read from its trunk on GitHub): %s. Each is saved once "
            "per repo in repo-profile.json and binds every session, thread and agent working there; never work in "
            "another mode, and change one only on the owner's explicit word (repo_profile.py branch-mode --replace). "
            "A branch that started before a mode change still carries the old answer: the trunk's answer wins. End "
            "every reply to the owner with a last line `%s`." % (listed, footer))
    return text + (" " + notes if notes else "")


def resolve(repo=".", branch=None, env=None, home=None, fetch=False):
    store = find_store(env=env, home=home)
    project = project_name(repo)
    branch = branch or current_branch(repo)
    folder = state_dir(repo, env=env) if project else None
    notes = notes_dir(store, project) if project else None
    live = live_profile(repo, folder=folder if folder else Path(repo).resolve(), fetch=fetch, env=env)
    has_profile, mode = live["has_profile"], live["mode"]
    return {
        "store": str(store),
        "store_reachable": store_reachable(store),
        "notes_dir": str(notes) if notes else None,
        "repo_root": str(main_repo_root(repo) or ""),
        "project": project,
        "state_dir": str(folder) if folder else None,
        "state_subdir": state_subdir(repo, env=env) if project else "",
        "state_ready": repo_migrated(folder),
        "branch": branch,
        "slug": slugify(branch) if branch else None,
        "state_file": str(folder / branch_state_name(branch, repo=repo, env=env)) if folder else None,
        "has_profile": has_profile,
        "branch_mode": mode,
        "mode_source": live["source"],
        "mode_line": mode_line(mode, live["note"]),
    }


def main(argv=None):
    configure_output()
    parser = argparse.ArgumentParser(description="Resolve the repo state folder, the STATE file and the notes store.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--branch")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--fetch", action="store_true",
                        help="fetch the remote trunk first (at most every 10 minutes) so the live mode is current")
    parser.add_argument("--modes", action="store_true",
                        help="print the live branch mode of the repo at --repo, or of the set-up clones one level "
                             "below it, and the Mode line every reply ends with")
    args = parser.parse_args(argv)
    if args.modes:
        entries = folder_modes(args.repo, fetch=args.fetch)
        inside = bool(_git(args.repo, "rev-parse", "--show-toplevel")) or (Path(args.repo) / REPO_PROFILE).is_file()
        single = inside and len(entries) == 1
        out = {"repos": [{"name": name, "mode": info["mode"], "source": info["source"], "note": info["note"]}
                         for name, info in entries],
               "footer": mode_footer(entries),
               "text": (mode_line(entries[0][1]["mode"], entries[0][1]["note"]) if single
                        else folder_mode_text(entries))}
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(out["text"] or "no repo set up with workstation-core here")
        return 0 if entries else 1
    info = resolve(args.repo, args.branch, fetch=args.fetch)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        for key, value in info.items():
            print("%s: %s" % (key, value))
    return 0 if info["project"] else 1


if __name__ == "__main__":
    sys.exit(main())
