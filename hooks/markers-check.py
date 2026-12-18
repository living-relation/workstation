#!/usr/bin/env python3
"""markers-check: SessionStart. Compares two pairs of short ids and speaks only when one pair differs
(D-2026-12-14-two-markers). Claude Code runs it through hooks/run-py.sh.

  Repo files  plugin TEMPLATE-ID  vs  `template_id` in the working repo's repo-profile.json
  PC setup    plugin SETUP-ID     vs  %LOCALAPPDATA%\\Workstation\\setup-id.json (Windows PCs that ran install.ps1)

It reads at most four small files and runs nothing else. Silent when the ids match, when the repo has no
repo-profile.json (state-init not run), in the workstation repo itself (repo files), on a PC without a
Workstation folder, and in cloud sessions (no PC). Fails open: any error is exit 0 with no output.
It never installs or edits anything. The agent is told to ask the user first, then run a dry run from this plugin
copy (no clone needed; install.ps1 copies itself into its fixed package home, D-2026-12-18-no-clone-setup).
Off switch for the owner only: WORKSTATION_MARKERS=off.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _git_root(cwd: Path) -> Path | None:
    try:
        out = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=5).stdout.strip()
    except Exception:
        return None
    return Path(out) if out else None


def _is_plugin_repo(root: Path) -> bool:
    return _json(root / ".claude-plugin" / "plugin.json").get("name") == "workstation-core"


def _profile(root: Path) -> Path:
    p = root / "repo-profile.json"
    if p.is_file():
        return p
    try:
        sub = subprocess.run(["git", "-C", str(root), "config", "--get", "workstation.stateDir"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=5).stdout.strip()
    except Exception:
        sub = ""
    if sub and not Path(sub).is_absolute() and ".." not in Path(sub).parts:
        return root / sub / "repo-profile.json"
    return p


def findings(cwd: Path) -> list[str]:
    out: list[str] = []
    want_t, want_s = _read(PLUGIN / "TEMPLATE-ID"), _read(PLUGIN / "SETUP-ID")
    root = _git_root(cwd)
    if want_t and root and not _is_plugin_repo(root):
        prof = _profile(root)
        if prof.is_file():
            have = str(_json(prof).get("template_id", ""))
            if have != want_t:
                out.append(
                    "Repo files are %s (plugin TEMPLATE-ID %s, this repo %s). Ask the user whether to refresh them now. "
                    "On a yes: branch, run `python \"%s\" repo-status --repo .`, then the workstation-core:state-init "
                    "refresh (show the plan first), then `python \"%s\" stamp-repo --repo .`, and open the PR."
                    % ("not stamped yet" if not have else "behind", want_t, have or "none",
                       PLUGIN / "scripts" / "markers.py", PLUGIN / "scripts" / "markers.py"))
    local = os.environ.get("LOCALAPPDATA")
    if want_s and local:
        folder = Path(local) / "Workstation"
        if (folder / "workstation.json").is_file():
            stamp = _json(folder / "setup-id.json")
            have_s = str(stamp.get("setup_id", ""))
            if have_s != want_s:
                out.append(
                    "PC setup is behind (plugin SETUP-ID %s, this PC %s). Ask the user whether to run it now. "
                    "On a yes, follow the workstation-core:pc-setup skill: a dry run first, `powershell -NoProfile "
                    "-ExecutionPolicy Bypass -File \"%s\" -WhatIf` (this plugin copy; no clone or pull needed), show "
                    "it, ask which parts to set up (last time: %s), and only then the real run with -Pieces. Do not "
                    "run it without a yes. It is once per PC, not per repo."
                    % (want_s, have_s or "none", PLUGIN / "install.ps1",
                       ", ".join(stamp.get("pieces") or []) or "all"))
    return out


def main() -> int:
    if os.environ.get("WORKSTATION_MARKERS", "").lower() == "off":
        return 0
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        cwd = Path(json.loads(raw).get("cwd") or os.getcwd()) if raw.strip() else Path(os.getcwd())
    except Exception:
        cwd = Path(os.getcwd())
    try:
        found = findings(cwd)
    except Exception:
        return 0
    if not found:
        return 0
    text = "workstation-core markers:\n- " + "\n- ".join(found)
    obj = {"systemMessage": text,
           "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
