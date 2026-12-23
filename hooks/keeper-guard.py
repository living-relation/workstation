#!/usr/bin/env python3
"""keeper-guard: the artifact keeper keeps its replies short and keeps teaching its own skill
(D-2026-12-23-keeper-guard, D-2026-12-23-keeper-changed-only).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/keeper-guard.py pre      < PreToolUse payload   (Skill; mcp__hearthbot__ post_message, reply)
    python hooks/keeper-guard.py prompt   < UserPromptSubmit payload (a short reminder on each keeper wake)

Why: the artifact-keeper skill (D-2026-12-22-artifact-keeper) says a reply names only the artifacts that changed
(the full list lives on the status board) and every correction from the user goes back into the skill's lesson
log in the same pass. Both were only words. The first rule was once the opposite (the full list at the end of
every reply); the owner found those replies too long and could not see what he had to do.

Only a keeper session is touched. A session becomes one when the Skill tool is called for artifact-keeper or its
slash command is typed; every other session exits at once with no output.
  - list: a reply to the user that ends with a full artifact list (a line naming artifacts with more than
    MAX_LISTED linked lines under it) is held once; sent again unchanged, it goes through (a pass can really
    change that many, and the owner can ask for the full list).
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
MAX_LISTED = 3
REPLY = re.compile(r"^mcp__hearthbot__(post_message|reply)$")
LIST_HEAD = re.compile(r"\bartifacts?\b", re.I)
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


def listed_artifacts(text: str) -> int:
    """How many linked lines sit under the last line naming artifacts at the end of the reply (0 = no list)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][-TAIL_LINES:]
    most = 0
    for i, line in enumerate(lines):
        if not LIST_HEAD.search(line) or LINK.search(line):
            continue
        count = 0
        for nxt in lines[i + 1:]:
            if not (nxt.startswith(("-", "*", "•")) and LINK.search(nxt)):
                break
            count += 1
        most = max(most, count)
    return most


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
    listed = listed_artifacts(str(data.get("text") or ""))
    hold = listed > MAX_LISTED and not state.get("held")
    state["held"] = bool(hold)  # held once; the same reply sent again goes through, a good reply resets it
    save_state(session, state)
    if hold:
        reason = (f"keeper-guard (D-2026-12-23-keeper-changed-only): message held (not shown yet). It ends with a "
                  f"list of {listed} artifacts. A keeper's reply names only the artifacts that changed in this "
                  "pass (made, updated, replaced, deleted, or newly ageing), after the result and what the owner "
                  "must do; the full list lives on the status board. Cut the list to what changed, or drop it when "
                  "nothing did. If the owner asked for the full list, or this many really changed, send it again "
                  "unchanged: it goes through.")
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
