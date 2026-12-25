#!/usr/bin/env python3
"""status-board: every project that uses workstation-core has one status board, made from the plugin's page
template and remade when the template changes (D-2026-12-23-status-board-everywhere).

Claude Code runs it through hooks/run-py.sh (hooks/hooks.json):

    python hooks/status-board.py start   < SessionStart payload  (asks the session to make or remake the board)
    python hooks/status-board.py stop    < Stop payload          (holds the turn's end once while it is still owed)

The session runs the other three itself:

    python hooks/status-board.py render --project "<name>" --repos "<short names>" --out <folder>/index.html
                                        [--title "<title>"] [--phases top|below] [--plain --live <folder in the project's files> | --plain --data <folder>]
    python hooks/status-board.py record --url <the board's link> [--plain] [--title "<title>"] [--replaced "<what it replaced>"]
    python hooks/status-board.py record --cannot "<why this session cannot publish a page>"
    python hooks/status-board.py record --hold "<why the board waits>"    (quiet for a week, then asked again)
    python hooks/status-board.py check                           (prints the state; exit 1 when a board is owed)

Why: the owner's rule (2026-12-23) is that every project using this plugin gets a status board from the one
template, that an older status page of another kind is replaced by it, and that boards follow the template when
it changes, enforced rather than written down. A hook cannot publish a page, so it does the part it can: it
knows whether the project's board exists and which template made it, tells the session exactly what to do, and
holds the end of the turn once while the board is still owed.

One board per project, not one per chat:
  - The board lives only in the project's artifacts library (the owner, 2026-12-23). Nothing about it is ever
    written into a repo: no link, no mark, no record. The record is one small file in the project's shared
    files (claude.ai projects: /mnt/project-files/status-board/ws-board-record.json, a name only this hook
    uses), and the first session to be asked claims the job for two hours so parallel threads do not each make
    a board.
  - A session with no such shared files (a session on a PC, a plain terminal) cannot see the project's
    artifacts or its record. There the hook says nothing and writes nothing.
  - Entries earlier versions wrote into a repo's repo-profile.json (`status_board`, `status_boards`) are taken
    out by a session that can see the project's record, after the link is safe in that record.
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
import html
import json
import os
import sys
import tempfile
import time
from pathlib import Path

DECISION = "D-2026-12-23-status-board-everywhere"
DECISION_ARTIFACTS_ONLY = "D-2026-12-23-board-only-in-artifacts"
PLUGIN = Path(__file__).resolve().parents[1]
TEMPLATE = PLUGIN / "skills" / "artifact-keeper" / "assets" / "board-page.html"
HISTORY = TEMPLATE.with_name("board-page-history.txt")
SHARED = Path("/mnt/project-files")


def shared_root() -> Path:
    """The project's shared files; WORKSTATION_SHARED_FILES points tests at a folder of their own."""
    forced = os.environ.get("WORKSTATION_SHARED_FILES")
    return Path(forced) if forced else SHARED

RECORD_NAME = "ws-board-record.json"   # a name only this hook uses; never write into any other file there
OLD_RECORD_NAME = "board.json"         # the first version's name; a project may keep a file of its own under it
OWNER = "workstation-core status-board"
OLD_REPO_KEYS = ("status_board", "status_boards")  # what earlier versions wrote into repo-profile.json
OURS = {"owner", "url", "template", "made", "replaced", "claim", "cannot", "plain", "hold", "title"}
HOLD_DAYS = 7
CLAIM_HOURS = 2
KEEP_DAYS = 14
STAMP = '<meta name="ws-board-template" content="{version}">\n'


def template_version() -> str:
    return hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()[:12]


def known_versions() -> list[str]:
    """Every template version this copy of the plugin knows, oldest first (the history file beside the template)."""
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [ln.split()[0] for ln in lines if ln.strip() and not ln.startswith("#")]


def repos_here(cwd: Path) -> list[Path]:
    """The repos set up with this plugin: the working folder itself, or the folders right under it.

    Only where the project has shared files to hold the board record (a claude.ai project). Anywhere else the
    session cannot see the project's artifacts, so there is no board to check and the hook stays quiet.
    """
    if not (os.environ.get("WORKSTATION_BOARD_RECORD") or shared_root().is_dir()):
        return []
    found = [cwd] if (cwd / "repo-profile.json").is_file() else []
    try:
        found += sorted(p for p in cwd.iterdir() if p.is_dir() and (p / "repo-profile.json").is_file())
    except OSError:
        pass
    return found


def record_place(repos: list[Path]) -> tuple[Path, bool]:
    """(file, True): the project's own record in its shared files. Never a file in a repo."""
    forced = os.environ.get("WORKSTATION_BOARD_RECORD")
    place = Path(forced) if forced else shared_root() / "status-board" / RECORD_NAME
    carry_over(place.with_name(OLD_RECORD_NAME), place)
    return place, True


def carry_over(old: Path, new: Path) -> None:
    """Move a record the first version saved under the old name to the hook's own file, once.

    The old name is a common one, and a project may keep a file of its own there. A file holding only this
    hook's fields is the old record: it is moved. Any other file is the project's: the one entry the first
    version may have added to it (`claim`, a session and a time) is taken out again and nothing else is touched.
    """
    if old == new or new.exists() or not old.is_file():
        return
    try:
        raw = old.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    claim = data.get("claim")
    ours_claim = isinstance(claim, dict) and set(claim) <= {"session", "at"}
    if set(data) <= OURS and (data.get("url") or data.get("cannot")):
        data.pop("claim", None)
        new.parent.mkdir(parents=True, exist_ok=True)
        new.write_text(json.dumps({"owner": OWNER, **data}, indent=1) + "\n", encoding="utf-8")
        try:
            old.unlink()
        except OSError:
            pass
    elif ours_claim:
        del data["claim"]
        if data:
            indent = 1 if "\n " in raw and "\n  " not in raw else (2 if "\n  " in raw else None)
            old.write_text(json.dumps(data, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""),
                           encoding="utf-8")
        else:
            try:
                old.unlink()  # it held nothing but the claim, so it was this hook's own file
            except OSError:
                pass


def read_record(place: Path, shared: bool = True) -> dict:
    try:
        data = json.loads(place.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get("owner") == OWNER else {}


def write_record(place: Path, shared: bool, entry: dict) -> None:
    if place.exists():
        try:
            there = json.loads(place.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            there = None
        if not (isinstance(there, dict) and there.get("owner") == OWNER):
            raise RuntimeError(f"{place} is not this hook's record; nothing written")
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(json.dumps({"owner": OWNER, **entry}, indent=1) + "\n", encoding="utf-8")


def clear_repos(repos: list[Path], place: Path, entry: dict) -> tuple[dict, list[Path]]:
    """Take out of each repo's repo-profile.json what earlier versions wrote there about the board.

    The board lives only in the project's artifacts library, and a repo can be public. A record a repo held
    as the project's only one (`status_board` with a link) is first saved in the project's own record, and
    taken out only once that is written; if the project's record already names another board, the repo's
    entry is left alone and reported, so no board is lost or mixed up. A list of copies or marks
    (`status_boards`) holds nothing the project needs. Returns (the project's record, the profiles changed).
    """
    changed = []
    for repo in repos:
        profile_file = repo / "repo-profile.json"
        try:
            profile = json.loads(profile_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(profile, dict) or not any(k in profile for k in OLD_REPO_KEYS):
            continue
        old = profile.get("status_board")
        if isinstance(old, dict) and old.get("url"):
            if not entry.get("url"):
                entry = {**{k: v for k, v in old.items() if k in OURS and k != "claim"},
                         **{k: v for k, v in entry.items() if k == "claim"}}
                try:
                    write_record(place, True, entry)
                except (OSError, RuntimeError):
                    continue  # not saved: the repo's record stays where it is
            elif entry.get("url") != old.get("url"):
                continue  # two different boards on record: leave the repo's entry for a person to sort out
        copies = profile.get("status_boards") if isinstance(profile.get("status_boards"), list) else []
        if not entry.get("url") and any(isinstance(i, dict) and i.get("url") for i in copies):
            continue  # a link here and none in the project's record yet: keep it until the board is recorded
        for key in OLD_REPO_KEYS:
            profile.pop(key, None)
        try:
            profile_file.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        except OSError:
            continue
        changed.append(profile_file)
    return entry, changed


def leftovers(cwd: Path) -> list[Path]:
    """The working folder's own profile, when it still holds what earlier versions wrote about a board.

    Only the repo the session is in: a folder that merely holds many repos is nobody's project.
    """
    try:
        profile = json.loads((cwd / "repo-profile.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    held = isinstance(profile, dict) and any(k in profile for k in OLD_REPO_KEYS)
    return [cwd / "repo-profile.json"] if held else []


def forget_steps(left: list[Path]) -> str:
    """What a session with no project record is told about an old board entry in a repo. The hook writes nothing."""
    me = f'python "{Path(__file__).resolve()}"'
    return (f"Status board: {', '.join(str(p) for p in left)} still holds a status board entry an earlier plugin "
            f"version wrote. The board lives only in the project's artifacts library ({DECISION_ARTIFACTS_ONLY}). "
            "Only if this session can list the project's artifacts AND the board named there is in that list: run "
            f'{me} forget in that repo (it takes the entry out; nothing else changes) and commit it with your next '
            "normal commit. If you cannot list the project's artifacts (a session on a PC), or the board is not "
            "found: do nothing and say nothing about it.")


def cmd_forget(_args) -> int:
    """Run by a session that has just seen the board in the project's artifacts: take the old entry out here."""
    place = Path.cwd() / "repo-profile.json"
    try:
        profile = json.loads(place.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("no repo-profile.json in this folder")
        return 1
    if not isinstance(profile, dict) or not any(k in profile for k in OLD_REPO_KEYS):
        print("nothing about a status board in this repo's profile")
        return 0
    for key in OLD_REPO_KEYS:
        profile.pop(key, None)
    place.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    print(f"status board entry taken out of {place} (commit it with your next commit)")
    return 0


def owed(entry: dict, version: str) -> str:
    """'' when the board is in place and made from this template, else 'missing' or 'behind'."""
    hold = entry.get("hold") if isinstance(entry.get("hold"), dict) else {}
    if time.time() - float(hold.get("at") or 0) < HOLD_DAYS * 86400:
        return ""  # the project said why its board waits; asked again when the hold runs out
    if not entry.get("url"):
        return "missing"
    recorded = entry.get("template")
    if recorded == version:
        return ""
    # A version this copy has never heard of was made by a newer copy of the plugin: the board is ahead of this
    # session, not behind it. Remaking it from here would roll the page back, so stay quiet.
    return "behind" if recorded in known_versions() else ""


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
                   "brought back) and tell the owner in one plain line what was replaced. A plain page: render with "
                   "--plain --live <folder inside the project's shared files that holds the data files> (the page reads "
                   "them each time it opens, so a refresh is only new data files and a page shared by mistake shows "
                   "no project data; declare the files capability with this project's id on the artifact), or, where "
                   "there are no shared project files, --plain --data <folder> (the data built into the page), "
                   "and publish that over the same link the same way; record it with --plain. A page you are not "
                   "sure is a status board: leave it exactly as it is, publish the board at a new link, and tell "
                   "the owner both links; never delete anything. No such page: publish a new one.")
    else:
        head = ("STATUS BOARD BEHIND: the board page template changed since this project's board was made "
                f"({entry.get('url')}). Remake the page from the new template in this session, without asking.")
        publish = ("3. Publish the page over the same link, as a new version. The data files stay as they are."
                   + (" This board is a plain page: render with --plain and the same --live or --data choice as before."
                      if entry.get("plain") else "")
                   + (f" Its title was chosen: give render and record --title {json.dumps(entry['title'], ensure_ascii=False)}."
                      if entry.get("title") else ""))
    where = (f"{place} (the project's shared files; nothing about the board is ever written into a repo)")
    return "\n".join([
        f"{head} ({DECISION})",
        "1. Read the artifact-keeper skill's references/board-data.md (the page template, the data files, the helper).",
        f'2. {me} render --project "<project name>" --repos "<repo short names>" --out <working folder>/index.html '
        "and build the data files with the helper it names.",
        publish,
        f'4. {me} record --url <the board\'s link> [--plain] [--replaced "<what it replaced>"]. That writes {where}.',
        "No tool here to publish a page (Cursor, a plain terminal): run "
        f'{me} record --cannot "<why>" and tell the owner in one line; the next session that can publish does it.',
        "One board per project: if another chat already made it, record its link instead of making a second one, "
        "and never make a second board beside a status page the project already has.",
        f'The project is moving its own status page over on purpose and needs time: {me} record --hold "<why>" '
        f"keeps this quiet for {HOLD_DAYS} days; say so to the owner in one line.",
    ])


def run_start(payload: dict) -> int:
    cwd = Path(str(payload.get("cwd") or os.getcwd()))
    repos = repos_here(cwd)
    if not repos:
        left = leftovers(cwd)
        if left:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                     "additionalContext": forget_steps(left)}}))
        return 0
    if not TEMPLATE.is_file():
        return 0
    place, shared = record_place(repos)
    entry, cleared = clear_repos(repos, place, read_record(place, shared))
    cleared_note = ("Status board: the board lives only in the project's artifacts library, so what an earlier "
                    "version wrote about it was taken out of " + ", ".join(str(c) for c in cleared)
                    + ". Commit that with the repo's next commit; nothing else to do.") if cleared else ""
    version = template_version()
    why = owed(entry, version)
    session = str(payload.get("session_id") or "")
    if not why:
        mark_session(session, None)
        if cleared_note:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                     "additionalContext": cleared_note}}))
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
                                             "additionalContext": "\n".join(
                                                 t for t in (steps(why, entry, place, shared), cleared_note) if t)}}))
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


PLAIN_HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root{{--color-fg:#0b0b0b;--color-fg-muted:#5c5c5c;--color-bg:#f9f9f9;--color-panel:#fff;--color-border-line:#e3e3e3;
--color-ok:#1f7a2e;--color-warn:#9a5b00;--color-bad:#b42626;--cds-chart-grid:#e6e6e6;--cds-gap-sm:.75rem;--cds-gap-md:1rem;
--cds-gap-lg:1.75rem;--cds-pad-lg:1rem;--cds-radius:.5rem;--cds-font-size-title:1.5rem;--cds-font-size-heading:.9375rem;
--cds-font-size-body:.875rem;--cds-font-size-caption:.75rem;--cds-font-weight-medium:500;
--font-anthropic-serif:"Anthropic Serif","Source Serif 4",ui-serif,Georgia,serif}}
@media (prefers-color-scheme: dark){{:root:not([data-theme="light"]){{color-scheme:dark;--color-fg:#efefef;--color-fg-muted:#a8a8a8;
--color-bg:#0b0b0b;--color-panel:#1f1f1f;--color-border-line:#2e2e2e;--color-ok:#53c556;--color-warn:#f0960f;--color-bad:#f7a7a7;
--cds-chart-grid:#383838}}}}
:root[data-theme="dark"]{{color-scheme:dark;--color-fg:#efefef;--color-fg-muted:#a8a8a8;--color-bg:#0b0b0b;--color-panel:#1f1f1f;
--color-border-line:#2e2e2e;--color-ok:#53c556;--color-warn:#f0960f;--color-bad:#f7a7a7;--cds-chart-grid:#383838}}
body{{margin:0;padding:20px;background:var(--color-bg);color:var(--color-fg);font:400 .875rem/1.5 "Anthropic Sans",ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
.kb{{max-width:1300px;margin:0 auto}}
@media (max-width:700px){{body{{padding:14px 12px 40px}}}}
</style>
<script>
window.BOARD_DATA = {data};
(function(){{
  var draws = {{}}, ready = false{live_vars};
  function run(name){{ var el = document.querySelector('[data-draw="' + name + '"]'); if (el && draws[name]) draws[name](el); }}
  window.dash = {{
    draw: function(name, fn){{ if (fn){{ draws[name] = fn; if (ready) run(name); }} else run(name); }},
    data: function(name){{ var d = window.BOARD_DATA[name]; if (d) return {{status: 'ok', data: d.rows || []}};
      return {{status: {no_data}, data: []}}; }},
    meta: function(name){{ var d = window.BOARD_DATA[name]; return d ? (d.meta || []) : []; }},
    setLink: function(id){{ try {{ history.replaceState(null, '', '#' + id); }} catch (e) {{}} }}
  }};
  window.d3 = {{
    utcFormat: function(){{ return function(d){{ return new Date(d).toISOString().slice(0, 10); }}; }},
    format: function(spec){{ var n = parseInt(String(spec).replace(/[^0-9]/g, ''), 10) || 0; return function(v){{ return Number(v).toFixed(n); }}; }}
  }};
  function drawAll(){{ Object.keys(draws).forEach(run); }}
{live_read}  document.addEventListener('DOMContentLoaded', function(){{
    ready = true; drawAll();
{live_start}  }});
}})();
</script>
</head><body>
"""
# Only in a page that reads the project's files (--live). A page with its data built in must not carry this: it asks for
# the files capability, which such a page never declares (a project reported a warning about files when publishing one).
LIVE_READ = """  // live page: nothing is built in; the page reads the project's data files as the person looking at it
  var NAMES = ['summary', 'open_items', 'finish', 'drift', 'artifacts', 'decisions', 'prs', 'phases'];
  function problem(msg){ var el = document.getElementById('live-problem'); if (el) el.textContent = msg || ''; }
  async function readOne(files, name){
    var last = null, paths = [LIVE + '/' + name + '.json', '/' + LIVE + '/' + name + '.json'];
    for (var i = 0; i < paths.length; i++){
      try { return JSON.parse(new TextDecoder().decode((await files.read(paths[i])).bytes)); }
      catch (e) { last = e; if (e && e.code === 'not_granted') break; }
    }
    throw last;
  }
  async function loadFiles(){
    var bar = document.getElementById('live'), btn = document.getElementById('live-read');
    if (bar){ bar.dataset.live = '1'; bar.hidden = false; } if (btn) btn.hidden = false;
    var files = null; try { files = await window.claude.use('files'); } catch (e) {}
    lastRead = Date.now();
    if (!files){ loaded = true; problem("Open this page on claude.ai while signed in; it reads the project's files."); return drawAll(); }
    var next = {}, fail = null;
    for (var i = 0; i < NAMES.length; i++){
      try { next[NAMES[i]] = await readOne(files, NAMES[i]); }
      catch (e) { if (NAMES[i] !== 'phases' && !fail) fail = e; if (e && e.code === 'not_granted') break; }
    }
    window.BOARD_DATA = next; loaded = true;
    problem(!fail ? '' : fail.code === 'not_granted' ? 'You chose not to let this page read project files.'
      : 'The project files could not be read (' + ((fail && fail.code) || 'error') + '). Press Read again.');
    drawAll();
  }
"""
LIVE_START = """    var btn = document.getElementById('live-read'); if (btn) btn.addEventListener('click', loadFiles);
    document.addEventListener('visibilitychange', function(){ if (!document.hidden && Date.now() - lastRead > 15 * 60000) loadFiles(); });
    loadFiles();
"""
PLAIN_TAIL = "\n</body></html>\n"


def board_data(folder: Path) -> dict:
    """Every data file in the folder, by name. A missing optional file (phases) is simply left out."""
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))}


def cmd_render(args) -> int:
    page = TEMPLATE.read_text(encoding="utf-8")
    title = html.escape(args.title or f"{args.project} status board", quote=False)
    page = page.replace("{{PROJECT}} status board", title).replace("{{REPOS}}", args.repos)
    page = page.replace("{{BOARD_CLASS}}", "phases-top" if args.phases == "top" else "")
    stamp = STAMP.format(version=template_version())
    if args.plain:
        if bool(args.data) == bool(args.live):
            print("--plain needs one of: --data <folder with the data files> (data built into the page) or "
                  "--live <folder inside the project's shared files> (the page reads the files when it opens)")
            return 1
        data = json.dumps(board_data(Path(args.data)) if args.data else {}, ensure_ascii=False).replace("</", "<\\/")
        folder = json.dumps(args.live.strip("/")).replace("</", "<\\/") if args.live else ""
        live = {"live_vars": f", loaded = false, LIVE = {folder}, lastRead = 0", "no_data": "loaded ? 'error' : 'loading'",
                "live_read": LIVE_READ, "live_start": LIVE_START} if args.live else {
                "live_vars": "", "no_data": "'error'", "live_read": "", "live_start": ""}
        page = PLAIN_HEAD.format(title=title, data=data, **live) + stamp + page + PLAIN_TAIL
    else:
        page = stamp + page
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} from template {template_version()}" + ((" (plain page, reads the project's files when opened: declare the files capability "
                                                               "with this project's id on the artifact)" if args.live
                                                              else " (plain page, data built in)") if args.plain else ""))
    return 0


def cmd_record(args) -> int:
    repos = repos_here(Path.cwd())
    if not (os.environ.get("WORKSTATION_BOARD_RECORD") or shared_root().is_dir()):
        print("no project shared files here: nothing recorded. The board lives only in the project's artifacts "
              "library, and nothing about it is written into a repo.")
        return 1
    place, shared = record_place(repos)
    entry = read_record(place, shared)
    entry.pop("claim", None)
    if args.hold:
        entry["hold"] = {"why": args.hold, "at": time.time()}
    elif args.cannot:
        entry["cannot"] = args.cannot
    elif args.url:
        entry.pop("cannot", None)
        entry.pop("hold", None)
        entry.update({"url": args.url, "template": template_version(), "made": time.strftime("%Y-%m-%d")})
        if args.plain:
            entry["plain"] = True
        else:
            entry.pop("plain", None)
        if args.title:
            entry["title"] = args.title
        else:
            entry.pop("title", None)
        if args.replaced:
            entry["replaced"] = [*entry.get("replaced", []), args.replaced]
    else:
        print("give --url, --cannot or --hold")
        return 1
    write_record(place, shared, entry)
    print(f"recorded in {place}")
    return 0


def cmd_check(_args) -> int:
    repos = repos_here(Path.cwd())
    if not repos:
        print("status board: nothing to check here (no project shared files, or no repo set up with workstation-core)")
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
    render.add_argument("--title", help='the page\'s title and heading; default "<project> status board"')
    render.add_argument("--phases", choices=("below", "top"), default="below",
                        help="where the optional apps-by-phase table sits: below the count tiles, or at the very top")
    render.add_argument("--plain", action="store_true",
                        help="one self-contained page with the data built in, for a plain page's link")
    render.add_argument("--data", help="with --plain: the folder holding the data files, built into the page")
    render.add_argument("--live", help="with --plain, instead of --data: the folder inside the project's shared files "
                                       "(for example status-board/data) that the page reads each time it opens")
    record = sub.add_parser("record")
    record.add_argument("--url")
    record.add_argument("--replaced")
    record.add_argument("--title", help="the title the board was rendered with, so the next remake keeps it")
    record.add_argument("--plain", action="store_true", help="the board is a plain page with its data built in")
    record.add_argument("--cannot")
    record.add_argument("--hold", help="why the board waits; the hook stays quiet for a week")
    sub.add_parser("check")
    sub.add_parser("forget")
    args = parser.parse_args(argv[1:])
    return {"render": cmd_render, "record": cmd_record, "check": cmd_check, "forget": cmd_forget}[args.cmd](args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    sys.exit(main(sys.argv))
