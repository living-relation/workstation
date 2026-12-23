"""Replaced decisions say so (D-2026-12-23-decision-back-links).

When a decision's Supersedes line names an older decision, the older entry must name the newer one too (on its
Status line, as "superseded by <id>" or "part superseded by <id>"), so an agent who reads only the old entry does
not follow a rule that was replaced. A Supersedes line that starts with "none" names no replaced decision.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r"(?m)^(?=## D-)")
HEAD = re.compile(r"## (D-\d{4}-\d{2}-\d{2}-[\w-]+):")
REF = re.compile(r"D-\d{4}-\d{2}-\d{2}-[\w-]*\w")
SUPERSEDES = re.compile(r"^- \*\*Supersedes:\*\*\s*(.*)$", re.M)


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
    bad = missing_back_links((ROOT / "DECISIONS.md").read_text(encoding="utf-8"))
    assert not bad, (
        "add 'superseded by <newer>' (or 'part superseded by <newer>') to each older entry's Status line "
        "(CONTRIBUTING, D-2026-12-23-decision-back-links): %s" % bad)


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
