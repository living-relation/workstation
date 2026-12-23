"""Tests for scripts/gen-decision-list.py (D-2026-12-23-short-decision-list)."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gen_decision_list", ROOT / "scripts" / "gen-decision-list.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

LOG = """# Decisions

## D-2026-01-02-part: two rules
- **Status:** accepted, 2026-01-02 (owner; twice); colour bullet superseded by D-2026-01-03-new (blue; not red)

## D-2026-01-03-new: blue
- **Status:** accepted, 2026-01-03
- **Supersedes:** the colour bullet of D-2026-01-02-part; D-2026-01-01-old.

## D-2026-01-04-whole: gone
- **Status:** superseded 2026-01-05 by D-2026-01-05-last (was accepted)

## D-2026-01-05-last: last word
- **Decision:** yes. Replaces the "ask first" part of D-2026-01-03-new.
- **Supersedes:** none; widens D-2026-01-02-part.
"""
OLD = """# Moved

## D-2026-01-01-old: old
- **Status:** accepted, 2026-01-01; size part superseded by D-2026-01-02-part

## D-2026-01-01-job: a job
- **Status:** accepted, 2026-01-01
"""


def make(tmp_path):
    (tmp_path / "archives").mkdir()
    (tmp_path / "DECISIONS.md").write_text(LOG, encoding="utf-8")
    (tmp_path / "archives" / "DECISIONS-20260106.md").write_text(OLD, encoding="utf-8")
    return tmp_path


def test_marks_full_partial_and_history(tmp_path):
    text = gen.render(make(tmp_path))
    for line in (
        "- D-2026-01-02-part: two rules [PARTLY REPLACED: colour bullet superseded by D-2026-01-03-new (blue; not red)]",
        "- D-2026-01-03-new: blue [PARTLY REPLACED: see D-2026-01-05-last]",
        "- D-2026-01-04-whole: gone [REPLACED by D-2026-01-05-last]",
        "- D-2026-01-05-last: last word",
        "- D-2026-01-01-old: old [REPLACED by D-2026-01-02-part, D-2026-01-03-new]",
        "- D-2026-01-01-job: a job [FINISHED]",
    ):
        assert line in text.splitlines(), text
    assert text.index("D-2026-01-05-last: last") < text.index("## History, in `archives/DECISIONS-20260106.md`")


def test_check_fails_when_out_of_date_and_writes_nothing(tmp_path):
    root = make(tmp_path)
    assert gen.main(["--check"], root) == 1 and not (root / gen.OUT).exists()
    assert gen.main([], root) == 0 and gen.main(["--check"], root) == 0
    with open(root / "DECISIONS.md", "a", encoding="utf-8") as f:
        f.write("\n## D-2026-01-07-more: more\n")
    assert gen.main(["--check"], root) == 1


def test_this_repos_list_is_current_and_complete():
    assert gen.main(["--check"]) == 0, "run python3 scripts/gen-decision-list.py and commit the list"
    listed = re.findall(r"(?m)^- (D-[\w-]+): ", (ROOT / gen.OUT).read_text(encoding="utf-8"))
    files = [ROOT / "DECISIONS.md", *(ROOT / "archives").glob("DECISIONS-*.md")]
    written = [k for f in files for k in re.findall(r"(?m)^## (D-[\w-]+)", f.read_text(encoding="utf-8"))]
    assert sorted(listed) == sorted(written)
