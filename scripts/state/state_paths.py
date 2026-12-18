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

Usage: state_paths.py [--repo DIR] [--branch B] [--json]
"""
import argparse
import json
import os
import re
import subprocess
import sys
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


def mode_line(mode):
    """The per-repo mode rule every session start prints (D-2026-12-18-mode-footer)."""
    shown = mode or "not set"
    text = ("Branch mode for this repo: %s. It is saved once per repo in repo-profile.json and binds every session, "
            "thread and agent here; never work in another mode, and change it only on the owner's explicit word "
            "(repo_profile.py branch-mode --replace). End every reply to the owner with a last line `Mode: %s`."
            % (shown, shown))
    if not mode:
        text += (" Until the owner picks (the state-init step 1c question), work as short-lived and remind them "
                 "they can set it any time.")
    return text


def resolve(repo=".", branch=None, env=None, home=None):
    store = find_store(env=env, home=home)
    project = project_name(repo)
    branch = branch or current_branch(repo)
    folder = state_dir(repo, env=env) if project else None
    notes = notes_dir(store, project) if project else None
    has_profile, mode = saved_profile(folder if folder else Path(repo).resolve())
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
        "mode_line": mode_line(mode),
    }


def main(argv=None):
    configure_output()
    parser = argparse.ArgumentParser(description="Resolve the repo state folder, the STATE file and the notes store.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--branch")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    info = resolve(args.repo, args.branch)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        for key, value in info.items():
            print("%s: %s" % (key, value))
    return 0 if info["project"] else 1


if __name__ == "__main__":
    sys.exit(main())
