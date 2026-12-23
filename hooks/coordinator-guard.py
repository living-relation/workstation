#!/usr/bin/env python3
"""coordinator-guard: the coordinator follows its duties in every project (D-2026-12-22-coordinator-duties).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/coordinator-guard.py pre      < PreToolUse payload   (Skill; mcp__hearthbot__ start_thread,
                                                                      ask_decision, post_message, message_thread)
    python hooks/coordinator-guard.py prompt   < UserPromptSubmit payload (a reminder on each coordinator wake)
    python hooks/coordinator-guard.py compact  < SessionStart payload (compact, clear: the kit must be loaded again)

Why: a claude.ai project's main chat is the coordinator, and nothing made it load the coordinator kit or check the
threads' work; the owner found rules slipping with no one fixing them. The main chat and its threads have the same
environment, so a hook cannot tell them apart at session start. Only the main chat has the start_thread and
ask_decision tools, so the first call of either marks the session as the coordinator; a Skill call for
coordinator-kit marks it too (any surface, such as a Claude Code chat the owner made coordinator). The duties
themselves load in every session through the rules (memory/templates/coordinator.md, rules-inject part 3).

A hold must never leave the owner with silence, so every hold is short-lived:
  - kit: in a coordinator session, start_thread, ask_decision and post_message are held until the coordinator-kit
    skill has been called in this session, at most WORKSTATION_COORDINATOR_GUARD_MAX_BLOCKS (default 2) times
    between compactions; after that the calls go through and only the wake reminder keeps asking. A Skill call
    counts even when it fails, and nothing is held when the skill file is missing from this plugin copy.
  - brief: a start_thread whose brief has text but names no branch mode (short-lived, integration, no-git,
    "Mode: not set", "no repo") or no question letter is held once; sent again, it goes through. A thread started
    with no brief text (straight on the owner's message) is never held. Either way the guard notes that the thread
    still needs them and reminds the coordinator (on that call and on the next wakes) until a message_thread
    carries both.
  - reply: a post_message line that says something waits on the owner with no link (to the open card or the PR),
    or an open-question line with no link to its card, is held once; sent again, it goes through. Lines that say
    something does not wait on him are skipped, and so is a question whose card this session posted in the last
    15 minutes or that goes out on the same message.
prompt: in a coordinator session, adds one short reminder to each wake: check each thread report against the kit's
  report check, send misses back, keep threads moving. Loading the kit through its slash command counts.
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
KIT_FILE = Path(__file__).resolve().parents[1] / "skills" / KIT / "SKILL.md"
DECISION = "D-2026-12-22-coordinator-duties"
KEEP_DAYS = 14
CARD_FRESH_S = 15 * 60
OWED_WAKES = 3
EMPTY_BRIEF = 80
COORD_ONLY = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision)$")
GUARDED = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision|post_message|message_thread)$")
MODE_WORDS = re.compile(r"\b(short-lived|integration|no-git)\b|\bmode\s*[:=]?\s*(not set|none)\b|\bno repo\b", re.I)
LETTER = re.compile(r"(?i:\bletter)\s*[:=]?\s*[\"'`*(]*([A-Z])(?![A-Za-z])|\b[A-Z]1\b")
WAITS = re.compile(r"\b(waiting|waits|wait|blocked|held|stuck)\s+(on|for)\s+(you|your|dan)\b"
                   r"|\bneeds?\s+(you\b|your\s+(yes|go|go-ahead|merge|answer|approval|ok|reply|input|pick)\b)", re.I)
NEGATED = re.compile(r"\b(not|no|nothing|none|never|without)\b|n['’]t\b", re.I)
MERGE_HEAD = re.compile(r"^\W*waiting for your merge\W*$", re.I)
LINK = re.compile(r"\]\(|https?://|#cmsg_")
OPEN_HEAD = re.compile(r"open questions?", re.I)
ID_LINE = re.compile(r"^[\s>*_\-•·❓]*([A-Z]\d{1,2})\b(?!\.\d)")
CARD_WORD = re.compile(r"\bcard\b", re.I)
CARD_KEY = re.compile(r"card|decision|widget", re.I)
LABEL_KEY = re.compile(r"title|name|model|effort|(^|_)ids?$", re.I)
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


def prose(value, key: str = "") -> list[str]:
    """The brief's own words: strings with spaces, leaving out titles, names and ids."""
    if isinstance(value, str):
        return [value] if (" " in value.strip() and not LABEL_KEY.search(key)) else []
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in prose(v, str(k))]
    if isinstance(value, list):
        return [s for v in value for s in prose(v, key)]
    return []


def hold_once(state: dict, check: str, reason: str | None) -> str | None:
    """Hold a call once; the same miss sent again goes through. A clean call resets the check."""
    held = state.setdefault("held", {})
    if not reason or held.get(check):
        held.pop(check, None)
        return None
    held[check] = True
    return reason


def kit_reason(state: dict) -> str | None:
    """Ask for the kit a few times per session (or per compaction), then stop holding."""
    if state.get("kit") or not KIT_FILE.is_file() or state.get("kit_holds", 0) >= max_blocks():
        return None
    state["kit_holds"] = state.get("kit_holds", 0) + 1
    return (f"coordinator-guard ({DECISION}): this session is the project's coordinator, and the coordinator kit is "
            "not loaded in this session (or it was, before a compaction). Load it first: call the Skill tool with "
            "skill workstation-core:coordinator-kit, then follow its coordinator duties and send this again. "
            "If the skill will not load, send this again anyway: it goes through.")


def brief_missing(text: str) -> list[str]:
    out = []
    if not MODE_WORDS.search(text):
        out.append("each repo's branch mode (for example \"Repo: workstation, Mode: short-lived\", read from "
                   "repo-profile.json on main; \"Mode: not set\" when the repo has none saved, \"no repo\" for work "
                   "outside a repo)")
    if not LETTER.search(text):
        out.append("the thread's own question letter (for example \"use question letter X\"), one that no other "
                   "open question or running thread uses")
    return out


def reply_lines(text: str, carded: set[str]) -> tuple[list[str], list[str]]:
    """(lines that say something waits on the owner with no link, open-question lines with no card link)."""
    waits, ids = [], []
    in_open = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        found = ID_LINE.match(line)
        if OPEN_HEAD.search(line) and not found:
            in_open = True
            continue
        if in_open and SECTION_END.search(line):
            in_open = False
        has_link = bool(LINK.search(line))
        if WAITS.search(line) and not has_link and not NEGATED.search(line) and not MERGE_HEAD.match(line):
            waits.append(line)
        if found and not has_link and found.group(1) not in carded and (in_open or CARD_WORD.search(line)):
            ids.append(line)
    return waits, ids


def short(lines: list[str], limit: int = 4) -> str:
    return "; ".join(f'"{ln[:120]}"' for ln in lines[:limit])


def fresh_cards(state: dict) -> set[str]:
    now = time.time()
    cards = {k: v for k, v in (state.get("cards") or {}).items() if now - float(v) < CARD_FRESH_S}
    state["cards"] = cards
    return set(cards)


def emit(decision: str | None, text: str) -> None:
    out = {"hookEventName": "PreToolUse"}
    if decision:
        out.update(permissionDecision=decision, permissionDecisionReason=text)
    else:
        out["additionalContext"] = text
    print(json.dumps({"hookSpecificOutput": out}))


def check_brief(state: dict, data: dict) -> tuple[str | None, str | None]:
    """(hold reason, reminder) for a start_thread call."""
    missing = brief_missing("\n".join(strings(data)))
    if not missing:
        return None, None
    ask = "; and ".join(missing)
    if len(" ".join(prose(data))) >= EMPTY_BRIEF:
        reason = hold_once(state, "brief", f"coordinator-guard ({DECISION}): thread not started. The brief does not "
                           f"name {ask}. Add them and start it again; or start it again as it is and send them in "
                           "your next message to the thread.")
        if reason:
            return reason, None
    state["owed"] = int(state.get("owed", 0)) + 1
    state["owed_wakes"] = 0
    return None, (f"coordinator-guard ({DECISION}): thread started, but it has not been told {ask}. Send them now "
                  "with message_thread.")


def check_reply(state: dict, data: dict) -> str | None:
    carded = fresh_cards(state)
    waits, ids = reply_lines(str(data.get("text") or ""), carded)
    if any(CARD_KEY.search(str(k)) and v for k, v in data.items()):
        ids = []  # the card goes out on this same message
    parts = []
    if waits:
        parts.append("before saying something waits on the owner, check it live: a card that is still open, or a PR "
                     "only he can merge (repo rules), and link it on that line; if it does not really wait on him, "
                     "do it or send it back to the thread, and drop the claim. Lines: " + short(waits))
    if ids:
        parts.append("give every open question from an unanswered card a link to its card on its line (post the "
                     "card first if it is new). Lines: " + short(ids))
    return hold_once(state, "reply", (f"coordinator-guard ({DECISION}): message held (not shown yet). Please "
                                      + "; and ".join(parts) + ". If it is right as written, send it again "
                                      "unchanged: it goes through.") if parts else None)


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    session = str(payload.get("session_id") or "")
    if tool == "Skill":
        if KIT in " ".join(strings(data)).lower():  # an attempt counts, so a broken skill never blocks
            state = load_state(session)
            state.update(coordinator=True, kit=True)
            save_state(session, state)
        return 0
    if not GUARDED.match(tool):
        return 0
    state = load_state(session)
    if COORD_ONLY.match(tool):
        state["coordinator"] = True
    if not state.get("coordinator"):
        return 0
    name = tool.rsplit("__", 1)[-1]
    reason = note = None
    if name == "message_thread":
        if state.get("owed") and not brief_missing("\n".join(strings(data))):
            state["owed"] = int(state["owed"]) - 1
    else:
        reason = kit_reason(state)
    if not reason and name == "start_thread":
        reason, note = check_brief(state, data)
    if not reason and name == "post_message":
        reason = check_reply(state, data)
    if not reason and name == "ask_decision":
        found = ID_LINE.match(" ".join(strings(data)).strip())
        if found:
            state.setdefault("cards", {})[found.group(1)] = time.time()
    save_state(session, state)
    if reason:
        emit("deny", reason)
    elif note:
        emit(None, note)
    return 0


def reminder(state: dict) -> str:
    first = "" if state.get("kit") or not KIT_FILE.is_file() else (
        "Load the coordinator kit first (Skill tool, workstation-core:coordinator-kit); it is not loaded in this "
        "session. ")
    owed = int(state.get("owed", 0))
    last = f" {owed} thread(s) you started still lack a branch mode or question letter: send them." if owed else ""
    return (f"coordinator-guard ({DECISION}): you are this project's coordinator. {first}This wake: check any thread "
            "report against the kit's report check before you pass it on (Mode line, close-out marks on a PR it "
            "opened or merged, \"waiting on you\" really true, copy-ready handoffs, card links) and send each miss "
            "back to the thread; check thread states and nudge quiet or wrongly blocked threads, resolve finished "
            "ones." + last)


def run_prompt(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    prompt = str(payload.get("prompt") or "")
    if re.search(rf"<command-name>/?[\w:-]*{KIT}</command-name>|^\s*/[\w:-]*{KIT}\b", prompt):
        state.update(coordinator=True, kit=True)
    if not state.get("coordinator"):
        return 0
    text = reminder(state)
    if state.get("owed"):
        state["owed_wakes"] = int(state.get("owed_wakes", 0)) + 1
        if state["owed_wakes"] >= OWED_WAKES:  # said it three times: stop repeating
            state.update(owed=0, owed_wakes=0)
    save_state(session, state)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
    return 0


def run_compact(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    if state.get("kit") or state.get("kit_holds"):
        state.update(kit=False, kit_holds=0)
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
        run = {"pre": run_pre, "prompt": run_prompt, "compact": run_compact}.get(mode)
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
