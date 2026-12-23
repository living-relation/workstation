"""Replaced decisions say so (D-2026-12-23-decision-back-links).

When a decision's Supersedes line names an older decision, the older entry must name the newer one too (on its
Status line, as "superseded by <id>" or "part superseded by <id>"), so an agent who reads only the old entry does
not follow a rule that was replaced. A Supersedes line that starts with "none" names no replaced decision.

Fully replaced and finished entries live in archives/DECISIONS-<date>.md (D-2026-12-23-decision-archive). They count
here too: every id written in this repo must lead to one entry, in the log or in the archive.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r"(?m)^(?=## D-)")
HEAD = re.compile(r"## (D-\d{4}-\d{2}-\d{2}-[\w-]+):")
REF = re.compile(r"D-\d{4}-\d{2}-\d{2}-[\w-]*\w")
SUPERSEDES = re.compile(r"^- \*\*Supersedes:\*\*\s*(.*)$", re.M)
MOVED = re.compile(r"^- (D-\d{4}-\d{2}-\d{2}-[\w-]+): ", re.M)
CITED = re.compile(r"\bD-\d{4}-\d{2}-\d{2}-[a-z0-9-]*[a-z0-9]\b")
# A slip in an old entry (the log is append-only): it means D-2026-11-24-no-powershell-quiet.
KNOWN_SLIPS = {"D-2026-11-24-no-ps-stop-silent"}


def log_text() -> str:
    return (ROOT / "DECISIONS.md").read_text(encoding="utf-8")


def archive_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "archives").glob("DECISIONS-*.md")))


def entries(text: str) -> dict[str, str]:
    out = {}
    for chunk in ENTRY.split(text):
        m = HEAD.match(chunk)
        if m:
            out[m.group(1)] = chunk
    return out


def missing_back_links(text: str) -> list[tuple[str, str]]:
    """[(newer id, older id)] where the older entry never names the newer one."""
    ents = entries(text)
    bad = []
    for new, body in ents.items():
        for line in SUPERSEDES.findall(body):
            if line.strip().lower().startswith("none"):
                continue
            for old in REF.findall(line):
                if old != new and old in ents and new not in ents[old]:
                    bad.append((new, old))
    return bad


def test_every_replaced_decision_names_its_replacement():
    bad = missing_back_links(archive_text() + "\n" + log_text())
    assert not bad, (
        "add 'superseded by <newer>' (or 'part superseded by <newer>') to each older entry's Status line "
        "(CONTRIBUTING, D-2026-12-23-decision-back-links): %s" % bad)


def test_moved_decisions_are_listed_and_in_one_place_only():
    log, moved = entries(log_text()), entries(archive_text())
    assert moved, "no archived decisions found"
    assert not set(log) & set(moved), "in the log and in the archive: %s" % sorted(set(log) & set(moved))
    listed = MOVED.findall(log_text().split("\n## ", 1)[0])
    assert sorted(listed) == sorted(moved), "the list at the top of DECISIONS.md must name each archived entry once"


def test_every_decision_id_in_the_repo_leads_to_an_entry():
    known = set(entries(log_text())) | set(entries(archive_text())) | KNOWN_SLIPS
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    lost = {}
    for name in names.split("\0"):
        # tests use made-up ids; other archives are history as written
        if not name or Path(name).name.startswith("test") or (
                name.startswith("archives/") and not name.startswith("archives/DECISIONS-")):
            continue
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for key in set(CITED.findall(text)) - known:
            lost.setdefault(key, []).append(name)
    assert not lost, "decision ids with no entry in DECISIONS.md or archives/DECISIONS-*.md: %s" % lost


SAMPLE = """# Decisions

## D-2026-01-01-old: old rule
- **Status:** accepted, 2026-01-01

## D-2026-01-02-new: new rule
- **Status:** accepted, 2026-01-02
- **Supersedes:** the first bullet of D-2026-01-01-old.

## D-2026-01-03-wider: adds to it
- **Status:** accepted, 2026-01-03
- **Supersedes:** none; widens D-2026-01-01-old.
"""


def test_checker_finds_a_missing_back_link():
    assert missing_back_links(SAMPLE) == [("D-2026-01-02-new", "D-2026-01-01-old")]


def test_checker_accepts_a_back_link_and_skips_none():
    fixed = SAMPLE.replace("accepted, 2026-01-01", "accepted, 2026-01-01; part superseded by D-2026-01-02-new")
    assert missing_back_links(fixed) == []
