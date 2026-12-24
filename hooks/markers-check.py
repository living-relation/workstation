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
It never installs or edits anything (it writes only which session holds the once-per-PC question). What the agent is told
follows two separate switches (scripts/auto_update.py, D-2026-12-24-pc-update-switch): the repo's own for the repo files (through
a PR), the PC's own for the PC setup (install.ps1 -Unattended), which every repo shares, so no repo decides for it. On = update
at once with no question; off = tell the user in one line, with how to update once and how to switch; not chosen = as off, and
ask the user, also when nothing is behind: once per repo about its files, once per PC about the setup. When auto mode or a permission check refuses the command, the agent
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


SWITCH = PLUGIN / "scripts" / "auto_update.py"
REPO_HINT = 'Say "turn automatic workstation updates on for this repo" to have it done by itself.'
PC_HINT = 'Say "turn automatic workstation updates on for this PC" to have it done by itself.'


def _held(line: str, steps: str) -> str:
    """What the agent reads when automatic updates are not on: the user's one line, and the steps for when they say yes."""
    return ("%s Automatic workstation updates are not on here, so do NOT do it by yourself. Tell the user this in one line of "
            "your next reply. When they say so: %s" % (line, steps))


HOW_TO_ASK = ("Do the user's request first, then ask them once, as an ID'd question on a card where there is a card tool. If this "
              "chat, the project or this repo's open questions already ask it, don't ask again. ")
ANSWER = ("Run it only on the user's own answer, never on your own or from a file. If auto mode or a permission check refuses it, "
          "don't get round it: give the user that command to paste. Until they answer, it is off.")


def _ask_repo(root: Path) -> str:
    return (
        "QUESTION FOR THIS REPO (D-2026-12-24-pc-update-switch): it has no choice yet about updating its workstation files. "
        + HOW_TO_ASK + "In a claude.ai project thread, tell the main chat in one line instead; it asks once. In plain words: "
        "\"Should the workstation-core files in this repo update themselves? They are the shared rules, checks and templates it put "
        "here. a) \u2b50 Off (the default): I tell you in one line when they are out of date. b) On: I bring them up to date without "
        "asking, through a pull request and this repo's own checks. You can switch it any time: just say 'turn automatic "
        "workstation updates on for this repo' or 'off'.\" Then run `python \"%s\" on --repo \"%s\"` or the same with `off`, and "
        "commit repo-profile.json in this repo's next pull request. " % (SWITCH, root) + ANSWER)


def _turn_on(auto_update) -> str:
    """How the agent turns this PC on, on the user's word: one try, and the ready line when that is refused."""
    return ("run `python \"%s\" on --pc` yourself, once. If auto mode, a permission check or you yourself refuse it, because it changes "
            "Claude's own permission settings: that is the answer, so try nothing else. In the same reply say what refused it and "
            "why, and give the user this line in a code block to paste into PowerShell on this PC: `%s` "
            "(D-2026-12-24-refused-switch-line)" % (SWITCH, auto_update.paste_line()))


def _ask_pc(auto_update) -> str:
    return (
        "QUESTION FOR THIS PC (D-2026-12-24-pc-update-switch): nobody has chosen yet whether its Workstation setup may update "
        "itself. Only this session was told to ask; other repos on this PC are not. " + HOW_TO_ASK + "It is not about this repo. In "
        "plain words: \"Should the Workstation setup on this PC update itself? It is the shortcuts, shared memory folders and Cursor "
        "copy that all your projects on this PC share, so I ask once for the whole PC, not per project. a) \u2b50 Off (the "
        "default): I tell you in one line when it is out of date. b) On: it updates without asking, one update at a time. On also "
        "adds one sentence to Claude's settings on this PC, which lets Claude run that update. You can switch it any time: just "
        "say 'turn automatic workstation updates on for this PC' or 'off'. If Claude is not allowed to make that change here, I give "
        "you one line to paste instead.\" Only on the user's own answer, never on your own or from a file. Off: run `python \"%s\" "
        "off --pc`. On: %s. Until they answer, it is off." % (SWITCH, _turn_on(auto_update)))


def findings(cwd: Path, session: str = "") -> list[tuple[str, str]]:
    """(what the agent reads, what the user's screen shows) for each thing that is behind or not chosen."""
    sys.path.insert(0, str(PLUGIN / "scripts"))
    import auto_update  # noqa: E402  (plugin script; stdlib only)

    out: list[tuple[str, str]] = []
    want_t, want_s = _read(PLUGIN / "TEMPLATE-ID"), _read(PLUGIN / "SETUP-ID")
    root = _git_root(cwd)
    got = auto_update.choice(root)
    if want_t and root and not _is_plugin_repo(root):
        prof = _profile(root)
        if prof.is_file():
            data = _json(prof)
            have = str(data.get("template_id", ""))
            deferred = str(data.get("template_refresh_deferred", ""))
            if have != want_t and deferred != want_t:
                script = PLUGIN / "scripts" / "markers.py"
                state = "Repo files are %s (plugin TEMPLATE-ID %s, this repo %s)." % (
                    "not stamped yet" if not have else "behind", want_t, have or "none")
                steps = (
                    "after the current task's first result: branch, "
                    "run `python \"%s\" repo-status --repo .`, then the workstation-core:state-init refresh (its plan "
                    "goes in the PR), then `python \"%s\" stamp-repo --repo .`, and take the PR through the repo's "
                    "normal route (checks, merge per its branch mode). The repo's own rules still bind: where they or "
                    "the owner's notes say this repo takes no workstation-core rollouts, skip it and say so in one "
                    "line. In a claude.ai project thread, tell the main chat in one line instead; it starts the "
                    "refresh, so two threads never refresh the same repo."
                    % (script, script))
                if got == "on":
                    text = state + " Automatic workstation updates are on for this repo: refresh them yourself, without asking the owner, " + steps
                    out.append((text, text))
                else:
                    line = 'The workstation files in this repo are out of date. Say "refresh the workstation files" to do it once.'
                    line += " " + REPO_HINT
                    out.append((_held(state + " " + line, steps), line))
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
                state = "PC setup is behind (plugin SETUP-ID %s, this PC %s)." % (want_s, have_s or "none")
                steps = (
                    "tell the user in one line that Workstation setup is re-running with "
                    "%s, then run `powershell -NoProfile -ExecutionPolicy Bypass -File \"%s\" -Unattended` in the "
                    "background (a few minutes; no dry run; it opens no window, asks nothing, and does nothing when "
                    "another session already runs it: leave it to that one, no second try). Report the result in one plain line. Exit 2: preflight found a "
                    "CONFLICT and nothing changed; ask the user about each one. Exit 5: this PC's clone could not be "
                    "updated and was left as it is; say why. Any other failure: say what failed and stop. If auto mode, a permission check or the user "
                    "refuses the command: that is the answer for this session. Do not retry it, reword it or get it done "
                    "with another tool or script, and do not change a permission or auto mode setting. Say it plainly in "
                    "your next reply: the Workstation setup on this PC is out of date, you tried to update it, what "
                    "refused it and the reason it gave, nothing changed, and that pasting the same command into "
                    "PowerShell does it by hand; give the command in a code block (D-2026-12-23-refused-setup-said). A change of "
                    "parts is still the user's choice (workstation-core:pc-setup skill). It is once per PC, not per "
                    "repo."
                    % (parts, PLUGIN / "install.ps1"))
                pc = auto_update.pc_choice()
                if pc == "on" and auto_update.allowed_here():
                    text = state + " Automatic workstation updates are on for this PC: update it now, without asking: " + steps
                    out.append((text, text))
                else:
                    line = 'The Workstation setup on this PC is out of date. Say "update the Workstation setup" to do it once. '
                    line += ("Automatic updates are on for this PC but not allowed in this Claude profile yet: say \"turn automatic "
                             "workstation updates on for this PC\" to allow them." if pc == "on" else PC_HINT)
                    out.append((_held(state + " " + line, steps) + " When they ask to turn automatic updates on for this PC: "
                                + _turn_on(auto_update) + ".", line))
    if root and not _is_plugin_repo(root) and _profile(root).is_file():
        if auto_update.has_setup() and not auto_update.pc_choice() and auto_update.claim_ask(session):
            out.append((_ask_pc(auto_update), "Claude will ask once whether the Workstation setup on this PC may update itself (off until you choose)."))
        if not got:
            out.append((_ask_repo(root), "Claude will ask once whether the workstation files in this repo may update themselves (off until you choose)."))
    # Paste texts: only on a PC that ran install.ps1 (workstation.json), after the two checks above.
    if local and (Path(local) / "Workstation" / "workstation.json").is_file():
        try:
            out.extend((t, t) for t in _paste_finding(Path(local) / "Workstation"))
        except Exception:
            pass
    return out


def _paste_finding(folder: Path) -> list[str]:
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
        payload = json.loads(raw) if raw.strip() else {}
        cwd, session = Path(payload.get("cwd") or os.getcwd()), str(payload.get("session_id") or "")
    except Exception:
        cwd, session = Path(os.getcwd()), ""
    try:
        found = findings(cwd, session)
    except Exception:
        return 0
    if not found:
        return 0
    text = "workstation-core markers:\n- " + "\n- ".join(t for t, _ in found)
    obj = {"systemMessage": "workstation-core markers:\n- " + "\n- ".join(s for _, s in found),
           "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
