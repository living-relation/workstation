#!/usr/bin/env python3
"""keeper-guard: the artifact keeper keeps its two reply habits and keeps teaching its own skill
(D-2026-12-23-keeper-guard).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/keeper-guard.py pre      < PreToolUse payload   (Skill; mcp__hearthbot__ post_message, reply)
    python hooks/keeper-guard.py prompt   < UserPromptSubmit payload (a short reminder on each keeper wake)

Why: the artifact-keeper skill (D-2026-12-22-artifact-keeper) says every reply ends with the project's artifact
list and every correction from the user goes back into the skill's lesson log in the same pass. Both were only
words, and both slipped in the thread the skill was written from.

Only a keeper session is touched. A session becomes one when the Skill tool is called for artifact-keeper or its
slash command is typed; every other session exits at once with no output.
  - list: a reply to the user with no artifact list at its end (a line naming artifacts, then at least one linked
    line, or a plain "no artifacts") is held once; sent again unchanged, it goes through.
  - lesson: each wake adds one line: if the user's message corrects the keeper or sets a rule about artifacts, add
    the lesson to the skill (or, outside the project that owns the plugin, write the plugin-problem block) in this
    pass; and read the skill again if a compaction dropped it.

Storage: one small file per session in the temp folder (workstation-keeper/<session>.json); files older than
14 days are removed. Never in a repo. Fails open: any error is exit 0 with no output.
Off switch for the owner only: WORKSTATION_KEEPER_GUARD=off.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

SKILL = "artifact-keeper"
DECISION = "D-2026-12-23-keeper-guard"
KEEP_DAYS = 14
TAIL_LINES = 40
REPLY = re.compile(r"^mcp__hearthbot__(post_message|reply)$")
LIST_HEAD = re.compile(r"\bartifacts?\b", re.I)
NONE_YET = re.compile(r"\bno artifacts\b|\bartifacts?\b.*\bnone\b", re.I)
LINK = re.compile(r"\]\(\s*\S+\)|https?://")
SLASH = re.compile(rf"<command-name>/?[\w:-]*{SKILL}</command-name>|^\s*/[\w:-]*{SKILL}\b")


def state_path(session: str) -> Path:
    key = hashlib.sha256((session or "no-session").encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / "workstation-keeper" / f"{key}.json"


def load_state(session: str) -> dict:
    try:
        data = json.loads(state_path(session).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session: str, data: dict) -> None:
    path = state_path(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    cutoff = time.time() - KEEP_DAYS * 86400
    for old in path.parent.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


def strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def has_artifact_list(text: str) -> bool:
    """True when the end of the reply holds an artifact list: a line naming artifacts with a linked line under it."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][-TAIL_LINES:]
    for i, line in enumerate(lines):
        if not LIST_HEAD.search(line):
            continue
        if NONE_YET.search(line):
            return True
        if any(LINK.search(nxt) for nxt in lines[i + 1:i + 4]):
            return True
    return False


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    session = str(payload.get("session_id") or "")
    if tool == "Skill":
        if SKILL in " ".join(strings(data)).lower():
            state = load_state(session)
            state["keeper"] = True
            save_state(session, state)
        return 0
    if not REPLY.match(tool):
        return 0
    state = load_state(session)
    if not state.get("keeper"):
        return 0
    missing = not has_artifact_list(str(data.get("text") or ""))
    hold = missing and not state.get("held")
    state["held"] = bool(hold)  # held once; the same reply sent again goes through, a good reply resets it
    save_state(session, state)
    if hold:
        reason = (f"keeper-guard ({DECISION}): message held (not shown yet). An artifact keeper's reply ends with the "
                  "project's artifact list: a line naming it, then one short bullet per artifact with its title as "
                  "a link, a few words, the date made, and a flag only if it is ageing. Build it from a live lookup "
                  "of the project's artifacts, or write \"no artifacts yet\". If this message is right without it, "
                  "send it again unchanged: it goes through.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


def run_prompt(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    if SLASH.search(str(payload.get("prompt") or "")) and not state.get("keeper"):
        state["keeper"] = True
        save_state(session, state)
    if not state.get("keeper"):
        return 0
    text = (f"keeper-guard ({DECISION}): you are this project's artifact keeper. If this message corrects you or "
            "sets a rule about artifacts, add the lesson to the artifact-keeper skill in this same pass (its lesson "
            "log, and the skill text if a rule changed); in a project that does not own the plugin, write the "
            "plugin-problem block instead. No lesson: carry on. If the skill's text is no longer in your context, "
            "load it again.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
    return 0


def main(argv: list[str]) -> int:
    if os.environ.get("WORKSTATION_KEEPER_GUARD", "").lower() == "off":
        return 0
    mode = argv[1] if len(argv) > 1 else ""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        run = {"pre": run_pre, "prompt": run_prompt}.get(mode)
        return run(payload) if run else 0
    except Exception:  # fail open: a broken guard must never block or loop a session
        return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    sys.exit(main(sys.argv))
