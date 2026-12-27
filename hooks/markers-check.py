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
repo-profile.json (state-init not run) or its profile says it keeps no shared files (D-2026-12-24-repo-keeps-no-shared-files), in the workstation repo itself (repo files), on a PC without a
Workstation folder, and in cloud sessions (no PC). Fails open: any error is exit 0 with no output.
It never installs or edits anything (it writes only which session has the job). One session per version is told
(scripts/update_ask.py), the others stay quiet, and there is no switch. Repo files behind: that session refreshes them through
a PR without asking, and keeps every file that was changed in the repo (D-2026-12-27-repo-files-update-themselves).
PC setup behind, which every repo on the PC shares: it asks one yes/no question (D-2026-12-24-one-update-question); yes re-runs
install.ps1 -Unattended, a no holds until the next version. No answer in 10 minutes counts as yes for the PC question only, and only where the
card says so and the session can wake itself up. When auto mode or a permission check refuses the command, the agent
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


TOOL = PLUGIN / "scripts" / "update_ask.py"
ASK = ("Ask the user before you change anything (D-2026-12-24-one-update-question). Do the user's request first, then ask once, on a "
       "question card where there is a card tool. If this chat, the project or an open pull request already covers it, don't ask. ")


def _do_repo(root: Path) -> str:
    return ("Update them yourself, without asking the user (D-2026-12-27-repo-files-update-themselves): no card, no question. Look at this "
            "repo's open pull requests first: when one already does this update, leave it to that one. In a claude.ai project thread "
            "whose task is something else, tell the main chat in one line instead; it starts the update, so two threads never do the "
            "same one. A file that was changed in this repo is never overwritten: it stays as it is, and you name it in the pull "
            "request and to the user. Only when the user says by themselves not to update: run `python \"%s\" not-now --repo \"%s\"` "
            "and commit repo-profile.json with this repo's next pull request. Do it " % (TOOL, root))


def _ask_pc() -> str:
    return (ASK + "Only this session was told to ask; the others on this PC stay quiet. In a session that a claude.ai project thread "
            "started on this PC, don't ask here: say in your report that the Workstation setup on this PC is out of date, and that "
            "thread asks. The question: \"The Workstation setup on this PC is out of date. Update it now?\" a) \u2b50 Yes: I update it "
            "for you, with the same parts as last time. b) No: I ask again only when the next version is out.\n"
            "  Time limit, for this question only: where the card does not hold up your turn and you can wake yourself up (a project "
            "thread: `request_decision` with `send_later`), add to the question \"No answer in 10 minutes = Yes, it installs.\", set the "
            "wake-up for 10 minutes and end your turn. Still no answer then: close the card and do the update as on a yes. "
            "Everywhere else (AskUserQuestion, Cursor, plain text) leave that sentence out and wait: there, a question without an "
            "answer is not a yes. Never change Claude Code's own question timeout setting; it covers every question.\n"
            "  No: run `python \"%s\" not-now` and leave the setup alone. Yes: do all of it yourself, with nothing for the user to paste: "
            % TOOL)


def findings(cwd: Path, session: str = "") -> list[tuple[str, str]]:
    """(what the agent reads, what the user's screen shows) for each thing that is behind and this session may ask about."""
    sys.path.insert(0, str(PLUGIN / "scripts"))
    import update_ask  # noqa: E402  (plugin script; stdlib only)

    out: list[tuple[str, str]] = []
    want_t, want_s = _read(PLUGIN / "TEMPLATE-ID"), _read(PLUGIN / "SETUP-ID")
    root = _git_root(cwd)
    none_kept = bool(root) and str(_json(_profile(root)).get("shared_files", "")).lower() == "off"
    if want_t and root and not _is_plugin_repo(root) and not none_kept:
        prof = _profile(root)
        if prof.is_file():
            data = _json(prof)
            have = str(data.get("template_id", ""))
            deferred = str(data.get("template_refresh_deferred", ""))
            if (have != want_t and deferred != want_t and not update_ask.repo_said_no(root, want_t)
                    and update_ask.claim_ask(session, want_t, root)):
                script = PLUGIN / "scripts" / "markers.py"
                state = "Repo files are %s (plugin TEMPLATE-ID %s, this repo %s)." % (
                    "not stamped yet" if not have else "behind", want_t, have or "none")
                steps = (
                    "after the current task's first result: branch, "
                    "run `python \"%s\" repo-status --repo .`, then the workstation-core:state-init refresh mode (its plan "
                    "goes in the PR), then `python \"%s\" stamp-repo --repo .`, and take the PR through the repo's "
                    "normal route (checks, merge per its branch mode). The repo's own rules still bind: where they or "
                    "the owner's notes say this repo takes no workstation-core rollouts, skip it and say so in one "
                    "line. Take an `auto_update` line out of repo-profile.json in the same PR if it has one (the old switch; "
                    "nothing reads it)."
                    % (script, script))
                out.append((state + " " + _do_repo(root) + steps,
                            "The workstation files in this repo are out of date. Claude updates them through a pull request; files changed in this repo stay as they are."))
    local = os.environ.get("LOCALAPPDATA")
    if want_s and local:
        folder = Path(local) / "Workstation"
        if (folder / "workstation.json").is_file():
            stamp = _json(folder / "setup-id.json")
            have_s = str(stamp.get("setup_id", ""))
            history = _read(PLUGIN / "SETUP-ID-HISTORY").split()
            newer = bool(have_s and history and have_s not in history)  # set up by a newer version than this copy
            if have_s != want_s and not newer and update_ask.claim_ask(session, want_s):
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
                    "refused it and the reason it gave, and that nothing changed. Give the command to paste only if they ask how to do it "
                    "by hand (D-2026-12-23-refused-setup-said). A change of "
                    "parts is still the user's choice (workstation-core:pc-setup skill). It is once per PC, not per "
                    "repo."
                    % (parts, PLUGIN / "install.ps1"))
                out.append((state + " " + _ask_pc() + steps,
                            "The Workstation setup on this PC is out of date. Claude will ask you once whether to update it now."))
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
