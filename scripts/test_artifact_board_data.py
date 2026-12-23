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


def test_decisions_adr_and_bold_layouts():
    log = ["- 2026-12-15 ADR-2026-12-15-panel-no-redesign (Dan J5). Status: accepted. Context: x. Decision: (a) no board redesign; (b) more.",
           "- 2026-12-16 ADR-2026-12-16-short-one (Dan). Status: accepted.",
           "- **P2 a: Claude asks before any harness edit (Dan, 2026-12-22)**",
           "- **A bold line with no date**", "- an ordinary bullet"]
    rows = bd.latest_decisions(log, "X", "u")
    assert [(r["date"], r["decision"]) for r in rows] == [
        ("2026-12-22", "P2 a: Claude asks before any harness edit"), ("2026-12-16", "Short one"),
        ("2026-12-15", "No board redesign")]
    assert rows[0]["link"] == "u#L3"


def test_backlog_dated_lines_signature_dates_and_closed_lines():
    text = "\n".join([
        "# BACKLOG (close with a new [closed <date>] <item> line)",
        "- 2026-11-19 [BKLG] Digi-Key numbers for KEMET C0805 47 nF and UNI-ROYAL 120R are missing",
        "- 2026-11-20 [BKLG] fwkilis: text left stale on purpose in verify_spice kILIS column",
        "- [BKLG] Firmware flashing method is not written up in the repo. -- pkgfix, 2026-11-24",
        "- [2026-11-21] Dan: a standing note, not a backlog line",
        "- [closed 2026-11-30] 2026-11-19 Digi-Key numbers for KEMET C0805 47 nF and UNI-ROYAL 120R: both in the parts list",
        "- [closed 2026-11-30] [BKLG] Something nobody ever listed as open: done elsewhere",
        "- 2026-11-24 [closed 2026-11-24] Firmware flashing method is not written up in the repo: docs/firmware-flashing.md",
    ])
    rows = bd.backlog_rows(text, "P", "https://github.com/o/r", NOW, "docs/BACKLOG.md", "trunk")
    assert [r["item"][:7] for r in rows] == ["fwkilis"]            # two closed, the note and the stray closing line skipped
    assert rows[0]["maybe_closed"] is False
    assert rows[0]["date"] == "2026-11-20" and rows[0]["link"].endswith("/blob/trunk/docs/BACKLOG.md?plain=1#L3")
    still = bd.backlog_rows("\n".join(text.splitlines()[:5]), "P", "u", NOW)
    assert [r["date"] for r in still] == ["2026-11-19", "2026-11-20", "2026-11-24"]   # the last from its signature


def test_backlog_table_rows_open_only_and_not_parked():
    text = "\n".join([
        "### Open rows", "| # | Area | Item | Owner | Source | Status | What unblocks it |", "|---|---|---|---|---|---|---|",
        "| 102 | CAN | Knock warning must never be delayed (Dan 2026-10-15) | Dan | x | Open - setup time | y |",
        "| 117 | Wiring | Circuit tracer | Dan | x | Built (2026-12-08 cleanup) | y |",
        "| 22 | Tune | No table data above 7000 RPM | Dan | x | Setup-time | y |",
        "### Parked (out of scope)", "| # | Area | Item | Owner | Source | Status | What unblocks it |", "|---|---|---|---|---|---|---|",
        "| 4 | CAN | Analog 3-8 have no signal | Dan | x | Open | y |",
        "## Notes", "| 9 | a table with no status column | z |",
    ])
    rows = bd.backlog_rows(text, "S", "u", NOW)
    assert [r["item"].split(":")[0] for r in rows] == ["Row 102", "Row 22"]
    assert rows[0]["date"] == "2026-10-15" and rows[1]["date"] == ""


def test_workstation_layout_still_reads_the_same():
    text = "# Backlog\n- [BKLG] 2026-12-01: Fix the thing\n- [BKLG] (undated): later\n"
    assert [(r["date"], r["item"]) for r in bd.backlog_rows(text, "WS", "u", NOW)] == [("2026-12-01", "Fix the thing"), ("", "later")]


def test_unread_files_are_reported_and_the_decision_path_is_found():
    assert bd.looks_unread("* [BKLG] a\n* [BKLG] b\n* [BKLG] c\n", "backlog")          # entries, but in a layout not read
    assert not bd.looks_unread("# Backlog\n\nNothing open.\n", "backlog")
    assert bd.looks_unread("## 2026-12-01 one\n## 2026-12-02 two\n## 2026-12-03 three\n", "decisions")
    assert bd.decisions_path({"decisions": "a/D.md"}, "") == "a/D.md"
    assert bd.decisions_path({}, "| Decisions | `docs/harness/redesign/DECISIONS.md` (append only) |") == "docs/harness/redesign/DECISIONS.md"
    assert bd.decisions_path({}, "no table here") == "DECISIONS.md"
    assert bd.summarize([], [], [], [], [], ["X: unread"])["read_problems"] == ["X: unread"]


def test_a_weak_closing_match_keeps_the_line_and_marks_it():
    text = "\n".join([
        "- 2026-11-23 [BKLG] ADR to log: Dan wants a fusion electronics check of each board (PR 138)",
        "- [closed 2026-11-23] 2026-11-23 Dan 05:54 fusion check line (per board, then assembly): graduated",
        "- 2026-11-24 [BKLG] Parts data has no Mouser part numbers",
        "- [closed 2026-11-24] Parts data has no Mouser part numbers: added",
    ])
    rows = bd.backlog_rows(text, "P", "u", NOW)
    assert len(rows) == 1 and rows[0]["maybe_closed"] and rows[0]["item"].startswith("Maybe closed: ADR to log")
    assert bd.summarize([], [], [], rows, [])["maybe_closed"] == 1


def test_board_page_template_ships_and_is_project_neutral():
    page = (SRC.parent / "assets" / "board-page.html").read_text(encoding="utf-8")
    assert "{{PROJECT}}" in page and "{{REPOS}}" in page
    for own in ("HB and WS", "chan_", "living-relation"):
        assert own not in page
    # every data file the helper writes has a place on the page
    for name in ("summary", "open_items", "finish", "drift", "artifacts", "decisions", "prs"):
        assert f'data-source="{name}"' in page, name
    # one normal link per thread: the claude:// kind failed on the owner's PC ("can't be opened here")
    assert "claude://" not in page and "Open in desktop app" not in page
    # optional parts: shown only when their data exists
    assert 'id="phases" data-embeddable hidden' in page and 'data-source="phases"' in page
    assert "{{BOARD_CLASS}}" in page and "r.context" in page and "r.choices" in page and "byPhase" in page


def test_untagged_dated_backlog_lines_and_adr_headings_are_read():
    now = datetime.datetime(2026, 12, 23, tzinfo=datetime.timezone.utc)
    text = ("# BACKLOG\n- 2026-11-19 (Daniel): Rev is blank until PDM approval. Open: who stamps the rev.\n"
            "- [closed 2026-12-18, ADR-152: engine skips I, L, O] 2026-11-19 (session): rules doc lists letters to skip\n"
            "- 2026-11-20 (session): Fusion MCP showed Connection closed from the claude.ai session.\n")
    rows = bd.backlog_rows(text, "SR", "https://github.com/o/r", now)
    assert [r["date"] for r in rows] == ["2026-11-19", "2026-11-20"] and rows[0]["item"].startswith("Rev is blank")
    assert bd.looks_unread("* 2026-11-19 a\n* 2026-11-20 b\n* 2026-11-21 c\n", "backlog")
    log = ["- 2026-12-12: An older entry (who)", "## ADR-257: A bore that a face cuts far open gets its center too "
           "(2026-12-23, Claude Code; changes ADR-253)"]
    found = bd.latest_decisions(log, "SR", "https://x")
    assert found[0]["date"] == "2026-12-23" and found[0]["decision"].startswith("A bore that a face cuts")
    assert bd.unread_newer_decisions(log, found) == ""
    assert bd.unread_newer_decisions(log + ["## Entry 300 in a new layout, 2026-12-30"], found) == "2026-12-30"
