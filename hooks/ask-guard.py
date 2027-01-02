#!/usr/bin/env python3
"""ask-guard: look in the repo's own docs before asking the owner anything (D-2026-12-18-read-before-asking).

Claude Code runs it through hooks/run-py.sh; Cursor runs it with python directly.

    python hooks/ask-guard.py pre    < PreToolUse payload  (Claude: AskUserQuestion and the hearthbot
                                                              reply, post_message, this_task and
                                                              request_decision tools)
    python hooks/ask-guard.py post   < PostToolUse payload (request_decision, ask_decision: note the card's message id;
                                                              list_prs: note the live PR states it answered)
    python hooks/ask-guard.py prompt < UserPromptSubmit payload (a tapped card counts as answered)
    python hooks/ask-guard.py stop   < Stop payload        (Claude Stop, Cursor stop)
    python hooks/ask-guard.py lookup "<question text>" [--repo DIR]   (the agent runs this itself, any time)

What it does: when an agent is about to ask the owner a question (an ID'd question such as `A1 ...: a) ...`, a
line ending in "?", an AskUserQuestion call, or a Duet task question), it pulls the question's key words and
searches, itself, the docs of every repo the session works in (the repo at the cwd, plus repos the session's
tool calls touched): AGENTS.md, DECISIONS.md (and decisions/ or docs/adr/ folders), STATE.md and STATE-*.md,
BACKLOG.md, GLOSSARY.md, SPEC*.md, TASK.md, CONTRIBUTING.md, README.md, .claude/rules/, docs/, archives/,
the memory store notes for that repo when the PC has a projects root, and the owner's own earlier messages in
this chat (from the transcript). Sections that share most of the question's rarer words are "possible answers".

A question that is only listed as open is not an answer (D-2026-12-24-open-question-not-an-answer): "Open questions"
sections, and the question entries in the repo's own open-questions file, are left out of that search. An entry that
carries its answer, and an answer anywhere else, still counts.

What a question is about (D-2026-12-24-one-hold-per-question): its text, title and choices, without the `Checked:` line, the
"Other (type your answer)" choice and the text under each choice. A line is a possible answer only when those words stand
close together (WINDOW_WORDS), not spread over a long section. A shown line is remembered by what it says, not by where
it stands. After one hold, a Checked: line that names what was read lets the question through; only a line not shown yet
that covers most of the question (STRONG_COVERAGE), or an owner's message, holds it once more.

pre: denies the call (the agent sees the reason, the owner sees nothing) when
  - possible answers were found that this session has not been shown yet: the reason lists them (file:line and
    the line itself) and says to act on the answer and cite it, or re-send with a Checked: line;
  - a text question (reply, post_message) carries an ID'd decision question but no `Checked:` line naming the
    docs looked at.
stop: blocks the turn once (Claude `decision: block`, Cursor `followup_message`) when the final reply asked a
  question and possible answers this session has not been shown exist; the reply already reached the owner, so
  the agent corrects itself in one line if a hit answers it. Never blocks when stop_hook_active is set.
lookup: prints the same possible answers. Running it before asking (it shows in the transcript) counts as having
  seen the current hits, so the guard does not block for them again.

Loops cannot happen: a hit blocks once per session (seen hits are kept in the temp folder
workstation-ask-guard/<session>.json), and the Checked: block stops after WORKSTATION_ASK_GUARD_MAX_BLOCKS
(default 2) in a row. Short questions (fewer than 3 key words, such as "Should I merge?") are not searched.
Outside a repo or doc folder nothing is checked. Fails open: any error means exit 0 with no output.
Off switch for the owner only: WORKSTATION_ASK_GUARD=off.

Question cards (D-2026-12-21-question-cards): an ID'd question with lettered choices goes on a tappable card
(AskUserQuestion, request_decision, Cursor AskQuestion) when the surface has one. The guard notes every card's
question IDs (from the card call itself and from the transcript). A text message (pre) or finished reply (stop)
that asks an ID'd question with choices that never had a card is held once, with the card steps. Sending the same
text again means this surface has no card tool: the guard stops asking for cards for the rest of the session (in a
claude.ai project session, which has one, only for the questions in that text).
A question already on a card (a reminder line in the open-question list) needs no Checked: line.

Questions open elsewhere in the project (D-2026-12-23-questions-open-elsewhere): a question another chat already
asked needs no card here and no Checked: line. Each cloud session
is its own machine, so the guard looks where it can see: the cards other sessions of the project noted in the shared
project files (status-board/ws-open-cards.json, written by this guard only), the open_items.json data of a status
board kept there, and the open-questions files on the repo's other fetched branches (this branch's own copy does not
count: a question written there may be new). The ID and two key words must match. A question open somewhere the guard
cannot see is held once, and the hold says to send the text again and never to make a second card.

Mode line (D-2026-12-18-mode-footer, D-2026-12-22-mode-line-guard, D-2026-12-22-live-branch-mode): in a repo set up
with workstation-core (a repo-profile.json at its root, or on its trunk), the last line of every reply is
`Mode: <branch mode>` or `Mode: not set`. The mode is read live before each check (scripts/state/state_paths.py: the
trunk's saved mode wins over an older copy on this branch; the trunk is fetched at most every 10 minutes). A session in
a folder holding several set-up clones (a project session in /home/user) is checked against each clone's mode:
`Mode: <mode>` when they agree, else `Mode: <repo> <mode> · <repo> <mode>`. A Mode line with the wrong value is held
every time; a missing one once per session, and once more after the live mode changes. The stop check skips a turn
that talked to the owner through hearthbot tools (its final text is not shown to the owner).

Reply shape (D-2026-12-22-reply-shape-checks, D-2026-12-23-owner-action-replies, D-2026-12-23-merge-now-list), on a
hearthbot reply or post (pre) and a finished reply (stop): a reply that says a pull request waits on the owner's merge
but has no `Merge now` section (the older `Waiting for your merge` heading still counts), or whose merge section lists
a PR it calls not ready (checks failing or running, a conflict, a draft, keep open), is held (at most
WORKSTATION_ASK_GUARD_MAX_BLOCKS times in a row); in a set-up repo, a reply with a section about work still running or
waiting (Next, In progress, Still working, Waiting on ...) is held once per session, and so is a reply of 60 words or
more with no `Open questions` or `Still open` line.

Merge list read live (D-2026-12-25-merge-list-read-live): each PR linked under `Merge now`, or in a line that asks the
owner to merge it, is read on GitHub before the reply goes out (through pr-ci-guard.py, at most READ_BUDGET seconds).
Merged, closed or not ready: held, every time, until the link is out. Not readable from here: the link passes only when
this turn's list_prs answer shows the PR open with passed checks, or when a session that can see the repo passed on a
live read (D-2026-12-25-passed-on-pr-read): `ask-guard.py read-pr <PR link>` there prints one stamped `PR-READ` line;
the prompt hook takes it from an incoming message, `read-pr "<line>"` takes it by hand, and it counts for ten minutes.
A list_threads answer shows no checks, so it can only say that a PR is merged or closed. Else it is held the same way.

Cards once, text lists repeat (D-2026-12-26-cards-once-text-repeats, replaces D-2026-12-23-questions-in-full), on a
hearthbot reply or post (pre) and a finished reply (stop). A question asked as text only is listed in full in every
reply until answered: a listed open question that points to an earlier message, has no lettered choices, or has
fewer than 9 words of title and context before its choices is held (pre: at most WORKSTATION_ASK_GUARD_MAX_BLOCKS
times in a row; stop: once). A question on a card of this chat is different: it may be left out or named in a short
line with no choices (`Still open: A1 <title>`), and a reply that writes it out again after an earlier reply did is
held (pre, once per message text: the same text sent again means the owner asked to see it).
Questions that went out once in a text need no new Checked: line. A
Checked: line must name what was read (a file or doc name, code, a screen); a question on how a running app works or
on who can see or do what needs code files and the app itself named there.

No card means listed (D-2027-01-01-no-card-means-listed): each open question that is on no open card goes out in full in
every reply, and this hook puts it there. Before a hearthbot reply or post goes out (pre), the questions it lacks are
added to its Open questions section (the hook returns the changed text), so nothing has to be remembered or sent again.
A plain-text reply (Claude Code, Cursor) is on screen before a hook sees it: the prompt hook hands over the list with
each message, and a finished reply that lacks one is held once with the list to send. Open are the entries in the
open-questions files of the session's set-up repos (the trunk's last fetched copy, plus what this branch added, less
what it answered) and questions a reply asked as text. In a claude.ai project they are kept in the shared project files
(status-board/ws-open-questions.json, written by this guard only), so a main chat with no clone has the list too; it
reads the repos' files on GitHub itself when the kept copy is over ten minutes old and GitHub answers. A question is
done once its card was tapped or closed with a choice, the owner wrote its ID and a letter, a reply says
"A1 answered", or it left the file. `ask-guard.py open-questions` prints the list.

Open questions live in the repo (D-2026-12-23-repo-not-artifacts): a card whose ID is in none of the open-questions
files of the set-up repos at the session's folder (the repo holding it, or the clones one level below) is held once per
ID. A repo's open-questions file is the one it names (D-2026-12-23-open-questions-file): the `open_questions` key in
repo-profile.json (a path or a list of paths, from the repo root), else the paths on the AGENTS.md role-table row whose
role mentions open questions, else BACKLOG.md (under `## Open questions`). An ID found in BACKLOG.md also counts.
A card that asks only "The ... setup on this PC is out of date. Update it now?" (D-2026-12-24-one-update-question) skips this
check and the doc search; the card shape check still applies. The same card about a repo's copied files is
held every time: those are updated without asking (D-2026-12-27-repo-files-update-themselves).
Every question on a card (D-2027-01-01-every-question-on-a-card): many cards may be open at once, and an AskUserQuestion
call may hold several questions. Only a card already in front of the owner, sent again with no answer or close_decision
after it, is held (project sessions). In a claude.ai project thread (CLAUDE_CODE_PROJECTS_SESSION=1, request_decision)
a question card is held once per ID: threads send questions to the main chat with message_coordinator, which posts the
cards (D-2026-12-26-cards-once-text-repeats); sent again it goes through (it stops all work and only the owner can clear it).

Project sessions (D-2026-12-22-project-session-guard): in a claude.ai project session (CLAUDE_CODE_PROJECTS_SESSION=1,
or a hearthbot call seen in this session) plain reply text never reaches the owner, so the stop side skips the
handoff, merge-list, end-of-turn and Mode checks there; each hearthbot reply or post is checked before it is sent.
Such a session keeps no transcript on disk, so the open-card check goes by this guard's own record: the IDs of the
cards it let through, each cleared by a close_decision call on it or by the owner's tap on that card
(D-2026-12-23-tapped-card-is-answered). A tap arrives as a wake with reason="decision-chosen" and the card's message
id in a decision_id note; only the prompt hook reads it, so the same words in a tool result never count.

Copy-ready handoffs (D-2026-12-22-copy-ready-handoffs): a message whose lines ask the owner to tell, pass, paste or
forward something to another chat, thread, project, agent or session, and that has no fenced code block holding the
handoff, is held (pre: at most WORKSTATION_ASK_GUARD_MAX_BLOCKS times in a row; stop: once). Lines in the agent's own
sections (Done, Next, Found ...), lines inside code blocks and asks aimed at the owner themselves ("tell me") do not
count. Checked in any folder, not only in a repo.

Direct handoffs (D-2026-12-23-direct-project-handoffs): projects send handoffs to each other themselves, so in a claude.ai
project session (a hearthbot tool, or CLAUDE_CODE_PROJECTS_SESSION=1) a message that asks the owner to pass something
to another chat, thread or project, or that hands him a `Plugin problem:` block, is held once per message text: send it
with message_coordinator (a thread) or resolve_project_session + send_message (a main chat). The same text sent again
(the send failed or the tool is missing) goes on to the copy-ready check above.
"""
from __future__ import annotations

import hashlib
import hmac
import base64
import html
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

TOP_DOCS = ("AGENTS.md", "DECISIONS.md", "STATE.md", "BACKLOG.md", "GLOSSARY.md", "TASK.md", "CONTRIBUTING.md",
            "README.md")
TOP_GLOBS = ("STATE-*.md", "SPEC*.md", "ADR*.md", "DECISION*.md")
DIR_GLOBS = ((".claude/rules", "*.md"), ("decisions", "**/*.md"), ("docs", "**/*.md"), ("adr", "**/*.md"),
             ("archives", "*.md"))
MAX_FILES = 400
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 12 * 1024 * 1024
MAX_HITS = 6
MIN_KEYWORDS = 3
MIN_MATCHED = 3
MIN_COVERAGE = 0.5
CHUNK_LINES = 30
WINDOW_WORDS = 40  # an answer has the question's words this close together, not spread over a long section
STRONG_COVERAGE = 0.65  # after one hold and a Checked: line, only a new line that covers this much holds again
ITEM_LINES = 6  # a long section is cut into pieces of about this many lines, at item starts
TRANSCRIPT_TAIL = 8 * 1024 * 1024
TIME_BUDGET = 8.0  # seconds; hooks.json gives 20

STOP = set("""
a about above after again against all also am an and any are aren as at be because been before being below
between both but by can cannot could couldn did didn do does doesn doing don down during each either else
etc even ever every few for from further get gets got had has have having he her here hers him his how i if
in into is isn it its itself just keep let like ll made make many may me might mine more most much must my
need needs no nor not now of off on once one only or other our ours out over own per please put quite rather
re really s same say says see seem she should shall so some still such sure t than that the their theirs them
then there these they this those though through to too under until up upon us use used using ve very via want
wants was wasn way we well were weren what when where whether which while who whom whose why will with won
would wouldn yes yet you your yours
ok okay go going choose chose choice choices option options pick picked recommend recommended recommendation
question questions answer answers ask asking asked decide decision decided default thing things something
anything everything now new old good best better right left next first last also either both
claude agent owner user dan daniel thanks thank hi hey
""".split())

ID_LINE = re.compile(r"^\s*(?:[-*>]\s*)?(?:\*\*|__)?\s*(?:❓\s*)?([A-Z][1-9]\d?)\b(?!\.\d)")
CHOICES = re.compile(r"(?:^|[\s(·|])[a-c]\)\s")
CARD_TOOL = re.compile(r"^(?:AskUserQuestion|AskQuestion|ask_question)$|(?:^|__)(?:request_decision|ask_decision)$")
CARD_ID = re.compile(r"^\W*([A-Z][1-9]\d?)\b(?!\.\d)")
CHECKED = re.compile(r"(?im)^[\s>*_-]*(?:\*\*)?\s*checked\s*(?:\*\*)?\s*[:\-]")
FENCE = re.compile(r"^\s*(```|~~~)")
WORD = re.compile(r"[a-z0-9]+")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")
DECISION_ID = re.compile(r"\b(?:D-\d{4}-\d\d-\d\d-[\w-]+|(?:D|ADR)-\d+(?:-[\w-]+)?)\b")
DATED = re.compile(r"\b20\d\d-\d\d-\d\d\b")
PATHISH = re.compile(r"(?:(?<=\s)|^|(?<=[\"'=]))((?:[A-Za-z]:[\\/]|/)[^\s\"'`;|&<>()]+)")


# ---------- words ----------

def stem(word: str) -> str:
    """A crude stem, the same for move, moves, moved and moving (mov), or stop and stopped (stop)."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) - len(suffix) >= 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiouls":
                word = word[:-1]
            break
    if len(word) > 3 and word.endswith("e") and not word.endswith("ee"):
        word = word[:-1]
    return word


def words(text: str) -> list[str]:
    out = []
    for piece in WORD.findall(text.lower()):
        if len(piece) < 3 or piece in STOP or piece.isdigit():
            continue
        piece = stem(piece)
        if piece not in STOP:
            out.append(piece)
    return out


def keywords(text: str, limit: int = 20) -> list[str]:
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\b[A-Z][1-9]\b", " ", text)  # question IDs
    text = re.sub(r"(?:^|\s)[a-c]\)\s", " ", text)  # choice letters
    seen: list[str] = []
    for w in words(text):
        if w not in seen and w not in STOP:
            seen.append(w)
        if len(seen) >= limit:
            break
    return seen


# ---------- questions ----------

def visible_lines(text: str) -> list[str]:
    """Lines outside code fences and block quotes."""
    out, fenced = [], False
    for line in (text or "").splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced or line.lstrip().startswith(">"):
            continue
        out.append(line)
    return out


def text_questions(text: str) -> tuple[list[str], bool]:
    """(question units, has an ID'd decision question) found in a reply's text."""
    lines = visible_lines(text)
    units: list[str] = []
    has_id = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if ID_LINE.match(stripped) and (CHOICES.search(stripped) or "⭐" in stripped or stripped.rstrip("*_ )").endswith("?")):
            units.append(subject(stripped))
            has_id = True
            continue
        bare = stripped.rstrip("*_)` ")
        if bare.endswith("?") and len(bare) > 3:
            unit = stripped
            if len(stripped.split()) < 8:
                for back in range(i - 1, -1, -1):
                    if lines[back].strip():
                        unit = lines[back].strip() + " " + stripped
                        break
            units.append(subject(unit))
    return units, has_id


CHECKED_PART = re.compile(r"(?m)(?:^[\s>*_-]*[Cc]hecked|(?<=\s)[*_]*Checked)\s*[*_]*\s*:[^\n]*")
OTHER_CHOICE = re.compile(r"[\s·|;,]*\b[a-h]\)\s*[*_⭐ ]*other\b\s*(?=[(:,.·|;—-]|$)[^·|\n]*", re.I)
TYPE_LINE = re.compile(r"[^.?!\n]*\btype\b[^.?!\n]*\bin (?:the|this) chat\b[^.?!\n]*[.?!]?", re.I)
OTHER_LABEL = re.compile(r"^\W*(?:[a-h]\)\W*)?other\s*(?:[(:,.;—-]|$)", re.I)


def subject(text) -> str:
    """The part of a question that says what it is about: no `Checked:` line and no "Other (type your answer)" choice,
    and no "type your own answer in the chat" line, whose words are the same on every card (D-2026-12-24-one-hold-per-question)."""
    return OTHER_CHOICE.sub(" ", TYPE_LINE.sub(" ", CHECKED_PART.sub(" ", str(text or ""))))


def option_labels(options) -> str:
    """The card's choices without the Other choice, and without what follows from each: that is about its effects."""
    labels = [str(o.get("label") or "") for o in options or [] if isinstance(o, dict)]
    return " ".join(x for x in labels if not OTHER_LABEL.match(x))


def tool_questions(tool: str, data: dict) -> tuple[list[str], bool, bool]:
    """(question units, has an ID'd question, is a text message the owner reads) for a PreToolUse call."""
    name = tool.rsplit("__", 1)[-1]
    if tool == "AskUserQuestion":
        units = []
        for q in data.get("questions") or []:
            if not isinstance(q, dict):
                continue
            units.append(" ".join(subject(q.get(k)) for k in ("header", "question")) + " " + option_labels(q.get("options")))
        return [u for u in units if u.strip()], False, False
    if name in ("request_decision", "ask_decision"):
        unit = (subject(data.get("question")) + " " + option_labels(data.get("options"))).strip()
        return ([unit] if unit else []), False, False
    if name == "this_task":
        if not data.get("needs_you") or not str(data.get("question") or "").strip():
            return [], False, False
        unit = " ".join(subject(data.get(k)) for k in ("question", "options", "facts"))
        return [unit], False, False
    if name in ("reply", "post_message"):
        units, has_id = text_questions(str(data.get("text") or ""))
        return units, has_id, True
    return [], False, False


# ---------- where to look ----------

def doc_root(start: Path) -> Path | None:
    """The repo (a .git folder) or doc folder (AGENTS.md with DECISIONS.md or STATE.md) holding start."""
    try:
        p = start if start.is_dir() else start.parent
    except OSError:
        return None
    for d in [p, *p.parents]:
        try:
            if (d / ".git").exists():
                return d if any((d / n).is_file() for n in ("AGENTS.md", "DECISIONS.md", "STATE.md")) else None
            if (d / "AGENTS.md").is_file() and ((d / "DECISIONS.md").is_file() or (d / "STATE.md").is_file()):
                return d
        except OSError:
            return None
    return None


def iter_entries(transcript: str | None):
    """Transcript entries, oldest first, from the last TRANSCRIPT_TAIL bytes."""
    if not transcript:
        return []
    try:
        with open(transcript, "rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - TRANSCRIPT_TAIL))
            raw = handle.read()
    except OSError:
        return []
    lines = raw.split(b"\n")
    if len(raw) >= TRANSCRIPT_TAIL:
        lines = lines[1:]
    out = []
    for line in lines:
        try:
            entry = json.loads(line.decode("utf-8", errors="replace"))
        except ValueError:
            continue
        if isinstance(entry, dict):
            out.append(entry)
    return out


def _content(entry: dict):
    msg = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    return msg.get("content") if msg else entry.get("content")


def user_text(entry: dict) -> str | None:
    """The text of a message the owner wrote (not a tool result, hook note or command), else None."""
    if entry.get("type") != "user" and (entry.get("role") != "user"):
        return None
    if entry.get("isMeta") or entry.get("isSidechain"):
        return None
    content = _content(entry)
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        text = "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        return None
    text = text.strip()
    if not text or text.startswith(("<command-", "<local-command", "Caveat:")):
        return None
    return text


def tool_uses(entry: dict) -> list[dict]:
    content = _content(entry)
    if entry.get("type") not in ("assistant", None) or not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]


def split_turn(entries: list[dict]):
    """(earlier owner messages with timestamps, tool uses since the newest owner message)."""
    last_user = -1
    owner: list[tuple[str, str]] = []
    for i, entry in enumerate(entries):
        text = user_text(entry)
        if text is not None:
            owner.append((str(entry.get("timestamp") or ""), text))
            last_user = i
    uses = [u for e in entries[last_user + 1:] for u in tool_uses(e)]
    return owner[:-1], uses


def repos_from_tools(entries: list[dict], limit: int = 4) -> list[Path]:
    roots: list[Path] = []
    checked: set[str] = set()
    for entry in reversed(entries):
        for use in reversed(tool_uses(entry)):
            data = use.get("input") if isinstance(use.get("input"), dict) else {}
            cands = [str(data.get(k)) for k in ("file_path", "path", "notebook_path", "directory", "repo_path")
                     if data.get(k)]
            command = str(data.get("command") or "")
            cands += PATHISH.findall(command)
            for cand in cands:
                if cand in checked or len(checked) > 400:
                    continue
                checked.add(cand)
                root = doc_root(Path(cand))
                if root and root not in roots:
                    roots.append(root)
                    if len(roots) >= limit:
                        return roots
    return roots


def projects_root() -> str | None:
    root = os.environ.get("WORKSTATION_PROJECTS_ROOT")
    if root:
        return root.rstrip("\\/")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cfg = Path(local) / "Workstation" / "workstation.json"
        try:
            root = str(json.loads(cfg.read_text(encoding="utf-8-sig")).get("projectsRoot") or "")
        except (OSError, ValueError, AttributeError):
            root = ""
        if root:
            return root.rstrip("\\/")
    return None


def doc_files(root: Path) -> list[Path]:
    files: list[Path] = []

    def add(p: Path):
        if p.is_file() and p not in files and len(files) < MAX_FILES:
            files.append(p)

    try:
        names = {p.name.lower(): p for p in root.iterdir() if p.is_file()}
    except OSError:
        return files
    for name in TOP_DOCS:
        if name.lower() in names:
            add(names[name.lower()])
    for pattern in TOP_GLOBS:
        for p in sorted(root.glob(pattern)):
            add(p)
    for sub, pattern in DIR_GLOBS:
        base = root / sub
        if base.is_dir():
            # decision files first, so the size and file limits never cut them off (a split log's archive is in docs/)
            found = sorted(base.glob(pattern), key=lambda p: ("decision" in p.name.lower(),
                                                              p.stat().st_mtime if p.exists() else 0), reverse=True)
            for p in found:
                if "node_modules" not in p.parts:
                    add(p)
    proot = projects_root()
    if proot:
        notes = Path(proot) / "_claude" / "Claude Projects" / "Working Memory" / "memory" / root.name
        if notes.is_dir():
            for p in sorted(notes.glob("*.md")):
                add(p)
    return files


# ---------- search ----------

OPEN_Q_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(?:[^\w#]*)(?:\d+[.)]\s*)?open[ -]questions?"
                            r"(?:\s+(?:for|from|to)\s+[\w ]+)?\s*(?:\(.*\))?\W*$", re.I)
ANSWERED_HEADING = re.compile(r"^\s{0,3}#{1,6}\s.*\b(?:answered|decided|closed|resolved|done)\b", re.I)
ENTRY_ID = re.compile(r"^\s*(?:#{1,6}\s+|[-*>|]\s*|\d+[.)]\s+)?(?:\[[ xX]\]\s*)?\W*[A-Z][1-9]\d?\b(?!\.\d)")
ENTRY_CHOICE = re.compile(r"^\W*(?:[a-h]\)|checked:)", re.I)
# "Answered 2026-12-24: b", "**Answer:** green"; not "until answered:", "no answer:", "type your answer:"
ANSWER_MARK = re.compile(r"(?<!\bno )(?<!\buntil )(?<!\byour )(?<!\bnot )\b(?:answer|answered|decided)\b"
                         r"(?:[\s,]+(?:by\s+\w+|on|\(?\d{4}-\d\d-\d\d\)?)){0,3}\s*[*_]*\s*:", re.I)


PICKED = re.compile(r"^\W*(?:\[[ xX]\]\s*)?\W*[A-Z][1-9]\d?\s*[=:]?\s*\(?[a-h]\)?[*_]*\s*(?:[:(.,=]|$)")  # "- A1 b (2026-12-24): ..."


def _heading_level(line: str) -> int:
    return len(line) - len(line.lstrip("#")) if HEADING.match(line := line.lstrip()) else 0


def _entry_end(lines: list[str], i: int, end: int) -> int:
    """The line after the question entry that starts at line i: a heading entry runs to the next heading of its level,
    a list, table or text entry to the next heading, entry or item that is not one of its lettered choices."""
    level = _heading_level(lines[i])
    indent = len(lines[i]) - len(lines[i].lstrip())
    for j in range(i + 1, end):
        line = lines[j]
        if not line.strip():
            continue
        if ENTRY_ID.match(line) and (level or len(line) - len(line.lstrip()) <= indent) and _heading_level(line) == level:
            return j
        if _heading_level(line):
            if not level or _heading_level(line) <= level:
                return j
        elif not level and len(line) - len(line.lstrip()) <= indent and not ENTRY_CHOICE.match(line) \
                and (not lines[j - 1].strip() or re.match(r"\s*(?:[-*|]|\d+[.)])\s", line)):
            return j
    return end


def open_question_lines(lines: list[str], own_file: bool) -> set[int]:
    """The lines (0-based) that only list a question as open, so they can never answer it
    (D-2026-12-24-open-question-not-an-answer): every "Open questions" section, and, in the repo's open-questions file
    when it has no such section, every entry that starts with a question ID, except under an "Answered" heading. An entry
    that carries its own answer ("Answered 2026-12-24: b") stays searchable."""
    out: set[int] = set()
    n = len(lines)
    i = 0
    found = False
    while i < n:
        m = OPEN_Q_HEADING.match(lines[i])
        if not m:
            i += 1
            continue
        found = True
        level = len(m.group(1))
        end = next((j for j in range(i + 1, n) if 0 < _heading_level(lines[j]) <= level), n)
        out.update(range(i, end))
        i = end
    if own_file and not found:
        answered = 0  # the level of the "Answered" heading we are under
        for i, line in enumerate(lines):
            level = _heading_level(line)
            if level and (not answered or level <= answered):
                answered = level if ANSWERED_HEADING.match(line) else 0
            if not answered and ENTRY_ID.match(line):
                out.update(range(i, _entry_end(lines, i, n)))
    for i in sorted(out):
        if ENTRY_ID.match(lines[i]):
            entry = range(i, _entry_end(lines, i, n))
            if "not asked yet" in lines[i].lower():
                continue  # "the slot case is answered: ..." in such an entry is about another point
            if PICKED.match(lines[i]) or ANSWER_MARK.search("\n".join(lines[j] for j in entry)):
                out.difference_update(entry)
    return out


def sections(path: Path, label: str, own_file: bool = False) -> list[dict]:
    """The searchable pieces of one doc; own_file: the repo's open-questions file. Open questions are blanked in them, so
    line numbers stay right, and go in one piece marked "open": its words count for how rare a word is, it is never a hit."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return []
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    opened = open_question_lines(lines, own_file)
    open_text = [lines[i] for i in sorted(opened)]
    lines = ["" if i in opened else line for i, line in enumerate(lines)]
    out, start, heading = [], 0, ""

    def close(end: int):
        if end - start <= CHUNK_LINES:
            pieces = [(start, end)]
        else:  # a long section (a heading-less backlog, a big list): one piece per top-level item, grouped
            cuts = [start] + [i for i in range(start + 1, end) if re.match(r"^(?:[-*] |\d+\. |\S)", lines[i])
                              and not lines[i - 1].rstrip().endswith(",")] + [end]
            pieces, s = [], start
            for c in cuts[1:]:
                if c - s >= ITEM_LINES or c == end:
                    pieces.append((s, c))
                    s = c
        for s, e in pieces:
            for s2 in range(s, e, CHUNK_LINES):
                chunk = lines[s2:min(e, s2 + CHUNK_LINES)]
                if any(c.strip() for c in chunk):
                    out.append({"label": label, "line": s2 + 1, "heading": heading, "lines": chunk})

    for i, line in enumerate(lines):
        if HEADING.match(line):
            close(i)
            start, heading = i, line.strip()
    close(len(lines))
    if any(t.strip() for t in open_text):
        out.append({"label": label, "line": 1, "heading": "", "lines": open_text, "open": True})
    return out


def gather(roots: list[Path], owner_msgs: list[tuple[str, str]]) -> tuple[list[dict], int]:
    secs: list[dict] = []
    total = 0
    nfiles = 0
    for root in roots:
        own = {root / name for name in [*open_question_files(root)[0], DEFAULT_OPEN_Q]}
        for path in doc_files(root):
            try:
                total += path.stat().st_size
            except OSError:
                continue
            if total > MAX_TOTAL_BYTES:
                break
            nfiles += 1
            try:
                label = path.relative_to(root).as_posix()
            except ValueError:
                label = "notes/" + path.name
            key = f"{root.name}/{label}"
            for sec in sections(path, key if len(roots) > 1 else label, path in own):
                secs.append(sec | {"key": key})
    for stamp, text in owner_msgs:
        secs.append({"label": "this chat, your message" + (f" of {stamp[:16].replace('T', ' ')}" if stamp else ""),
                     "line": 0, "heading": "", "lines": text[:6000].splitlines(), "chat": True})
    for sec in secs:
        sec["words"] = set(words("\n".join([sec["heading"], *sec["lines"]])))
    return secs, nfiles


def placed_words(sec: dict) -> list[tuple[str, int, int]]:
    """(word, line index, column) for each counted word of a section, in order; kept on the section."""
    if "placed" not in sec:
        sec["placed"] = [(w, i, m.start()) for i, line in enumerate(sec["lines"]) for m in WORD.finditer(line.lower())
                         for w in words(m.group(0))]
    return sec["placed"]


def best_window(sec: dict, weight: dict[str, float], head: set[str]) -> tuple[float, set[str], int, int]:
    """(weight, matched words, line index, column) of the WINDOW_WORDS stretch of a section that holds most of the
    question's words; the words of its heading count for each stretch."""
    seq = placed_words(sec)
    top = (sum(weight[k] for k in head), set(head), 0, 0)
    for n, (word, _, _) in enumerate(seq):
        if word not in weight:
            continue
        stretch = [x for x in seq[n:n + WINDOW_WORDS] if x[0] in weight]
        found = head | {x[0] for x in stretch}
        total = sum(weight[k] for k in found)
        if total > top[0] + 1e-9:
            by_line: dict[int, set[str]] = {}
            for w, i, _ in stretch:
                by_line.setdefault(i, set()).add(w)
            line = max(by_line, key=lambda i: (len(by_line[i]), -i))
            top = (total, found, line, next(c for _, i, c in stretch if i == line))
    return top


def excerpt(line: str, column: int, size: int = 220) -> str:
    """The line, or for a long one the part around the match."""
    if len(line) > size:
        start = max(0, column - 30)
        start = line.rfind(" ", 0, start) + 1 if start else 0
        line = ("..." if start else "") + line[start:start + size - 6] + ("..." if start + size - 6 < len(line) else "")
    return re.sub(r"\s+", " ", line).strip()


def hit_id(sec: dict, line: str) -> str:
    """What a shown hit is remembered by: its doc and decision, else its doc, heading and line text. Never a line
    number or a label that changes with the number of repos, so a merge or an edit above it does not make it new."""
    where = DECISION_ID.search(sec["heading"])
    what = where.group(0) if where else sec["heading"] + "|" + re.sub(r"\s+", " ", line).strip()
    return hashlib.sha1(f"{sec.get('key') or sec['label']}|{what}".encode()).hexdigest()[:16]


def search(question: str, secs: list[dict]) -> list[dict]:
    keys = keywords(question)
    if len(keys) < MIN_KEYWORDS or not secs:
        return []
    n = len(secs)
    weight = {}
    for k in keys:
        df = sum(1 for s in secs if k in s["words"])
        weight[k] = math.log(1 + n / (1 + df)) if df else 0.0
    total = sum(weight.values()) or 1.0
    # a key word no doc uses still counts in the total: the docs do not cover that part of the question
    for k in keys:
        if weight[k] == 0.0:
            total += math.log(1 + n)
    need = min(MIN_MATCHED, len(keys))
    hits = []
    for sec in secs:
        if sec.get("open"):
            continue  # only listed as an open question: never an answer
        matched = [k for k in keys if k in sec["words"]]
        if len(matched) < need or sum(weight[k] for k in matched) / total < MIN_COVERAGE:
            continue
        found_weight, found, best_i, column = best_window(sec, weight, set(words(sec["heading"])) & set(keys))
        cov = found_weight / total
        if len(found) < need or cov < MIN_COVERAGE:
            continue
        line = sec["lines"][best_i] if sec["lines"] else ""
        hits.append({"label": sec["label"], "line": sec["line"] + best_i if sec["line"] else 0,
                     "heading": sec["heading"][:90], "snippet": excerpt(line, column), "cover": cov,
                     "cov": cov * source_weight(sec["label"], bool(sec.get("chat"))),
                     "matched": [k for k in keys if k in found], "chat": bool(sec.get("chat")),
                     "id": hit_id(sec, line)})
    # equal matches: the newest dated one first, since it is the one that holds
    hits.sort(key=lambda h: max(DATED.findall(h["heading"]) or DATED.findall(h["snippet"]) or [""]), reverse=True)
    hits.sort(key=lambda h: (-h["cov"], -len(h["matched"])))
    return hits


def source_weight(label: str, chat: bool) -> float:
    """Owner answers and decisions first, history last."""
    low = label.lower()
    if chat:
        return 1.15
    if "decision" in low or "/adr" in low or low.startswith("adr"):
        return 1.15
    if "agents.md" in low or ".claude/rules" in low or "spec" in low:
        return 1.1
    if "state" in low and "archives/" not in low:
        return 1.05
    if "archives/" in low:
        return 0.8
    return 0.95


def find_hits(units: list[str], secs: list[dict], deadline: float) -> list[dict]:
    out: list[dict] = []
    for n, unit in enumerate(units[:8]):
        if time.monotonic() > deadline:
            break
        top: list[dict] = []
        for hit in search(unit, secs):
            if hit["id"] not in {h["id"] for h in top}:
                top.append(hit | {"unit": n})
            if len(top) == 3:
                break
        out += [h for h in top if h["id"] not in {o["id"] for o in out}]
    out.sort(key=lambda h: (-h["cov"], -len(h["matched"])))
    return out[:MAX_HITS]


def render(hits: list[dict]) -> str:
    rows = []
    for h in hits:
        where = h["label"] + (f":{h['line']}" if h["line"] else "")
        head = f" ({h['heading']})" if h["heading"] else ""
        rows.append(f"- {where}{head}: \"{h['snippet']}\"")
    return "\n".join(rows)


# ---------- session state ----------

def state_path(session: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session or "no-session")[:120]
    return Path(tempfile.gettempdir()) / "workstation-ask-guard" / f"{safe}.json"


def load_state(session: str) -> dict:
    try:
        data = json.loads(state_path(session).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"seen": [], "checked_blocks": 0}


def save_state(session: str, data: dict) -> None:
    path = state_path(session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data["seen"] = list(dict.fromkeys(data.get("seen") or []))[-2000:]
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def max_blocks() -> int:
    try:
        return max(0, int(os.environ.get("WORKSTATION_ASK_GUARD_MAX_BLOCKS", "2")))
    except ValueError:
        return 2


def looked_up(uses: list[dict]) -> bool:
    for use in uses:
        command = str((use.get("input") or {}).get("command") or "") if isinstance(use.get("input"), dict) else ""
        if "ask-guard.py" in command and "lookup" in command:
            return True
    return False


# ---------- question cards ----------

def card_ids(tool: str, data: dict) -> list[str]:
    """Question IDs on a card call: the ID each card question (or AskUserQuestion header) starts with."""
    texts: list[str] = []
    if isinstance(data.get("questions"), list):
        for q in data["questions"]:
            if isinstance(q, dict):
                texts += [str(q.get("question") or ""), str(q.get("header") or "")]
    texts.append(str(data.get("question") or ""))
    out: list[str] = []
    for t in texts:
        m = CARD_ID.match(t)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def typing_problems(question: str, labels: list[str]) -> list[str]:
    """A card with no typing box: a tap on "Other" comes back with no words, so it has no such choice and says where
    to type instead (D-2027-01-01-no-other-without-a-box). The fixed "Update it now?" cards are yes or no only."""
    problems = []
    if any(OTHER_LABEL.match(lab) for lab in labels):
        problems.append("take out the `Other` choice: this card has no typing box, so a tap on it brings no answer")
    if labels and not TYPE_LINE.search(question) and not UPDATE_CARD.search(question) and not REPO_UPDATE_CARD.search(question):
        problems.append("end the question with `Or type your own answer in the chat.`")
    return problems


def card_problems(tool: str, data: dict) -> list[str]:
    """What a card is missing from the card shape (ID first, lettered labels, the star pick)."""
    qs = [q for q in data.get("questions") or [] if isinstance(q, dict)] if isinstance(data.get("questions"), list) \
        else [data]
    problems: list[str] = []
    for q in qs:
        question = str(q.get("question") or "")
        labels = [str((o or {}).get("label") or "") for o in q.get("options") or [] if isinstance(o, dict)]
        if not CARD_ID.match(question):
            problems.append("start each card question with its ID (`A1: ...`)")
        if labels and not all(re.match(r"^\s*[a-d]\)\s", lab) for lab in labels):
            problems.append("start each choice label with its letter (`a) ...`)")
        if labels and not any("⭐" in lab for lab in labels):
            problems.append("mark the recommended choice `a) ⭐ <words>`, listed first")
        problems += [] if "questions" in data else typing_problems(question, labels)
    return list(dict.fromkeys(problems))


# ---------- questions already open elsewhere in the project (D-2026-12-23-questions-open-elsewhere) ----------

CARDS_NAME = "ws-open-cards.json"  # a name only this guard uses, in the project's shared files
CARDS_OWNER = "workstation-core ask-guard"
CARD_DAYS = 14   # a noted card older than this is taken as answered
BRANCHES = 20    # newest fetched branches searched for the question
TRUNKS = ("main", "master", "trunk")


def shared_files() -> Path | None:
    """The claude.ai project's shared folder, the one place every session of the project can read; else None."""
    folder = Path(os.environ.get("WORKSTATION_SHARED_FILES") or "/mnt/project-files")
    return folder if folder.is_dir() else None


def noted_cards() -> list[dict]:
    """The open cards sessions of this project noted in the shared files."""
    shared = shared_files()
    if not shared:
        return []
    try:
        data = json.loads((shared / "status-board" / CARDS_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("cards") if isinstance(data, dict) and data.get("owner") == CARDS_OWNER else None
    oldest = time.time() - CARD_DAYS * 86400
    return [r for r in rows or [] if isinstance(r, dict) and float(r.get("at") or 0) > oldest]


def note_shared_card(session: str, cards: list[tuple[str, str]]) -> None:
    """Replace this session's noted cards with (ID, question) pairs; none clears them. Never fails: the note only saves a needless hold."""
    shared = shared_files()
    if not shared or not session:
        return
    before = noted_cards()
    rows = [r for r in before if r.get("session") != session]
    if not cards and len(rows) == len(before):
        return
    rows += [{"id": i, "question": q[:300], "session": session, "at": int(time.time())} for i, q in cards]
    path = shared / "status-board" / CARDS_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"owner": CARDS_OWNER, "cards": rows}, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    except OSError:
        pass


def board_questions() -> list[tuple[str, str]]:
    """(ID, text) of the rows in a status board's open_items.json, where a project keeps its data in the shared files."""
    shared = shared_files()
    out: list[tuple[str, str]] = []
    for path in [*shared.glob("*/open_items.json"), *shared.glob("*/data/open_items.json")] if shared else []:
        try:
            rows = json.loads(path.read_text(encoding="utf-8")).get("rows") or []
            out += [(str(r.get("id") or ""), f"{r.get('item') or ''} {r.get('context') or ''}") for r in rows
                    if isinstance(r, dict)]
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return out


def _git(repo: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=4, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout


def branch_questions(repo: Path, ids: list[str]) -> list[tuple[str, str]]:
    """(ID, line) for lines naming one of the IDs in the open-questions files on the repo's other fetched branches."""
    own = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    refs = []
    for ref in _git(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname)", "refs/remotes").split():
        branch = ref.split("/", 3)[-1]
        if branch != "HEAD" and (branch != own or own in TRUNKS):
            refs.append(ref)
    if not refs:
        return []
    files = list(dict.fromkeys([*open_question_files(repo)[0], DEFAULT_OPEN_Q]))
    found = _git(repo, "grep", "-h", "-w", "-F", *[a for i in ids for a in ("-e", i)], *refs[:BRANCHES], "--", *files)
    return [(i, line) for line in dict.fromkeys(found.splitlines()) for i in ids
            if (m := ID_LINE.match(line)) and m.group(1) == i]


def same_question(one: str, other: str) -> bool:
    """The two texts share at least two key words (IDs get used again once a question is answered)."""
    a, b = set(keywords(one)), set(keywords(other))
    return len(a & b) >= min(2, len(a), len(b))


def open_elsewhere(text: str, payload: dict, known: set[str]) -> set[str]:
    """IDs of the text's questions, not in known, that another chat of the project already has open."""
    asked = {i: block for i, block, _ in question_blocks(text) if i in choice_ids(text) and i not in known}
    if not asked:
        return set()
    seen = [(str(r.get("id") or ""), str(r.get("question") or "")) for r in noted_cards()] + board_questions()
    found = {i for i, q in seen if i in asked and same_question(asked[i], q)}
    for repo in project_repos(str(payload.get("cwd") or os.getcwd())):
        left = [i for i in asked if i not in found]
        if not left:
            break
        found |= {i for i, line in branch_questions(repo, left) if same_question(asked[i], line)}
    return found


# ---------- open cards ----------

ASYNC_CARD = re.compile(r"(?:^|__)(?:request_decision|ask_decision)$")
CLOSE_CARD = re.compile(r"(?:^|__)close_decision$")
ANSWER_HINT = re.compile(r"\b(decision|chose|chosen|picked|selected|answered)\b", re.I)


def open_card_ids(entries: list[dict]) -> list[str]:
    """IDs of earlier request_decision / ask_decision cards that look still open: no close_decision call after
    them, and no later message that names the ID or reads as a card answer. Unsure means not open."""
    opened: list[str] = []
    for entry in entries:
        text = user_text(entry)
        if text is not None and opened:
            named = [i for i in opened if re.search(r"\b%s\b" % re.escape(i), text)]
            if named:
                opened = [i for i in opened if i not in named]
            elif ANSWER_HINT.search(text):
                opened = []
        for use in tool_uses(entry):
            name = str(use.get("name") or "")
            if CLOSE_CARD.search(name):
                opened = []
            elif ASYNC_CARD.search(name) and isinstance(use.get("input"), dict):
                opened += [i for i in card_ids(name, use["input"]) if i not in opened]
    return opened


WAKE = re.compile(r"<wake\b(?=[^>]*\breason=\"decision-chosen\")[^>]*>(.*?)</wake>", re.S)
RELAYED = re.compile(r"<coordinator-relay\b.*?</coordinator-relay>", re.S)


def tapped_cards(prompt: str) -> list[tuple[str, list[str]]]:
    """(message id, question IDs named in the tap's own text) for each card the owner tapped, from the wakes in this
    prompt. The id comes only from the notes after the project element, never from a message inside it."""
    found = []
    for body in WAKE.findall(RELAYED.sub("", prompt)):
        message, _, notes = body.rpartition("</project>")
        hit = re.search(r"\bdecision_id\s*=\s*(cmsg_\w+)", notes)
        if hit:
            asked = html.unescape(html.unescape(message)).rpartition("on the decision card asking")[2]
            found.append((hit.group(1), re.findall(r"^\W*([A-Z]\d{1,2})\b", asked)))
    return found


def run_prompt(payload: dict) -> int:
    """Clear a tapped card from the session's open cards: by message id, or by question ID for a card whose message id
    was never noted (it went out before this version)."""
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    note_reads(str(payload.get("prompt") or ""))  # a live read that another session passed on
    state = load_state(session)
    if state.pop("listed_prs", None) is not None:  # a new turn: PR states read in the last one no longer count
        save_state(session, state)
    picks = owner_picks(str(payload.get("prompt") or ""))
    if picks:
        finish_questions(session, picks, only_open=True)
    clear_taps(payload, session, state)
    if not owner_reads_tools_only(session, []):  # plain-text replies: a hook can't add to them, so hand over the list
        lacking = questions_without_card(sync_questions(payload, session), payload, session)
        if lacking:
            listed = "\n".join(lacking.values())
            if len(listed) > 7000:
                listed = f"Print them with: python \"{Path(__file__).resolve()}\" open-questions {session}"
            note = ("Open questions with no card (D-2027-01-01-no-card-means-listed): end every reply to the owner with an "
                    f"Open questions section holding each of these in full, or put them on cards: {', '.join(lacking)}.\n"
                    + listed)
            print(json.dumps({"additional_context": note} if is_cursor(payload) else {"hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit", "additionalContext": note}}))
    return 0


def clear_taps(payload: dict, session: str, state: dict) -> None:
    """Take the cards the owner tapped in this prompt off the open ones, and their questions off the list."""
    taps = tapped_cards(str(payload.get("prompt") or ""))
    if not taps:
        return
    noted = state.get("card_messages") if isinstance(state.get("card_messages"), dict) else {}
    done: set[str] = set()
    for message_id, ids in taps:
        if message_id in noted:
            done |= set(noted.pop(message_id))
        else:
            known = {i for card in noted.values() for i in card}
            done |= {i for i in ids if i not in known}
    if done:
        finish_questions(session, done)
        state["open_cards"] = [i for i in state.get("open_cards") or [] if i not in done]
        state["card_messages"] = noted
        save_state(session, state)
        if any(c.get("session") == session and c.get("id") in done for c in noted_cards()):
            note_shared_card(session, [(str(c.get("id")), str(c.get("question") or "")) for c in noted_cards()
                                       if c.get("session") == session and c.get("id") not in done])


def run_post(payload: dict) -> int:
    """Note the message id a posted card got, so the owner's tap on it can be matched."""
    tool = str(payload.get("tool_name") or "")
    if tool.endswith(("__list_prs", "__list_threads")):
        note_listed_prs(payload)
        return 0
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    ids = card_ids(tool, data) if ASYNC_CARD.search(tool) else []
    answer = json.dumps(payload.get("tool_response"), ensure_ascii=False)
    hit = re.search(r"\b(?:message|decision)_id\W+(cmsg_\w+)", answer)
    every = set(re.findall(r"\bcmsg_\w+", answer))
    message_id = hit.group(1) if hit else every.pop() if len(every) == 1 else ""
    if ids and message_id:
        session = str(payload.get("session_id") or payload.get("conversation_id") or "")
        state = load_state(session)
        noted = state.get("card_messages") if isinstance(state.get("card_messages"), dict) else {}
        state["card_messages"] = dict(list({**noted, message_id: ids}.items())[-90:])
        save_state(session, state)
    return 0


def open_card_check(tool: str, data: dict, session: str) -> str | None:
    """The hold reason when a card that is open in front of the owner is sent again, else None. Any number of different
    cards may be open at once (D-2027-01-01-every-question-on-a-card). close_decision clears its card before it runs, so a
    card answered in words or never shown has a way out."""
    if not ASYNC_CARD.search(tool):
        return None
    state = load_state(session)
    messages = state.get("card_messages") if isinstance(state.get("card_messages"), dict) else {}
    posted = {i for ids in messages.values() for i in ids}  # the post hook saw these cards go out
    again = [i for i in card_ids(tool, data) if i in posted and i in (state.get("open_cards") or [])]
    if not again:
        return None
    return ("ask-guard (a card goes out once, D-2026-12-26-cards-once-text-repeats): card held (not shown). Card "
            f"{', '.join(again)} is already in front of the owner and has no answer yet: a card is posted once "
            "and never again while it is open, and replies do not repeat its question. Only when the owner asked to "
            "see it again, or answered it in words: call close_decision on the old card first, then post. Cards for "
            "other questions can go out now: many may be open at once.")


def close_cards(state: dict, message_id: str) -> list[str]:
    """Take the card with this message id off the session's open cards and return the IDs still open. A card whose
    message id was never noted: the only open card is meant, else the ones with no noted message id."""
    noted = state.get("card_messages") if isinstance(state.get("card_messages"), dict) else {}
    opened = list(state.get("open_cards") or [])
    if message_id in noted:
        gone = set(noted.pop(message_id))
    else:
        gone = set(opened) if len(opened) == 1 else set(opened) - {i for ids in noted.values() for i in ids}
    state["card_messages"] = noted
    state["open_cards"] = [i for i in opened if i not in gone]
    return state["open_cards"]


THREAD_CARD = re.compile(r"^mcp__hearthbot__request_decision$")


def thread_card_check(tool: str, data: dict, session: str) -> str | None:
    """In a claude.ai project thread (its card tool is request_decision; the main chat's is ask_decision), the hold
    reason for a question card, once per question ID: threads send their questions to the main chat, which posts
    the cards (D-2026-12-26-cards-once-text-repeats). Sent again, it goes through: the question stops all
    work and only the owner can clear it."""
    if not THREAD_CARD.match(tool) or os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") != "1":
        return None
    ids = card_ids(tool, data)
    state = load_state(session)
    held = set(state.get("thread_card_held") or [])
    if not ids or set(ids) <= held:
        return None
    state["thread_card_held"] = sorted(held | set(ids))
    save_state(session, state)
    return ("ask-guard (the main chat asks, D-2026-12-26-cards-once-text-repeats): card held (not shown). In a "
            "project the main chat posts the question cards, so a thread does not "
            f"post cards or questions to the owner by itself. Send {', '.join(ids)} in full to the main chat with "
            "message_coordinator (ID, one line of context, every choice, the ⭐ pick, how much it blocks), write it in "
            "the repo's open-questions file, and keep working on your pick. Only when it stops all work and only the "
            "owner can clear it, send this card again: the guard holds each question for this only once.")


def note_open_cards(tool: str, data: dict, session: str) -> None:
    """Add the IDs of a request_decision / ask_decision card that went out to the session's open cards."""
    ids = card_ids(tool, data) if ASYNC_CARD.search(tool) else []
    if ids:
        state = load_state(session)
        state["open_cards"] = [i for i in state.get("open_cards") or [] if i not in ids] + ids
        save_state(session, state)
        mine = [(str(c.get("id")), str(c.get("question") or "")) for c in noted_cards() if c.get("session") == session
                and c.get("id") in state["open_cards"] and c.get("id") not in ids]
        note_shared_card(session, mine + [(i, str(data.get("question") or "")) for i in ids])


def note_asked(text: str, session: str) -> None:
    """Record the IDs of ID'd questions with choices that went out in a text, so listing them again in later
    replies needs no new Checked: line, and a later reply that asks one again is held
    (D-2026-12-26-cards-once-text-repeats)."""
    blocks = asked_blocks(text)
    if blocks:
        state = load_state(session)
        state["asked"] = sorted(set(state.get("asked") or []) | set(blocks))
        before = state.get("asked_text") if isinstance(state.get("asked_text"), dict) else {}
        state["asked_text"] = dict(list({**before, **{i: b[:300] for i, b in blocks.items()}}.items())[-20:])
        save_state(session, state)


def owner_reads_tools_only(session: str, uses: list[dict]) -> bool:
    """True where plain reply text never reaches the owner: a claude.ai project session (main chat or thread), where
    only hearthbot tool calls do. Such a session has no transcript on disk, so the environment and this guard's own
    record of a hearthbot call count as well as the turn's tool uses."""
    if os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") == "1":
        return True
    if any(str(u.get("name") or "").startswith("mcp__hearthbot__") for u in uses):
        return True
    return bool(load_state(session).get("hearthbot"))


def carded_from_transcript(entries: list[dict]) -> set[str]:
    ids: set[str] = set()
    for entry in entries:
        for use in tool_uses(entry):
            name = str(use.get("name") or "")
            if CARD_TOOL.search(name) and isinstance(use.get("input"), dict):
                ids.update(card_ids(name, use["input"]))
    return ids


def choice_ids(text: str) -> list[str]:
    """IDs of the ID'd questions in a text that offer lettered choices (or a star pick)."""
    out: list[str] = []
    for line in visible_lines(text):
        stripped = line.strip()
        m = ID_LINE.match(stripped)
        if m and (CHOICES.search(stripped) or "⭐" in stripped) and m.group(1) not in out:
            out.append(m.group(1))
    return out


def drop_carded(units: list[str], has_id: bool, carded: set[str]) -> tuple[list[str], bool]:
    """Leave out reminder lines for questions already on a card; has_id stays only for uncarded ID'd questions."""
    kept, still_id = [], False
    for u in units:
        m = ID_LINE.match(u)
        if m and m.group(1) in carded:
            continue
        if m:
            still_id = True
        kept.append(u)
    return kept, has_id and still_id


CARD_STEPS = (
    "Put each one on its own tappable card with this surface's card tool (claude.ai project: request_decision; "
    "Claude Code: AskUserQuestion; Cursor: AskQuestion): the question starts with its ID (`A1: ...`), each choice "
    "label starts with its letter (`a) ...`), the ⭐ pick first as `a) ⭐ <words>` and set as the card's recommended "
    "choice where the tool has one, and `Or type your own answer in the chat.` at the end of the question where the card has no typing "
    "box of its own (request_decision, ask_decision; no `Other` choice there). The reply that asks it writes it out once in full (ID, one line of context, "
    "every choice); later replies do not repeat a question that has its card. Every open question gets its own card now: "
    "many may be open at once. In a claude.ai project thread, send the question to the main chat with message_coordinator "
    "instead of a card: the main chat posts the cards. "
)
OPEN_ELSEWHERE = (
    "A question another chat of this project already has open needs no card here: never make a second card for it, "
)
SEND_AGAIN = (
    OPEN_ELSEWHERE + "send the same text again unchanged and it goes through. Do the same if this surface has no card tool."
)


def card_check(text: str, payload: dict, state: dict, mode: str, project: bool = False) -> str | None:
    """The hold reason when a text asks ID'd questions with choices that never had a card, else None."""
    if state.get("no_card_tool"):
        return None
    ids = choice_ids(text)
    if not ids:
        return None
    carded = set(state.get("carded") or [])
    carded |= carded_from_transcript(iter_entries(str(payload.get("transcript_path") or "")))
    open_ids = [i for i in ids if i not in carded]
    if not open_ids:
        return None
    nagged = set(state.get("card_nagged") or [])
    if any(i in nagged for i in open_ids):
        # held once already and sent again as text: open in another chat, or no card tool here
        if project:
            state["carded"] = sorted(carded | set(open_ids))
        else:
            state["no_card_tool"] = True
        return None
    state["card_nagged"] = sorted(nagged | set(open_ids))
    joined = ", ".join(open_ids)
    if mode == "stop":
        return (f"ask-guard (question cards, D-2026-12-21-question-cards): your reply asked {joined} as text with "
                "choices; the owner answers on cards. " + CARD_STEPS + "Post the cards now. " + OPEN_ELSEWHERE
                + "just stop. If this surface has no card tool, say so in one line and stop; the guard will not ask "
                "again.")
    return (f"ask-guard (question cards, D-2026-12-21-question-cards): message held (not sent). {joined} "
            "asks the owner to choose in plain text. " + CARD_STEPS + SEND_AGAIN)


# ---------- questions in full, a carded one written out once (D-2026-12-26-cards-once-text-repeats) ----------

OPEN_HEADING = re.compile(r"^[^\w\n]{0,12}(?:\d+[.)]\s*)?[^\w\n]{0,8}open\s+questions?\b", re.I)
SECTION_HEAD = re.compile(r"^(?:#{1,6}\s|[^\w\s\-*•>]|\*\*[^*]+\*\*\s*:?\s*$|(?:mode|checked)\s*:)", re.I)
POINTER = re.compile(r"\b(?:on|in)\s+(?:the|its|a|their|his)\s+card\b|\bsee\s+(?:the\s+)?(?:card|above|below|earlier|previous)\b"
                     r"|\bas\s+(?:asked\s+)?(?:above|before)\b|\bsame\s+as\s+(?:above|before)\b|#cmsg_|\(card\)", re.I)
FIRST_CHOICE = re.compile(r"(?:^|[\s(·|:])a\)\s")
CONTEXT_MIN_WORDS = 9  # words between the ID and the first choice: a short title plus one line of context


def question_blocks(text: str) -> list[tuple[str, str, bool]]:
    """(ID, the item's text with its continuation lines, inside an Open questions section) for each ID'd item."""
    blocks: list[list] = []
    inside = False
    for line in visible_lines(text):
        stripped = line.strip()
        if not stripped:
            continue
        found = ID_LINE.match(stripped)
        if not found and OPEN_HEADING.match(stripped):
            inside = not re.search(r"open\s+questions?\W*:?\W*none\b", stripped, re.I)
            continue
        if found:
            blocks.append([found.group(1), stripped, inside])
            continue
        if blocks and line[:1] in (" ", "\t") and not SECTION_HEAD.match(stripped):
            blocks[-1][1] += " " + stripped  # an indented continuation of the item above
            continue
        if SECTION_HEAD.match(stripped) or MERGE_HEADING.match(stripped):
            inside = False
            if blocks:
                blocks.append(["", "", False])  # ends the item above
    return [(i, b, ins) for i, b, ins in blocks if i]


def incomplete_questions(text: str, carded: set[str] | None = None) -> list[tuple[str, str]]:
    """(ID, what is missing) for each open question the reply lists that is not written out in full. A question that
    has its card (carded) may be named in a short line instead: its card went out once and is not repeated."""
    out: list[tuple[str, str]] = []
    for qid, block, inside in question_blocks(text):
        pointer = bool(POINTER.search(block))
        choices = FIRST_CHOICE.search(block)
        if not (inside or pointer or "⭐" in block):
            continue  # a passing mention ("U1 answered: a"), not an open-question item
        if not choices and qid in (carded or ()):
            continue
        if pointer and not choices:
            out.append((qid, "points to a card or an earlier message instead of writing the question out"))
        elif not choices:
            out.append((qid, "has no lettered choices"))
        else:
            before = block[: choices.start()]
            before = re.sub(r"^[\s>*_\-•·❓]*" + re.escape(qid), "", before)
            if len(WORD.findall(before.lower())) < CONTEXT_MIN_WORDS:
                out.append((qid, "has no line of context (what it is and why it matters) before its choices"))
    return out


def own_cards(payload: dict, state: dict) -> set[str]:
    """IDs of the questions this chat put on a card of its own."""
    return set(state.get("own_cards") or []) | carded_from_transcript(
        iter_entries(str(payload.get("transcript_path") or "")))


def full_questions_check(text: str, session: str, limit: int | None = None, payload: dict | None = None,
                         known: set[str] | None = None) -> str | None:
    """The hold reason when a reply lists an open question asked as text only without its context line and choices,
    or points to an earlier message in its place; at most `limit` times in a row, else None. A question on a card of
    this chat may be left out or named. known: questions on the kept list, whose words are the repo's or an earlier
    reply's, so they are not measured again once their choices are there."""
    state = load_state(session)
    missing = [(i, why) for i, why in incomplete_questions(text, own_cards(payload or {}, state))
               if i not in (known or ()) or "line of context" not in why]
    if not missing:
        if state.get("full_questions_held"):
            state["full_questions_held"] = 0
            save_state(session, state)
        return None
    limit = max_blocks() if limit is None else limit
    if int(state.get("full_questions_held") or 0) >= limit:
        state["full_questions_held"] = 0
        save_state(session, state)
        return None
    state["full_questions_held"] = int(state.get("full_questions_held") or 0) + 1
    save_state(session, state)
    shown = "; ".join(f"{qid} {why}" for qid, why in missing[:4])
    return ("ask-guard (open questions in full, D-2026-12-26-cards-once-text-repeats): message held (not sent). A "
            "question asked as text only (no card) is written out in full in every reply until it is answered: "
            "`- **A1 <title>:** <one line: what it is and why it matters>. a) ⭐ <pick> · b) <other>`. Never a link or "
            f"\"see above\" in its place. Not in full: {shown}. Write them out and send again. A question on a "
            "card is left out of the reply.")


def asked_blocks(text: str) -> dict[str, str]:
    """ID -> the item's text, for each ID'd question in a text that offers lettered choices or a star pick."""
    ids = choice_ids(text)
    return {i: block for i, block, _ in question_blocks(text) if i in ids}


def repeated_card_check(text: str, payload: dict, session: str) -> str | None:
    """The hold reason, once per message text, when a reply writes out again a question that has its card and that an
    earlier reply already asked (D-2026-12-26-cards-once-text-repeats); the same text sent again means the owner
    asked to see it."""
    asked = asked_blocks(text)
    if not asked:
        return None
    state = load_state(session)
    cards = own_cards(payload, state)
    before = state.get("asked_text") if isinstance(state.get("asked_text"), dict) else {}
    repeated = [i for i, block in asked.items()
                if i in cards and i in before and same_question(block, str(before[i]))]
    if not repeated:
        return None
    digest = hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]
    if state.get("repeat_held") == digest:
        return None
    state["repeat_held"] = digest
    save_state(session, state)
    return ("ask-guard (a card is not repeated, D-2026-12-26-cards-once-text-repeats): message held (not sent). "
            f"{', '.join(repeated)} is on a card and an earlier reply already wrote it out. A card and its question go "
            "out once and are not repeated while open: leave it out. Only when the owner asked to see it again, send this "
            "message again unchanged.")


# ---------- questions with no card are in every reply (D-2027-01-01-no-card-means-listed) ----------

QUESTIONS_NAME = "ws-open-questions.json"  # a name only this guard uses, in the project's shared files
GITHUB_AGE = 600     # a repo with no clone here is read again on GitHub after this long
GITHUB_BUDGET = 6.0  # seconds for those reads
FILED_ID = re.compile(r"^(?:[-*>|]\s*|#{1,6}\s+|\d+[.)]\s+)?(?:\[ \]\s*)?[*_❓\s]*([A-Z][1-9]\d?)\b(?!\.\d)")
STATUS_NOTE = re.compile(r"(\*\*)\s*\((?:not asked yet|ready to ask)\b(?:[^()]|\([^()]*\))*\)\s*:?\s*", re.I)
SAID_DONE = re.compile(r"\b(?:answered|withdrawn|decided|on hold)\b", re.I)
NOT_DONE = re.compile(r"\b(?:not|no|never|until|once|when|if|after|before|unless|nothing|none|waits?|waiting)\b|n['’]t\b", re.I)
ANY_ID = re.compile(r"\b[A-Z][1-9]\d?\b(?!\.\d)")
OWNER_PICK = re.compile(r"\b([A-Z][1-9]\d?)(?:[a-h]\b|\b\s*(?:[:=,-]|is\b)?\s*\(?(?:[b-h]\b|a\b(?!\s+(?!(?:please|or|and|but|with)\b)[a-z])))(?!['’])")
HUMAN = re.compile(r"<message\b[^>]*\bfrom=\"human\"[^>]*>(.*?)</message>|<cited\b[^>]*\bauthor=\"user\"[^>]*>(.*?)</cited>",
                   re.S)
MACHINE = re.compile(r"<wake\b|<coordinator-relay>|<relay\b|<task-notification>|<system-note>|<cross-session-message\b"
                     r"|\[SYSTEM NOTIFICATION")


def project_repos(cwd: str) -> list[Path]:
    """setup_repos, and in a claude.ai project session also the set-up clones beside the one holding cwd: the open
    questions are the project's, whichever clone the last command ran in."""
    repos = setup_repos(cwd)
    if len(repos) == 1 and os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") == "1":
        return setup_repos(str(repos[0].parent)) or repos
    return repos


def filed_questions(text: str, own_file: bool) -> dict[str, str]:
    """ID -> the question as one list line, for each open entry with lettered choices in an open-questions file."""
    lines = text.splitlines()
    out: dict[str, str] = {}
    for i in sorted(open_question_lines(lines, own_file)):
        m = FILED_ID.match(lines[i])
        if not m:
            continue
        parts = [ln.strip() for ln in lines[i:_entry_end(lines, i, len(lines))] if ln.strip() and not CHECKED.match(ln)
                 and not re.match(r"\s*checked for\b", ln, re.I)]
        entry = re.sub(r"^(?:[-*>|]\s+|#{1,6}\s+|\d+[.)]\s+)?(?:\[ \]\s*)?", "", " ".join(parts))
        entry = re.sub(r"\s(?:Queue|Checked):\s.*$", "", entry)  # notes for the agents
        if FIRST_CHOICE.search(entry):
            out.setdefault(m.group(1), "- " + STATUS_NOTE.sub(r":\1 ", entry))
    return out


def repo_questions(repo: Path) -> dict:
    """The repo's open questions: name, when the trunk copy was fetched, its files, {ID: text} on the trunk, and what
    this checkout added to or took out of them."""
    files, source = open_question_files(repo)
    files = list(dict.fromkeys([*files, DEFAULT_OPEN_Q]))
    url = _git(repo, "config", "--get", "remote.origin.url").strip()
    m = re.search(r"([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    trunk = next((t for t in TRUNKS if _git(repo, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{t}").strip()), "")
    base = _git(repo, "merge-base", "HEAD", f"origin/{trunk}").strip() if trunk else ""
    here: dict[str, str] = {}
    top: dict[str, str] = {}
    start: dict[str, str] = {}
    for name in files:
        own_file = bool(source) and name != DEFAULT_OPEN_Q
        try:
            here |= filed_questions((repo / name).read_text(encoding="utf-8", errors="replace"), own_file)
        except OSError:
            pass
        if base:
            top |= filed_questions(_git(repo, "show", f"origin/{trunk}:{name}"), own_file)
            start |= filed_questions(_git(repo, "show", f"{base}:{name}"), own_file)
    at = time.time()
    if base:
        fetched = Path(_git(repo, "rev-parse", "--git-path", "FETCH_HEAD").strip() or "FETCH_HEAD")
        try:
            at = (fetched if fetched.is_absolute() else repo / fetched).stat().st_mtime
        except OSError:
            at = float(_git(repo, "log", "-1", "--format=%ct", f"origin/{trunk}").strip() or 0)
    else:
        top = start = here
    return {"name": m.group(1) if m else str(repo), "at": at, "files": files, "own": bool(source), "open": top,
            "added": {i: q for i, q in here.items() if i not in start and i not in top},
            "gone": {i: q for i, q in start.items() if i not in here}}


def load_store(session: str) -> dict:
    """The kept questions: the project's shared file, else this session's own record."""
    shared = shared_files()
    data = load_state(session).get("questions")
    if shared:
        try:
            data = json.loads((shared / "status-board" / QUESTIONS_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict) and data.get("owner") != CARDS_OWNER:
            data = None
    data = data if isinstance(data, dict) else {}
    return {"owner": CARDS_OWNER} | {k: data[k] if isinstance(data.get(k), dict) else {} for k in ("repos", "asked", "done")}


def save_store(session: str, store: dict) -> None:
    """Never fails: with no kept copy the next reply builds it again."""
    oldest = time.time() - CARD_DAYS * 86400
    for part in ("asked", "done"):
        store[part] = {i: r for i, r in store[part].items() if isinstance(r, dict) and float(r.get("at") or 0) > oldest}
    shared = shared_files()
    if not shared:
        state = load_state(session)
        state["questions"] = store
        save_state(session, state)
        return
    path = shared / "status-board" / QUESTIONS_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = json.dumps(store, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        if not path.is_file() or path.read_text(encoding="utf-8") != new:
            path.write_text(new, encoding="utf-8")
    except (OSError, ValueError):
        pass


def take_snapshot(store: dict, name: str, row: dict) -> None:
    """Keep a repo's trunk list when it is newer than the kept one. A question that left the file was answered."""
    old = store["repos"].get(name) if isinstance(store["repos"].get(name), dict) else {}
    if float(old.get("at") or 0) > float(row["at"]):
        return
    for i, q in (old.get("open") or {}).items():
        if i not in row["open"] and same_question(q, str((store["asked"].get(i) or {}).get("text") or "")):
            store["asked"].pop(i, None)
    store["repos"][name] = row


def github_snapshot(name: str, row: dict, guard) -> dict | None:
    """The same list read from the repo's default branch on GitHub, for a session with no clone of it; else None."""
    found: dict[str, str] = {}
    for f in row.get("files") or [DEFAULT_OPEN_Q]:
        got = guard.gh_api(f"repos/{name}/contents/{f}")
        if not isinstance(got, dict) or not got.get("content"):
            return None
        text = base64.b64decode(got["content"]).decode("utf-8", errors="replace")
        found |= filed_questions(text, bool(row.get("own")) and f != DEFAULT_OPEN_Q)
    return dict(row, at=time.time(), open=found)


def sync_questions(payload: dict, session: str) -> dict:
    """The kept questions, brought up to date with the repos this session can read."""
    store = load_store(session)
    now = time.time()
    local = set()
    for repo in project_repos(str(payload.get("cwd") or os.getcwd())):
        row = repo_questions(repo)
        name, added, gone = row.pop("name"), row.pop("added"), row.pop("gone")
        local.add(name)
        take_snapshot(store, name, row)
        for i, q in added.items():
            if i not in store["done"]:
                store["asked"].setdefault(i, {"text": q, "session": session, "at": now})
        for i, q in gone.items():
            if i in store["repos"][name]["open"]:
                store["done"].setdefault(i, {"text": q, "at": now})
            if same_question(q, str((store["asked"].get(i) or {}).get("text") or "")):
                store["asked"].pop(i, None)
    guard = None
    deadline = time.monotonic() + GITHUB_BUDGET
    for name, row in list(store["repos"].items()):
        if name in local or not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or not shared_files() \
                or now - max(float(row.get("at") or 0), float(row.get("tried") or 0)) < GITHUB_AGE:
            continue
        guard = guard or pr_guard_module()
        if not guard or time.monotonic() > deadline:
            break
        guard._deadline = deadline
        try:
            fresh = github_snapshot(name, row, guard)
        except Exception:  # noqa: BLE001 - keep the kept copy
            fresh = None
        finally:
            guard._deadline = None
        if fresh:
            take_snapshot(store, name, fresh)
        else:
            row["tried"] = now
    save_store(session, store)
    return store


def questions_without_card(store: dict, payload: dict, session: str) -> dict[str, str]:
    """ID -> text of every open question that is on no open card, in a steady order."""
    texts: dict[str, str] = {}
    for row in store["repos"].values():
        texts |= row.get("open") or {}
    texts |= {i: str(r.get("text") or "") for i, r in store["asked"].items()}
    carded = set(load_state(session).get("open_cards") or []) | carded_from_transcript(
        iter_entries(str(payload.get("transcript_path") or "")))
    for c in noted_cards():
        i = str(c.get("id") or "")
        if i in texts and same_question(texts[i], str(c.get("question") or "")):
            carded.add(i)
    done = {i for i, r in store["done"].items() if i in texts and (not r.get("text") or same_question(texts[i], r["text"]))}
    return {i: texts[i] for i in sorted(texts, key=lambda i: (i[0], int(i[1:]))) if i not in carded | done and texts[i]}


def finish_questions(session: str, ids, only_open: bool = False) -> None:
    """Note questions as answered, so they leave the list at once, before the repo's file is changed."""
    store = load_store(session)
    cards = {str(c.get("id")): str(c.get("question") or "") for c in noted_cards()}
    for i in ids:
        text = str((store["asked"].get(i) or {}).get("text") or "") or next(
            (r["open"][i] for r in store["repos"].values() if i in (r.get("open") or {})), "")
        if text or not only_open:
            store["done"][i] = {"text": text or cards.get(i, ""), "at": time.time()}
            store["asked"].pop(i, None)
    save_store(session, store)


def said_done(text: str) -> set[str]:
    """IDs a line of the reply calls answered, withdrawn or on hold ("A1 answered: a")."""
    out: set[str] = set()
    for line in visible_lines(text):
        m = SAID_DONE.search(line)
        if m and not FIRST_CHOICE.search(line) and not NOT_DONE.search(line[: m.start()]):
            out.update(ANY_ID.findall(line[: m.start()]))
    return out


def owner_picks(prompt: str) -> set[str]:
    """IDs the owner answered in his own words ("A1 a, B2: c")."""
    parts = [a or b for a, b in HUMAN.findall(prompt)]
    words_ = "\n".join(parts) if parts else "" if MACHINE.search(prompt) else prompt
    return set(OWNER_PICK.findall(words_))


def add_questions(text: str, questions: dict[str, str]) -> str:
    """The reply with these questions in its Open questions section: a short line that stands for one is taken out, and
    a section is made above the to-dos, the merge list and the Mode line when the reply has none."""
    lines = (text or "").splitlines()
    kept, fenced = [], False
    for line in lines:
        fenced ^= bool(FENCE.match(line))
        m = ID_LINE.match(line.strip())
        short = re.match(r"^\W*still\s+open\b", line, re.I)
        if not fenced and ((m and m.group(1) in questions) or (short and set(ANY_ID.findall(line)) & set(questions)
                                                              and set(ANY_ID.findall(line)) <= set(questions))):
            continue
        kept.append(line)
    lines, block = kept, list(questions.values())
    outside, fenced = [], False
    for i, line in enumerate(lines):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            outside.append(i)

    def ends(i: int) -> bool:
        bare = lines[i].strip()
        return bool(bare) and not ID_LINE.match(bare) and bool(SECTION_HEAD.match(bare) or MERGE_HEADING.match(bare)
                                                               or re.match(r"(?:WS|HB) updated:", bare))

    head = next((i for i in outside if OPEN_HEADING.match(lines[i].strip()) and not ID_LINE.match(lines[i].strip())), None)
    if head is None:
        at = next((i for i in outside if MERGE_HEADING.match(lines[i].strip()) or MODE_LINE.match(lines[i])
                   or re.match(r"^\W*for you\b\W*$", lines[i].strip(), re.I)
                   or re.match(r"(?:WS|HB) updated:", lines[i].strip())), len(lines))
        block = ["❓ **Open questions**", *block]
    else:
        if re.search(r"open\s+questions?\W*none\b", lines[head], re.I):
            lines[head] = "❓ **Open questions**"
        at = next((i for i in outside if i > head and ends(i)), len(lines))
    above, below = lines[:at], lines[at:]
    while above and not above[-1].strip():
        above.pop()
    gap = [] if head is not None and len(above) - 1 >= head else [""]
    return "\n".join([*above, *(gap if above else []), *block, *([""] + below if below else [])])


def complete_reply(text: str, payload: dict, session: str) -> tuple[str, dict[str, str], set[str]]:
    """(the reply with every open question that has no card, the ones that were added, every ID on the kept list). Also keeps questions the reply
    asks as text and takes off the ones it calls answered."""
    store = load_store(session)  # brought up to date just before (sync_questions)
    full = {i: block for i, block, _ in question_blocks(text) if FIRST_CHOICE.search(block)}
    done = said_done(text) - set(full)
    if done:
        finish_questions(session, done, only_open=True)
        store = load_store(session)
    listed = questions_without_card(store, payload, session)
    lacking = {i: q for i, q in listed.items() if i not in full}
    return (add_questions(text, lacking) if lacking else text), lacking, set(listed)


def missing_list_check(text: str, payload: dict, session: str) -> str | None:
    """For a finished plain-text reply: the hold reason, with the list to send, when it lacks an open question that has
    no card; once, then the next reply is free to end."""
    sync_questions(payload, session)
    _, lacking, _ = complete_reply(text, payload, session)
    keep_asked(text, session)
    state = load_state(session)
    if not lacking or state.get("list_held"):
        state["list_held"] = False
        save_state(session, state)
        return None
    state["list_held"] = True
    save_state(session, state)
    return ("ask-guard (no card means listed, D-2027-01-01-no-card-means-listed): your reply already reached the owner "
            "without these open questions, which are on no card. Send them now in one short follow-up reply, as they are "
            "here (or put each on a card). One that is answered: say `A1 answered: <choice>` and take it out of the "
            "repo's open-questions file.\n\n❓ **Open questions**\n" + "\n".join(lacking.values()))


def keep_asked(text: str, session: str) -> None:
    """Keep the questions a sent reply asked as text, so the next replies carry them too."""
    store = load_store(session)
    for i, block, _ in question_blocks(text):
        if not FIRST_CHOICE.search(block):
            continue
        was = store["done"].get(i)
        if was and (not was.get("text") or same_question(block, was["text"])):
            continue  # an old list pasted again does not reopen an answered question
        store["done"].pop(i, None)
        store["asked"][i] = {"text": re.sub(r"^(?![-*•]\s)", "- ", block), "session": session, "at": time.time()}
    save_store(session, store)


def run_open_questions(argv: list[str]) -> int:
    """`open-questions [session id]`: print the open questions with no card, one list line each."""
    session = argv[0] if argv else ""
    payload = {"cwd": os.getcwd()}
    for q in questions_without_card(sync_questions(payload, session), payload, session).values():
        print(q)
    return 0


# ---------- open questions recorded in the repo (D-2026-12-23-repo-not-artifacts) ----------

def setup_repos(cwd: str) -> list[Path]:
    """Set-up repos (a repo-profile.json at the root) holding cwd, or one level below it (a project session)."""
    try:
        here = Path(cwd)
        here = here if here.is_dir() else here.parent
    except OSError:
        return []
    for d in [here, *here.parents]:
        try:
            if (d / "repo-profile.json").is_file():
                return [d]
            if (d / ".git").exists():
                return []
        except OSError:
            return []
    out = []
    try:
        for child in sorted(here.iterdir()):
            if child.is_dir() and (child / "repo-profile.json").is_file() and (child / ".git").exists():
                out.append(child)
    except OSError:
        pass
    return out


OPEN_Q_KEY = "open_questions"  # repo-profile.json key naming the repo's open-questions file(s)
DEFAULT_OPEN_Q = "BACKLOG.md"


def _repo_paths(repo: Path, names) -> list[str]:
    """The names that are files inside repo (no `#anchor`, no escape outside the repo), in order, no repeats."""
    out = []
    try:
        root = repo.resolve()
    except OSError:
        return out
    for n in names:
        n = str(n).split("#", 1)[0].strip().strip("/\\")
        if not n or n in out:
            continue
        try:
            f = (repo / n).resolve()
            if f.is_file() and (f == root or root in f.parents):
                out.append(n)
        except OSError:
            continue
    return out


def open_question_files(repo: Path) -> tuple[list[str], str]:
    """(repo-relative files holding the repo's open questions, where that came from) (D-2026-12-23-open-questions-file):
    the repo-profile.json `open_questions` key, else the paths on the AGENTS.md role-table row whose role mentions open
    questions, else BACKLOG.md. A named file that does not exist is skipped; with none left, BACKLOG.md."""
    try:
        prof = json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prof = {}
    val = prof.get(OPEN_Q_KEY) if isinstance(prof, dict) else None
    vals = [val] if isinstance(val, str) else val if isinstance(val, list) else []
    named = _repo_paths(repo, [v for v in vals if isinstance(v, str)])
    if named:
        return named, f"repo-profile.json `{OPEN_Q_KEY}`"
    try:
        agents = (repo / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        agents = ""
    for line in agents.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2 or not re.search(r"open[ -]questions?", cells[0], re.I):
            continue
        found = re.findall(r"`([^`\s]+)`", cells[1]) or re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", cells[1]) \
            or re.findall(r"(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.\w+)", cells[1])
        named = _repo_paths(repo, found)
        if named:
            return named, "the AGENTS.md role table"
    return [DEFAULT_OPEN_Q], ""


def backlog_record_check(tool: str, data: dict, payload: dict, session: str) -> str | None:
    """Hold a card once per ID when the session works in set-up repos and none of their open-questions files
    (open_question_files; BACKLOG.md always counts too) holds the question yet; else None."""
    ids = card_ids(tool, data)
    if not ids:
        return None
    repos = setup_repos(str(payload.get("cwd") or os.getcwd()))
    if not repos:
        return None
    state = load_state(session)
    held = set(state.get("backlog_held") or [])
    texts, homes = [], []
    for r in repos:
        files, source = open_question_files(r)
        homes.append((r.name, files, source))
        for name in dict.fromkeys([*files, DEFAULT_OPEN_Q]):
            try:
                texts.append((r / name).read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
    missing = [i for i in ids if i not in held and not any(re.search(r"\b%s\b" % i, t) for t in texts)]
    if not missing:
        return None
    state["backlog_held"] = sorted(held | set(missing))
    save_state(session, state)
    where = "; ".join(f"{name}: {', '.join(files)}" + (f" (named in {src})" if src else "") for name, files, src in homes)
    own = any(src for _, _, src in homes)
    how = ("the way that file keeps them" if own and len(homes) == 1
           else "under `## Open questions` in BACKLOG.md, or the way the repo's own file keeps them" if own
           else "under `## Open questions`")
    return ("ask-guard (open questions live in the repo, D-2026-12-23-repo-not-artifacts, "
            f"D-2026-12-23-open-questions-file): card held (not shown). {', '.join(missing)} is not in the repo's "
            f"open-questions file ({where}). Write it there in full {how} (ID, one line of context, every choice, the "
            "⭐ pick, the date) and commit it with your next commit, so any agent can repeat it; delete the entry once it "
            "is answered. Then send the card again. If it is already recorded on another branch, send it again as it "
            "is: the guard holds each ID only once. A repo that keeps open questions somewhere else names that file in "
            f"repo-profile.json (`\"{OPEN_Q_KEY}\": \"<path>\"`) or on its AGENTS.md role-table row for open questions.")


# ---------- mode line ----------

MODE_LINE = re.compile(r"^[\s>*_`~-]*mode\s*[:\-]\s*\S", re.I)
MODE_VALUE = re.compile(r"^[\s>*_`~-]*mode\s*[:\-]\s*", re.I)
MODE_WORDS = re.compile(r"\b(integration|short[\s-]?lived|no[\s-]?git|not\s+set)\b", re.I)
_STATE_PATHS = []


def state_paths_module():
    """scripts/state/state_paths.py (the live branch mode lives there), imported once; None when missing."""
    if _STATE_PATHS:
        return _STATE_PATHS[0]
    module = None
    for folder in (os.environ.get("WORKSTATION_STATE_TOOLS") or "",
                   str(Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or "") / "scripts" / "state")
                   if os.environ.get("CLAUDE_PLUGIN_ROOT") else "",
                   str(Path(__file__).resolve().parent.parent / "scripts" / "state")):
        if folder and (Path(folder) / "state_paths.py").is_file():
            sys.path.insert(0, folder)
            try:
                import state_paths as module  # noqa: E402
            except Exception:  # noqa: BLE001 - fail open
                module = None
            finally:
                sys.path.pop(0)
            if module:
                break
    _STATE_PATHS.append(module)
    return module


def repo_mode(cwd: str) -> str | None:
    """The branch mode of the set-up repo holding cwd ('not set' when its profile has none), else None.
    Only the working copy's file: the fallback when state_paths.py cannot be loaded."""
    try:
        p = Path(cwd)
        p = p if p.is_dir() else p.parent
    except OSError:
        return None
    for d in [p, *p.parents]:
        try:
            prof = d / "repo-profile.json"
            if prof.is_file():
                try:
                    data = json.loads(prof.read_text(encoding="utf-8"))
                except ValueError:
                    data = {}
                mode = str(data.get("branch_mode") or "").strip() if isinstance(data, dict) else ""
                return mode or "not set"
            if (d / ".git").exists():
                return None
        except OSError:
            return None
    return None


def live_modes(cwd: str) -> list:
    """[(repo name, {"mode", "source", "note"})] for the session's folder, read live (D-2026-12-22-live-branch-mode):
    the repo holding cwd, or the set-up clones one level below it (a project session that starts in /home/user).
    The trunk is fetched at most every 10 minutes, so a mode the owner saved after the session started is seen."""
    sp = state_paths_module()
    if sp is not None:
        try:
            return sp.folder_modes(cwd, fetch=True)
        except Exception:  # noqa: BLE001 - fall back to the working copy
            pass
    mode = repo_mode(cwd)
    if mode is None:
        return []
    return [(Path(cwd).name, {"mode": None if mode == "not set" else mode, "source": "this checkout", "note": ""})]


def expected_footer(entries: list) -> str:
    pairs = [(name, info.get("mode") or "not set") for name, info in entries]
    if len({mode for _, mode in pairs}) == 1:
        return "Mode: " + pairs[0][1]
    return "Mode: " + " · ".join("%s %s" % pair for pair in pairs)


def has_mode_line(text: str) -> bool:
    return mode_line_value(text) is not None


def mode_line_value(text: str) -> str | None:
    """What the reply's Mode line says (one of its last 3 non-empty lines), or None when it has none."""
    tail = [line for line in (text or "").splitlines() if line.strip()][-3:]
    for line in reversed(tail):
        if MODE_LINE.match(line):
            return MODE_VALUE.sub("", line).strip()
    return None


def _mode_word(word: str) -> str:
    word = re.sub(r"[\s-]+", "-", word.lower())
    return {"shortlived": "short-lived", "nogit": "no-git", "not-set": "not set"}.get(word, word)


def mode_value_ok(value: str, entries: list) -> bool:
    """True when the Mode line names the live mode: the one mode when the repos agree, or each repo's own."""
    expected = {name.lower(): (info.get("mode") or "not set") for name, info in entries}
    found = {_mode_word(w) for w in MODE_WORDS.findall(value or "")}
    if not found:
        return False
    if len(set(expected.values())) == 1 and found == set(expected.values()):
        return True
    segments = re.split(r"[·|;,]", value.lower())
    for name, mode in expected.items():
        segment = next((seg for seg in segments if name in seg), None)
        if segment is None or {_mode_word(w) for w in MODE_WORDS.findall(segment)} != {mode}:
            return False
    return True


def mode_check(text: str, payload: dict, session: str) -> str | None:
    """The hold reason when a reply in a set-up repo has no Mode line, or one that is not the live mode, else None.

    A wrong mode is held every time; a missing line once per session, and once more after the live mode changes.
    The mode is read live before each reply (D-2026-12-22-live-branch-mode)."""
    if not (text or "").strip():
        return None
    entries = live_modes(str(payload.get("cwd") or os.getcwd()))
    if not entries:
        return None
    footer = expected_footer(entries)
    value = mode_line_value(text)
    state = load_state(session)
    told = state.get("mode_footer")
    if value is not None and mode_value_ok(value, entries):
        if told != footer:
            state["mode_footer"] = footer
            save_state(session, state)
        return None
    detail = "; ".join("%s: %s (read from %s)%s" % (name, info.get("mode") or "not set", info.get("source") or "?",
                                                     (" - " + info["note"].rstrip(".")) if info.get("note") else "")
                       for name, info in entries)
    changed = (" The branch mode changed since this session last showed `%s`." % told) if told and told != footer else ""
    state["mode_footer"] = footer
    if value is not None:
        save_state(session, state)
        return ("ask-guard (Mode line, D-2026-12-22-live-branch-mode): message held (not sent). It ends with "
                f"`Mode: {value}`, but the live branch mode is: {detail}.{changed} Work in that mode from now on "
                f"(only the owner changes it), make the last line `{footer}`, and send again.")
    if state.get("mode_held") == footer:
        save_state(session, state)
        return None
    state["mode_held"] = footer
    save_state(session, state)
    return ("ask-guard (Mode line, D-2026-12-18-mode-footer): this repo is set up with workstation-core, so the last "
            f"line of every reply to the owner is `{footer}` (live mode: {detail}).{changed} Add it as the last line "
            "and send again. A missing line is held once per session (and once more after the mode changes); a "
            "wrong one every time.")


# ---------- copy-ready handoffs ----------

RELAY_VERB = r"(?:tell|ask|remind|let|pass|forward|send|paste|copy|give|relay|hand|bring|take|post|start)"
RELAY_TARGET = r"(?:chat|thread|project|agent|session|claude\s+code|cursor|coordinator|window)s?"
RELAY_ASK = re.compile(
    r"(?:^\s*(?:[-*•]|\d+[.)])?\s*(?:\*\*[^*\n]{0,60}\*\*\s*:?\s*)?(?:[^\w\s*`]{1,3}\s*)?"
    r"(?:please\s+|then\s+|now\s+|also\s+|and\s+)?"
    r"|\byou(?:'ll|\s+will)?\s+(?:can\s+|could\s+|should\s+|must\s+|may\s+|need\s+to\s+|have\s+to\s+|want\s+to\s+)"
    r"|\b(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|\bplease\s+)"
    + RELAY_VERB + r"\b(?!\s+(?:me|us)\b)(?!'s)[^.!?\n]{0,120}?\b" + RELAY_TARGET + r"\b",
    re.I | re.M)
# "thread" and "window" are also things on a part: a screw thread, a window cut in a panel. A line that talks about
# one with size or machining words and no chat words is not a handoff ("start the thread at the face and run it
# 9 mm deep"; plugin-problem report from Spark Robotic Projects, 2026-12-24).
PHYSICAL_WORDS = re.compile(
    r"\b(?-i:M)\d|\d\s*(?:mm|cm|in|inch(?:es)?|tpi)\b|\d\s*\""
    r"|\b(?:tap(?:s|ped|ping)?|screws?|bolts?|nuts?|studs?|bores?|holes?|drill(?:s|ed|ing)?|pitch|helicoil|inserts?"
    r"|countersunk|countersinks?|counterbores?|fasteners?|unc|unf|npt|bspp?|turns|engagement|chamfers?|deep|depth"
    r"|diameter|coarse|fine|male|female|internal|external|left-hand|right-hand|cutouts?|panels?|glass|radius|slots?"
    r"|machined?|milled|printed|flange|wall)\b", re.I)
CHAT_WORDS = re.compile(
    r"\b(?:chats?|projects?|coordinator|sessions?|agents?|messages?|repl(?:y|ies)|handoffs?|claude|cursor"
    r"|pull\s+requests?|PRs?|cards?|new\s+(?:thread|window)|(?:other|another|that|separate|same|this)\s+(?:thread|window)"
    r"|threads?\s+(?:for|about|called|named|titled|know|knows))\b|\]\(#", re.I)
PHYSICAL_TARGET = re.compile(r"(?:thread|window)s?$", re.I)
ADDRESS_VERB = re.compile(r"\b(?:tell|ask|remind|let|paste|forward|relay|post)\b", re.I)  # said to a chat, never to a part


def physical_line(line: str) -> bool:
    """True when a line is about a thread or window on a part, not a chat thread or an app window."""
    return bool(PHYSICAL_WORDS.search(line)) and not CHAT_WORDS.search(line)


def relay_ask(line: str) -> bool:
    """True when a line asks the owner to pass something to another chat, thread, project or agent. A match that
    ends on a screw thread or a cut-out window (physical_line) does not count, unless its verb speaks to someone
    (tell, ask, paste ...)."""
    for m in RELAY_ASK.finditer(line):
        if PHYSICAL_TARGET.search(m.group(0)) and physical_line(line) and not ADDRESS_VERB.search(m.group(0)):
            continue
        return True
    return False


SELF_SECTION = re.compile(r"\b(next|done|found|doing|did|progress|status|plan|working\s+on|i'?ll|i\s+will)\b", re.I)
OWNER_WORDS = re.compile(r"\b(you|your|owner)\b", re.I)
SECTION_LINE = re.compile(r"^\s*(?:#{1,6}\s+.+|(?:\d+[.)]\s*)?\*\*[^*\n]+\*\*\s*:?|[^\s\-*•].{0,50}:"
                          r"|(?:\d+[.)]\s*)?[^\w\s]{0,4}\s*[A-Z][\w' ]{0,38})\s*$")
LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s")


def relay_lines(text: str) -> list[str]:
    """Lines that ask the owner to tell, pass or paste something to another chat, thread, project or agent.
    Lines in the agent's own sections (Done, Next, Found ...) and inside code blocks do not count."""
    out, section, in_code, blank = [], "", False, False
    for line in (text or "").splitlines():
        if FENCE.match(line):
            in_code = not in_code
            continue
        if in_code:
            continue
        if not line.strip():
            blank = True
            continue
        after_blank, blank = blank, False
        if SECTION_LINE.match(line) and not relay_ask(line):
            section = line
            continue
        if after_blank and not LIST_ITEM.match(line):
            section = ""  # a new paragraph after a list is no longer part of that section
        if SELF_SECTION.search(section) and not OWNER_WORDS.search(section):
            continue
        if relay_ask(line):
            out.append(line.strip())
    return out


def has_code_block(text: str) -> bool:
    return sum(1 for line in (text or "").splitlines() if FENCE.match(line)) >= 2


def relay_check(text: str, session: str, limit: int | None = None) -> str | None:
    """The hold reason when a message asks the owner to pass something to another chat but carries no copy-ready
    handoff in a code block (D-2026-12-22-copy-ready-handoffs), else None. Held at most `limit` times in a row."""
    lines = relay_lines(text)
    state = load_state(session)
    if not lines or has_code_block(text):
        if state.get("relay_held"):
            state["relay_held"] = 0
            save_state(session, state)
        return None
    limit = max_blocks() if limit is None else limit
    if int(state.get("relay_held") or 0) >= limit:
        state["relay_held"] = 0
        save_state(session, state)
        return None
    state["relay_held"] = int(state.get("relay_held") or 0) + 1
    save_state(session, state)
    shown = "; ".join('"%s"' % (ln if len(ln) <= 160 else ln[:157] + "...") for ln in lines[:2])
    return ("ask-guard (copy-ready handoff, D-2026-12-22-copy-ready-handoffs): message held (not sent). It asks the "
            f"owner to pass something to another chat, thread, project or agent ({shown}) but has no handoff they "
            "can copy. Put the whole handoff in the same message, in one fenced code block the owner pastes as is: "
            "who it is for, why, the full end state, and the exact steps or text, each part starting with a Check "
            "(a file, string or PR that shows it is already done), the same self-contained shape as a plugin-problem "
            "block. If you can reach that chat yourself (message_coordinator, message_thread, send_message), do it "
            "instead and say so. Then send again.")


PROBLEM_BLOCK = re.compile(r"^\W*plugin problem:\s*[a-z][\w-]+", re.I | re.M)


def is_project_session(tool: str) -> bool:
    return tool.startswith("mcp__hearthbot__") or os.environ.get("CLAUDE_CODE_PROJECTS_SESSION") == "1"


def direct_send_check(text: str, session: str, project: bool) -> str | None:
    """In a claude.ai project session, the hold reason when a message asks the owner to pass something to another
    chat, thread or project, or hands him a plugin-problem block (D-2026-12-23-direct-project-handoffs): the session
    can send it itself. Held once per message text; the same text sent again goes on to the copy-ready check."""
    if not project:
        return None
    lines = relay_lines(text)
    if not lines and not PROBLEM_BLOCK.search(text or ""):
        return None
    state = load_state(session)
    digest = hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]
    if state.get("direct_held") == digest:
        return None
    state["direct_held"] = digest
    save_state(session, state)
    shown = "; ".join('"%s"' % (ln if len(ln) <= 160 else ln[:157] + "...") for ln in lines[:2]) or "a plugin-problem block"
    return ("ask-guard (direct handoffs, D-2026-12-23-direct-project-handoffs): message held (not sent). It hands the "
            f"owner something to pass to another chat, thread or project ({shown}), but projects now send to each other "
            "directly and the owner is not the messenger. Send it yourself: a project thread with message_coordinator "
            "(its main chat passes it on; message_thread for a thread whose work depends on yours); a project main chat "
            "with resolve_project_session, then send_message to that project's main chat (problems "
            "with this plugin go to \"HB and WS Plugins\", another plugin's where that plugin says). Then tell the owner in one line that it was sent, or "
            "leave it out. Only if the send failed or there is no such tool, send this message again unchanged, with "
            "the whole handoff in one code block.")


# ---------- merge list ----------

MERGE_ASK = re.compile(
    r"(?:wait(?:s|ing)?\s+(?:for|on)\s+(?:you|your)\b[^.\n]{0,40}\bmerge"
    r"|(?:needs?|awaits?|awaiting|ready\s+for)\s+your\s+merge"
    r"|\byou(?:'ll)?\s+(?:can|could|should|must|need\s+to|have\s+to|will\s+need\s+to)\s+merge\b"
    r"|\bonly\s+you\s+can\s+merge\b|\bfor\s+you\s+to\s+merge\b|\bplease\s+merge\b)", re.I)
PR_REF = re.compile(r"(?:/pull/\d+|\bPRs?\s*#?\d+|#\d+\b|\bpull\s+requests?\b|\bPRs?\b)")
MERGE_HEADING = re.compile(r"^[^\w\n]{0,12}(?:\d+[.)]\s*)?[^\w\n]{0,8}(?:(?:PRs?\s+)?waiting\s+for\s+"
                           r"(?:your|my|the\s+owner'?s)\s+merge\b|(?:PRs?\s+(?:to\s+)?)?merge\s+now\b)", re.I | re.M)
# A line in the merge section that calls its PR not ready (D-2026-12-23-merge-now-list): such a PR is never listed.
NOT_READY = re.compile(
    r"\b(?:checks?|ci|tests?|builds?|status|live)\b[^.\n]{0,40}?\b(?:fail(?:s|ed|ing)?|running|pending|queued"
    r"|in\s+progress|not\s+(?:yet\s+)?(?:started|run|finished|passed)|never\s+(?:started|ran|run|finished))\b"
    r"|\b(?:merge\s+conflicts?|has\s+(?:a\s+)?conflicts?|conflicted|not\s+(?:yet\s+)?ready|keep\s+(?:it\s+)?open"
    r"|stays?\s+open|on\s+hold|behind\s+(?:main|the\s+base|its\s+base))\b"
    r"|(?:\bis\s+(?:still\s+)?a\s+|\(|·\s*)draft\b", re.I)


def merge_section_lines(text: str) -> list[str]:
    """The item lines under the reply's merge heading (`Merge now`, or the older `Waiting for your merge`)."""
    out, inside = [], False
    for line in visible_lines(text):
        stripped = line.strip()
        if MERGE_HEADING.match(stripped):
            inside = True
            continue
        if not inside or not stripped:
            continue
        if stripped.startswith(("-", "*", "•")) or re.match(r"^\d+[.)]\s", stripped):
            out.append(stripped)
        else:
            inside = False
    return out


PR_LINK = re.compile(r"https?://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)", re.I)
READ_BUDGET = 9.0  # seconds for all live reads of one reply, inside the hook's time limit
READ_AGE = 600  # a list_prs answer counts for this turn only, and for ten minutes at most; a PR-READ line for ten minutes
READ_LINE = re.compile(r"PR-READ\s+([\w.-]+/[\w.-]+#\d+)\s+(ready|not-ready|merged|closed)\s+(\d{4}-\d\d-\d\dT[\d:]{8}Z)\s+"
                       r"([0-9a-f]{16})\b")
_PR_GUARD: list = []


def pr_guard_module():
    """hooks/pr-ci-guard.py, which already reads a PR's live state, imported once; None when it can't be."""
    if not _PR_GUARD:
        module = None
        try:
            spec = importlib.util.spec_from_file_location("pr_ci_guard", Path(__file__).resolve().parent / "pr-ci-guard.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception:  # noqa: BLE001 - no reader: the PR counts as not read
            module = None
        _PR_GUARD.append(module)
    return _PR_GUARD[0]


def live_pr(guard, owner: str, repo: str, number: int) -> tuple[str, str]:
    """(state, why) read from GitHub now: 'merged', 'closed', 'not ready' (why says what), 'ready' or 'unread'."""
    try:
        pr = guard.gh_api(f"repos/{owner}/{repo}/pulls/{number}")
        if not isinstance(pr, dict) or not pr.get("state"):
            return "unread", ""
        if pr.get("merged_at") or pr.get("merged"):
            return "merged", ""
        if pr["state"] != "open":
            return "closed", ""
        info = guard.inspect_pr(owner, repo, number)
        if not info:
            return "unread", ""
        why = []
        if info["draft"]:
            why.append("it is a draft")
        elif info["parked"]:
            why.append("it is marked do not merge")
        if info["conflict"]:
            why.append("it has a merge conflict")
        if info["failing"]:
            why.append("a check failed: " + ", ".join(info["failing"][:3]))
        if info["pending"]:
            why.append("checks have not finished: " + ", ".join(info["pending"][:3]))
        if info["behind"] and info["total"]:
            why.append(f"{info['base']} moved on since its checks ran")
        if why:
            return "not ready", "; ".join(why)
        if not info["total"]:  # no check seen: none exist, none started, or they can't be read
            runs = guard.gh_api(f"repos/{owner}/{repo}/commits/{info['head_sha']}/check-runs?per_page=1")
            if not isinstance(runs, dict):
                return "unread", ""
            if guard.base_has_checks(owner, repo, info["base"]):
                return "not ready", "no check has started on it"
        return "ready", ""
    except Exception:  # noqa: BLE001
        return "unread", ""


def listed_pr(state: dict, key: str) -> tuple[str, str]:
    """The same, from this turn's list_prs answer (noted by the post hook, never by the chat)."""
    noted = state.get("listed_prs") if isinstance(state.get("listed_prs"), dict) else {}
    if time.time() - float(noted.get("at") or 0) > READ_AGE:
        return "unread", ""
    row = (noted.get("prs") or {}).get(key)
    if not row:
        return "unread", ""
    if row[0] in ("merged", "closed"):
        return row[0], ""
    if row[0] != "open":
        return "not ready", f"it is {row[0]}"
    if row[1] not in ("", "NONE", "SUCCESS"):
        return "not ready", f"its checks are {row[1].lower()}"
    return "ready", ""


def read_stamp(key: str, state: str, when: str) -> str:
    """The check code of a read line. It catches a line that was typed, edited or re-dated; the plugin is public, so it
    does not stop a chat that sets out to forge one."""
    return hmac.new(b"workstation-core/pr-read/v1", f"{key.lower()} {state} {when}".encode(), "sha256").hexdigest()[:16]


def pr_reads_path() -> Path:
    return state_path("x").with_name("pr-reads.json")


def note_reads(text: str) -> dict[str, list]:
    """Keep every valid, fresh `PR-READ` line in the text: a live read made by a session that can see the repo (a PC
    session, for example). Returns {pr: [state, time]} of what was taken. The newest read of a PR counts."""
    taken: dict[str, list] = {}
    for key, how, when, stamp in READ_LINE.findall(text or ""):
        try:
            at = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
        if hmac.compare_digest(stamp, read_stamp(key, how, when)) and -300 <= time.time() - at <= READ_AGE:
            if at >= (taken.get(key.lower()) or ["", 0])[1]:
                taken[key.lower()] = [how, at]
    if taken:
        kept = {k: v for k, v in fresh_reads().items() if k not in taken or v[1] > taken[k][1]}
        try:
            pr_reads_path().parent.mkdir(parents=True, exist_ok=True)
            pr_reads_path().write_text(json.dumps({**taken, **kept}), encoding="utf-8")
        except OSError:
            pass
    return taken


def fresh_reads() -> dict[str, list]:
    try:
        data = json.loads(pr_reads_path().read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if time.time() - float(v[1]) <= READ_AGE}
    except (OSError, ValueError, TypeError, AttributeError, IndexError):
        return {}


def passed_on_read(key: str) -> tuple[str, str]:
    how = (fresh_reads().get(key) or ["unread"])[0]
    return ("not ready", "a session that can see it read it as not ready") if how == "not-ready" else (how, "")


def run_read_pr(args: list[str]) -> int:
    """`read-pr <PR link>`: read it live and print one `PR-READ` line for a chat that can't see the repo.
    `read-pr "<PR-READ line>"`: take such a line, so this machine's check counts it for ten minutes."""
    text = " ".join(args)
    links = list(dict.fromkeys((o, r, int(n)) for o, r, n in PR_LINK.findall(text)))
    if not links:
        taken = note_reads(text)
        for key, (how, _) in taken.items():
            print(f"taken: {key} is {how}; it counts for ten minutes from the read")
        if not taken:
            print("nothing taken: give a full pull request link to read, or a PR-READ line exactly as it was printed, "
                  "at most ten minutes old", file=sys.stderr)
        return 0 if taken else 1
    guard = pr_guard_module()
    code = 0
    for owner, repo, number in links:
        if guard:
            guard._deadline = time.monotonic() + 25
        how, why = live_pr(guard, owner, repo, number) if guard else ("unread", "")
        if how == "unread":
            print(f"{owner}/{repo}#{number}: could not be read from here (no access, or GitHub is down)", file=sys.stderr)
            code = 1
            continue
        key, when = f"{owner}/{repo}#{number}", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        how = how.replace(" ", "-")
        print(f"PR-READ {key} {how} {when} {read_stamp(key, how, when)}")
        if why:
            print(f"  why: {why}")
    return code


def note_listed_prs(payload: dict) -> None:
    """Keep what list_prs answered: the app's own live state of the project's PRs, for a chat that can't read GitHub.
    list_threads (include_pull_requests) names no checks: of its rows only merged and closed ones are kept."""
    checks_shown = str(payload.get("tool_name") or "").endswith("__list_prs")
    texts: list[str] = []
    rows: list = []

    def walk(node):
        if isinstance(node, str):
            texts.append(node)
        elif isinstance(node, dict):
            if isinstance(node.get("pull_requests"), list):
                rows.extend(node["pull_requests"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(payload.get("tool_response"))
    for text in list(texts):  # the answer as text, with a notice and a tag around the JSON
        for m in list(re.finditer(r"\{\s*\"", text))[:20]:
            try:
                walk(json.JSONDecoder().raw_decode(text[m.start():])[0])
                break
            except ValueError:
                continue
    prs = {}
    for row in rows:
        if isinstance(row, dict) and row.get("repo") and row.get("number"):
            how = str(row.get("state") or "").lower()
            if checks_shown or how in ("merged", "closed"):
                prs[f"{row['repo']}#{row['number']}".lower()] = [how, str(row.get("ci_rollup_state") or "").upper()]
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    state = load_state(session)
    if not checks_shown:  # adds its "no" to what list_prs said this turn, never replaces it
        prs = {**((state.get("listed_prs") or {}).get("prs") or {}), **prs}
    state["listed_prs"] = {"at": time.time(), "prs": prs}
    save_state(session, state)


def merge_links(text: str) -> tuple[list[tuple[str, str, int]], list[str]]:
    """(PRs linked for the owner to merge, merge-section items that name a PR without a full link): everything from the
    merge heading to the next section, and any other line that asks the owner to merge."""
    links: list[tuple[str, str, int]] = []
    bare: list[str] = []
    inside = False
    for line in visible_lines(text):
        stripped = line.strip()
        if MERGE_HEADING.match(stripped):
            inside = True
        elif inside and SECTION_HEAD.match(stripped) and not PR_LINK.search(stripped):
            inside = False
        if not inside and not MERGE_ASK.search(stripped):
            continue
        found = [(o, r, int(n)) for o, r, n in PR_LINK.findall(stripped)]
        links += [f for f in found if f not in links]
        if inside and not found and re.search(r"#\d+\b|\bPRs?\s*\d+", re.sub(r"\]\([^)]*\)", "]", stripped)):
            bare.append(stripped)
    return links, bare


def live_merge_check(text: str, session: str, limit: int | None = None) -> str | None:
    """The hold reason when a PR the reply gives the owner to merge is merged, closed, not ready, or could not be read
    live just now (D-2026-12-25-merge-list-read-live), else None. Held each time: taking the link out always ends it, so a
    GitHub outage never blocks a reply. limit=1 (stop): the reply is already out, one correction is enough."""
    links, bare = merge_links(text)
    if not links and not bare:
        return None
    state = load_state(session)
    if limit is not None and int(state.get("live_merge_held") or 0) >= limit:
        state["live_merge_held"] = 0
        save_state(session, state)
        return None
    guard = pr_guard_module()
    found: dict = {}
    if guard and links:
        guard._deadline = time.monotonic() + READ_BUDGET
        with ThreadPoolExecutor(max_workers=6) as pool:
            for link, got in zip(links, pool.map(lambda x: live_pr(guard, *x), links)):
                found[link] = got
    bad, unread = [], []
    for link in links:
        name = f"{link[0]}/{link[1]}#{link[2]}"
        got = found.get(link) or ("unread", "")
        if got[0] == "unread":
            told = [listed_pr(state, name.lower()), passed_on_read(name.lower())]
            told = [t for t in told if t[0] != "unread"]  # one that says no wins over one that says ready
            got = next((t for t in told if t[0] != "ready"), told[0] if told else got)
        if got[0] == "unread":
            unread.append(name)
        elif got[0] != "ready":
            bad.append(f"- {name}: " + (f"not ready, {got[1]}" if got[0] == "not ready" else f"already {got[0]}"))
    unread += [b if len(b) <= 120 else b[:117] + "..." for b in bare]
    if not bad and not unread:
        return None
    if limit is not None:
        state["live_merge_held"] = int(state.get("live_merge_held") or 0) + 1
        save_state(session, state)
    msg = ("ask-guard (merge-now list, D-2026-12-25-merge-list-read-live): message held (not sent). The owner clicks "
           "every PR link he sees, so each PR he is given to merge is read live before the reply goes out.\n")
    if bad:
        msg += ("Read just now, not for the list:\n" + "\n".join(bad) + "\nTake each one out, and don't bring it back from "
                "memory or an earlier reply. ")
    if unread:
        msg += ("No live read this turn:\n" + "\n".join(f"- {u}" for u in unread) + "\nThis session could not read "
                "it on GitHub (no access, an outage, or no full PR link). In a claude.ai project, call list_prs "
                "(limit 100) and send again: a PR it lists as open with passed checks goes through. If a session on "
                "one of the owner's PCs can see the repo, have it run `python <its workstation-core folder>/hooks/"
                "ask-guard.py read-pr <PR link>` and send you the PR-READ line exactly as printed; take it here with "
                "the same command (`read-pr \"<the line>\"`) and send again within ten minutes, without that line in your "
                "reply. Otherwise take the link out, and say in one plain line, without a link, that you can't see its state from here. ")
    return msg + "With nothing left to merge, leave the section out. Then send again."


def merge_list_check(text: str, session: str, limit: int | None = None) -> str | None:
    """The hold reason when a reply says a pull request waits on the owner's merge but has no `Merge now` section
    (D-2026-12-20-merge-list), or its merge section lists a PR it calls not ready (D-2026-12-23-merge-now-list),
    else None. At most `limit` times in a row."""
    lines = [ln.strip() for ln in visible_lines(text) if MERGE_ASK.search(ln)]
    state = load_state(session)
    unready = [ln for ln in merge_section_lines(text) if PR_REF.search(ln) and NOT_READY.search(ln)]
    if unready:
        limit = max_blocks() if limit is None else limit
        if int(state.get("merge_list_held") or 0) >= limit:
            state["merge_list_held"] = 0
            save_state(session, state)
            return None
        state["merge_list_held"] = int(state.get("merge_list_held") or 0) + 1
        save_state(session, state)
        shown = unready[0] if len(unready[0]) <= 160 else unready[0][:157] + "..."
        return ("ask-guard (merge-now list, D-2026-12-23-merge-now-list): message held (not sent). The merge list "
                f"names a PR that is not ready (\"{shown}\"). The owner clicks every PR link he sees, so the list holds "
                "only PRs he should merge right now: every check passed on the current base, no conflict, not a "
                "draft. Take that line out (fix your own PR instead; a PR that must stay open or that you merge "
                "yourself is never linked). Then send again.")
    if not lines or not PR_REF.search(text or "") or MERGE_HEADING.search(text or ""):
        if state.get("merge_list_held"):
            state["merge_list_held"] = 0
            save_state(session, state)
        return None
    limit = max_blocks() if limit is None else limit
    if int(state.get("merge_list_held") or 0) >= limit:
        state["merge_list_held"] = 0
        save_state(session, state)
        return None
    state["merge_list_held"] = int(state.get("merge_list_held") or 0) + 1
    save_state(session, state)
    shown = lines[0] if len(lines[0]) <= 160 else lines[0][:157] + "..."
    return ("ask-guard (merge list, D-2026-12-20-merge-list): message held (not sent). It says a pull request waits "
            f"on the owner's merge (\"{shown}\") but has no `🔀 Merge now` section. Add it at the very end, just "
            "above the Mode line: only PRs the owner should merge right now (only he can merge it, every check passed "
            "on the current base, no conflict), a bulleted list of links in merge order, one line each "
            "(`- [<repo> #<n>](<url>) <what it does>`), each state read live from GitHub first. If you may merge it "
            "yourself, do that instead; a PR that is not ready is never linked. Then send again.")


# ---------- end-of-turn sections ----------

# D-2026-12-23-owner-action-replies: a reply ends with its open questions (or `Open questions: none`), and holds no
# section about work that is still running or waiting.
TURN_MARK = re.compile(r"^[^\w\n]{0,12}(?:\d+[.)]\s*)?[^\w\n]{0,8}(?:open\s+questions?|still\s+open)\b", re.I | re.M)
TURN_MIN_WORDS = 60
WAIT_SECTION = re.compile(
    r"^(?![-*•]\s)[^\w\n]{0,12}(?:\d+[.)]\s*)?[^\w\n]{0,8}"
    r"(next(?:\s+steps?)?|in\s+progress|still\s+(?:working|running|going|open)|running(?:\s+now)?|working\s+on"
    r"|waiting(?!\s+(?:on|for)\s+(?:you|your|me|dan|the\s+owner))(?:\s+(?:on|for)\s+[\w\s-]{1,30})?"
    r"|threads?(?:\s+status)?)"
    r"\s*(?:\*\*|__)?\s*(?::.*|\*\*|__)?\s*$", re.I)


def wait_sections(text: str) -> list[str]:
    """Section headings in a reply about work still running or waiting (Next, In progress, Still working ...)."""
    out = []
    for line in visible_lines(text):
        stripped = line.strip()
        m = WAIT_SECTION.match(stripped) if stripped and not ID_LINE.match(stripped) else None
        if m and m.group(1).lower().startswith("thread") and physical_line(stripped):
            continue  # "Thread: M6 x 1.0, 9 mm deep" is about a screw thread, not a list of project threads
        if m:
            out.append(stripped)
    return out


def turn_block_check(text: str, payload: dict, session: str) -> str | None:
    """The hold reason, once per session each, when a reply to the owner in a set-up repo has a section about work
    still running or waiting, or is 60 words or more with no `Open questions` line; else None. A short direct
    answer needs no sections."""
    waits = wait_sections(text)
    long_bare = len(WORD.findall((text or "").lower())) >= TURN_MIN_WORDS and not TURN_MARK.search(text or "")
    if not waits and not long_bare:
        return None
    state = load_state(session)
    if not live_modes(str(payload.get("cwd") or os.getcwd())):
        return None
    if waits and not state.get("wait_section_held"):
        state["wait_section_held"] = True
        save_state(session, state)
        return ("ask-guard (replies carry only what the owner must act on, D-2026-12-23-owner-action-replies): "
                f"message held (not sent). It has a section about work still running or waiting (\"{waits[0][:80]}\"). "
                "Leave that out: lead with the result (Done), then only what the owner must answer, do, merge or "
                "delete (Open questions, For you, Merge now), then the Mode line. Add them and send again; "
                "the guard holds a reply for this only once per session.")
    if long_bare and not state.get("turn_block_held"):
        state["turn_block_held"] = True
        save_state(session, state)
        return ("ask-guard (end-of-turn sections, D-2026-12-23-owner-action-replies): this reply to the owner has no "
                "open questions line. End a reply of more than a few lines with: Done (the result), then Open "
                "questions (each one that is on no card, in full: ID, one line of context, every choice, the ⭐ "
                "pick; one on a card is not listed; else `Open questions: none`), For you (what the owner must do), Merge now (only PRs ready for him to merge), "
                "then the Mode line. Add them and send again. A short direct answer can skip them; the guard holds a "
                "reply for this only once per session.")
    return None


# ---------- modes ----------

LOOKUP_HINT = 'python "{script}" lookup "<your question>"'

ANSWER_STEPS = (
    "If a line answers it, do not ask: act on that answer and cite it in one line (file and line, or your earlier "
    "message). If none answers it, send the question again with one line `Checked: <docs you read> - no answer` "
    "(say in a few words why the hit does not answer it)."
)


def context(payload: dict):
    entries = iter_entries(str(payload.get("transcript_path") or ""))
    roots: list[Path] = []
    cwd = str(payload.get("cwd") or os.getcwd())
    root = doc_root(Path(cwd))
    if root:
        roots.append(root)
    for r in repos_from_tools(entries):
        if r not in roots:
            roots.append(r)
    owner, uses = split_turn(entries)
    return roots, owner, uses


def question_key(unit: str) -> str:
    """What a question is remembered by: its ID, else its key words."""
    m = CARD_ID.match(unit)
    return m.group(1) if m else hashlib.sha1(" ".join(sorted(keywords(unit))).encode()).hexdigest()[:16]


def card_text(data: dict) -> str:
    """Every text on a card, one per line, to find its Checked: line."""
    out = []
    for q in [data, *(data.get("questions") if isinstance(data.get("questions"), list) else [])]:
        if isinstance(q, dict):
            out += [str(v) for v in q.values() if isinstance(v, str)]
            out += [str(v) for o in q.get("options") or [] if isinstance(o, dict) for v in o.values()]
    return "\n".join(re.sub(r"(?<=\s)(?=[*_]*Checked\s*[*_]*\s*:)", "\n", t) for t in out)


def decide(units: list[str], has_id: bool, is_text: bool, text: str, payload: dict, mode: str,
           between=None, checked_text: str = "") -> str | None:
    """The block reason, or None to let the question through. between() runs after the doc search and before the
    Checked: check (the question-card check), and its reason wins when it has one. checked_text: where a card's Checked: line may be."""
    if not units:
        return between() if between else None
    deadline = time.monotonic() + TIME_BUDGET
    roots, owner, uses = context(payload)
    if not roots and not owner:
        return between() if between else None
    secs, nfiles = gather(roots, owner)
    hits = find_hits(units, secs, deadline)
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    state = load_state(session)
    seen = set(state.get("seen") or [])
    if looked_up(uses):
        seen.update(h["id"] for h in hits)
    fresh = [h for h in hits if h["id"] not in seen]
    # one hold per question is enough: once held, a Checked: line that names what was read lets it through, unless a
    # line the session was never shown covers most of the question (D-2026-12-24-one-hold-per-question)
    held = set(state.get("doc_held") or [])
    names = [question_key(u) for u in units]
    if checked_problem(checked_text or text, []) is None:
        fresh = [h for h in fresh if h["chat"] or h["cover"] >= STRONG_COVERAGE or names[h["unit"]] not in held]
    state["doc_held"] = sorted(held | {names[h["unit"]] for h in fresh})
    state["seen"] = list(seen | {h["id"] for h in hits})
    script = Path(__file__).resolve()
    where = ", ".join(r.name for r in roots) or "this chat"
    if fresh:
        state["checked_blocks"] = 0
        save_state(session, state)
        lead = ("your reply asked the owner a question, and these lines" if mode == "stop"
                else "question held (not sent). These lines")
        msg = (f"ask-guard (read before asking, D-2026-12-18-read-before-asking): {lead} in {where} may already "
               f"answer it:\n{render(fresh)}\n")
        if mode == "stop":
            msg += ("Your reply already reached the owner. If a line answers the question, send one short line that "
                    "you found the answer (cite it) and are going ahead, then carry on. If none does, end with one "
                    "line: `Checked: <docs> - no answer`.")
        else:
            msg += ANSWER_STEPS
        return msg
    if between:
        held = between()
        if held:
            return held
        state = load_state(session) | {"seen": state["seen"]}
    problem = checked_problem(text, units) if (mode == "pre" and is_text and has_id) else None
    if problem == "missing" and not drop_carded(units, has_id, set(state.get("carded") or []))[1]:
        problem = None  # sent again after the card hold: open in another chat, which did the looking
    if problem:
        if state.get("checked_blocks", 0) >= max_blocks():
            state["checked_blocks"] = 0
            save_state(session, state)
            return None
        state["checked_blocks"] = state.get("checked_blocks", 0) + 1
        save_state(session, state)
        if problem == "app":
            return ("ask-guard (look before asking, D-2026-12-18-read-before-asking): this question is about how a "
                    "running app works or who can see or do what. Look in its code and in the app itself first; "
                    "if that does not answer it, name the code files and the screens you checked on the `Checked:` "
                    "line and send it again.")
        return ("ask-guard (read before asking, D-2026-12-18-read-before-asking): a decision question to the owner "
                "must show where you looked. Read AGENTS.md, DECISIONS.md, STATE and BACKLOG for it first (or run "
                + LOOKUP_HINT.format(script=script) + f"; it searched {nfiles} docs in {where}), then "
                "add one line `Checked: <files you read> - no answer`, naming the files (not just \"docs\"), and "
                "send it again.")
    state["checked_blocks"] = 0
    save_state(session, state)
    return None


CHECKED_LINE = re.compile(r"(?im)^[\s>*_-]*(?:\*\*)?\s*checked\s*(?:\*\*)?\s*[:\-](.*)$")
NAMED = re.compile(r"[\w-]+\.(?:md|py|ps1|psm1|sh|json|ya?ml|toml|txt|ts|tsx|js|jsx|sql|cs|cpp|c|h|html|css|go|rs)\b"
                   r"|\w[\\/]\w|\b(?:AGENTS|DECISIONS|STATE|BACKLOG|GLOSSARY|SPEC|README|CONTRIBUTING|TASK|CHANGELOG)\b"
                   r"|\b(?:code|screens?|pages?|app|rules?|skills?|transcript|messages?|chat)\b", re.I)
ACCESS_Q = re.compile(r"\b(?:access|permissions?|log\s*-?\s*in|sign\s*-?\s*in|roles?|who\s+can|can\s+(?:see|edit|open|view)"
                      r"|visible\s+to|how\s+(?:does|do|did)\b[^?\n]{0,60}\bwork)", re.I)
CODE_REF = re.compile(r"[\w-]+\.(?:py|ps1|sh|ts|tsx|js|jsx|sql|cs|cpp|c|h|go|rs|html|css|vue|svelte|rb|java|kt)\b"
                      r"|\w/\w|\bcode\b", re.I)
APP_REF = re.compile(r"\b(?:app|screens?|pages?|ran|opened|tried|test\s+server|live\s+server|ui|browser)\b", re.I)


def checked_problem(text: str, units: list[str]) -> str | None:
    """Why an ID'd text question's `Checked:` line falls short, else None: 'missing' (none), 'empty' (names nothing
    read), 'app' (a question on a running app or on access whose line names no code and no screen)."""
    lines = [m.group(1) for m in CHECKED_LINE.finditer(text or "")]
    if not lines:
        return "missing"
    said = " ".join(lines)
    if not NAMED.search(said):
        return "empty"
    if any(ACCESS_Q.search(u) for u in units) and not (CODE_REF.search(said) and APP_REF.search(said)):
        return "app"
    return None


def is_cursor(payload: dict) -> bool:
    return bool(os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload)


def last_reply(payload: dict) -> str:
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    for entry in reversed(iter_entries(str(payload.get("transcript_path") or ""))):
        if entry.get("type") == "user" and user_text(entry) is not None:
            return ""
        content = _content(entry)
        role = entry.get("type") or entry.get("role")
        if role != "assistant":
            continue
        if isinstance(content, str) and content.strip():
            return content
        if isinstance(content, list):
            texts = [str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
            if any(t.strip() for t in texts):
                return "\n".join(texts)
    return ""


def note_elsewhere(text: str, payload: dict, known: set[str], session: str) -> set[str]:
    """open_elsewhere, remembered for the session as questions that have their card."""
    found = open_elsewhere(text, payload, known)
    if found:
        state = load_state(session)
        state["carded"] = sorted(set(state.get("carded") or []) | found)
        save_state(session, state)
    return found


def cards_between(text: str, payload: dict, session: str, mode: str = "pre"):
    """The card check as a step for decide(): loads and saves its own state."""
    def step():
        state = load_state(session)
        tool = str(payload.get("tool_name") or "")
        held = card_check(text, payload, state, mode, is_project_session(tool))
        save_state(session, state)
        return held
    return step


UPDATE_CARD = re.compile(r"\bsetup (?:on|of) [^?\n]{1,80} is out of date\. Update it now\?", re.I)
REPO_UPDATE_CARD = re.compile(r"\brepo\b[^?\n]{0,80} (?:is|are) out of date\. Update (?:it|them) now\?", re.I)


def repo_update_check(tool: str, data: dict) -> str | None:
    """Holds the card that asks whether to update a repo's copied files: they are updated without asking."""
    qs = data.get("questions") if tool == "AskUserQuestion" else [data]
    if not any(REPO_UPDATE_CARD.search(str(q.get("question") or "")) for q in qs or [] if isinstance(q, dict)):
        return None
    return ("ask-guard (D-2026-12-27-repo-files-update-themselves): card held (not shown). A repo's copied files are updated "
            "without asking: do it now on a branch through this repo's own pull request and checks, unless an open pull request "
            "already does it. Leave every file or part that was changed in this repo as it is and name it in the pull request.")


def update_card(tool: str, data: dict) -> bool:
    """True when every question on the card is the plugins' own "The ... setup on this PC is out of date. Update it now?"
    (D-2026-12-24-one-update-question). The decisions that prescribe it are no answer to it, and it lives for minutes,
    so the doc search and the open-questions file check leave it alone."""
    qs = data.get("questions") if tool == "AskUserQuestion" else [data]
    texts = [str(q.get("question") or "") for q in qs or [] if isinstance(q, dict)]
    return bool(texts) and all(UPDATE_CARD.search(t) for t in texts)


def card_shape_between(tool: str, data: dict, session: str):
    """The card-shape check as a step for decide(): holds a badly shaped card once per session."""
    def step():
        problems = card_problems(tool, data)
        state = load_state(session)
        always = [p for p in problems if "typing box" in p]  # an Other choice with nowhere to type never goes out
        if not problems or (state.get("card_shape_held") and not always):
            return None
        state["card_shape_held"] = True
        save_state(session, state)
        return ("ask-guard (question cards, D-2026-12-21-question-cards): card held (not shown). Please "
                + "; ".join(problems) + ". Then send it again; the guard checks the shape only once per session (an `Other` choice with no typing box: every time).")
    return step


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def run_pre(payload: dict) -> int:
    tool = str(payload.get("tool_name") or "")
    data = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    is_card = bool(CARD_TOOL.search(tool))
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    if tool.startswith("mcp__hearthbot__"):
        state = load_state(session)
        closing = bool(CLOSE_CARD.search(tool))
        answered: list[str] = []
        if not state.get("hearthbot") or (closing and state.get("open_cards")):
            state["hearthbot"] = True
            if closing:
                before = list(state.get("open_cards") or [])
                left = close_cards(state, str(data.get("message_id") or ""))
                if data.get("chose") is not None:  # with no choice it is withdrawn: open again, with no card
                    answered = [i for i in before if i not in left]
            save_state(session, state)
        if answered:
            finish_questions(session, answered)
        if closing:
            left = state.get("open_cards") or []
            note_shared_card(session, [(str(c.get("id")), str(c.get("question") or "")) for c in noted_cards()
                                       if c.get("session") == session and c.get("id") in left])
    if not (is_card or re.match(r"^mcp__hearthbot__(reply|post_message|this_task)$", tool)):
        return 0
    state = load_state(session)
    if is_card:
        ids = card_ids(tool, data)
        if ids:
            state["carded"] = sorted(set(state.get("carded") or []) | set(ids))
            state["own_cards"] = sorted(set(state.get("own_cards") or []) | set(ids))
            save_state(session, state)
    units, has_id, is_text = tool_questions(tool, data)
    text = str(data.get("text") or "")
    reply = bool(re.match(r"^mcp__hearthbot__(reply|post_message)$", tool))
    if reply:
        live_modes(str(payload.get("cwd") or os.getcwd()))  # fetches the trunk when the last fetch is old
        sync_questions(payload, session)
    between = None
    if is_card:
        shape = card_shape_between(tool, data, session)
        update = update_card(tool, data)
        if update:
            units = []
        between = lambda: (repo_update_check(tool, data) or shape() or (None if update else thread_card_check(tool, data, session))  # noqa: E731
                           or open_card_check(tool, data, session)
                           or (None if update else backlog_record_check(tool, data, payload, session)))
    if is_text:
        carded = set(state.get("carded") or []) | set(state.get("asked") or []) | carded_from_transcript(
            iter_entries(str(payload.get("transcript_path") or "")))
        carded |= note_elsewhere(text, payload, carded, session)
        units, has_id = drop_carded(units, has_id, carded)
        between = cards_between(text, payload, session)
    reason = decide(units, has_id, is_text, text, payload, "pre", between, card_text(data) if is_card else "")
    if not reason and is_text:
        reason = direct_send_check(text, session, is_project_session(tool)) or relay_check(text, session)
    sent, added, known = text, {}, set()
    if not reason and reply:
        sent, added, known = complete_reply(text, payload, session)
        reason = (full_questions_check(sent, session, payload=payload, known=known)
                  or repeated_card_check(text, payload, session)
                  or merge_list_check(text, session)
                  or live_merge_check(text, session) or turn_block_check(sent, payload, session) or mode_check(text, payload, session))
    if reason:
        deny(reason)
    else:
        note_open_cards(tool, data, session)
        if is_text:
            note_asked(text, session)
        if reply:
            keep_asked(text, session)
        if added:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "allow", "updatedInput": dict(data, text=sent),
                "additionalContext": f"ask-guard (D-2027-01-01-no-card-means-listed): the open questions with no card were added to "
                f"your message for you ({', '.join(added)}). Don't send them again in a second message."}}))
    return 0


def run_stop(payload: dict) -> int:
    if payload.get("stop_hook_active") or (payload.get("loop_count") or 0) > 0:
        return 0
    text = last_reply(payload)
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")
    state = load_state(session)
    units, has_id = text_questions(text)
    carded = set(state.get("carded") or []) | set(state.get("asked") or []) | carded_from_transcript(
        iter_entries(str(payload.get("transcript_path") or "")))
    carded |= note_elsewhere(text, payload, carded, session)
    units, has_id = drop_carded(units, has_id, carded)
    held = decide(units, has_id, True, text, payload, "stop", cards_between(text, payload, session, "stop"))
    if not held:
        _, uses = split_turn(iter_entries(str(payload.get("transcript_path") or "")))
        if not owner_reads_tools_only(session, uses):
            held = relay_check(text, session, limit=1)
            if held:
                held = held.replace("message held (not sent)", "your reply already reached the owner").replace(
                    "Then send again.", "Send the handoff now in one short follow-up reply.")
            if not held:
                held = missing_list_check(text, payload, session) or full_questions_check(
                    text, session, limit=1, payload=payload, known=set(questions_without_card(load_store(session), payload, session)))
                if held:
                    held = held.replace("message held (not sent)", "your reply already reached the owner").replace(
                        "Write them out and send again.", "Send them in full now in one short follow-up reply.")
            if not held:
                held = merge_list_check(text, session, limit=1)
                if held:
                    held = held.replace("message held (not sent)", "your reply already reached the owner").replace(
                        "Then send again.", "Send the section now in one short follow-up reply.")
            if not held:
                held = live_merge_check(text, session, limit=1)
                if held:
                    held = held.replace("message held (not sent)", "your reply already reached the owner").replace(
                        "Then send again.", "Say so now in one short follow-up reply, without the link.").replace(
                        "and send again: a PR", "first: a PR")
            if not held:
                held = turn_block_check(text, payload, session)
                if held:
                    held = held.replace("Add them and send again.", "Send them now in one short follow-up reply.")
            if not held:
                held = mode_check(text, payload, session)
    if held:
        print(json.dumps({"followup_message": held} if is_cursor(payload) else {"decision": "block", "reason": held}))
    return 0


def run_lookup(argv: list[str]) -> int:
    repo = None
    if "--repo" in argv:
        i = argv.index("--repo")
        repo = argv[i + 1] if i + 1 < len(argv) else None
        argv = argv[:i] + argv[i + 2:]
    question = " ".join(argv).strip()
    if not question:
        print('usage: ask-guard.py lookup "<question text>" [--repo DIR]')
        return 2
    root = doc_root(Path(repo or os.getcwd()))
    if not root:
        print(f"ask-guard lookup: no repo or doc folder at {repo or os.getcwd()} (pass --repo DIR)")
        return 1
    secs, nfiles = gather([root], [])
    keys = keywords(question)
    if len(keys) < MIN_KEYWORDS:
        print(f"ask-guard lookup: too few key words ({', '.join(keys) or 'none'}); add the subject words")
        return 0
    hits = find_hits([question], secs, time.monotonic() + 30)
    if not hits:
        print(f"ask-guard lookup: no possible answer in {nfiles} docs in {root} (key words: {', '.join(keys)}). "
              "Read DECISIONS.md and STATE yourself too; then you may ask, with a Checked: line.")
        return 0
    print(f"ask-guard lookup: {len(hits)} possible answer(s) in {root} ({nfiles} docs; key words: {', '.join(keys)}):")
    print(render(hits))
    print("Read each one in full. " + ANSWER_STEPS)
    return 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "lookup":
        return run_lookup(argv[2:])
    if mode == "open-questions":
        return run_open_questions(argv[2:])
    if mode == "read-pr":
        return run_read_pr(argv[2:])
    if os.environ.get("WORKSTATION_ASK_GUARD", "").lower() == "off":
        return 0
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        if mode == "pre":
            return run_pre(payload)
        if mode == "post":
            return run_post(payload)
        if mode == "prompt":
            return run_prompt(payload)
        if mode == "stop":
            return run_stop(payload)
    except Exception:  # fail open: a broken guard must never block or loop a session
        return 0
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    sys.exit(main(sys.argv))
