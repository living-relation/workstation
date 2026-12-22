#!/usr/bin/env python3
"""coordinator-guard: the coordinator follows its duties in every project (D-2026-12-22-coordinator-duties).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/coordinator-guard.py pre      < PreToolUse payload   (mcp__hearthbot__ start_thread, ask_decision,
                                                                      post_message)
    python hooks/coordinator-guard.py post     < PostToolUse payload  (Skill, Read: notes the kit as loaded)
    python hooks/coordinator-guard.py prompt   < UserPromptSubmit payload (a reminder on each coordinator wake)
    python hooks/coordinator-guard.py compact  < SessionStart payload (compact, clear: the kit must be loaded again)

Why: a claude.ai project's main chat is the coordinator, and nothing made it load the coordinator kit or check the
threads' work; the owner found rules slipping with no one fixing them. The main chat and its threads have the same
environment, so a hook cannot tell them apart at session start. Only the main chat has the start_thread and
ask_decision tools, so the first call of either marks the session as the coordinator; loading the coordinator-kit
skill marks it too (any surface, such as a Claude Code chat the owner made coordinator). The duties themselves load
in every session through the rules (memory/templates/coordinator.md, rules-inject part 3).

pre, in a coordinator session:
  - start_thread, ask_decision and post_message are held until the coordinator-kit skill has been loaded in this
    session (again after each compaction);
  - start_thread: a brief that names no branch mode (short-lived, integration, no-git, "Mode: not set", or
    "no repo") or no question letter for the thread is held, with the fix;
  - post_message: a line that says something waits on the owner with no link (to the open card or the PR) is
    held, and so is an open-question line with no link to its card.
  Each check holds at most WORKSTATION_COORDINATOR_GUARD_MAX_BLOCKS (default 2) times in a row, then lets the call
  through, so a guard can never trap a session.
post: a Skill call for coordinator-kit, or a Read of its SKILL.md, notes the kit as loaded and the session as the
  coordinator.
prompt: in a coordinator session, adds one short reminder to each wake: check each thread report against the kit's
  report check, send misses back, keep threads moving. Loading the kit through its slash command counts as loading it.
compact: forgets that the kit was loaded (its text left the context); the session stays marked as the coordinator.

Storage: one small file per session in the temp folder (workstation-coordinator/<session>.json); files older than
14 days are removed. Never in a repo. Fails open: any error is exit 0 with no output.
Off switch for the owner only: WORKSTATION_COORDINATOR_GUARD=off.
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

KIT = "coordinator-kit"
DECISION = "D-2026-12-22-coordinator-duties"
KEEP_DAYS = 14
COORD_ONLY = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision)$")
GUARDED = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision|post_message)$")
MODE_WORDS = re.compile(r"\b(short-lived|integration|no-git)\b|\bmode\s*[:=]?\s*(not set|none)\b|\bno repo\b", re.I)
LETTER = re.compile(r"(?i:\bletter)\s*[:=]?\s*[\"'`*(]*([A-Z])(?![A-Za-z])|\b[A-Z]1\b")
WAITS = re.compile(r"\b(waiting|waits|wait|blocked|held|stuck)\s+(on|for)\s+(you|your|dan)\b"
                   r"|\bneeds?\s+(you\b|your\s+(yes|go|go-ahead|merge|answer|approval|ok|reply|input|pick)\b)", re.I)
MERGE_HEAD = re.compile(r"^\W*waiting for your merge\W*$", re.I)
LINK = re.compile(r"\]\(|https?://|#cmsg_")
OPEN_HEAD = re.compile(r"open questions?", re.I)
ID_LINE = re.compile(r"^[\s>*_\-•·❓]*([A-Z]\d{1,2})\b(?!\.\d)")
CARD_WORD = re.compile(r"\bcard\b", re.I)
SECTION_END = re.compile(r"^\s*#|waiting for your merge|^\s*(✅|➡️|⛔|🔀|📋|🌿|Mode:)", re.I)


def state_dir() -> Path:
    return Path(tempfile.gettempdir()) / "workstation-coordinator"


def state_path(session: str) -> Path:
    key = hashlib.sha256((session or "no-session").encode("utf-8")).hexdigest()[:16]
    return state_dir() / f"{key}.json"


def load_state(session: str) -> dict:
    try:
        data = json.loads(state_path(session).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session: str, data: dict) -> None:
    folder = state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    state_path(session).write_text(json.dumps(data), encoding="utf-8")
    cutoff = time.time() - KEEP_DAYS * 86400
    for old in folder.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


def max_blocks() -> int:
    try:
        return max(1, int(os.environ.get("WORKSTATION_COORDINATOR_GUARD_MAX_BLOCKS", "2")))
    except ValueError:
        return 2


def strings(value) -> list[str]:
    """Every string inside a tool input, so the brief is found whatever its field is called."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def hold(state: dict, check: str, reason: str | None) -> str | None:
    """Count holds in a row per check; a passing check resets its count; past the limit, let it through."""
    counts = state.setdefault("holds", {})
    if not reason:
        counts.pop(check, None)
        return None
    if counts.get(check, 0) >= max_blocks():
        counts.pop(check, None)
        return None
    counts[check] = counts.get(check, 0) + 1
    return reason


def kit_reason() -> str:
    return (f"coordinator-guard ({DECISION}): this session is the project's coordinator, and the coordinator kit is "
            "not loaded in this session (or it was, before a compaction). Load it first: call the Skill tool with "
            "skill workstation-core:coordinator-kit, then follow its coordinator duties and send this again.")


def brief_reasons(text: str) -> list[str]:
    out = []
    if not MODE_WORDS.search(text):
        out.append("name each repo's branch mode in the brief (for example \"Repo: workstation, Mode: short-lived\"; "
                   "\"no repo\" for work outside a repo), read from repo-profile.json on main, so the thread ends "
                   "its replies with the right Mode line")
    if not LETTER.search(text):
        out.append("give the thread its own question letter (for example \"use question letter X\"), one that no "
                   "other open question or running thread uses (Question_Counter in the root STATE.md)")
    return out


def reply_lines(text: str) -> tuple[list[str], list[str]]:
    """(lines that say something waits on the owner with no link, open-question lines with no card link)."""
    waits, ids = [], []
    in_open = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if OPEN_HEAD.search(line) and not ID_LINE.match(line):
            in_open = True
            continue
        if in_open and SECTION_END.search(line):
            in_open = False
        has_link = bool(LINK.search(line))
        if WAITS.search(line) and not has_link and not MERGE_HEAD.match(line):
            waits.append(line)
        id_line = bool(ID_LINE.match(line))
        if id_line and not has_link and (in_open or CARD_WORD.search(line)):
            ids.append(line)
    return waits, ids


def short(lines: list[str], limit: int = 4) -> str:
    return "; ".join(f'"{ln[:120]}"' for ln in lines[:limit])


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    if not GUARDED.match(tool):
        return 0
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    if COORD_ONLY.match(tool):
        state["coordinator"] = True
    if not state.get("coordinator"):
        return 0
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    reason = hold(state, "kit", None if state.get("kit") else kit_reason())
    if not reason and tool.endswith("__start_thread"):
        missing = brief_reasons("\n".join(strings(data)))
        reason = hold(state, "brief", (f"coordinator-guard ({DECISION}): thread not started. Please "
                                       + "; and ".join(missing) + ". Then start it again.") if missing else None)
    if not reason and tool.endswith("__post_message"):
        waits, ids = reply_lines(str(data.get("text") or ""))
        parts = []
        if waits:
            parts.append("before saying something waits on the owner, check it live: a card that is still open, or "
                         "a PR only he can merge (repo rules), and link it on that line; if it does not really wait "
                         "on him, do it or send it back to the thread, and drop the claim. Lines: " + short(waits))
        if ids:
            parts.append("every open question from an unanswered card gets a link to its card on its line. Lines: "
                         + short(ids))
        reason = hold(state, "reply", (f"coordinator-guard ({DECISION}): message held (not shown). Please "
                                       + "; and ".join(parts) + ". Then send it again.") if parts else None)
    save_state(session, state)
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


def loads_kit(tool: str, data: dict) -> bool:
    if tool == "Skill":
        return KIT in " ".join(strings(data)).lower()
    if tool == "Read":
        path = str(data.get("file_path") or "").replace("\\", "/").lower()
        return path.endswith(f"/{KIT}/skill.md")
    return False


def run_post(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if loads_kit(tool, data):
        session = str(payload.get("session_id") or "")
        state = load_state(session)
        state.update(coordinator=True, kit=True)
        state.get("holds", {}).pop("kit", None)
        save_state(session, state)
    return 0


def reminder(kit: bool) -> str:
    first = "" if kit else ("Load the coordinator kit first (Skill tool, workstation-core:coordinator-kit); it is not "
                            "loaded in this session. ")
    return (f"coordinator-guard ({DECISION}): you are this project's coordinator. {first}This wake: check any thread "
            "report against the kit's report check before you pass it on (Mode line, close-out marks on a PR it "
            "opened or merged, \"waiting on you\" really true, copy-ready handoffs, card links) and send each miss "
            "back to the thread; check thread states and nudge quiet or wrongly blocked threads, resolve finished "
            "ones.")


def run_prompt(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    prompt = str(payload.get("prompt") or "")
    if re.search(rf"<command-name>/?[\w:-]*{KIT}</command-name>|skills/{KIT}\b", prompt):
        state.update(coordinator=True, kit=True)
        save_state(session, state)
    if not state.get("coordinator"):
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                             "additionalContext": reminder(bool(state.get("kit")))}}))
    return 0


def run_compact(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    if state.get("kit"):
        state["kit"] = False
        save_state(session, state)
    return 0


def main(argv: list[str]) -> int:
    if os.environ.get("WORKSTATION_COORDINATOR_GUARD", "").lower() == "off":
        return 0
    mode = argv[1] if len(argv) > 1 else ""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        run = {"pre": run_pre, "post": run_post, "prompt": run_prompt, "compact": run_compact}.get(mode)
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
