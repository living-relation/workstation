#!/usr/bin/env python3
"""Template drift: compare a repo's copies of the workstation template files with this clone's versions.

Stdlib only. state-init copies these templates into each repo, because CI and cloud sessions cannot reach the
workstation clone on a PC (D-2026-12-08-template-drift). Copies then fall behind, or get changed on purpose in the
repo. `template-history.json` (next to this file) holds a fingerprint of every version of each template the plugin has
ever shipped, so a copy that differs can be told apart (D-2026-12-22-refresh-keeps-hand-edits):
  SAME     the repo's copy matches (line endings ignored)
  BEHIND   the repo's copy is an older shipped version, unchanged since: safe to refresh
  EDITED   the repo's copy matches no shipped version, so someone changed it in the repo: never overwrite it;
           list it in the refresh PR for the owner to merge by hand
  MISSING  no copy at any usual path (fine when the repo does not use that check)

A shared repo keeps its state in a sub-folder (env WORKSTATION_STATE_DIR, else git config workstation.stateDir, or
--state-dir) and may keep its copies there too, because the root belongs to someone else. There each template is looked
for in <state folder>/ci/, then under the state folder at its usual path, then at its usual path from the root, and the
ones the repo does not keep are counted but not listed as missing (D-2026-12-23-drift-shared-repo).

A repo whose repo-profile.json says "shared_files": "off" keeps no copies on purpose (D-2026-12-24-repo-keeps-no-shared-files):
nothing is compared, listed or copied there.

    python template_drift.py [<repo>] [--strict]   read-only; --strict exits 1 on BEHIND or EDITED
    python template_drift.py [<repo>] --apply      copy the template over every BEHIND copy; EDITED copies are kept
    python template_drift.py --record              (plugin repo) add each template's current fingerprint to the history
    python template_drift.py --seed-from-git       (plugin repo, one time) add every past version found in git history
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
HOOKS = WS / "skills" / "git-checker" / "hooks"
HISTORY = Path(__file__).resolve().parent / "template-history.json"
sys.path.insert(0, str(WS / "scripts" / "state"))
sys.path.insert(0, str(WS / "scripts"))
import repo_profile  # noqa: E402
import state_paths  # noqa: E402

TEMPLATES = [
    (HOOKS / "state-check.sh", [".github/state-check.sh", "scripts/state-check.sh"]),
    (HOOKS / "state-check.yml", [".github/workflows/state-check.yml"]),
    (HOOKS / "state-files-gate.sh", [".github/state-files-gate.sh"]),
    (HOOKS / "state-files-gate.yml", [".github/workflows/state-files-gate.yml"]),
    (HOOKS / "state-fresh.sh", [".github/state-fresh.sh"]),
    (HOOKS / "state-fresh.yml", [".github/workflows/state-fresh.yml"]),
    (HOOKS / "pr-closeout-check.py", [".github/pr-closeout-check.py"]),
    (HOOKS / "pr-closeout.yml", [".github/workflows/pr-closeout.yml"]),
    (HOOKS / "secret-scan.yml", [".github/workflows/secret-scan.yml"]),
    (HOOKS / "registry-check.py", [".github/registry-check.py", "scripts/registry-check.py"]),
    (WS / "scripts" / "check_no_claude_md.py", ["scripts/check_no_claude_md.py"]),
    (WS / ".github" / "workflows" / "no-claude-md.yml", [".github/workflows/no-claude-md.yml"]),
    (WS / "scripts" / "fetch-gitleaks.sh", ["scripts/fetch-gitleaks.sh"]),
    (WS / "scripts" / "run-gitleaks.sh", ["scripts/run-gitleaks.sh"]),
    (WS / ".gitleaks.toml", [".gitleaks.toml"]),
    (WS / ".gitleaks-version", [".gitleaks-version"]),
    (WS / "scripts" / "test_check_no_claude_md.py", ["scripts/test_check_no_claude_md.py"]),
    (WS / ".claude" / "rules" / "00-state-protocol.md", [".claude/rules/00-state-protocol.md"]),
]


def _norm(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _text(path):
    return _norm(path.read_bytes())


def fingerprint(data: bytes) -> str:
    """sha256 of the text with line endings ignored."""
    return hashlib.sha256(_norm(data)).hexdigest()


def load_history(path: Path = HISTORY) -> dict[str, list[str]]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_history(history: dict[str, list[str]], path: Path = HISTORY) -> None:
    text = json.dumps({k: sorted(set(v)) for k, v in sorted(history.items())}, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def state_dir(repo, given: str | None = None) -> str:
    """The repo's state sub-folder ('' = the root): the one given, else as the state tools find it."""
    env = {state_paths.ENV_STATE_DIR: given} if given else None
    return state_paths.state_subdir(Path(repo), env=env)


def places(candidates: list[str], sub: str) -> list[str]:
    """Where a copy may be, nearest first. Workflows run only from the root's .github/workflows/."""
    if not sub:
        return candidates
    near = [f"{sub}/ci/{Path(c).name}" for c in candidates[:1]] + [f"{sub}/{c}" for c in candidates]
    return near + candidates


def keeps_none(repo: Path, sub: str = "") -> bool:
    """The repo's own profile (root, else its state folder) says it keeps no shared files."""
    home = repo if (repo / repo_profile.PROFILE_NAME).is_file() or not sub else repo / sub
    return repo_profile.shared_files_off(home)


def drift(repo, history: dict[str, list[str]] | None = None, sub: str | None = None):
    """[(status, template relative to the workstation clone, repo path or '')]"""
    repo = Path(repo)
    sub = state_dir(repo) if sub is None else sub
    if keeps_none(repo, sub):
        return []
    history = load_history() if history is None else history
    rows = []
    for template, candidates in TEMPLATES:
        name = template.relative_to(WS).as_posix()
        found = next((c for c in places(candidates, sub) if (repo / c).is_file()), "")
        if not found:
            rows.append(("MISSING", name, ""))
        elif repo.resolve() == WS.resolve() and (repo / found).resolve() == template.resolve():
            rows.append(("SAME", name, found))
        else:
            have = _text(repo / found)
            if have == _text(template):
                rows.append(("SAME", name, found))
            elif fingerprint(have) in history.get(name, []):
                rows.append(("BEHIND", name, found))
            else:
                rows.append(("EDITED", name, found))
    return rows


def apply(repo, history: dict[str, list[str]] | None = None, sub: str | None = None) -> list[tuple[str, str, str]]:
    """Copy the template over each BEHIND copy (bytes as shipped). EDITED and other rows are left alone."""
    repo = Path(repo)
    rows = drift(repo, history, sub)
    for status, name, found in rows:
        if status == "BEHIND":
            (repo / found).write_bytes((WS / name).read_bytes())
    return rows


def record(history: dict[str, list[str]] | None = None) -> dict[str, list[str]]:
    """Add each template's current fingerprint. Never removes one: old copies in repos must still read as BEHIND."""
    history = load_history() if history is None else history
    for template, _ in TEMPLATES:
        name = template.relative_to(WS).as_posix()
        history.setdefault(name, [])
        fp = fingerprint(template.read_bytes())
        if fp not in history[name]:
            history[name].append(fp)
    return history


def seed_from_git(history: dict[str, list[str]] | None = None) -> dict[str, list[str]]:
    """Add every version of each template that git history holds, renames followed."""
    history = record(history)
    for template, _ in TEMPLATES:
        name = template.relative_to(WS).as_posix()
        log = subprocess.run(["git", "-C", str(WS), "log", "--follow", "--format=%H", "--name-only", "--", name],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout.split()
        pairs = zip(log[0::2], log[1::2])
        for sha, path in pairs:
            blob = subprocess.run(["git", "-C", str(WS), "show", "%s:%s" % (sha, path)], capture_output=True)
            if blob.returncode == 0:
                fp = fingerprint(blob.stdout)
                if fp not in history[name]:
                    history[name].append(fp)
    return history


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--state-dir", help="state folder of a shared repo (default: env WORKSTATION_STATE_DIR, else git "
                    "config workstation.stateDir)")
    ap.add_argument("--apply", action="store_true", help="copy the template over BEHIND copies; keep EDITED ones")
    ap.add_argument("--record", action="store_true", help="plugin repo: add the current template fingerprints")
    ap.add_argument("--seed-from-git", action="store_true", help="plugin repo: add every past version from git")
    a = ap.parse_args(argv)
    if a.record or a.seed_from_git:
        save_history(seed_from_git() if a.seed_from_git else record())
        print("template history: %d templates, %d versions" % (
            len(load_history()), sum(len(v) for v in load_history().values())))
        return 0
    sub = state_dir(a.repo, a.state_dir)
    if a.state_dir and not sub:
        ap.error("--state-dir must be a folder inside the repo, as a relative path")
    if keeps_none(Path(a.repo), sub):
        print("template drift: this repo keeps no shared files (its own setting); nothing to compare or copy")
        return 0
    rows = apply(a.repo, sub=sub) if a.apply else drift(a.repo, sub=sub)
    for status, name, found in rows:
        if sub and status == "MISSING":
            continue
        label = "COPIED" if a.apply and status == "BEHIND" else status
        print(f"{label:8} {name}" + (f" -> {found}" if found else ""))
    count = {s: sum(1 for r in rows if r[0] == s) for s in ("SAME", "BEHIND", "EDITED", "MISSING")}
    print("template drift: %d behind%s, %d edited in the repo (kept), %d same, %d %s" % (
        count["BEHIND"], " (copied)" if a.apply else "", count["EDITED"], count["SAME"], count["MISSING"],
        f"not kept in this shared repo (state in {sub})" if sub else "missing"))
    return 1 if a.strict and (count["BEHIND"] or count["EDITED"]) else 0


if __name__ == "__main__":
    sys.exit(main())
