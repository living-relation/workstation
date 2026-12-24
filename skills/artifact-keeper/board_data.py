#!/usr/bin/env python3
"""Build the artifact keeper's status board data files (stdlib only; needs the gh command signed in).

Usage: python board_data.py <folder with curated.json>   -> <folder>/data/<name>.json, each {"rows", "meta"}

curated.json: {"asof": "...Z", "repos": [{"repo": "owner/name", "short": "XX", "decisions": "path (optional)",
"backlog": "path (optional)"}], "active_branches": ["branch a thread still works on"], "open_items": [...],
"artifacts": [...]}; decisions are read from each repo's log. Build in the working folder, not the temp folder. Field lists and the stale meter's formula: references/board-data.md.
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys

DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
OPEN_LINE = re.compile(r"^- (?:(\d{4}-\d{2}-\d{2})\s+)?\[BKLG\]\s*(.*)$")
DATED_LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2})(?![\d-])[\s:]+(?!\[)(.+)$")  # - <date> (who): item, no tag
CLOSED_LINE = re.compile(r"^- (?:\d{4}-\d{2}-\d{2}\s+)?\[(?:closed|done)[^\]]*\]\s*(.*)$", re.I)
SIGNED = re.compile(r"--[^-]*?(\d{4}-\d{2}-\d{2})\s*$")
TABLE_ROW = re.compile(r"^\|\s*\d+\s*\|")
NOT_OPEN = re.compile(r"^\W*(done|closed|parked|built|dropped|fixed|merged|won't|wontfix|cancelled|canceled)\b", re.I)
SURE = 0.75  # share of a closing line's first words an open line must hold to be taken off the list
CLOSE_FILLER = {"line", "lines", "the", "and", "for", "graduated", "done", "closed", "from"}
WORD = re.compile(r"[a-z0-9#][a-z0-9#_.-]{2,}")
DECISION_FORMS = (
    re.compile(r"^## D-(?P<date>\d{4}-\d{2}-\d{2})-[^:]+:\s*(?P<title>.+)$"),          # ## D-<date>-slug: title
    re.compile(r"^- (?P<date>\d{4}-\d{2}-\d{2}):\s*(?P<title>.+)$"),                   # - <date>: title (...)
    re.compile(r"^- (?P<date>\d{4}-\d{2}-\d{2}) ADR-[\d-]*(?P<slug>[\w-]+)(?P<rest>.*)$"),  # - <date> ADR-<date>-slug (...). Decision: ...
    re.compile(r"^## ADR-[\w.-]+:\s*(?P<title>.+)$"),                                  # ## ADR-n: title (<date>, who)
    re.compile(r"^- \*\*(?P<title>.+)\*\*\s*$"),                                       # - **Title (who, <date>)**
)


def age_days(iso, now):
    """Days from an ISO time (or date) to now, never negative."""
    if len(iso) == 10:
        iso += "T00:00:00Z"
    then = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return max(0.0, (now - then).total_seconds() / 86400)


def branch_points(days):
    return round(1 + days / 7, 2)


def state_points(commits_behind):
    return round(commits_behind * 0.25, 2)


def backlog_points(ages):
    """Only lines older than 14 days count; each adds its age / 30."""
    return round(sum(a / 30 for a in ages if a > 14), 2)


def level(score):
    return "Tidy" if score < 5 else ("Drifting" if score < 15 else "Needs a clean run")


def clip(text, limit):
    text = text.strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def decision_row(line):
    """(date, title) when the line starts a decision in one of the known layouts, else None."""
    for form in DECISION_FORMS:
        m = form.match(line)
        if not m:
            continue
        got = m.groupdict()
        if "slug" in got:  # the ADR layout keeps its title after "Decision:"
            rest = got["rest"]
            title = rest.split("Decision:", 1)[1] if "Decision:" in rest else got["slug"].replace("-", " ")
            title = re.split(r"; |\. ", re.sub(r"^\s*\(\w\)\s*", "", title), maxsplit=1)[0]
        else:
            title = got["title"]
        date = got.get("date")
        if not date:  # the bold layout keeps its date in the closing brackets
            tail = re.search(r"\(([^()]*)\)\s*$", title)
            found = DATE.findall(tail.group(1)) if tail else DATE.findall(title)
            if not found:
                return None
            date = found[-1]
            title = title[:tail.start()] if tail else title
        else:
            title = re.split(r" \(|\. ", title, maxsplit=1)[0]
        title = clip(title.strip().rstrip(".:"), 120)
        return date, title[:1].upper() + title[1:]
    return None


def latest_decisions(log_lines, short, link_base, keep=6):
    """Newest decisions of one decision log, read from the log itself so the list never goes stale.

    The log is append-only, so the newest are the last ones in the file. Layouts read: DECISION_FORMS.
    """
    rows = []
    for i, line in enumerate(log_lines):
        got = decision_row(line)
        if got:
            rows.append({"date": got[0], "repo": short, "decision": got[1], "link": f"{link_base}#L{i + 1}"})
    return rows[-keep:][::-1]


def words(text):
    return set(WORD.findall(text.lower()))


def closes(closed_text, open_rows):
    """(open row, score 0..1) for the open row a "[closed <date>] <item>" line most likely closes, else (None, 0).

    The closing line starts by naming the item, so its first words are compared with each open line; when it
    starts with the open line's date, only lines of that date are tried.
    """
    item = closed_text.replace("[BKLG]", "").strip()
    start = DATE.match(item)
    pool = [r for r in open_rows if start and r["date"] == start.group(1)] or open_rows
    def name_words(text):
        return [w for w in WORD.findall(DATE.sub("", text).lower()) if w not in CLOSE_FILLER]

    named = name_words(re.split(r":\s", item, maxsplit=1)[0])  # "<item>: <how it was closed>"
    want = set(named[:12] if len(named) >= 3 else name_words(item[:110])[:10])
    need = min(3, len(want))
    best, best_score = None, 0.0
    for row in pool:
        hit = len(want & row["_words"])
        score = hit / len(want) if want else 0
        if hit >= need and score > best_score:
            best, best_score = row, score
    return (best, best_score) if best_score >= 0.5 else (None, 0.0)


def backlog_rows(text, short, url_base, now, path="BACKLOG.md", branch="main"):
    """One row per open backlog line: where it is, how old, and a short version of what it says.

    Open lines: "- [BKLG] ...", "- <date> [BKLG] ...", "- <date> (who): ..." with no tag, and numbered table rows
    with a Status column, outside a
    "Parked" section. A later "- [closed <date>] <item>" line takes the open line it names off the list when the
    match is sure; a weak match keeps the line and marks it "Maybe closed".
    """
    rows, status_col, parked = [], None, False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            parked, status_col = "parked" in line.lower(), None
            continue
        closed = CLOSED_LINE.match(line)
        if closed:
            gone, score = closes(closed.group(1), rows)
            if gone and score >= SURE:
                rows.remove(gone)
            elif gone:  # a weak guess: hiding a line that is still open is the worse mistake
                gone["maybe_closed"] = True
            continue
        row = None
        m = OPEN_LINE.match(line) or DATED_LINE.match(line)
        if m:
            body = re.sub(r"^(\([^)]*\)|\d{4}-\d{2}-\d{2})?[:\s]*(\([^)]*\))?[:\s]*", "", m.group(2))
            signed = SIGNED.search(line)
            inline = DATE.search(m.group(2)[:90])
            date = m.group(1) or (inline.group(1) if inline else "") or (signed.group(1) if signed else "")
            row = {"date": date, "item": body}
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if any(c.lower() == "status" for c in cells):
                status_col = [c.lower() for c in cells].index("status")
            elif TABLE_ROW.match(line) and status_col is not None and not parked and len(cells) > status_col:
                if not NOT_OPEN.match(cells[status_col]):
                    found = DATE.search(line)
                    row = {"date": found.group(1) if found else "", "item": f"Row {cells[0]}: {cells[2] if len(cells) > 2 else ''}"}
        if row:
            row.update(repo=short, item=clip(row["item"].replace("`", ""), 170), _words=words(line), maybe_closed=False,
                       age_days=round(age_days(row["date"], now)) if row["date"] else None,
                       link=f"{url_base}/blob/{branch}/{path}?plain=1#L{n}", link_label="Open line")
            rows.append(row)
    for row in rows:
        del row["_words"]
        if row["maybe_closed"]:
            row["item"] = "Maybe closed: " + row["item"]
    return rows


def looks_unread(text, kind):
    """True when a file plainly holds backlog lines or decisions but none was read: say so, never show zero."""
    if kind == "backlog":
        return len(re.findall(r"\[BKLG\]|^\|\s*\d+\s*\||^[-*] \d{4}-\d{2}-\d{2}", text, re.M)) >= 3
    return len(re.findall(r"^(## |- ).*\d{4}-\d{2}-\d{2}", text, re.M)) >= 3


def unread_newer_decisions(log_lines, found):
    """The newest date on a heading or bullet that was not read, when it is later than every decision that was.

    A log can change layout part way: the old entries read fine and the new ones are skipped, so the list looks
    full while it is weeks behind. Returns that date, or "" when nothing newer was missed.
    """
    read_dates = {row["date"] for row in found}
    newest_read = max(read_dates, default="")
    newest_missed = ""
    for line in log_lines:
        if line.startswith(("## ", "- ")) and not decision_row(line):
            for date in DATE.findall(line[:200]):
                newest_missed = max(newest_missed, date)
    return newest_missed if newest_missed > newest_read else ""


def decisions_path(entry, agents_text):
    """Where a repo keeps its decision log: curated.json says, else the repo's AGENTS.md names it, else the root."""
    if entry.get("decisions"):
        return entry["decisions"]
    named = re.search(r"`([\w./-]*DECISIONS\.md)`", agents_text or "")
    return named.group(1) if named else "DECISIONS.md"


def summarize(items, arts, prs, finish, drift, problems=()):
    score = round(sum(r["points"] for r in drift), 1)
    return {"open_questions": sum(1 for i in items if i.get("kind") in ("Question", "Waiting prompt")),
            "waiting_on_you": sum(1 for i in items if i.get("waiting") == "yes"),
            "owner_todos": sum(1 for i in items if i.get("kind") == "Owner to-do"),
            "prs_open": sum(1 for p in prs if p["state"] == "Open"),
            "blockers": sum(1 for i in items if i.get("kind") == "Blocker"),
            "threads_working": sum(1 for i in items if i.get("kind") == "In progress"),
            "artifacts_need_action": sum(1 for a in arts if a.get("status") != "Current"),
            "left_to_finish": len(finish), "maybe_closed": sum(1 for r in finish if isinstance(r, dict) and r.get("maybe_closed")), "stale_score": score, "stale_level": level(score),
            "stale_items": len(drift), "read_problems": list(problems)}


def gh(path, jq=None, raw=False):
    cmd = ["gh", "api", path] + (["--jq", jq] if jq else [])
    if raw:
        cmd += ["-H", "Accept: application/vnd.github.raw"]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout


def gh_file(repo, name):
    try:
        return gh(f"repos/{repo}/contents/{name}", raw=True)
    except subprocess.CalledProcessError:
        return ""


def build(folder):
    folder = pathlib.Path(folder)
    src = json.loads((folder / "curated.json").read_text(encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc)
    prs, finish, drift, decisions, problems = [], [], [], [], []
    working = set(src.get("active_branches", []))
    for entry in src.get("repos", []):
        repo, short = entry["repo"], entry.get("short") or entry["repo"].split("/")[-1]
        owner, base = repo.split("/")[0], f"https://github.com/{repo}"
        out = gh(f"repos/{repo}/pulls?state=all&per_page=12&sort=updated&direction=desc",
                 '.[]|[.number,.state,(.merged_at//""),.title,.html_url]|@tsv')
        for line in out.strip().splitlines():
            n, st, merged, title, url = line.split("\t")
            prs.append({"repo": short, "pr": int(n), "title": title, "url": url, "merged": merged[:10],
                        "state": "Merged" if merged else ("Open" if st == "open" else "Closed")})
        default = gh(f"repos/{repo}", ".default_branch").strip()
        for b in gh(f"repos/{repo}/branches?per_page=100", ".[].name").split():
            if b == default or b in working or f"{repo}:{b}" in working:
                continue  # a branch a thread is still working on is not stale
            states = gh(f"repos/{repo}/pulls?state=all&head={owner}:{b}&per_page=10",
                        '[.[]|(if .merged_at then "merged" else .state end)]|join(",")').strip()
            if "open" in states:
                continue
            days = age_days(gh(f"repos/{repo}/commits/{b}", ".commit.committer.date").strip(), now)
            kind = "Merged branch still on GitHub" if "merged" in states else "Branch with no open pull request"
            drift.append({"area": f"{short} branches", "item": f"{kind}: {b}", "age_days": round(days, 1),
                          "points": branch_points(days), "link": f"{base}/branches/all", "link_label": "Branches"})
        sha = next((l.split(":", 1)[1].strip() for l in gh_file(repo, "STATE.md").splitlines()
                    if l.startswith("Last_Verified_SHA:")), "")
        if sha:
            try:
                behind = int(gh(f"repos/{repo}/compare/{sha}...{default}", ".ahead_by").strip() or 0)
            except subprocess.CalledProcessError:
                behind = 0
            if behind:
                drift.append({"area": f"{short} state", "item": f"State file last verified {behind} commits behind",
                              "age_days": None, "points": state_points(behind),
                              "link": f"{base}/blob/{default}/STATE.md", "link_label": "State file"})
        backlog_file = entry.get("backlog", "BACKLOG.md")
        backlog = gh_file(repo, backlog_file)
        rows = backlog_rows(backlog, short, base, now, backlog_file, default)
        if not rows and looks_unread(backlog, "backlog"):
            problems.append(f"{short}: {backlog_file} has backlog lines but none could be read (unknown layout)")
        finish += rows
        old = [r["age_days"] for r in rows if r["age_days"] is not None and r["age_days"] > 14]
        if old:
            drift.append({"area": f"{short} backlog", "age_days": max(old), "points": backlog_points(old),
                          "item": f"{len(old)} backlog lines older than 14 days (oldest {int(max(old))} days)",
                          "link": f"{base}/blob/{default}/{backlog_file}", "link_label": "Backlog"})
        log_file = decisions_path(entry, "" if entry.get("decisions") else gh_file(repo, "AGENTS.md"))
        log = gh_file(repo, log_file)
        found = latest_decisions(log.splitlines(), short, f"{base}/blob/{default}/{log_file}?plain=1")
        if not found and looks_unread(log, "decisions"):
            problems.append(f"{short}: {log_file} has decisions but none could be read (unknown layout)")
        elif found and unread_newer_decisions(log.splitlines(), found):
            problems.append(f"{short}: {log_file} has entries dated {unread_newer_decisions(log.splitlines(), found)} "
                            "in a layout that was not read, newer than every decision shown")
        elif not log:
            problems.append(f"{short}: no decision log found at {log_file} (name it in curated.json: repos[].decisions)")
        decisions += found
    decisions.sort(key=lambda d: d["date"], reverse=True)
    arts = src.get("artifacts", [])
    for a in arts:
        if a.get("status") != "Current" and a.get("made"):
            days = age_days(a["made"][:10], now)
            drift.append({"area": "Project artifacts", "item": f'{a["name"]}: {a.get("action", "")}',
                          "age_days": round(days, 1), "points": branch_points(days),
                          "link": a.get("link", ""), "link_label": a.get("link_label", "Open")})
    prs.sort(key=lambda r: r["merged"] or "9999", reverse=True)
    finish += src.get("finish", [])  # hand-kept rows, for example by phase: phase, when (now, next, later), item
    finish.sort(key=lambda r: r.get("date") or "0")
    drift.sort(key=lambda r: -r["points"])
    items = src.get("open_items", [])
    sets = {"summary": [summarize(items, arts, prs, finish, drift, problems)], "open_items": items, "finish": finish,
            "drift": drift, "artifacts": arts, "decisions": decisions, "prs": prs}
    if src.get("phases"):  # optional apps-by-phase table: one row per app and phase
        sets["phases"] = src["phases"]
    meta = [{"label": "Built by", "value": "artifact-keeper board_data.py"}, {"label": "As of", "value": src.get("asof", "")}]
    (folder / "data").mkdir(exist_ok=True)
    for name, rows in sets.items():
        own = [{"updatedAt": src.get("asof", "")}] if name == "phases" else meta
        (folder / "data" / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": own}, indent=1), encoding="utf-8")
    for problem in problems:
        print(f"WARNING: {problem}", file=sys.stderr)
    return sets["summary"][0]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(build(sys.argv[1])))
