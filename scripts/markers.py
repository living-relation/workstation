#!/usr/bin/env python3
"""Two short markers that say "is this copy behind the plugin?" (D-2026-12-14-two-markers).

TEMPLATE-ID  fingerprint of the files state-init copies into working repos (the list in
             skills/git-checker/template_drift.py). A repo records the value it was refreshed from as
             `template_id` in its repo-profile.json.
SETUP-ID     fingerprint of the files that define the PC setup (install.ps1 and what it reads). install.ps1
             writes the value it ran from to %LOCALAPPDATA%\\Workstation\\setup-id.json.

SETUP-ID-HISTORY every SETUP-ID so far, oldest first, so an older plugin copy never rolls back a PC that a newer one
             set up (D-2026-12-23-auto-pc-setup). `write` adds the new id.

PASTE-ID.json one fingerprint per paste text (the files scripts/paste-instructions.ps1 opens). The PC records what
             the owner confirmed pasting in %LOCALAPPDATA%\\Workstation\\paste-ack.json (paste-instructions.ps1 writes it).

The ids live in committed files at the plugin root (`TEMPLATE-ID`, `SETUP-ID`, `PASTE-ID.json`). A repo test fails when a file
is stale, so a change to a template or setup file cannot merge without its new id. Line endings are ignored.

    python scripts/markers.py show                  print both computed ids
    python scripts/markers.py write                 rewrite the committed id files, and the template_id in this
                                                    repo's own repo-profile.json
    python scripts/markers.py check                 exit 1 when a committed file is stale
    python scripts/markers.py stamp-repo --repo D   record TEMPLATE-ID as `template_id` in D's repo-profile.json
    python scripts/markers.py defer-repo --repo D   save the owner's "not until the next version" answer for this
                                                    TEMPLATE-ID (`template_refresh_deferred`; D-2026-12-27-repo-files-update-themselves)
    python scripts/markers.py repo-status --repo D  print SAME / BEHIND / UNSTAMPED / NO-PROFILE for repo D, or NONE-KEPT when its
                                                    profile says it keeps no shared files
    python scripts/markers.py paste-status          print OK / MISSING / CHANGED per paste text on this PC
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WS / "skills" / "git-checker"))
sys.path.insert(0, str(WS / "scripts" / "state"))
sys.path.insert(0, str(WS / "scripts"))
import repo_profile  # noqa: E402
import state_paths  # noqa: E402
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
SETUP_HISTORY = "SETUP-ID-HISTORY"  # every SETUP-ID so far, oldest first (D-2026-12-23-auto-pc-setup)
PASTE_FILE = "PASTE-ID.json"
PASTE_SCRIPT = "scripts/paste-instructions.ps1"
PASTE_ACK = "paste-ack.json"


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


def setup_history(root: Path = WS) -> list[str]:
    """Every SETUP-ID so far, oldest first. An id that is not in it belongs to a newer setup than this copy."""
    p = root / SETUP_HISTORY
    return p.read_text(encoding="utf-8").split() if p.is_file() else []


def setup_status(have: str, root: Path = WS) -> str:
    """SAME, BEHIND, or NEWER (this PC was set up by a newer version than this copy) for a PC's setup_id."""
    if have and have == committed(root, SETUP_FILE):
        return "SAME"
    history = setup_history(root)
    return "NEWER" if have and history and have not in history else "BEHIND"


def paste_places(root: Path = WS) -> list[tuple[str, str]]:
    """(file name, where it is pasted) for each paste text, read from paste-instructions.ps1 (one list, not two)."""
    text = (root / PASTE_SCRIPT).read_text(encoding="utf-8")
    pairs = re.findall(r"File\s*=\s*'instructions[\\/]([^']+)'\s*\n\s*Where\s*=\s*'([^']*)'", text)
    return [(name, where.replace("''", "'")) for name, where in pairs]


def paste_ids(root: Path = WS) -> dict[str, str]:
    """One 12-character fingerprint per paste text, keyed by file name; line endings ignored."""
    return {name: _fingerprint(root, ["instructions/" + name]) for name, _ in paste_places(root)}


def paste_ids_text(root: Path = WS) -> str:
    return json.dumps(paste_ids(root), indent=2) + "\n"


def committed_paste_ids(root: Path = WS) -> dict[str, str]:
    try:
        data = json.loads((root / PASTE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def paste_status(state_dir: Path, plugin_root: Path = WS, now: datetime | None = None) -> dict:
    """Compare the committed paste ids with what the owner confirmed on this PC (state_dir/paste-ack.json).

    Returns {"texts": [(name, where, status)], "behind": [names], "snoozed_until": str or ""}, where status is
    OK, MISSING (never confirmed) or CHANGED (the text changed since it was confirmed)."""
    want = committed_paste_ids(plugin_root)
    try:
        ack = json.loads((state_dir / PASTE_ACK).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        ack = {}
    ack = ack if isinstance(ack, dict) else {}
    have = ack.get("texts") if isinstance(ack.get("texts"), dict) else {}
    rows, behind = [], []
    for name, where in paste_places(plugin_root):
        rec = have.get(name) if isinstance(have.get(name), dict) else {}
        got = str(rec.get("id", ""))
        status = "MISSING" if not got else ("OK" if got == want.get(name) else "CHANGED")
        rows.append((name, where, status))
        if status != "OK":
            behind.append(name)
    snooze = str(ack.get("snooze_until") or "")
    active = ""
    if snooze:
        try:
            until = datetime.fromisoformat(snooze.replace("Z", "+00:00"))
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            if until > (now or datetime.now(timezone.utc)):
                active = snooze
        except ValueError:
            active = ""
    return {"texts": rows, "behind": behind, "snoozed_until": active}


def committed(root: Path, name: str) -> str:
    p = root / name
    return p.read_text(encoding="utf-8").strip() if p.is_file() else ""


def profile_file(repo: Path) -> Path:
    """repo-profile.json at the repo root, or in the state folder the state tools use: env WORKSTATION_STATE_DIR,
    else git config workstation.stateDir (state_paths.state_subdir; D-2026-12-02-state-subfolder)."""
    root = repo / "repo-profile.json"
    if root.is_file():
        return root
    sub = state_paths.state_subdir(repo)
    if sub and (repo / sub / "repo-profile.json").is_file():
        return repo / sub / "repo-profile.json"
    return root


def repo_status(repo: Path, plugin_root: Path = WS) -> tuple[str, str, str]:
    """(status, plugin template id, repo template id). Status: SAME, BEHIND, UNSTAMPED, NO-PROFILE, NONE-KEPT."""
    want = committed(plugin_root, TEMPLATE_FILE)
    p = profile_file(repo)
    if not p.is_file():
        return "NO-PROFILE", want, ""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return "NO-PROFILE", want, ""
    if repo_profile.shared_files_off(p.parent):
        return "NONE-KEPT", want, ""
    have = str(data.get("template_id", "")) if isinstance(data, dict) else ""
    if not have:
        return "UNSTAMPED", want, ""
    return ("SAME" if have == want else "BEHIND"), want, have


def defer_repo(repo: Path) -> Path:
    """Save "not until the next version" for this TEMPLATE-ID, so markers-check stays quiet until it changes."""
    p = profile_file(repo)
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    data["template_refresh_deferred"] = template_id()
    data.pop("auto_update", None)  # the on/off switch of 2026-12-24
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p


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
    data.pop("template_refresh_deferred", None)
    data.pop("auto_update", None)  # the on/off switch of 2026-12-24
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["show", "write", "check", "stamp-repo", "defer-repo", "repo-status", "paste-status"])
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    t, s = template_id(), setup_id()
    if a.cmd == "show":
        print("TEMPLATE-ID %s\nSETUP-ID %s" % (t, s))
        for name, pid in paste_ids().items():
            print("PASTE-ID %s %s" % (pid, name))
        return 0
    if a.cmd == "write":
        (WS / TEMPLATE_FILE).write_text(t + "\n", encoding="utf-8")
        (WS / SETUP_FILE).write_text(s + "\n", encoding="utf-8")
        past = [i for i in setup_history() if i != s] + [s]
        (WS / SETUP_HISTORY).write_text("\n".join(past) + "\n", encoding="utf-8")
        (WS / PASTE_FILE).write_text(paste_ids_text(), encoding="utf-8")
        stamp_repo(WS)  # this repo keeps copies of its own templates, so its stamp moves with them
        print("wrote TEMPLATE-ID %s, SETUP-ID %s (and its history), PASTE-ID.json and this repo's own stamp" % (t, s))
        return 0
    if a.cmd == "check":
        bad = [n for n, v in ((TEMPLATE_FILE, t), (SETUP_FILE, s)) if committed(WS, n) != v]
        if committed_paste_ids() != paste_ids():
            bad.append(PASTE_FILE)
        if setup_history()[-1:] != [s]:
            bad.append(SETUP_HISTORY)
        if repo_status(WS)[2] != t:
            bad.append("repo-profile.json (template_id)")
        for n in bad:
            print("%s is stale: run python scripts/markers.py write" % n)
        return 1 if bad else 0
    if a.cmd == "paste-status":
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            print("no LOCALAPPDATA: not a Windows PC, nothing to compare")
            return 0
        st = paste_status(Path(local) / "Workstation")
        for name, _, status in st["texts"]:
            print("%-8s %s" % (status, name))
        if st["snoozed_until"]:
            print("snoozed until %s" % st["snoozed_until"])
        return 0
    repo = Path(a.repo).resolve()
    if a.cmd in ("stamp-repo", "defer-repo") and repo_status(repo)[0] == "NONE-KEPT":
        print("this repo keeps no shared files (its own setting); nothing to record")
        return 0
    if a.cmd == "stamp-repo":
        print("stamped %s template_id %s" % (stamp_repo(repo), t))
        return 0
    if a.cmd == "defer-repo":
        print("saved %s template_refresh_deferred %s (quiet until the next TEMPLATE-ID)" % (defer_repo(repo), t))
        return 0
    status, want, have = repo_status(repo)
    print("%s plugin=%s repo=%s" % (status, want, have or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
