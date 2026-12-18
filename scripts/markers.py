#!/usr/bin/env python3
"""Two short markers that say "is this copy behind the plugin?" (D-2026-12-14-two-markers).

TEMPLATE-ID  fingerprint of the files state-init copies into working repos (the list in
             skills/git-checker/template_drift.py). A repo records the value it was refreshed from as
             `template_id` in its repo-profile.json.
SETUP-ID     fingerprint of the files that define the PC setup (install.ps1 and what it reads). install.ps1
             writes the value it ran from to %LOCALAPPDATA%\\Workstation\\setup-id.json.

Both ids live in committed files at the plugin root (`TEMPLATE-ID`, `SETUP-ID`). A repo test fails when a file
is stale, so a change to a template or setup file cannot merge without its new id. Line endings are ignored.

    python scripts/markers.py show                  print both computed ids
    python scripts/markers.py write                 rewrite the two committed files
    python scripts/markers.py check                 exit 1 when a committed file is stale
    python scripts/markers.py stamp-repo --repo D   record TEMPLATE-ID as `template_id` in D's repo-profile.json
    python scripts/markers.py repo-status --repo D  print SAME / BEHIND / UNSTAMPED / NO-PROFILE for repo D
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WS / "skills" / "git-checker"))
import template_drift as td  # noqa: E402

# PC setup definition: everything install.ps1 runs or reads. Relative to the plugin root.
SETUP_FILES = [
    "install.ps1",
    "uninstall.ps1",
    "preflight.ps1",
    "toolkit.psd1",
    "workstation/make-shortcuts.ps1",
    "workstation/pc-setup.ps1",
    "install-plugins.ps1",
    "scripts/retire-cli-copy.ps1",
    "scripts/retire-cli-copy.py",
]
TEMPLATE_FILE = "TEMPLATE-ID"
SETUP_FILE = "SETUP-ID"


def _fingerprint(root: Path, rels: list[str]) -> str:
    h = hashlib.sha256()
    for rel in sorted(rels):
        p = root / rel
        h.update(rel.encode("utf-8") + b"\0")
        h.update(p.read_bytes().replace(b"\r\n", b"\n") if p.is_file() else b"<missing>")
        h.update(b"\0")
    return h.hexdigest()[:12]


def template_id(root: Path = WS) -> str:
    rels = [t.relative_to(td.WS).as_posix() for t, _ in td.TEMPLATES]
    return _fingerprint(root, rels)


def setup_id(root: Path = WS) -> str:
    return _fingerprint(root, SETUP_FILES)


def committed(root: Path, name: str) -> str:
    p = root / name
    return p.read_text(encoding="utf-8").strip() if p.is_file() else ""


def profile_file(repo: Path) -> Path:
    """repo-profile.json at the repo root, or in the state folder named by git config workstation.stateDir."""
    import subprocess

    root = repo / "repo-profile.json"
    if root.is_file():
        return root
    try:
        out = subprocess.run(["git", "-C", str(repo), "config", "--get", "workstation.stateDir"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=10).stdout.strip()
    except Exception:
        out = ""
    if out and not Path(out).is_absolute() and ".." not in Path(out).parts:
        sub = repo / out / "repo-profile.json"
        if sub.is_file():
            return sub
    return root


def repo_status(repo: Path, plugin_root: Path = WS) -> tuple[str, str, str]:
    """(status, plugin template id, repo template id). Status: SAME, BEHIND, UNSTAMPED, NO-PROFILE."""
    want = committed(plugin_root, TEMPLATE_FILE)
    p = profile_file(repo)
    if not p.is_file():
        return "NO-PROFILE", want, ""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return "NO-PROFILE", want, ""
    have = str(data.get("template_id", "")) if isinstance(data, dict) else ""
    if not have:
        return "UNSTAMPED", want, ""
    return ("SAME" if have == want else "BEHIND"), want, have


def stamp_repo(repo: Path) -> Path:
    p = profile_file(repo)
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    data["template_id"] = template_id()
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["show", "write", "check", "stamp-repo", "repo-status"])
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    t, s = template_id(), setup_id()
    if a.cmd == "show":
        print("TEMPLATE-ID %s\nSETUP-ID %s" % (t, s))
        return 0
    if a.cmd == "write":
        (WS / TEMPLATE_FILE).write_text(t + "\n", encoding="utf-8")
        (WS / SETUP_FILE).write_text(s + "\n", encoding="utf-8")
        print("wrote TEMPLATE-ID %s, SETUP-ID %s" % (t, s))
        return 0
    if a.cmd == "check":
        bad = [n for n, v in ((TEMPLATE_FILE, t), (SETUP_FILE, s)) if committed(WS, n) != v]
        for n in bad:
            print("%s is stale: run python scripts/markers.py write" % n)
        return 1 if bad else 0
    repo = Path(a.repo).resolve()
    if a.cmd == "stamp-repo":
        print("stamped %s template_id %s" % (stamp_repo(repo), t))
        return 0
    status, want, have = repo_status(repo)
    print("%s plugin=%s repo=%s" % (status, want, have or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
