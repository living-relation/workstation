#!/usr/bin/env python3
"""status-board: every project that uses workstation-core has one status board, made from the plugin's page
template and remade when the template changes (D-2026-12-23-status-board-everywhere).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/status-board.py start   < SessionStart payload  (asks the session to make or remake the board)
    python hooks/status-board.py stop    < Stop payload          (holds the turn's end once while it is still owed)

The session runs the other three itself:

    python hooks/status-board.py render --project "<name>" --repos "<short names>" --out <folder>/index.html
    python hooks/status-board.py record --url <the board's link> [--replaced "<what it replaced>"]
    python hooks/status-board.py record --cannot "<why this session cannot publish a page>"
    python hooks/status-board.py check                           (prints the state; exit 1 when a board is owed)

Why: the owner's rule (2026-12-23) is that every project using this plugin gets a status board from the one
template, that an older status page of another kind is replaced by it, and that boards follow the template when
it changes, enforced rather than written down. A hook cannot publish a page, so it does the part it can: it
knows whether the project's board exists and which template made it, tells the session exactly what to do, and
holds the end of the turn once while the board is still owed.

One board per project, not one per chat:
  - The record is one small file. Where the project has a shared files folder (claude.ai projects:
    /mnt/project-files/status-board/board.json) it lives there, and the first session to be asked claims the job
    for two hours so parallel threads do not each make a board. Elsewhere it is the `status_board` entry of the
    repo's repo-profile.json (committed with the session's next commit).
  - The template's version is the hash of the page file itself, so there is no number to forget: any change to
    the template makes every recorded board "behind" on the next session start.

Not covered, and said plainly: a session with no tool to publish a page (Cursor, a plain terminal) cannot make
the board; it records why and the next session that can publish picks the job up. The hook never deletes or
replaces anything itself. Fails open: any error is exit 0 with no output. Off switch for the owner only:
WORKSTATION_STATUS_BOARD=off.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

DECISION = "D-2026-12-23-status-board-everywhere"
PLUGIN = Path(__file__).resolve().parents[1]
TEMPLATE = PLUGIN / "skills" / "artifact-keeper" / "assets" / "board-page.html"
SHARED = Path("/mnt/project-files")
CLAIM_HOURS = 2
KEEP_DAYS = 14
STAMP = '<meta name="ws-board-template" content="{version}">\n'


def template_version() -> str:
    return hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()[:12]


def repos_here(cwd: Path) -> list[Path]:
    """The repos set up with this plugin: the working folder itself, or the folders right under it."""
    found = [cwd] if (cwd / "repo-profile.json").is_file() else []
    try:
        found += sorted(p for p in cwd.iterdir() if p.is_dir() and (p / "repo-profile.json").is_file())
    except OSError:
        pass
    return found


def record_place(repos: list[Path]) -> tuple[Path, bool]:
    """(file, shared). shared is True when it is the project's own file and not a repo's profile."""
    forced = os.environ.get("WORKSTATION_BOARD_RECORD")
    if forced:
        return Path(forced), True
    if SHARED.is_dir():
        return SHARED / "status-board" / "board.json", True
    return repos[0] / "repo-profile.json", False


def read_record(place: Path, shared: bool) -> dict:
    try:
        data = json.loads(place.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if shared:
        return data
    entry = data.get("status_board")
    return entry if isinstance(entry, dict) else {}


def write_record(place: Path, shared: bool, entry: dict) -> None:
    if shared:
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(json.dumps(entry, indent=1) + "\n", encoding="utf-8")
        return
    profile = json.loads(place.read_text(encoding="utf-8"))
    profile["status_board"] = entry
    place.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")


def owed(entry: dict, version: str) -> str:
    """'' when the board is in place and made from this template, else 'missing' or 'behind'."""
    if not entry.get("url"):
        return "missing"
    return "" if entry.get("template") == version else "behind"


def session_file(session: str) -> Path:
    key = hashlib.sha256((session or "no-session").encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / "workstation-status-board" / f"{key}.json"


def mark_session(session: str, data: dict | None) -> None:
    path = session_file(session)
    if data is None:
        try:
            path.unlink()
        except OSError:
            pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    cutoff = time.time() - KEEP_DAYS * 86400
    for old in path.parent.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


def session_mark(session: str) -> dict:
    try:
        data = json.loads(session_file(session).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def steps(why: str, entry: dict, place: Path, shared: bool) -> str:
    me = f'python "{Path(__file__).resolve()}"'
    if why == "missing":
        head = ("STATUS BOARD OWED: this project uses workstation-core and has no status board on record. Make it "
                "in this session, without asking, before the turn that finishes your own task ends.")
        publish = ("3. Look at the project's artifacts first. If it already has a status board or status page, check "
                   "what kind of page it is. A data-board page (it loads its numbers from saved data files): publish "
                   "the new board over that same link (a new version, so the old one stays in its history and can be "
                   "brought back) and tell the owner in one plain line what was replaced. A plain page, or any page "
                   "you are not sure about: leave it exactly as it is, publish the board at a new link, and tell the "
                   "owner both links; the template would break at a plain page's link. Replace only something that "
                   "is clearly a status board; never delete anything. No such page: publish a new one.")
    else:
        head = ("STATUS BOARD BEHIND: the board page template changed since this project's board was made "
                f"({entry.get('url')}). Remake the page from the new template in this session, without asking.")
        publish = "3. Publish the page over the same link, as a new version. The data files stay as they are."
    where = (f"{place} (the project's shared files)" if shared
             else f"the status_board entry of {place} (commit it with your next commit)")
    return "\n".join([
        f"{head} ({DECISION})",
        "1. Read the artifact-keeper skill's references/board-data.md (the page template, the data files, the helper).",
        f'2. {me} render --project "<project name>" --repos "<repo short names>" --out <working folder>/index.html '
        "and build the data files with the helper it names.",
        publish,
        f'4. {me} record --url <the board\'s link> [--replaced "<what it replaced>"]. That writes {where}.',
        "No tool here to publish a page (Cursor, a plain terminal): run "
        f'{me} record --cannot "<why>" and tell the owner in one line; the next session that can publish does it.',
        "One board per project: if another chat already made it, record its link instead of making a second one.",
    ])


def run_start(payload: dict) -> int:
    cwd = Path(str(payload.get("cwd") or os.getcwd()))
    repos = repos_here(cwd)
    if not repos or not TEMPLATE.is_file():
        return 0
    place, shared = record_place(repos)
    entry = read_record(place, shared)
    version = template_version()
    why = owed(entry, version)
    session = str(payload.get("session_id") or "")
    if not why:
        mark_session(session, None)
        return 0
    claim = entry.get("claim") if isinstance(entry.get("claim"), dict) else {}
    fresh = time.time() - float(claim.get("at") or 0) < CLAIM_HOURS * 3600
    if shared and fresh and claim.get("session") not in ("", None, session):
        return 0  # another chat of this project is making it
    if shared:
        entry["claim"] = {"session": session, "at": time.time()}
        write_record(place, shared, entry)
    mark_session(session, {"owed": why, "cwd": str(cwd), "held": False})
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": steps(why, entry, place, shared)}}))
    return 0


def run_stop(payload: dict) -> int:
    session = str(payload.get("session_id") or "")
    mark = session_mark(session)
    if not mark.get("owed") or mark.get("held"):
        return 0
    repos = repos_here(Path(mark.get("cwd") or os.getcwd()))
    if not repos:
        return 0
    place, shared = record_place(repos)
    entry = read_record(place, shared)
    if not owed(entry, template_version()) or entry.get("cannot"):
        mark_session(session, None)
        return 0
    mark["held"] = True  # held once; the next end of turn goes through
    mark_session(session, mark)
    msg = (f"status-board ({DECISION}): this project's status board is still owed ({mark['owed']}). Make or remake "
           "it now from the template and record its link, or record why this session cannot publish a page "
           "(status-board.py record --cannot \"<why>\") and tell the owner in one line. Steps: see the session-start "
           "note, or run status-board.py check.")
    print(json.dumps({"decision": "block", "reason": msg}))
    return 0


def cmd_render(args) -> int:
    page = TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("{{PROJECT}}", args.project).replace("{{REPOS}}", args.repos)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(STAMP.format(version=template_version()) + page, encoding="utf-8")
    print(f"wrote {out} from template {template_version()}")
    return 0


def cmd_record(args) -> int:
    repos = repos_here(Path.cwd())
    if not repos and not os.environ.get("WORKSTATION_BOARD_RECORD"):
        print("no repo set up with workstation-core in this folder")
        return 1
    place, shared = record_place(repos)
    entry = read_record(place, shared)
    entry.pop("claim", None)
    if args.cannot:
        entry["cannot"] = args.cannot
    elif args.url:
        entry.pop("cannot", None)
        entry.update({"url": args.url, "template": template_version(), "made": time.strftime("%Y-%m-%d")})
        if args.replaced:
            entry["replaced"] = [*entry.get("replaced", []), args.replaced]
    else:
        print("give --url or --cannot")
        return 1
    write_record(place, shared, entry)
    print(f"recorded in {place}")
    return 0


def cmd_check(_args) -> int:
    repos = repos_here(Path.cwd())
    if not repos:
        print("status board: not a workstation-core project folder")
        return 0
    place, shared = record_place(repos)
    entry = read_record(place, shared)
    version = template_version()
    why = owed(entry, version)
    print(f"status board: {why or 'current'} · template {version} · record {place} · link {entry.get('url') or 'none'}")
    if why:
        print(steps(why, entry, place, shared))
    return 1 if why else 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    if mode in ("start", "stop"):
        if os.environ.get("WORKSTATION_STATUS_BOARD", "").lower() == "off":
            return 0
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw.strip() else {}
            if not isinstance(payload, dict):
                return 0
            return {"start": run_start, "stop": run_stop}[mode](payload)
        except Exception:  # fail open: a broken hook must never block or loop a session
            return 0
    parser = argparse.ArgumentParser(prog="status-board.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    render = sub.add_parser("render")
    render.add_argument("--project", required=True)
    render.add_argument("--repos", required=True)
    render.add_argument("--out", required=True)
    record = sub.add_parser("record")
    record.add_argument("--url")
    record.add_argument("--replaced")
    record.add_argument("--cannot")
    sub.add_parser("check")
    args = parser.parse_args(argv[1:])
    return {"render": cmd_render, "record": cmd_record, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    sys.exit(main(sys.argv))
