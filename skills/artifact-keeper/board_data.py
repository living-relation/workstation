#!/usr/bin/env python3
"""Build the artifact keeper's status board data files (stdlib only; needs the gh command signed in).

Usage: python board_data.py <folder with curated.json>   -> <folder>/data/<name>.json, each {"rows", "meta"}

curated.json: {"asof": "...Z", "repos": [{"repo": "owner/name", "short": "XX"}], "open_items": [...],
"artifacts": [...]}; decisions are read from each repo's log. Field lists and the stale meter's formula: references/board-data.md.
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys

BKLG = re.compile(r"^- \[BKLG\]")
DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")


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


def latest_decisions(log_lines, short, link_base, keep=6):
    """Newest decisions of one decision log, read from the log itself so the list never goes stale.

    Reads both layouts: a heading `## D-YYYY-MM-DD-slug: title` and a bullet `- YYYY-MM-DD: title (...)`.
    """
    import re
    rows = []
    for i, line in enumerate(log_lines):
        m = re.match(r"^## D-(\d{4}-\d{2}-\d{2})-[^:]+:\s*(.+)$", line) or re.match(r"^- (\d{4}-\d{2}-\d{2}):\s*(.+)$", line)
        if not m:
            continue
        title = re.split(r" \(|\. ", m.group(2), maxsplit=1)[0].strip().rstrip(".")
        if len(title) > 120:
            title = title[:117].rstrip() + "..."
        rows.append({"date": m.group(1), "repo": short, "decision": title[:1].upper() + title[1:],
                     "link": f"{link_base}#L{i + 1}"})
    return rows[-keep:][::-1]


def backlog_rows(text, short, url_base, now):
    """One row per open backlog line: where it is, how old, and a short version of what it says."""
    rows = []
    for n, line in enumerate(text.splitlines(), 1):
        if not BKLG.match(line):
            continue
        m = DATE.search(line[:90])
        date = m.group(1) if m else ""
        body = re.sub(r"^- \[BKLG\]\s*(\([^)]*\)|\d{4}-\d{2}-\d{2})?[:\s]*(\([^)]*\))?[:\s]*", "", line).replace("`", "")
        if len(body) > 170:
            body = body[:170].rsplit(" ", 1)[0] + " ..."
        rows.append({"repo": short, "date": date, "item": body,
                     "age_days": round(age_days(date, now)) if date else None,
                     "link": f"{url_base}/blob/main/BACKLOG.md?plain=1#L{n}", "link_label": "Open line"})
    return rows


def summarize(items, arts, prs, finish, drift):
    score = round(sum(r["points"] for r in drift), 1)
    return {"open_questions": sum(1 for i in items if i.get("kind") in ("Question", "Waiting prompt")),
            "waiting_on_you": sum(1 for i in items if i.get("waiting") == "yes"),
            "owner_todos": sum(1 for i in items if i.get("kind") == "Owner to-do"),
            "prs_open": sum(1 for p in prs if p["state"] == "Open"),
            "blockers": sum(1 for i in items if i.get("kind") == "Blocker"),
            "threads_working": sum(1 for i in items if i.get("kind") == "In progress"),
            "artifacts_need_action": sum(1 for a in arts if a.get("status") != "Current"),
            "left_to_finish": len(finish), "stale_score": score, "stale_level": level(score),
            "stale_items": len(drift)}


def gh(path, jq=None, raw=False):
    cmd = ["gh", "api", path] + (["--jq", jq] if jq else [])
    if raw:
        cmd += ["-H", "Accept: application/vnd.github.raw"]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def gh_file(repo, name):
    try:
        return gh(f"repos/{repo}/contents/{name}", raw=True)
    except subprocess.CalledProcessError:
        return ""


def build(folder):
    folder = pathlib.Path(folder)
    src = json.loads((folder / "curated.json").read_text(encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc)
    prs, finish, drift, decisions = [], [], [], []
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
            if b == default:
                continue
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
        rows = backlog_rows(gh_file(repo, "BACKLOG.md"), short, base, now)
        finish += rows
        old = [r["age_days"] for r in rows if r["age_days"] is not None and r["age_days"] > 14]
        if old:
            drift.append({"area": f"{short} backlog", "age_days": max(old), "points": backlog_points(old),
                          "item": f"{len(old)} backlog lines older than 14 days (oldest {int(max(old))} days)",
                          "link": f"{base}/blob/{default}/BACKLOG.md", "link_label": "Backlog"})
        log = gh_file(repo, "DECISIONS.md").splitlines()
        decisions += latest_decisions(log, short, f"{base}/blob/{default}/DECISIONS.md?plain=1")
    decisions.sort(key=lambda d: d["date"], reverse=True)
    arts = src.get("artifacts", [])
    for a in arts:
        if a.get("status") != "Current" and a.get("made"):
            days = age_days(a["made"][:10], now)
            drift.append({"area": "Project artifacts", "item": f'{a["name"]}: {a.get("action", "")}',
                          "age_days": round(days, 1), "points": branch_points(days),
                          "link": a.get("link", ""), "link_label": a.get("link_label", "Open")})
    prs.sort(key=lambda r: r["merged"] or "9999", reverse=True)
    finish.sort(key=lambda r: r["date"] or "0")
    drift.sort(key=lambda r: -r["points"])
    items = src.get("open_items", [])
    sets = {"summary": [summarize(items, arts, prs, finish, drift)], "open_items": items, "finish": finish,
            "drift": drift, "artifacts": arts, "decisions": decisions, "prs": prs}
    meta = [{"label": "Built by", "value": "artifact-keeper board_data.py"}, {"label": "As of", "value": src.get("asof", "")}]
    (folder / "data").mkdir(exist_ok=True)
    for name, rows in sets.items():
        (folder / "data" / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, indent=1), encoding="utf-8")
    return sets["summary"][0]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(build(sys.argv[1])))
