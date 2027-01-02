#!/usr/bin/env python3
"""concise-guard: concise mode holds from the first reply to the last, once the owner turned it on
(D-2026-12-27-concise-mode-holds).

Rule text wears off in a long session; this hook does not. It acts only where concise mode is on:
  prompt  UserPromptSubmit: turns the mode on or off from the owner's own words, notes whether he asked for
          detail, and adds one reminder line to every message while the mode is on.
  pre     PreToolUse Skill and mcp__hearthbot__post_message|reply: a Skill call for the concise skill turns
          the mode on for the session; a post to the owner that is too long, lists too much, is full of code
          names or is one more progress post is held before it goes out (twice in a row at most).
  stop    Stop: where the reply is plain text (Claude Code, Cursor) it has already been shown, so a long one
          is only noted and named in the next reminder.
  start   SessionStart: the reminder again, so the mode survives a compaction or a resume.
By hand: `on|off [--standing]`, `status`, `check <file>...` (measures saved replies, changes nothing).

On or off is decided in this order: the session (the concise skill was called, or the owner said "concise mode",
"concise on", "/concise", "concise off", "normal mode"), then the standing answer (the claude.ai project's
shared files, then this PC), then the owner's own CLAUDE.md line "Follow its concise skill from your first
reply". None of them: off, and this hook does nothing.

Fails open. Off switch for the owner: WORKSTATION_CONCISE_GUARD=off.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

WORDS = 120          # words in a reply, outside its question block and its last lines
DETAIL_WORDS = 200   # when the owner's message asked for detail, an explanation or a summary
BULLETS = 15
JARGON = 3           # this many different code names in one reply
HOLDS = 2            # holds in a row; the next try goes through, so a reply is never stuck
STATE_DAYS = 14
MARK_OWNER = "workstation-core"
MARK_NAME = "ws-concise.json"

OFF = re.compile(r"\bconcise(\s+mode)?\s+(is\s+|stays\s+)?off\b|\bturn(ing)?\s+(off\s+concise|concise(\s+mode)?\s+off)\b"
                 r"|\b(stop|end|leave|exit)\s+concise\b|\bnormal\s+mode\b", re.I)
ON = re.compile(r"(^|\s)/[\w:-]*concise\b|<command-name>/?[\w:-]*concise</command-name>|\bconcise\s+mode\b"
                r"|\bconcise\s+on\b", re.I)
STANDING = re.compile(r"\b(always|persist\w*|every\s+(chat|thread|reply|time|session|project)|all\s+the\s+time"
                      r"|from\s+now\s+on|stays?\s+on|keep\s+it\s+on|by\s+default|everywhere|for\s+good)\b", re.I)
DETAIL = re.compile(r"\b(explain\w*|more\s+detail\w*|in\s+detail|detailed|elaborate|walk\s+me\s+through"
                    r"|step\s+by\s+step|summar\w+|restate|in\s+depth|thorough\w*|tell\s+me\s+more|expand"
                    r"|full\s+(list|report|answer|text|explanation|version)|long(er)?\s+(answer|version|reply)"
                    r"|(a|the)\s+table|how\s+(do|does|did|is|are)\b.{0,60}\b(work|relate)\w*)\b", re.I)
OWNER_LINE = re.compile(r"concise skill from (your|the) first reply", re.I)
HUMAN = re.compile(r"<message\b[^>]*\bfrom=\"human\"[^>]*>(.*?)</message>|<cited\b[^>]*\bauthor=\"user\"[^>]*>(.*?)</cited>",
                   re.S)
MACHINE = re.compile(r"<wake\b|<coordinator-relay>|<relay\b|<task-notification>|<system-note>|<cross-session-message\b"
                     r"|<system-reminder>|\[SYSTEM NOTIFICATION")
POST = re.compile(r"^mcp__hearthbot__(post_message|reply)$")
SKILL = re.compile(r"(^|:)concise$")

WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’./%°-]*")
FENCE = re.compile(r"^\s*(```|~~~)")
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"https?://\S+")
TRAILER = re.compile(r"^\W*(mode|checked|(hb|ws) updated|state|open questions:\s*none|still open)\b", re.I)
QUESTION_HEAD = re.compile(r"^\W*open questions?\b(?!:?\s*none)|^\s*❓", re.I)
SECTION_HEAD = re.compile(r"^\s*(?:#{1,6}\s|\*\*[^*]+\*\*\s*:?\s*$|(?!⭐|❓)[^\w\s*_`>#\[(\"'•·-]|mode\s*:)", re.I)
ID_START = re.compile(r"^\W*[A-Z]\d{1,2}\b")
CHOICE = re.compile(r"(^|\s)a\)\s")
BULLET = re.compile(r"^\s*([-*•]|\d+[.)])\s+\S")
FILE = re.compile(r"(?<![\w/])[\w.\\/-]*\w\.(?:py|ps1|psm1|sh|cmd|json|ya?ml|toml|mdc?|js|tsx?|cs|cpp|sql)\b")
HASH = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
CODE_NAME = re.compile(r"\b[A-Za-z]\w*\(\)|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


# ---------- what is stored ----------

def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))


def shared_files() -> Path | None:
    folder = Path(os.environ.get("WORKSTATION_SHARED_FILES") or "/mnt/project-files")
    return folder if folder.is_dir() else None


def state_path(session: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session or "no-session")[:120]
    return Path(tempfile.gettempdir()) / "workstation-concise" / f"{safe}.json"


def load_state(session: str) -> dict:
    try:
        data = json.loads(state_path(session).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session: str, data: dict) -> None:
    path = state_path(session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        oldest = time.time() - STATE_DAYS * 86400
        for old in path.parent.glob("*.json"):
            if old.stat().st_mtime < oldest:
                old.unlink()
    except OSError:
        pass


def mark_paths() -> list[Path]:
    """Where a standing answer is kept, first found wins: the project's shared files, then this PC."""
    shared = shared_files()
    return ([shared / "status-board" / MARK_NAME] if shared else []) + [config_dir() / "workstation-core" / MARK_NAME]


def read_mark(path: Path) -> bool | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("owner") != MARK_OWNER:
        return None
    return {"on": True, "off": False}.get(str(data.get("concise")))


def write_mark(on: bool) -> Path | None:
    path = mark_paths()[0]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"owner": MARK_OWNER, "concise": "on" if on else "off",
                                    "at": time.strftime("%Y-%m-%d")}) + "\n", encoding="utf-8")
        return path
    except OSError:
        return None


def standing() -> tuple[bool, str]:
    """(on, where it says so). The owner's CLAUDE.md line counts last: a saved answer is newer than a pasted text."""
    for path in mark_paths():
        mark = read_mark(path)
        if mark is not None:
            return mark, "the project's shared files" if path.parent.name == "status-board" else "this PC's saved answer"
    try:
        if OWNER_LINE.search((config_dir() / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")):
            return True, "the owner's own instructions"
    except OSError:
        pass
    return False, "nothing turned it on"


def is_on(state: dict) -> bool:
    if os.environ.get("WORKSTATION_CONCISE_GUARD", "").lower() == "off":
        return False
    if isinstance(state.get("on"), bool):
        return state["on"]
    return standing()[0]


def number(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name) or default))
    except ValueError:
        return default


# ---------- measuring a reply ----------

def ends_questions(line: str) -> bool:
    """A heading or the Mode line, so the open questions above it are over. A question's own bold title is neither."""
    return bool(SECTION_HEAD.match(line)) and not ID_START.match(line)


def measure(text: str) -> dict:
    """Words, bullets and code names in a reply. Code blocks, the open questions section up to the next heading (every
    question with no card goes out in full in every reply, D-2027-01-01-no-card-means-listed), link addresses and the last lines the rules ask for (Mode, Checked, updated) are not counted."""
    blocks: list[list[str]] = [[]]
    fenced = False
    for line in (text or "").splitlines():
        if FENCE.match(line):
            fenced = not fenced
        elif fenced:
            continue
        elif not line.strip():
            blocks.append([])
        else:
            blocks[-1].append(line)
    kept: list[str] = []
    asking = False
    for block in blocks:
        plain = [re.sub(r"[*_`#>]", "", line).strip() for line in block]
        if plain and QUESTION_HEAD.match(plain[0]):
            asking = True
        elif block and ends_questions(block[0]):
            asking = False
        if plain and (asking or (any(ID_START.match(p) for p in plain)
                                                        and any(CHOICE.search(p) for p in plain))):
            head = next((n for n, line in enumerate(block) if n and ends_questions(line)), None)
            if head is None:
                continue  # a question goes out in full
            asking = False
            block, plain = block[head:], plain[head:]  # another section right under it, with no blank line between
        kept.extend(line for line, bare in zip(block, plain) if not TRAILER.match(bare))
    body = URL.sub(" ", LINK.sub(lambda m: m.group(1) if m.group(0)[0] != "!" else " ", "\n".join(kept)))
    names = sorted({m.group(0) for rx in (FILE, HASH, CODE_NAME) for m in rx.finditer(body)})
    return {"words": len(WORD.findall(body)), "bullets": sum(1 for line in kept if BULLET.match(line)), "names": names}


def problems(text: str, detail: bool) -> list[str]:
    got = measure(text)
    limit = number("WORKSTATION_CONCISE_DETAIL_WORDS", DETAIL_WORDS) if detail else number("WORKSTATION_CONCISE_WORDS", WORDS)
    out = []
    if got["words"] > limit:
        out.append(f"it is {got['words']} words; the limit is {limit}"
                   + (" (the owner asked for detail in his last message)" if detail else ""))
    if got["bullets"] > BULLETS:
        out.append(f"it has {got['bullets']} bullets; the limit is {BULLETS}")
    if len(got["names"]) >= JARGON:
        out.append("it names code the owner does not read (" + ", ".join(got["names"][:4]) + "): say what changed "
                   "on screen or in the saved data instead")
    return out


# ---------- the owner's message ----------

def owner_text(prompt: str) -> str | None:
    """The owner's own words in this message; None when the message is a machine's (a wake with no person in it)."""
    parts = [a or b for a, b in HUMAN.findall(prompt)]
    if parts:
        return "\n".join(parts)
    return None if MACHINE.search(prompt) else prompt


def reminder(state: dict, where: str = "") -> str:
    limit = number("WORKSTATION_CONCISE_WORDS", WORDS)
    text = (f"Concise mode is ON{f' ({where})' if where else ''} and stays on until the owner says \"concise off\". "
            f"Every reply to him: the result first, plain everyday words, at most {limit} words outside the "
            "open questions, only what he must answer, do or merge, no status or waiting lists, one reply per message.")
    if state.get("detail"):
        text += f" His last message asked for detail: up to {number('WORKSTATION_CONCISE_DETAIL_WORDS', DETAIL_WORDS)} words this time."
    if state.get("last_over"):
        text += f" Your last reply ran {state['last_over']} words. Shorter this time."
    return text


def emit(event: str, text: str, payload: dict) -> None:
    if os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload:
        print(json.dumps({"additional_context": text}))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def session_of(payload: dict) -> str:
    return str(payload.get("session_id") or payload.get("conversation_id") or "")


def run_prompt(payload: dict) -> int:
    session = session_of(payload)
    state = load_state(session)
    words = owner_text(str(payload.get("prompt") or ""))
    if words is not None:
        if OFF.search(words):
            state["on"] = False
            if STANDING.search(words):
                write_mark(False)
        elif ON.search(words):
            state["on"] = True
            if STANDING.search(words):
                write_mark(True)
        state.update(detail=bool(DETAIL.search(words)), holds=0, progress=0, prompts=int(state.get("prompts") or 0) + 1)
        save_state(session, state)
    if is_on(state):
        emit("UserPromptSubmit", reminder(state), payload)
        if state.pop("last_over", None):
            save_state(session, state)
    return 0


# ---------- a post to the owner ----------

def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    session = session_of(payload)
    state = load_state(session)
    if tool == "Skill":
        if SKILL.search(str(data.get("skill") or "")) and state.get("on") is None:
            state["on"] = True
            save_state(session, state)
        return 0
    if not POST.match(tool) or not is_on(state):
        return 0
    found = problems(str(data.get("text") or ""), bool(state.get("detail")))
    progress = data.get("update_type") == "progress"
    if progress and int(state.get("prompts") or 0) and int(state.get("progress") or 0) >= 1:
        found.append("it is another progress post since his last message: put progress on the checklist and post "
                     "again when there is a result, a blocker or a question")
    if found and int(state.get("holds") or 0) < HOLDS:
        state["holds"] = int(state.get("holds") or 0) + 1
        save_state(session, state)
        deny("concise-guard (concise mode is on, D-2026-12-27-concise-mode-holds): message held (not sent). "
             + "; ".join(found).capitalize() + ". Cut it down: the result in a line or two, then only what the "
             "owner must answer, do or merge. Detail he did not ask for goes in a file or doc you attach, or is "
             "left out. A question stays in full and is not counted. Then send again.")
        return 0
    state["holds"] = 0
    if progress:
        state["progress"] = int(state.get("progress") or 0) + 1
    save_state(session, state)
    return 0


# ---------- plain-text replies ----------

def last_reply(payload: dict) -> str:
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    try:
        lines = Path(str(payload.get("transcript_path") or "")).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines[-400:]):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry.get("message"), dict) else entry
        role = entry.get("type") or message.get("role")
        content = message.get("content")
        if role == "user" and isinstance(content, str):
            return ""
        if role != "assistant":
            continue
        if isinstance(content, str) and content.strip():
            return content
        if isinstance(content, list):
            texts = [str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
            if any(t.strip() for t in texts):
                return "\n".join(texts)
    return ""


def run_stop(payload: dict) -> int:
    """A plain-text reply is on the owner's screen before any hook sees it, and a second reply would only add to it.
    So nothing is held here: a long one is noted, and the next reminder names it."""
    if os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") == "1":
        return 0  # a project session's plain text reaches nobody; its posts are measured before they go out
    session = session_of(payload)
    state = load_state(session)
    if not is_on(state):
        return 0
    detail = bool(state.get("detail"))
    words = measure(last_reply(payload))["words"]
    limit = number("WORKSTATION_CONCISE_DETAIL_WORDS", DETAIL_WORDS) if detail else number("WORKSTATION_CONCISE_WORDS", WORDS)
    if words > limit:
        state["last_over"] = words
        save_state(session, state)
    return 0


def run_start(payload: dict) -> int:
    state = load_state(session_of(payload))
    if is_on(state):
        where = "" if isinstance(state.get("on"), bool) else standing()[1]
        text = reminder(state, where)
        if os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload:
            print(json.dumps({"additional_context": text}))
        else:
            print("concise-guard: " + text)
    return 0


# ---------- by hand ----------

def run_switch(on: bool, argv: list[str]) -> int:
    if "--standing" in argv:
        path = write_mark(on)
        print(f"concise mode: standing answer {'on' if on else 'off'} saved in {path}" if path
              else "concise mode: could not save the standing answer")
        return 0 if path else 1
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    state = load_state(session)
    state["on"] = on
    save_state(session, state)
    print(f"concise mode: {'on' if on else 'off'} for this session")
    return 0


def run_status() -> int:
    state = load_state(os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
    on, where = standing()
    said = state.get("on")
    print(f"concise mode: {'on' if is_on(state) else 'off'} "
          f"(this session: {'on' if said else 'off' if said is False else 'not said'}; standing: "
          f"{'on' if on else 'off'}, {where})")
    return 0


def run_check(argv: list[str]) -> int:
    detail = "--detail" in argv
    for name in [a for a in argv if not a.startswith("--")]:
        try:
            text = Path(name).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"{name}: not read ({exc})")
            continue
        got, found = measure(text), problems(text, detail)
        print(f"{'HELD' if found else 'sent'}  {got['words']:>4} words  {got['bullets']:>2} bullets  {Path(name).name}"
              + (f"  <- {'; '.join(found)}" if found else ""))
    return 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    if mode in ("on", "off"):
        return run_switch(mode == "on", argv[2:])
    if mode == "status":
        return run_status()
    if mode == "check":
        return run_check(argv[2:])
    runner = {"prompt": run_prompt, "pre": run_pre, "stop": run_stop, "start": run_start}.get(mode)
    if not runner:
        print(__doc__)
        return 0
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").lstrip("\ufeff")
        payload = json.loads(raw) if raw.strip() else {}
        return runner(payload if isinstance(payload, dict) else {})
    except Exception:  # noqa: BLE001  a guard that cannot run must not block a reply
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
