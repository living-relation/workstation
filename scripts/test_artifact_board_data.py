"""Tests for skills/artifact-keeper/board_data.py: the stale meter's arithmetic and the backlog reader (no network)."""
import datetime
import importlib.util
import pathlib

SRC = pathlib.Path(__file__).resolve().parent.parent / "skills" / "artifact-keeper" / "board_data.py"
spec = importlib.util.spec_from_file_location("board_data", SRC)
bd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bd)
NOW = datetime.datetime(2026, 12, 22, tzinfo=datetime.timezone.utc)


def test_points_grow_with_age():
    assert bd.branch_points(0) == 1
    assert bd.branch_points(14) == 3
    assert bd.state_points(20) == 5
    assert bd.backlog_points([10, 14]) == 0          # 14 days or younger adds nothing
    assert bd.backlog_points([30, 60]) == 3


def test_levels():
    assert bd.level(4.9) == "Tidy"
    assert bd.level(5) == "Drifting"
    assert bd.level(15) == "Needs a clean run"


def test_age_is_never_negative_and_takes_a_date():
    assert bd.age_days("2026-12-25", NOW) == 0
    assert bd.age_days("2026-12-08", NOW) == 14
    assert bd.age_days("2026-12-21T12:00:00Z", NOW) == 0.5


def test_backlog_rows_link_to_their_line_and_skip_other_lines():
    text = "# Backlog\n\n- [BKLG] 2026-12-01: Fix `the thing` soon\n- a note\n- [BKLG] (undated): later\n"
    rows = bd.backlog_rows(text, "WS", "https://github.com/o/r", NOW)
    assert [r["link"][-3:] for r in rows] == ["#L3", "#L5"]
    assert rows[0]["item"] == "Fix the thing soon" and rows[0]["age_days"] == 21 and rows[0]["repo"] == "WS"
    assert rows[1]["date"] == "" and rows[1]["age_days"] is None and rows[1]["item"] == "later"


def test_long_backlog_line_is_cut_at_a_word():
    rows = bd.backlog_rows("- [BKLG] 2026-12-01: " + "word " * 60, "X", "u", NOW)
    assert rows[0]["item"].endswith(" ...") and len(rows[0]["item"]) <= 175


def test_summary_counts_only_checked_waiting_rows():
    items = [{"kind": "Question", "waiting": "yes"}, {"kind": "Owner to-do", "waiting": "optional"},
             {"kind": "In progress", "waiting": "no"}, {"kind": "Blocker", "waiting": "yes"}]
    s = bd.summarize(items, [{"status": "Current"}, {"status": "Stale"}], [{"state": "Open"}, {"state": "Merged"}],
                     [1, 2, 3], [{"points": 2.5}, {"points": 3}])
    assert (s["waiting_on_you"], s["open_questions"], s["owner_todos"], s["blockers"], s["threads_working"]) == (2, 1, 1, 1, 1)
    assert (s["prs_open"], s["artifacts_need_action"], s["left_to_finish"]) == (1, 1, 3)
    assert s["stale_score"] == 5.5 and s["stale_level"] == "Drifting" and s["stale_items"] == 2


def test_latest_decisions_reads_both_layouts_newest_first():
    log = ["# Log", "## D-2026-12-20-old-one: an older choice", "text",
           "- 2026-12-21: Rows come from a standard (the owner: \"quote\"). More words.",
           "## D-2026-12-22-new-one: the newest choice"]
    rows = bd.latest_decisions(log, "WS", "https://x/DECISIONS.md", keep=2)
    assert [r["decision"] for r in rows] == ["The newest choice", "Rows come from a standard"]
    assert rows[0]["link"].endswith("#L5") and rows[1]["date"] == "2026-12-21" and rows[0]["repo"] == "WS"
