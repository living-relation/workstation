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
themselves load in every session as section 5 of the one-page rules (full text:
skills/coordinator-kit/references/coordinator.md).

A hold must never leave the owner with silence, so every hold is short-lived:
  - kit: in a coordinator session, start_thread, ask_decision and post_message are held until the coordinator-kit
    skill has been called in this session, at most WORKSTATION_COORDINATOR_GUARD_MAX_BLOCKS (default 2) times
    between compactions; after that the calls go through and only the wake reminder keeps asking. A Skill call
    counts even when it fails, and nothing is held when the skill file is missing from this plugin copy.
  - session-start (D-2026-12-27-main-chat-reads-the-repo-first): the same hold, with the same limit, also asks
    for the session-start skill, so a main chat reads the repo's goal, state and open items after every start and
    compaction instead of working from memory. Every Skill call for session-start, in any session, adds a line
    (when, which kind of chat, which repos) to status-board/ws-session-starts.json in the project's shared files
    (no shared files: the temp folder), newest last, 40 kept; the session scan prints the last one.
  - wait: an ask_decision that asks the owner whether something should wait ("should X wait until ...?") is held
    once; sent again unchanged it goes through.
  - brief: a start_thread whose brief has text but names no branch mode (short-lived, integration, no-git,
    "Mode: not set", "no repo") or no question letter is held once; sent again, it goes through. A thread started
    with no brief text (straight on the owner's message) is never held. Either way the guard notes that the thread
    still needs them and reminds the coordinator (on that call and on the next wakes) until a message_thread
    carries both.
  - reply: a post_message line that says something waits on the owner with no link (to the open card or the PR)
    is held once; sent again, it goes through. Lines that say something does not wait on him are skipped. Open
    questions are not checked here: the ask-guard hook holds, on every surface including this one, a reply whose open
    text-only questions are not written out in full, a second card and a repeated card
    (D-2026-12-26-cards-once-text-repeats); this guard no longer asks for card links in their place.
  - drift (D-2026-12-27-new-work-names-its-goal-line): a start_thread with a written brief, or a message_thread that
    gives a go-ahead or adds work ("go ahead", "yes, do", "also fix"), is held until it carries a line
    `Serves: <finish-list ID>`, `Serves: parked` or `Serves: owner's ask ...`; at most DRIFT_HOLDS (2) times in a
    row, then it goes through. The hold prints the goal and the finish list. Never held: a call with one of the
    owner's messages attached (his own ask is always in scope), a thread started with no brief text, a
    message_thread with no go-ahead words. No goal file, or one with no finish list: no hold, the wake reminder
    asks for one. The goal and finish list are read from GOAL.md on the trunk of each repo at the session's folder (the
    folder itself or clones one level below) and from the copies in the project's shared files
    (status-board/goal-<repo>.md, or status-board/goal.md for a project with no repo); the newer one wins.
prompt: in every session that has a repo checkout and the project's shared files, copies each repo's trunk GOAL.md
  to status-board/goal-<repo>.md when the trunk's is newer (at most every 30 minutes), so a main chat with no
  checkout can read it. In a coordinator session, also adds one short reminder to each wake: check each thread report against the kit's
  report check, send misses back, keep threads moving. Loading the kit through its slash command counts. On the
  first wake and every GOAL_EVERY (10) wakes it prints the goal and finish list and asks which running threads
  serve no line.
  A wake that carries a tapped card (reason="decision-chosen") adds: save his answer in the repo this turn.
compact: forgets that the kit was loaded and that session-start ran (their text left the context); the session stays marked as the coordinator.

Storage: one small file per session in the temp folder (workstation-coordinator/<session>.json); files older than
14 days are removed. Never in a repo; the only other file written is the goal copy in the shared files. Fails open: any error is exit 0 with no output.
Off switch for the owner only: WORKSTATION_COORDINATOR_GUARD=off.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = "coordinator-kit"
START = "session-start"
STARTED = "D-2026-12-27-main-chat-reads-the-repo-first"
STARTS_NAME = "ws-session-starts.json"
STARTS_KEPT = 40
CHOSEN = re.compile(r"<wake\b[^>]*\breason=\"decision-chosen\"")
SHOULD_WAIT = re.compile(
    r"\b(?:should|shall|can|could|may|do you want|would you like|ok(?:ay)?|fine)\b[^.?!\n]{0,120}"
    r"\b(?:wait|hold off|be held|later|defer(?:red)?|postponed?|put off|paused?|parked?|on hold|after (?:that|this))\b"
    r"[^.!\n]{0,80}\?", re.I)
KIT_FILE = Path(__file__).resolve().parents[1] / "skills" / KIT / "SKILL.md"
START_FILE = Path(__file__).resolve().parents[1] / "skills" / START / "SKILL.md"
DECISION = "D-2026-12-22-coordinator-duties"
KEEP_DAYS = 14
OWED_WAKES = 3
EMPTY_BRIEF = 80
COORD_ONLY = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision)$")
GUARDED = re.compile(r"^mcp__hearthbot__(start_thread|ask_decision|post_message|message_thread)$")
MODE_WORDS = re.compile(r"\b(short-lived|integration|no-git)\b|\bmode\s*[:=]?\s*(not set|none)\b|\bno repo\b", re.I)
LETTER = re.compile(r"(?i:\bletter)\s*[:=]?\s*[\"'`*(]*([A-Z])(?![A-Za-z])|\b[A-Z]1\b")
WAITS = re.compile(r"\b(waiting|waits|wait|blocked|held|stuck)\s+(on|for)\s+(you|your|dan)\b"
                   r"|\bneeds?\s+(you\b|your\s+(yes|go|go-ahead|merge|answer|approval|ok|reply|input|pick)\b)", re.I)
NEGATED = re.compile(r"\b(not|no|nothing|none|never|without)\b|n['’]t\b", re.I)
MERGE_HEAD = re.compile(r"^\W*(?:waiting for your merge|merge now)\W*$", re.I)
LINK = re.compile(r"\]\(|https?://|#cmsg_")
ID_LINE = re.compile(r"^[\s>*_\-•·❓]*([A-Z]\d{1,2})\b(?!\.\d)")
LABEL_KEY = re.compile(r"title|name|model|effort|(^|_)ids?$", re.I)
DRIFT = "D-2026-12-27-new-work-names-its-goal-line"
GOAL_NAME = "GOAL.md"
DRIFT_HOLDS = 2
GOAL_EVERY = 10
SYNC_SECONDS = 1800
OWNER_KEY = re.compile(r"message_ids?$", re.I)
SERVES = re.compile(r"(?i)\bserves\**\s*:\s*\**\s*([^\n]+)")
_DO = r"(?:do|go|fix|add|change|update|edit|make|build|run|start|take|test|check|cover|include|handle|also)"
GRANT = re.compile(
    r"\b(?:go ahead|go for it|green light|approved?)\b"
    rf"|\b(?:yes|yep|ok|okay|sure|agreed|good idea|sounds good|fine)\b[\s,.!:;-]+(?:please\s+)?(?:and\s+)?{_DO}\b"
    rf"|\balso\s+(?:please\s+)?{_DO}\b|\bwhile you(?:'re|’re| are) (?:at it|there|in there)\b"
    r"|\b(?:new|extra|another|one more) (?:task|job|piece of work|thing)\b", re.I)
GOAL_LINE = re.compile(r"(?im)^[\s>*_\-]*goal\**\s*:\s*\**\s*(\S.*?)\s*$")
FINISH_LINE = re.compile(r"(?m)^\s*[-*]\s*(\[[ xX]\]\s*)?\**([A-Z]{1,2}\d{1,2})\b\**[:.)\s]\s*(\S.*?)\s*$")
ITEM_ID = re.compile(r"\b[A-Z]{1,2}\d{1,2}\b")
STAMP = re.compile(r"^<!-- copy of (.+?) GOAL\.md on its trunk, changed (\d+)\b")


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


def starts_file() -> Path:
    """Where each run of session-start is noted: the project's shared files, else this machine's temp folder."""
    named = os.environ.get("WORKSTATION_SESSION_STARTS")
    return Path(named) if named else (shared_board() or state_dir()) / STARTS_NAME


def note_start(state: dict, cwd: str) -> None:
    """One line per session-start run (when, which kind of chat, which repos), so "when did it last run?" has a
    file to answer it. Newest last; the oldest fall off."""
    path = starts_file()
    try:
        runs = json.loads(path.read_text(encoding="utf-8")).get("runs", [])
    except (OSError, ValueError, AttributeError):
        runs = []
    runs.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "who": "main chat" if state.get("coordinator") else "chat or thread",
                 "repos": [r.name for r in checkouts(cwd) if (r / ".git").exists()]})
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"runs": runs[-STARTS_KEPT:]}, indent=1), encoding="utf-8")
    except OSError:
        pass


def kit_reason(state: dict) -> str | None:
    """Ask for the kit and for session-start a few times per session (or per compaction), then stop holding."""
    need = [] if state.get("kit") or not KIT_FILE.is_file() else [f"workstation-core:{KIT}"]
    if not state.get("started") and START_FILE.is_file():
        need.append(f"workstation-core:{START}")
    if not need or state.get("kit_holds", 0) >= max_blocks():
        return None
    state["kit_holds"] = state.get("kit_holds", 0) + 1
    which = DECISION if KIT in need[0] else STARTED
    return (f"coordinator-guard ({which}): this session is the project's coordinator, and since it started (or since "
            f"the last compaction) it has not run: {' and '.join(need)}. Call the Skill tool for each first; "
            "session-start reads the repo's goal, state and open items, so nothing is worked from memory (no repo "
            "checkout here: its main-chat steps say how). Then send this again. "
            "If a skill will not load, send this again anyway: it goes through.")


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


def reply_lines(text: str) -> list[str]:
    """Lines that say something waits on the owner with no link. Open questions are the ask-guard hook's to check
    (D-2026-12-26-cards-once-text-repeats), so a question line is never asked for a card link here."""
    waits = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or ID_LINE.match(line):
            continue
        if WAITS.search(line) and not LINK.search(line) and not NEGATED.search(line) and not MERGE_HEAD.match(line):
            waits.append(line)
    return waits


def short(lines: list[str], limit: int = 4) -> str:
    return "; ".join(f'"{ln[:120]}"' for ln in lines[:limit])


def emit(decision: str | None, text: str) -> None:
    out = {"hookEventName": "PreToolUse"}
    if decision:
        out.update(permissionDecision=decision, permissionDecisionReason=text)
    else:
        out["additionalContext"] = text
    print(json.dumps({"hookSpecificOutput": out}))


def shared_board() -> Path | None:
    folder = Path(os.environ.get("WORKSTATION_SHARED_FILES") or "/mnt/project-files")
    return folder / "status-board" if folder.is_dir() else None


def git(repo: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=5)
        return proc.stdout if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def trunk_goal(repo: Path) -> tuple[str, int]:
    """(text, time of its last change) of GOAL.md on the repo's trunk as this clone last fetched it; a branch's
    own edit does not count until it is merged. A folder that is not a git clone: the file itself."""
    base = "main"
    try:
        base = str(json.loads((repo / "repo-profile.json").read_text(encoding="utf-8")).get("base_branch") or base)
    except (OSError, ValueError, AttributeError):
        pass
    for ref in (f"origin/{base}", "origin/HEAD"):
        text = git(repo, "show", f"{ref}:{GOAL_NAME}")
        if text.strip():
            stamp = git(repo, "log", "-1", "--format=%ct", ref, "--", GOAL_NAME).strip()
            return text, int(stamp) if stamp.isdigit() else 0
    if not (repo / ".git").exists():
        try:
            return (repo / GOAL_NAME).read_text(encoding="utf-8"), int((repo / GOAL_NAME).stat().st_mtime)
        except OSError:
            pass
    return "", 0


def checkouts(cwd: str) -> list[Path]:
    """The session's folder and the clones one level below it (a cloud session holds its repos side by side)."""
    here = Path(cwd or os.getcwd())
    try:
        below = sorted(p for p in here.iterdir() if p.is_dir() and not p.name.startswith("."))[:40]
    except OSError:
        below = []
    return [p for p in [here, *below] if (p / ".git").exists() or (p / GOAL_NAME).is_file()]


def goal_sources(cwd: str) -> dict[str, tuple[str, int]]:
    """Goal file text by repo name: the trunk's in each checkout, or the shared copy when that one is newer."""
    found: dict[str, tuple[str, int]] = {}
    for repo in checkouts(cwd):
        text, stamp = trunk_goal(repo)
        if text.strip():
            found[repo.name] = (text, stamp)
    board = shared_board()
    for copy in sorted(board.glob("goal*.md")) if board else []:
        try:
            text = copy.read_text(encoding="utf-8")
        except OSError:
            continue
        mark = STAMP.match(text)
        name, stamp = (mark.group(1), int(mark.group(2))) if mark else (copy.stem, int(copy.stat().st_mtime))
        if text.strip() and (name not in found or stamp > found[name][1]):
            found[name] = (text, stamp)
    return found


def sync_goal_copies(state: dict, cwd: str) -> bool:
    """Copy each checkout's trunk GOAL.md into the shared files when it is newer than the copy there. True when the
    time of this try was noted in the state (so the caller saves it)."""
    board = shared_board()
    if not board or time.time() - float(state.get("goal_sync", 0)) < SYNC_SECONDS:
        return False
    state["goal_sync"] = time.time()
    for repo in checkouts(cwd):
        if not (repo / ".git").exists():
            continue
        text, stamp = trunk_goal(repo)
        if not text.strip():
            continue
        copy = board / f"goal-{repo.name}.md"
        try:
            old = STAMP.match(copy.read_text(encoding="utf-8")) if copy.is_file() else None
            if old and int(old.group(2)) >= stamp:
                continue
            board.mkdir(parents=True, exist_ok=True)
            copy.write_text(f"<!-- copy of {repo.name} GOAL.md on its trunk, changed {stamp}; written by the "
                            f"workstation-core coordinator guard, do not edit: change the repo's file -->\n{text}",
                            encoding="utf-8")
        except (OSError, ValueError):
            pass
    return True


def read_goal(cwd: str) -> tuple[list[str], dict[str, str]]:
    """(goal lines, open finish-list lines by ID) over every goal file found. A ticked line ([x]) is done."""
    goals, items = [], {}
    sources = goal_sources(cwd)
    for name, (text, _) in sorted(sources.items()):
        line = GOAL_LINE.search(text)
        if line:
            goals.append(line.group(1) if len(sources) == 1 else f"{line.group(1)} ({name})")
        for done, item, words in FINISH_LINE.findall(text):
            if "x" not in done.lower():
                items.setdefault(item, words)
    return goals, items


def goal_words(goals: list[str], items: dict[str, str]) -> str:
    listed = "; ".join(f"{k} {v[:140]}" for k, v in items.items()) or "none written yet"
    return f"Goal: {' / '.join(goals) or 'not written yet'}. Finish list: {listed}."


NO_GOAL = (f"coordinator-guard ({DRIFT}): this project has no goal file with a finish list yet, so new work cannot be "
           f"checked against it. Write one from the owner's own words (his last confirmed goal and the to-do list he "
           f"named; do not ask him for it): `{GOAL_NAME}` at the repo root through a thread's PR, or "
           "status-board/goal.md in the project's shared files when the project has no repo. Shape: a line "
           "`Goal: <one line>`, then `## Finish list` with lines `- F1: <what must be true to be finished>`. "
           "Tick a line (`- [x] F1: ...`) when it is done.")


def check_drift(state: dict, name: str, data: dict, cwd: str) -> tuple[str | None, str | None]:
    """(hold reason, reminder) for a start_thread or message_thread that hands out new work."""
    if any(v for k, v in data.items() if OWNER_KEY.search(str(k))):
        return None, None  # the owner's own message is attached: his ask is always in scope
    text = "\n".join(prose(data))
    if (name == "start_thread" and len(text) < EMPTY_BRIEF) or (name == "message_thread" and not GRANT.search(text)):
        return None, None
    goals, items = read_goal(cwd)
    if not items:  # no goal file or no finish list yet: the wake reminder asks for one, nothing is held
        return None, None
    serves = SERVES.search(text)
    value = serves.group(1) if serves else ""
    named = [i for i in ITEM_ID.findall(value) if i in items]
    if named or re.search(r"\bparked\b", value, re.I) or (re.search(r"\bowner\b", value, re.I) and len(value) > 20):
        state["drift_holds"] = 0
        return None, None
    if int(state.get("drift_holds", 0)) >= DRIFT_HOLDS:  # never a dead end: asked twice, then it goes through
        state["drift_holds"] = 0
        return None, f"coordinator-guard ({DRIFT}): sent without a `Serves:` line. " + goal_words(goals, items)
    state["drift_holds"] = int(state.get("drift_holds", 0)) + 1
    wrong = f" `Serves: {value[:60]}` names no open line of that list." if serves else ""
    return (f"coordinator-guard ({DRIFT}): not sent. This hands a thread new work and does not say which line of the "
            f"project's finish list it serves.{wrong} {goal_words(goals, items)} "
            "Serves a line: add a line `Serves: <ID>` and send it again. The owner asked for it in his own words: "
            "attach his message, or add `Serves: owner's ask` with his words and when he said them. Serves no line "
            "(it only follows from the last step, or a thread proposed it): do not hand it out; add one dated line "
            "to BACKLOG.md and tell the thread it is parked (`Serves: parked`). Do not ask the owner about this "
            "hold."), None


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
    waits = reply_lines(str(data.get("text") or ""))
    reason = None
    if waits:
        reason = (f"coordinator-guard ({DECISION}): message held (not shown yet). Please check it live before saying "
                  "something waits on the owner: a card that is still open (posted once, not repeated), "
                  "or a PR only he can merge (repo rules) that is ready now, linked under Merge now; if it "
                  "does not really wait on him, do it or send it back to the thread, and drop the claim. Lines: "
                  + short(waits) + ". If it is right as written, send it again unchanged: it goes through.")
    return hold_once(state, "reply", reason)


def check_wait_question(state: dict, data: dict) -> str | None:
    """Hold once a card that asks the owner whether something should wait."""
    asked = SHOULD_WAIT.search("\n".join(strings(data)))
    reason = None
    if asked:
        reason = (f"coordinator-guard ({STARTED}): card held (not shown yet). It asks the owner whether something "
                  f"should wait: \"{asked.group(0)[:160]}\". What he asked for does not wait and is not asked "
                  "about: do it. What he did not ask for is parked in BACKLOG.md without a question. Only when two "
                  "of his own asks cannot both go first is the order his to pick: then send this again unchanged, "
                  "it goes through.")
    return hold_once(state, "wait", reason)


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    session = str(payload.get("session_id") or "")
    if tool == "Skill":
        asked = " ".join(strings(data)).lower()
        if KIT in asked or START in asked:  # an attempt counts, so a broken skill never blocks
            state = load_state(session)
            if KIT in asked:
                state.update(coordinator=True, kit=True)
            else:
                state["started"] = time.time()
                note_start(state, str(payload.get("cwd") or ""))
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
    if not reason and name in ("start_thread", "message_thread"):
        reason, more = check_drift(state, name, data, str(payload.get("cwd") or ""))
        note = " ".join(t for t in (note, more) if t) or None
    if not reason and name == "post_message":
        reason = check_reply(state, data)
    if not reason and name == "ask_decision":
        reason = check_wait_question(state, data)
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
    if not state.get("started") and START_FILE.is_file():
        first += (f"Run session-start (Skill tool, workstation-core:{START}; {STARTED}): it has not run in this "
                  "chat since it started or was last compacted. ")
    owed = int(state.get("owed", 0))
    last = f" {owed} thread(s) you started still lack a branch mode or question letter: send them." if owed else ""
    return (f"coordinator-guard ({DECISION}): you are this project's coordinator. {first}This wake: check any thread "
            "report against the kit's report check before you pass it on (Mode line, close-out marks on a PR it "
            "opened or merged, \"waiting on you\" really true, handoffs sent on directly, its questions sent to you "
            "and queued, not posted by the thread) "
            "and send each miss back to the thread; check thread states and nudge quiet or wrongly blocked threads, "
            "resolve finished ones. Send handoffs and plugin-problem blocks to the other project's main chat yourself "
            "(resolve_project_session, then send_message), never through the owner "
            "(D-2026-12-23-direct-project-handoffs). Post to the owner only at a milestone or when something needs "
            "him, never a list of running or waiting threads (D-2026-12-23-owner-action-replies). One question card "
            "at a time, posted once and never repeated; the rest wait in the open-questions file "
            "(D-2026-12-26-cards-once-text-repeats)." + last)


def run_prompt(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    state = load_state(session)
    prompt = str(payload.get("prompt") or "")
    if re.search(rf"<command-name>/?[\w:-]*{KIT}</command-name>|^\s*/[\w:-]*{KIT}\b", prompt):
        state.update(coordinator=True, kit=True)
    cwd = str(payload.get("cwd") or "")
    if re.search(rf"<command-name>/?[\w:-]*{START}</command-name>|^\s*/[\w:-]*{START}\b", prompt):
        state["started"] = time.time()
        note_start(state, cwd)
        save_state(session, state)
    synced = sync_goal_copies(state, cwd)
    if not state.get("coordinator"):
        if synced:
            save_state(session, state)
        return 0
    text = reminder(state)
    if CHOSEN.search(prompt):
        text += (f" The owner just answered a card ({STARTED}): his answer is saved in the repo this turn, not only in "
                 "memory or project files. Send it to the thread that owns the work (or one repo thread) to write "
                 "into DECISIONS or the rules and to take out of the open-questions file, and keep the thread's "
                 "name or the commit to show when asked.")
    state["wakes"] = int(state.get("wakes", 0)) + 1
    if state["wakes"] % GOAL_EVERY == 1:
        goals, items = read_goal(cwd)
        text += (f" Scope check ({DRIFT}): {goal_words(goals, items)} Which running threads serve no line of it? "
                 "Park those: one dated BACKLOG.md line each, tell the thread, no post to the owner about it."
                 if items else " " + NO_GOAL)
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
    if state.get("kit") or state.get("kit_holds") or state.get("started"):
        state.update(kit=False, kit_holds=0, started=0)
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
