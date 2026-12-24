#!/usr/bin/env python3
"""markers-check: SessionStart. Compares short ids and speaks only when one differs
(D-2026-12-14-two-markers, D-2026-12-17-paste-prompt). Claude Code runs it through hooks/run-py.sh.

  Repo files   plugin TEMPLATE-ID     vs  `template_id` in the working repo's repo-profile.json
  PC setup     plugin SETUP-ID        vs  %LOCALAPPDATA%\\Workstation\\setup-id.json (Windows PCs that ran install.ps1);
               silent when this PC was set up by a newer version than this copy (SETUP-ID-HISTORY)
  Paste texts  plugin PASTE-ID.json   vs  %LOCALAPPDATA%\\Workstation\\paste-ack.json (same PCs; what the owner
               confirmed pasting). Quiet while a snooze in paste-ack.json is active.

It reads a few small files and runs nothing else. Silent when the ids match, when the owner chose "not until the
next version" for this TEMPLATE-ID (`template_refresh_deferred` in repo-profile.json), when the repo has no
repo-profile.json (state-init not run), in the workstation repo itself (repo files), on a PC without a
Workstation folder, and in cloud sessions (no PC). Fails open: any error is exit 0 with no output.
It never installs or edits anything. Repo files: the agent refreshes them itself through a PR, without asking
(D-2026-12-22-auto-template-refresh). PC setup: the agent re-runs it at once with the same parts, also without asking
(D-2026-12-23-auto-pc-setup; install.ps1 -Unattended). When auto mode or a permission check refuses the command, it
says so plainly and stops (D-2026-12-23-refused-setup-said). A PC where setup never ran is never suggested an install.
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
    sub = (os.environ.get("WORKSTATION_STATE_DIR") or "").strip()  # same order as the state tools: env, then git config
    if not sub:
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
            data = _json(prof)
            have = str(data.get("template_id", ""))
            deferred = str(data.get("template_refresh_deferred", ""))
            if have != want_t and deferred != want_t:
                script = PLUGIN / "scripts" / "markers.py"
                out.append(
                    "Repo files are %s (plugin TEMPLATE-ID %s, this repo %s). Refresh them yourself, without asking "
                    "the owner (D-2026-12-22-auto-template-refresh), after the current task's first result: branch, "
                    "run `python \"%s\" repo-status --repo .`, then the workstation-core:state-init refresh (its plan "
                    "goes in the PR), then `python \"%s\" stamp-repo --repo .`, and take the PR through the repo's "
                    "normal route (checks, merge per its branch mode). The repo's own rules still bind: where they or "
                    "the owner's notes say this repo takes no workstation-core rollouts, skip it and say so in one "
                    "line. In a claude.ai project thread, tell the main chat in one line instead; it starts the "
                    "refresh, so two threads never refresh the same repo."
                    % ("not stamped yet" if not have else "behind", want_t, have or "none", script, script))
    local = os.environ.get("LOCALAPPDATA")
    if want_s and local:
        folder = Path(local) / "Workstation"
        if (folder / "workstation.json").is_file():
            stamp = _json(folder / "setup-id.json")
            have_s = str(stamp.get("setup_id", ""))
            history = _read(PLUGIN / "SETUP-ID-HISTORY").split()
            newer = bool(have_s and history and have_s not in history)  # set up by a newer version than this copy
            if have_s != want_s and not newer:
                pieces = stamp.get("pieces")
                pieces = [str(x) for x in pieces if x] if isinstance(pieces, list) else []
                parts = ("the same parts as last time (%s)" % ", ".join(pieces)) if pieces else \
                    "all parts (this PC's record is older than the parts choice)"
                out.append(
                    "PC setup is behind (plugin SETUP-ID %s, this PC %s). Update it now, without asking "
                    "(D-2026-12-23-auto-pc-setup): tell the user in one line that Workstation setup is re-running with "
                    "%s, then run `powershell -NoProfile -ExecutionPolicy Bypass -File \"%s\" -Unattended` in the "
                    "background (a few minutes; no dry run; it opens no window, asks nothing, and does nothing when "
                    "another session already runs it). Report the result in one plain line. Exit 2: preflight found a "
                    "CONFLICT and nothing changed; ask the user about each one. Exit 5: this PC's clone could not be "
                    "updated and was left as it is; say why. Any other failure: say what failed and stop. If auto mode, a permission check or the user "
                    "refuses the command: that is the answer for this session. Do not retry it, reword it or get it done "
                    "with another tool or script, and do not change a permission or auto mode setting. Say it plainly in "
                    "your next reply: the Workstation setup on this PC is out of date, you tried to update it, what "
                    "refused it and the reason it gave, nothing changed, and that pasting the same command into "
                    "PowerShell does it by hand; give the command in a code block (D-2026-12-23-refused-setup-said). A change of "
                    "parts is still the user's choice (workstation-core:pc-setup skill). It is once per PC, not per "
                    "repo."
                    % (want_s, have_s or "none", parts, PLUGIN / "install.ps1"))
    # Paste texts: only on a PC that ran install.ps1 (workstation.json), after the two checks above.
    if local and (Path(local) / "Workstation" / "workstation.json").is_file():
        try:
            out.extend(_paste_finding(Path(local) / "Workstation"))
        except Exception:
            pass
    return out


def _paste_finding(folder: Path) -> list[str]:
    sys.path.insert(0, str(PLUGIN / "scripts"))
    import markers  # noqa: E402  (plugin script; stdlib only)

    st = markers.paste_status(folder, PLUGIN)
    if not st["behind"] or st["snoozed_until"]:
        return []
    where = {name: w for name, w, _ in st["texts"]}
    status = {name: s for name, _, s in st["texts"]}
    lines = "; ".join("%s (%s; paste into %s)" % (n, "never confirmed" if status[n] == "MISSING" else "changed since you pasted it",
                                                  where[n]) for n in st["behind"])
    script = PLUGIN / "scripts" / "paste-instructions.ps1"
    names = ",".join(st["behind"])
    run = ("Start-Process powershell -ArgumentList '-NoExit','-NoProfile','-ExecutionPolicy','Bypass','-File',"
           "'\"%s\"'" % script)
    return [
        "Paste texts need pasting on this PC's accounts: %s. Every Claude Code project and every cloud environment "
        "needs the same text, not just one. Ask the user once, as an ID'd question with clickable choices: "
        "a) \u2b50 open them now: run `%s,'-Only','%s'` (a window opens each text in turn and asks the user after "
        "each one whether it was pasted; only their Enter records it); "
        "b) already done on another PC or account: `powershell -NoProfile -ExecutionPolicy Bypass -File \"%s\" "
        "-Ack %s`; "
        "c) later: the same with `-Snooze` in place of `-Ack ...` (quiet for 24 hours). "
        "Do not run any of them without a yes."
        % (lines, run, names, script, names)]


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
