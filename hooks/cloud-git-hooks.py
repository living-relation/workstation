#!/usr/bin/env python3
"""cloud-git-hooks: SessionStart, cloud sessions only. Switches the workstation git hook pack on in each cloud clone
(D-2026-12-22-cloud-git-hooks). Claude Code runs it through hooks/run-py.sh.

    python hooks/cloud-git-hooks.py              < SessionStart payload   (the hook)
    python hooks/cloud-git-hooks.py run <dir>    (one pass on <dir>, cloud check skipped; for tests and by hand)

A fresh cloud clone has no core.hooksPath, so the pack's pre-commit (state lint, source-of-truth check, secret
scan) never ran there. On a PC, setup wires it. This hook runs only when CLAUDE_CODE_REMOTE is "true" (Claude Code
on the web, the cloud) and does, every session (a plugin update can rename the synced plugin folder):

  1. Repos: the session's repo, or, when the session folder is not a repo, every git repo one folder below it
     (a cloud session often starts in the folder that holds the clones).
  2. core.hooksPath (the value git uses, any scope):
       - empty, or an older copy of this plugin's pack (a path ending in hooks/git whose plugin folder is
         workstation-core, or a gone path under a .claude/plugins folder): set the clone's LOCAL core.hooksPath to
         this copy's hooks/git;
       - this copy's hooks/git: nothing;
       - anything else (the repo's own .githooks, another tool's dispatcher): left alone.
     When it sets the path and the repo has a .githooks folder and no workstation.chainHooksPath, it also sets
     workstation.chainHooksPath .githooks, so the repo's own guard still runs through the pack
     (D-2026-12-08-keep-hooks-path).
  3. gitleaks: when none is found (the repo's .tools, this copy's .tools, PATH), it downloads the version pinned in
     this copy's .gitleaks-version to ~/.local/bin/gitleaks (on PATH in cloud sessions), checked against the sha256
     pinned in scripts/fetch-gitleaks.sh. A failed download only prints a note; the pack then skips the scan.

Prints one line for the agent when it changed something or the download failed; silent otherwise. Never fails the
session: any error is exit 0. Off switch for the owner only: WORKSTATION_CLOUD_HOOKS=off, or
`git config workstation.cloudHooks off` in a repo.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
PACK = PLUGIN_ROOT / "hooks" / "git"
PLUGIN_NAME = "workstation-core"
GIT_TIMEOUT = 15
DOWNLOAD_TIMEOUT = 25


def _git(repo: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _norm(p: str | Path) -> str:
    return str(p).replace("\\", "/").rstrip("/")


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return _norm(a) == _norm(b)


def is_old_plugin_pack(value: str) -> bool:
    """A hooks path that points at a copy of this plugin's pack other than the running one."""
    v = _norm(value)
    if not v.endswith("/hooks/git"):
        return False
    root = Path(v).parent.parent
    manifest = root / ".claude-plugin" / "plugin.json"
    try:  # a folder we may not read (another user's home) raises PermissionError on is_file/exists
        if manifest.is_file():
            try:
                return json.loads(manifest.read_text(encoding="utf-8")).get("name") == PLUGIN_NAME
            except (OSError, ValueError):
                return False
        gone = not Path(v).exists()
    except OSError:
        gone = False
    if root.name.split("~")[0] == PLUGIN_NAME:
        return True
    return gone and "/.claude/plugins/" in v + "/"


def find_repos(start: Path) -> list[Path]:
    rc, top = _git(start, "rev-parse", "--show-toplevel")
    if rc == 0 and top:
        return [Path(top)]
    out = []
    try:
        children = sorted(start.iterdir())
    except OSError:
        return out
    for child in children:
        if child.is_dir() and not child.name.startswith(".") and (child / ".git").exists():
            rc, top = _git(child, "rev-parse", "--show-toplevel")
            if rc == 0 and top and _same(Path(top), child):
                out.append(child)
    return out


def wire_repo(repo: Path) -> str | None:
    """Sets the hooks path when it is empty or an older plugin copy. Returns a note, or None when nothing changed."""
    if _git(repo, "config", "--get", "workstation.cloudHooks")[1].lower() == "off":
        return None
    _, current = _git(repo, "config", "--get", "core.hooksPath")
    if current:
        cur = Path(current) if os.path.isabs(current) else repo / current
        if _same(cur, PACK) or not is_old_plugin_pack(str(cur)):
            return None
    rc, _ = _git(repo, "config", "--local", "core.hooksPath", PACK.as_posix())
    if rc != 0:
        return f"{repo.name}: could not set core.hooksPath (git config failed)"
    note = f"{repo.name}: hooks path set to the workstation-core hook pack"
    if current:
        note += " (was an older plugin copy)"
    if (repo / ".githooks").is_dir() and not _git(repo, "config", "--get", "workstation.chainHooksPath")[1]:
        if _git(repo, "config", "--local", "workstation.chainHooksPath", ".githooks")[0] == 0:
            note += "; its .githooks run through the pack"
    return note


def gitleaks_found(repos: list[Path]) -> bool:
    places = [PLUGIN_ROOT / ".tools"] + [r / ".tools" for r in repos]
    for d in places:
        for name in ("gitleaks", "gitleaks.exe"):
            f = d / name
            if f.is_file() and os.access(f, os.X_OK):
                return True
    return shutil.which("gitleaks") is not None


def pinned_gitleaks() -> tuple[str, str] | None:
    """(version, sha256 of the linux x64 tarball), both read from this copy; None when either is missing."""
    try:
        version = (PLUGIN_ROOT / ".gitleaks-version").read_text(encoding="utf-8").strip()
        script = (PLUGIN_ROOT / "scripts" / "fetch-gitleaks.sh").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^SHA=([0-9a-f]{64})\s+#\s*gitleaks_([0-9.]+)_linux_x64", script, re.M)
    if not version or not m or m.group(2) != version:
        return None
    return version, m.group(1)


def fetch_gitleaks(dest_dir: Path) -> str:
    """Downloads the pinned gitleaks into dest_dir. Returns '' on success, else a short reason."""
    pin = pinned_gitleaks()
    if not pin:
        return "no matching version and sha256 pin in this plugin copy"
    version, sha = pin
    url = (f"https://github.com/gitleaks/gitleaks/releases/download/v{version}/"
           f"gitleaks_{version}_linux_x64.tar.gz")
    curl = shutil.which("curl")
    if not curl:
        return "curl is missing"
    try:
        p = subprocess.run([curl, "-fsSL", "--max-time", str(DOWNLOAD_TIMEOUT), url], capture_output=True,
                           timeout=DOWNLOAD_TIMEOUT + 5)
    except (OSError, subprocess.SubprocessError) as e:
        return f"download failed ({type(e).__name__})"
    if p.returncode != 0 or not p.stdout:
        return f"download failed (curl exit {p.returncode})"
    if hashlib.sha256(p.stdout).hexdigest() != sha:
        return "download did not match the pinned sha256"
    try:
        with tarfile.open(fileobj=io.BytesIO(p.stdout), mode="r:gz") as tar:
            member = tar.getmember("gitleaks")
            data = tar.extractfile(member).read()  # type: ignore[union-attr]
        dest_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dest_dir, prefix=".gitleaks-")
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest_dir / "gitleaks")
    except (OSError, KeyError, tarfile.TarError) as e:
        return f"could not unpack ({type(e).__name__})"
    return ""


def run(start: Path) -> list[str]:
    repos = find_repos(start)
    if not repos:
        return []
    notes = [n for n in (wire_repo(r) for r in repos) if n]
    if os.environ.get("WORKSTATION_CLOUD_HOOKS_FETCH", "on").lower() != "off" and not gitleaks_found(repos):
        dest = Path(os.environ.get("WORKSTATION_CLOUD_GITLEAKS_DIR") or Path.home() / ".local" / "bin")
        why = fetch_gitleaks(dest)
        if why:
            notes.append(f"gitleaks not installed ({why}): the pack skips its secret scan, and a repo .githooks "
                         "that needs gitleaks blocks commits; run scripts/fetch-gitleaks.sh in the repo")
        else:
            notes.append(f"gitleaks installed to {dest} for the secret scan")
    return notes


def main(argv: list[str]) -> int:
    try:
        if os.environ.get("WORKSTATION_CLOUD_HOOKS", "").lower() == "off":
            return 0
        if len(argv) >= 3 and argv[1] == "run":
            start = Path(argv[2])
        else:
            if os.environ.get("CLAUDE_CODE_REMOTE", "").lower() != "true":
                return 0
            try:
                payload = json.loads(sys.stdin.read() or "{}")
            except ValueError:
                payload = {}
            start = Path(payload.get("cwd") or os.getcwd())
        notes = run(start)
        if notes:
            print("Cloud git hooks (workstation-core): " + "; ".join(notes) + ".")
    except Exception:  # noqa: BLE001 - a session-start hook must never fail the session
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
