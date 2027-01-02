"""ask-guard: questions to the owner are looked up in the repo docs first (D-2026-12-18-read-before-asking)."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "hooks" / "ask-guard.py"
RUN_PY = ROOT / "hooks" / "run-py.sh"
# never the project's real shared files; a test about them sets its own folder
os.environ["WORKSTATION_SHARED_FILES"] = str(ROOT / "no-shared-files-in-tests")


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "proj"
    r.mkdir()
    (r / ".git").mkdir()
    (r / "AGENTS.md").write_text("# Agent guide\nRead DECISIONS first.\n", encoding="utf-8")
    (r / "DECISIONS.md").write_text(
        "# Decisions\n\n## D-1-no-backups: no backups anywhere\n"
        "- **Decision:** never make backup copies before moving or renaming files; git history is the backup.\n\n"
        "## D-2-stencil: framed stencil only\n- The pick and place machine runs a framed stencil only.\n",
        encoding="utf-8")
    (r / "STATE.md").write_text("# STATE\n## Current Goal\n- Objective: ship the board order\n", encoding="utf-8")
    return r


def transcript(tmp_path, entries):
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    return str(path)


def owner(text, stamp="2026-12-18T10:00:00Z"):
    return {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text}}


# A stand-in for `gh`: FAKE_PRS says how each PR number stands on GitHub (default "open", ready to merge).
FAKE_GH = '''
import json, os, re, sys, time
path = sys.argv[-1]
prs = json.loads(os.environ.get("FAKE_PRS") or "{}")
if os.environ.get("FAKE_GH_LOG"):
    open(os.environ["FAKE_GH_LOG"], "a").write(path + "\\n")
m = re.search(r"/pulls/(\\d+)$|commits/sha(\\d+)/|\\.\\.\\.sha(\\d+)$|head_sha=sha(\\d+)", path)
n = next((g for g in m.groups() if g), "") if m else ""
how = prs.get(n) or prs.get("*") or "open"
if how == "slow":
    time.sleep(30)
if how == "unreadable" or (how == "checks-unreadable" and "/pulls/" not in path):
    sys.stderr.write("gh: Not Found (HTTP 404)")
    sys.exit(1)
if "/pulls/" in path:
    out = {"number": int(n), "state": "closed" if how in ("merged", "closed") else "open", "draft": how == "draft",
           "merged_at": "2026-12-24T10:00:00Z" if how == "merged" else None, "mergeable": how != "conflict",
           "mergeable_state": "dirty" if how == "conflict" else "clean", "title": "x",
           "labels": [{"name": "do not merge"}] if how == "parked" else [],
           "head": {"sha": "sha" + n, "ref": "f"}, "base": {"ref": "main"}}
elif "/check-runs" in path:
    runs = [{"name": "tests", "status": "in_progress" if how == "running" else "completed",
             "conclusion": None if how == "running" else "failure" if how == "failing" else "success"}]
    runs = [] if how in ("no-ci", "not-started") and n or prs.get("*base") == "no-ci" and not n else runs
    out = {"check_runs": runs, "total_count": len(runs)}
elif "/compare/" in path:
    out = {"behind_by": 2 if how == "behind" else 0}
elif "/actions/runs" in path:
    out = {"workflow_runs": []}
else:
    out = {"statuses": []}
print(json.dumps(out))
'''


def run(mode, payload, tmp_path, *args, **env):
    full = dict(os.environ, TMPDIR=str(tmp_path / "tmp"), TEMP=str(tmp_path / "tmp"), TMP=str(tmp_path / "tmp"))
    fake = tmp_path / "fake_gh.py"
    if not fake.is_file():
        fake.write_text(FAKE_GH, encoding="utf-8")
    full.update(WORKSTATION_PR_GUARD_GH=str(fake), WORKSTATION_PR_GUARD_RETRY_SECONDS="0")
    full.pop("CLAUDE_CODE_PROJECTS_SESSION", None)  # a test that means a project session sets it itself
    full["WORKSTATION_SHARED_FILES"] = str(tmp_path / "no-shared-files")  # never the real ones of the session running this
    full.update(env)
    (tmp_path / "tmp").mkdir(exist_ok=True)
    proc = subprocess.run([sys.executable, str(GUARD), mode, *args], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", env=full, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def pre(tool, data, cwd, session="s1", tpath=None):
    return {"session_id": session, "cwd": str(cwd), "tool_name": tool, "tool_input": data,
            "transcript_path": tpath or "", "hook_event_name": "PreToolUse"}


def reason(out):
    assert out and out["hookSpecificOutput"]["permissionDecision"] == "deny", out
    return out["hookSpecificOutput"]["permissionDecisionReason"]


Q = "- **A1 Backups:** should I make backup copies before moving the files? a) ⭐ no backups · b) back up"


def test_answered_question_is_held_with_the_line(repo, tmp_path):
    out = run("pre", pre("mcp__hearthbot__reply", {"text": Q}, repo), tmp_path)
    text = reason(out)
    assert "DECISIONS.md" in text and "no backups" in text


def test_each_hit_holds_once_then_checked_line_lets_it_through(repo, tmp_path):
    run("pre", pre("mcp__hearthbot__reply", {"text": Q}, repo), tmp_path)
    second = run("pre", pre("mcp__hearthbot__reply", {"text": Q}, repo), tmp_path)
    assert "card" in reason(second)  # hit seen; a question with choices goes on a card first
    third = run("pre", pre("mcp__hearthbot__reply", {"text": Q + "\nChecked: DECISIONS.md - no answer"}, repo),
                tmp_path)
    assert third is None


def test_checked_block_stops_after_two(repo, tmp_path):
    q = "- **B1 Colour:** the lobby wall is bare; which paint colour goes on it?"  # no choices: no card ask
    outs = [run("pre", pre("mcp__hearthbot__reply", {"text": q}, repo, session="s9"), tmp_path) for _ in range(3)]
    assert "Checked:" in reason(outs[0]) and "Checked:" in reason(outs[1]) and outs[2] is None


def test_text_sent_again_after_the_card_hold_goes_through(repo, tmp_path):
    q = "- **B1 Colour:** the lobby wall is bare; which paint colour goes on it? a) ⭐ blue · b) green"
    outs = [run("pre", pre("mcp__hearthbot__reply", {"text": q}, repo, session="s9b"), tmp_path) for _ in range(3)]
    assert "card" in reason(outs[0]) and outs[1] is None and outs[2] is None


def test_unanswered_question_with_checked_line_passes(repo, tmp_path):
    q = ("- **B1 Colour:** the lobby wall is bare; which paint colour goes on it? a) ⭐ blue · b) green\n"
         "Checked: DECISIONS.md - no answer")
    assert "card" in reason(run("pre", pre("mcp__hearthbot__reply", {"text": q}, repo), tmp_path))
    assert run("pre", pre("mcp__hearthbot__reply", {"text": q}, repo), tmp_path) is None  # no card tool here


def test_owner_earlier_chat_answer_is_found(repo, tmp_path):
    tpath = transcript(tmp_path, [owner("For the filament cabinet always use the 24 volt PTC heater, never mains."),
                                  owner("now add the shelf", "2026-12-18T11:00:00Z")])
    data = {"questions": [{"question": "C1: Which heater should the filament cabinet use, 24 volt PTC or mains?",
                           "header": "C1 Heater", "options": [{"label": "a) ⭐ 24V PTC"}, {"label": "b) Mains"}]}]}
    text = reason(run("pre", pre("AskUserQuestion", data, tmp_path, tpath=tpath), tmp_path))
    assert "this chat" in text and "PTC" in text


def test_latest_owner_message_is_not_an_answer(repo, tmp_path):
    tpath = transcript(tmp_path, [owner("Which heater should the filament cabinet use, 24 volt PTC or mains?")])
    data = {"questions": [{"question": "C1: Which heater should the filament cabinet use, 24 volt PTC or mains?",
                           "options": [{"label": "a) ⭐ PTC"}, {"label": "b) mains"}]}]}
    assert run("pre", pre("AskUserQuestion", data, tmp_path, tpath=tpath), tmp_path) is None


def test_repo_found_from_tool_calls_when_cwd_is_not_a_repo(repo, tmp_path):
    other = tmp_path / "home"
    other.mkdir()
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": f"cd {repo} && git status"}}]}}])
    out = run("pre", pre("mcp__hearthbot__reply", {"text": Q}, other, tpath=tpath), tmp_path)
    assert "DECISIONS.md" in reason(out)


def test_task_question_is_checked(repo, tmp_path):
    data = {"needs_you": True, "question": "Should the pick and place machine use a framed stencil?",
            "options": "Framed\nFrameless"}
    assert "framed stencil" in reason(run("pre", pre("mcp__hearthbot__this_task", data, repo), tmp_path))
    assert run("pre", pre("mcp__hearthbot__this_task", {"needs_you": False}, repo, session="s2"), tmp_path) is None


def test_other_tools_and_non_questions_pass(repo, tmp_path):
    assert run("pre", pre("mcp__Gmail__reply", {"text": Q}, repo), tmp_path) is None
    assert run("pre", pre("mcp__hearthbot__reply", {"text": "Done: no backups made, files moved."}, repo), tmp_path) is None
    quoted = "> should I make backup copies before moving the files?\nDone."
    assert run("pre", pre("mcp__hearthbot__reply", {"text": quoted}, repo), tmp_path) is None
    assert run("pre", pre("mcp__hearthbot__reply", {"text": "Should I merge?"}, repo), tmp_path) is None


def test_outside_a_repo_nothing_is_checked(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert "card" in reason(run("pre", pre("mcp__hearthbot__reply", {"text": Q}, plain), tmp_path))  # card ask only
    assert run("pre", pre("mcp__hearthbot__reply", {"text": Q}, plain), tmp_path) is None


def test_lookup_run_this_turn_counts_as_seen(repo, tmp_path):
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "1", "name": "Bash",
         "input": {"command": f'python {GUARD} lookup "backup copies" --repo {repo}'}}]}}])
    text = Q + "\nChecked: DECISIONS.md - covers moves, not this rename"
    out = reason(run("pre", pre("mcp__hearthbot__reply", {"text": text}, repo, tpath=tpath), tmp_path))
    assert "no backups" not in out and "card" in out  # the hits count as seen; only the card ask is left


def test_stop_blocks_once_for_claude_and_cursor(repo, tmp_path):
    payload = {"session_id": "st", "cwd": str(repo), "last_assistant_message": Q}
    out = run("stop", payload, tmp_path)
    assert out["decision"] == "block" and "no backups" in out["reason"]
    assert "card" in run("stop", payload, tmp_path)["reason"]  # hits seen; then once for the card
    assert run("stop", payload, tmp_path) is None
    assert run("stop", dict(payload, session_id="st2", stop_hook_active=True), tmp_path) is None
    cur = run("stop", dict(payload, session_id=None, conversation_id="c1"), tmp_path)
    assert "followup_message" in cur


def test_stop_reads_last_reply_from_transcript(repo, tmp_path):
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": Q}]}}])
    out = run("stop", {"session_id": "st3", "cwd": str(repo), "transcript_path": tpath}, tmp_path)
    assert out and out["decision"] == "block"


def test_off_switch_and_bad_input(repo, tmp_path):
    assert run("pre", pre("mcp__hearthbot__reply", {"text": Q}, repo), tmp_path, WORKSTATION_ASK_GUARD="off") is None
    proc = subprocess.run([sys.executable, str(GUARD), "pre"], input="not json", capture_output=True, text=True)
    assert proc.returncode == 0 and not proc.stdout.strip()


def test_word_forms_match(repo):
    proc = subprocess.run([sys.executable, str(GUARD), "lookup", "should I make backups before I move the files",
                           "--repo", str(repo)], capture_output=True, text=True, encoding="utf-8")
    assert "DECISIONS.md" in proc.stdout, proc.stdout


def test_lookup_finds_an_archived_decision(repo):
    """D-2026-12-23-decision-archive: a decision moved out of the log is still found."""
    (repo / "archives").mkdir(exist_ok=True)
    (repo / "archives" / "DECISIONS-20261223.md").write_text(
        "# Moved\n\n## D-2026-01-05-lobby-wall-paint: lobby wall colour\n- **Decision:** paint the lobby wall green.\n",
        encoding="utf-8")
    for question in ("paint colour for the lobby wall", "D-2026-01-05-lobby-wall-paint"):
        proc = subprocess.run([sys.executable, str(GUARD), "lookup", question, "--repo", str(repo)],
                              capture_output=True, text=True, encoding="utf-8")
        assert "archives/DECISIONS-20261223.md" in proc.stdout.replace("\\", "/"), proc.stdout


def test_a_docs_archive_is_searched_before_the_other_docs(repo, monkeypatch):
    """D-2026-12-24-split-decision-log: a big docs folder never pushes the archive past the size limit."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ask_guard_split", GUARD)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    (repo / "docs").mkdir(exist_ok=True)
    archive = repo / "docs" / "DECISIONS-ARCHIVE.md"
    archive.write_text("# Archive\n\n## D-2026-01-05-lobby-wall-paint: lobby wall colour\n"
                       "- **Decision:** paint the lobby wall green.\n", encoding="utf-8")
    os.utime(archive, (1, 1))  # the oldest file in docs/
    for i in range(5):
        (repo / "docs" / f"guide-{i}.md").write_text("# Guide\n" + "filler words here\n" * 200, encoding="utf-8")
    monkeypatch.setattr(guard, "MAX_FILES", len(guard.doc_files(repo)) - 5)
    assert archive in guard.doc_files(repo)
    proc = subprocess.run([sys.executable, str(GUARD), "lookup", "paint colour for the lobby wall", "--repo", str(repo)],
                          capture_output=True, text=True, encoding="utf-8")
    assert "docs/DECISIONS-ARCHIVE.md" in proc.stdout.replace("\\", "/"), proc.stdout


def test_lookup_cli(repo):
    proc = subprocess.run([sys.executable, str(GUARD), "lookup", "make backup copies before moving files",
                           "--repo", str(repo)], capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0 and "DECISIONS.md" in proc.stdout
    proc = subprocess.run([sys.executable, str(GUARD), "lookup", "paint colour for the lobby wall", "--repo", str(repo)],
                          capture_output=True, text=True, encoding="utf-8")
    assert "no possible answer" in proc.stdout


def test_hooks_are_wired():
    claude = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    pre_groups = [g for g in claude["PreToolUse"] if any("ask-guard.py\" pre" in h["command"] for h in g["hooks"])]
    assert len(pre_groups) == 1
    assert pre_groups[0]["matcher"] == ("^AskUserQuestion$|"
                                        "^mcp__hearthbot__(reply|post_message|this_task|request_decision|ask_decision|"
                                            "close_decision)$")
    assert any("ask-guard.py\" stop" in h["command"] and "run-py.sh" in h["command"]
               for g in claude["Stop"] for h in g["hooks"])
    cursor = json.loads((ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert any("ask-guard.py\" stop" in g["command"] and g.get("loop_limit") == 1 for g in cursor["stop"])


def test_runs_through_the_launcher(repo, tmp_path):
    import shutil
    sh = shutil.which("sh")
    if not sh:
        pytest.skip("no sh")
    proc = subprocess.run([sh, str(RUN_PY), str(GUARD), "pre"],
                          input=json.dumps(pre("mcp__hearthbot__reply", {"text": Q}, repo, session="launch")),
                          capture_output=True, text=True, encoding="utf-8", timeout=60,
                          env=dict(os.environ, TMPDIR=str(tmp_path), TEMP=str(tmp_path), TMP=str(tmp_path)))
    assert proc.returncode == 0 and "permissionDecision" in proc.stdout


# ---------- question cards (D-2026-12-21-question-cards) ----------

COLOUR = ("- **B1 Colour:** the lobby wall is bare; which paint colour goes on it? a) ⭐ blue · b) green\n"
          "Checked: DECISIONS.md - no answer")
CARD = {"question": "B1: Which paint colour for the lobby wall? Or type your own answer in the chat.", "recommended": 0,
        "options": [{"label": "a) ⭐ blue", "consequence": "Paint it blue."},
                    {"label": "b) green", "consequence": "Paint it green."}]}


def test_text_choice_question_is_held_for_a_card_once(repo, tmp_path):
    text = reason(run("pre", pre("mcp__hearthbot__post_message", {"text": COLOUR}, repo, session="c1"), tmp_path))
    assert "request_decision" in text and "AskUserQuestion" in text and "B1" in text
    # sent again unchanged: it is open in another chat, so it goes through; a new question is still held
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": COLOUR}, repo, session="c1"), tmp_path) is None
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": COLOUR}, repo, session="c1"), tmp_path) is None
    other = COLOUR.replace("B1", "B2") + "\nB1 answered: a."
    assert "B2" in reason(run("pre", pre("mcp__hearthbot__post_message", {"text": other}, repo, session="c1"), tmp_path))
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": other}, repo, session="c1"), tmp_path) is None


def test_no_card_tool_outside_a_project_ends_the_card_holds(repo, tmp_path):
    first = {"session_id": "c1b", "cwd": str(repo), "last_assistant_message": COLOUR}
    assert run("stop", first, tmp_path)["decision"] == "block"
    assert run("stop", first, tmp_path) is None
    assert run("stop", dict(first, last_assistant_message=COLOUR.replace("B1", "B2") + "\nB1 answered: a."), tmp_path) is None


def test_card_is_recorded_and_the_full_question_passes(repo, tmp_path):
    post = lambda text: run("pre", pre("mcp__hearthbot__post_message", {"text": text}, repo, session="c2"), tmp_path)  # noqa: E731
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="c2"), tmp_path) is None
    assert post(COLOUR) is None  # the reply that asks it writes it out once
    # a card is not repeated (D-2026-12-26-cards-once-text-repeats): later replies leave it out or name it shortly
    assert post("✅ Done\n- The primer is on.\n\nStill open: B1 lobby colour") is None
    assert post("❓ Open questions\n- **B1 Which paint colour for the lobby wall?:** on the card") is None
    out = reason(post(COLOUR))
    assert "not repeated" in out and "B1" in out
    assert post(COLOUR) is None  # the same text again: the owner asked to see it


def test_card_seen_in_transcript_counts(repo, tmp_path):
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "1", "name": "AskUserQuestion", "input": {"questions": [
            {"question": "B1: Which paint colour for the lobby wall?", "header": "B1 Colour",
             "options": [{"label": "a) ⭐ blue"}, {"label": "b) green"}]}]}}]}}])
    out = run("stop", {"session_id": "c3", "cwd": str(repo), "transcript_path": tpath,
                       "last_assistant_message": COLOUR}, tmp_path)
    assert out is None


def test_stop_asks_for_cards_once(repo, tmp_path):
    payload = {"session_id": "c4", "cwd": str(repo), "last_assistant_message": COLOUR}
    out = run("stop", payload, tmp_path)
    assert out["decision"] == "block" and "Post the cards now" in out["reason"]
    assert run("stop", payload, tmp_path) is None
    cur = run("stop", dict(payload, session_id=None, conversation_id="c5"), tmp_path)
    assert "AskQuestion" in cur["followup_message"]


# ---------- questions open elsewhere in the project (D-2026-12-23-questions-open-elsewhere) ----------

ASKED = COLOUR.split("\n")[0]  # no Checked: line: the chat that asked it did the looking


def _shared(tmp_path):
    folder = tmp_path / "shared"
    folder.mkdir(exist_ok=True)
    return folder


def _post(repo, session, text=ASKED):
    return pre("mcp__hearthbot__post_message", {"text": text}, repo, session=session)


def test_question_on_another_threads_card_goes_through(repo, tmp_path):
    shared = str(_shared(tmp_path))
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="threadA"), tmp_path,
               WORKSTATION_SHARED_FILES=shared) is None
    assert run("pre", _post(repo, "threadB"), tmp_path, WORKSTATION_SHARED_FILES=shared) is None
    # the same ID on another question is a new question
    new = "- **B1 Supplier:** the framed parts need a maker before Friday. a) ⭐ Acme · b) Zenith"
    assert "B1" in reason(run("pre", _post(repo, "threadC", new), tmp_path, WORKSTATION_SHARED_FILES=shared))
    # closed: no longer open elsewhere
    close = pre("mcp__hearthbot__close_decision", {"message_id": "cmsg_1", "chose": 0}, repo, session="threadA")
    assert run("pre", close, tmp_path, WORKSTATION_SHARED_FILES=shared) is None
    assert "B1" in reason(run("pre", _post(repo, "threadD"), tmp_path, WORKSTATION_SHARED_FILES=shared))


def test_old_note_and_foreign_file_do_not_count(repo, tmp_path):
    folder = _shared(tmp_path) / "status-board"
    folder.mkdir()
    card = {"id": "B1", "question": CARD["question"], "session": "threadA", "at": 1}
    for n, data in enumerate(({"owner": "workstation-core ask-guard", "cards": [card]},
                              {"cards": [dict(card, at=4102444800)]}, ["x"])):
        (folder / "ws-open-cards.json").write_text(json.dumps(data), encoding="utf-8")
        assert reason(run("pre", _post(repo, f"old{n}"), tmp_path, WORKSTATION_SHARED_FILES=str(folder.parent)))


def test_question_in_the_boards_data_goes_through(repo, tmp_path):
    folder = _shared(tmp_path) / "keeper" / "data"
    folder.mkdir(parents=True)
    (folder / "open_items.json").write_text(json.dumps({"rows": [
        {"id": "B1", "kind": "Question", "item": "Which paint colour for the lobby wall?"}]}), encoding="utf-8")
    assert run("pre", _post(repo, "board"), tmp_path, WORKSTATION_SHARED_FILES=str(tmp_path / "shared")) is None


def test_question_on_another_branch_goes_through_but_not_from_this_branch(tmp_path):
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    ident = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null")
    line = "## Open questions\n- **B1 Lobby colour:** which paint colour goes on the lobby wall? a) blue b) green\n"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "repo-profile.json").write_text('{"version": 1, "branch_mode": "short-lived"}', encoding="utf-8")
    (origin / "BACKLOG.md").write_text("# Backlog\n", encoding="utf-8")
    _git(origin, "add", "-A")
    _git(origin, *ident, "commit", "-qm", "start")
    _git(origin, "switch", "-qc", "thread-a")
    (origin / "BACKLOG.md").write_text("# Backlog\n" + line, encoding="utf-8")
    _git(origin, *ident, "commit", "-qam", "ask")
    subprocess.run(["git", "clone", "-q", "-b", "main", str(origin), str(clone)], check=True, capture_output=True)
    _git(clone, "switch", "-qc", "thread-b")
    text = ASKED + "\n\nMode: short-lived"
    assert run("pre", _post(clone, "other-branch", text), tmp_path) is None
    _git(clone, "switch", "-q", "thread-a")  # its own branch: written down, never asked on a card
    assert "B1" in reason(run("pre", _post(clone, "own-branch", text), tmp_path))


def test_no_hold_says_on_the_card_or_asks_for_a_second_card(repo, tmp_path):
    held = reason(run("pre", _post(repo, "words", COLOUR), tmp_path))
    assert "on the card" not in held and "never make a second card" in held and "send the same text again" in held
    stop = run("stop", {"session_id": "words2", "cwd": str(repo), "last_assistant_message": COLOUR}, tmp_path)["reason"]
    assert "on the card`" not in stop and "never make a second card" in stop


def test_doc_answer_comes_before_the_card_ask(repo, tmp_path):
    out = reason(run("pre", pre("mcp__hearthbot__post_message", {"text": Q}, repo, session="c6"), tmp_path))
    assert "no backups" in out and "card" not in out.split("\n")[0]


def test_card_shape_is_checked_once(repo, tmp_path):
    bad = {"question": "Which paint colour for the lobby wall?", "options": [{"label": "Blue"}, {"label": "Green"}]}
    text = reason(run("pre", pre("mcp__hearthbot__request_decision", bad, repo, session="c7"), tmp_path))
    assert "ID" in text and "letter" in text and "⭐" in text and "in the chat" in text
    assert run("pre", pre("mcp__hearthbot__request_decision", bad, repo, session="c7"), tmp_path) is None
    ask = {"questions": [{"question": "B1: Which paint colour for the lobby wall?", "header": "B1 Colour",
                          "options": [{"label": "a) ⭐ blue"}, {"label": "b) green"}]}]}
    assert run("pre", pre("AskUserQuestion", ask, repo, session="c8"), tmp_path) is None


@pytest.mark.parametrize("tool", ["request_decision", "ask_decision"])
def test_no_other_choice_where_there_is_no_typing_box(repo, tmp_path, tool):
    # D-2027-01-01-no-other-without-a-box: a tap on it brings no words
    call = lambda card: run("pre", pre(f"mcp__hearthbot__{tool}", card, repo, session="cA"), tmp_path)  # noqa: E731
    other = dict(CARD, options=[*CARD["options"], {"label": "c) Other (type your answer)", "consequence": "Reply in words."}])
    for _ in range(3):
        text = reason(call(other))
        assert "typing box" in text and "start each" not in text
    assert call(dict(CARD, options=[*CARD["options"], {"label": "c) the other blue", "consequence": "x"}])) is None
    untold = dict(CARD, question="B2: Which paint colour for the lobby wall?")
    text = reason(run("pre", pre(f"mcp__hearthbot__{tool}", untold, repo, session="cB"), tmp_path))
    assert "type your own answer in the chat" in text


def test_the_owners_short_picks_are_read(tmp_path):
    mod = _guard_module()
    said = ("I8 show me both. U6a. U8 however best fits. U10 what's this? U13a or where it fits. U16 a. U15 a picture please. "
            "U18b no warning ever. B1: a, B2=c, H19 a please. C2 if you don't")
    assert mod.owner_picks(said) == {"U6", "U13", "U16", "U18", "B1", "B2", "H19"}


def test_card_check_runs_outside_a_repo(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert "card" in reason(run("pre", pre("mcp__hearthbot__post_message", {"text": COLOUR}, plain, session="c9"),
                                tmp_path))


def test_card_rule_ships_on_the_page_and_in_the_concise_skill():
    text = (ROOT / "skills" / "concise" / "references" / "question-cards.md").read_text(encoding="utf-8")
    assert "<!-- question-cards:v1 -->" in text and "request_decision" in text and "AskUserQuestion" in text
    assert "`ask_decision`" in text
    page = (ROOT / "memory" / "templates" / "rules-page.md").read_text(encoding="utf-8")
    assert "`request_decision`" in page and "`ask_decision`" in page and "question-cards.md" in page


def _guard_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ask_guard_mod", GUARD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _card_tool_pattern():
    return _guard_module().CARD_TOOL


def test_hook_matcher_covers_every_claude_code_card_tool():
    # A card tool the guard knows but the PreToolUse matcher misses is never checked: the claude.ai main chat's
    # ask_decision was missed that way (D-2026-12-22-question-id-per-repo). Claude Code calls the built-in
    # AskUserQuestion and the hearthbot MCP tools by their full mcp__hearthbot__<name> names; AskQuestion and
    # ask_question are Cursor's.
    import re
    card_tool = _card_tool_pattern()
    group = re.search(r"\(\?:\^\|__\)\(\?:([a-z_|]+)\)\$", card_tool.pattern)
    assert group, card_tool.pattern
    names = ["AskUserQuestion"] + ["mcp__hearthbot__" + n for n in group.group(1).split("|")]
    assert "mcp__hearthbot__ask_decision" in names and "mcp__hearthbot__request_decision" in names
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    matchers = [e["matcher"] for e in hooks if any("ask-guard.py" in h["command"] for h in e["hooks"])]
    assert len(matchers) == 1
    for name in names:
        assert card_tool.search(name), name
        assert re.search(matchers[0], name), f"{name} is a card tool but the ask-guard matcher misses it"


# ---------- Mode line (D-2026-12-18-mode-footer, D-2026-12-22-mode-line-guard) ----------

def _profiled(repo, mode="short-lived"):
    data = {"version": 1, "branch_mode": mode} if mode else {"version": 1}
    (repo / "repo-profile.json").write_text(json.dumps(data), encoding="utf-8")
    return repo


def test_reply_without_mode_line_is_held_once(repo, tmp_path):
    _profiled(repo)
    msg = pre("mcp__hearthbot__post_message", {"text": "Done: the fix is merged."}, repo, session="m1")
    out = reason(run("pre", msg, tmp_path))
    assert "Mode: short-lived" in out
    assert run("pre", msg, tmp_path) is None  # once per session, then let through


def test_reply_with_mode_line_passes(repo, tmp_path):
    _profiled(repo)
    text = "Done: the fix is merged.\n\nMode: short-lived"
    assert run("pre", pre("mcp__hearthbot__reply", {"text": text}, repo, session="m2"), tmp_path) is None
    assert run("pre", pre("mcp__hearthbot__reply", {"text": "Done.\n_Mode: **short-lived**_"}, repo, session="m3"),
               tmp_path) is None


def test_mode_not_set_and_no_profile(repo, tmp_path):
    out = run("pre", pre("mcp__hearthbot__post_message", {"text": "Done."}, repo, session="m4"), tmp_path)
    assert out is None  # no repo-profile.json: not a set-up repo
    _profiled(repo, mode=None)
    out = reason(run("pre", pre("mcp__hearthbot__post_message", {"text": "Done."}, repo, session="m5"), tmp_path))
    assert "Mode: not set" in out


def test_stop_holds_missing_mode_line_once(repo, tmp_path):
    _profiled(repo)
    payload = {"session_id": "m6", "cwd": str(repo), "last_assistant_message": "All checks passed."}
    out = run("stop", payload, tmp_path)
    assert out["decision"] == "block" and "Mode: short-lived" in out["reason"]
    assert run("stop", payload, tmp_path) is None


def test_stop_skips_turns_that_talked_through_hearthbot(repo, tmp_path):
    _profiled(repo)
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "mcp__hearthbot__post_message", "input": {"text": "x\nMode: short-lived"}}]}}])
    payload = {"session_id": "m7", "cwd": str(repo), "transcript_path": tpath, "last_assistant_message": "noted"}
    assert run("stop", payload, tmp_path) is None


def test_mode_rule_ships_in_plain_reporting():
    text = (ROOT / "skills" / "concise" / "references" / "plain-reporting.md").read_text(encoding="utf-8")
    assert "`Mode: <branch mode>`" in text and "exempt from the no-jargon rule" in text



# ---------- live mode (D-2026-12-22-live-branch-mode) ----------

def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


def test_wrong_mode_value_is_held_every_time(repo, tmp_path):
    _profiled(repo)
    msg = pre("mcp__hearthbot__post_message", {"text": "Done.\n\nMode: not set"}, repo, session="w1")
    for _ in range(3):
        out = reason(run("pre", msg, tmp_path))
        assert "`Mode: short-lived`" in out and "Work in that mode" in out


def test_missing_line_is_held_again_after_the_mode_changes(repo, tmp_path):
    _profiled(repo, mode=None)
    msg = pre("mcp__hearthbot__post_message", {"text": "Done."}, repo, session="w2")
    assert "Mode: not set" in reason(run("pre", msg, tmp_path))
    assert run("pre", msg, tmp_path) is None
    _profiled(repo, mode="short-lived")
    out = reason(run("pre", msg, tmp_path))
    assert "`Mode: short-lived`" in out and "changed since this session last showed `Mode: not set`" in out


def test_parent_folder_of_several_clones_is_checked(tmp_path):
    parent = tmp_path / "home"
    for name, mode in (("hb", "short-lived"), ("ws", "short-lived")):
        r = parent / name
        (r / ".git").mkdir(parents=True)
        _profiled(r, mode)
    assert "`Mode: short-lived`" in reason(run("pre", pre("mcp__hearthbot__post_message", {"text": "Done."}, parent,
                                                          session="w3"), tmp_path))
    ok = pre("mcp__hearthbot__post_message", {"text": "Done.\nMode: short-lived"}, parent, session="w4")
    assert run("pre", ok, tmp_path) is None
    _profiled(parent / "ws", "integration")
    both = "Done.\nMode: hb short-lived · ws integration"
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": both}, parent, session="w5"), tmp_path) is None
    swapped = "Done.\nMode: hb integration · ws short-lived"
    out = reason(run("pre", pre("mcp__hearthbot__post_message", {"text": swapped}, parent, session="w6"), tmp_path))
    assert "`Mode: hb short-lived · ws integration`" in out
    one = "Done.\nMode: short-lived"
    assert reason(run("pre", pre("mcp__hearthbot__post_message", {"text": one}, parent, session="w7"), tmp_path))


def test_one_repo_accepts_a_line_naming_several(tmp_path):
    r = tmp_path / "hb"
    (r / ".git").mkdir(parents=True)
    _profiled(r, "short-lived")
    text = "Done.\nMode: ws integration · hb short-lived"
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, r, session="w8"), tmp_path) is None


def test_stale_branch_is_held_to_the_trunks_mode(tmp_path):
    """The case behind this rule: a thread's branch started before the owner saved the mode on main."""
    origin, up, work = tmp_path / "origin.git", tmp_path / "up", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(up)], check=True, capture_output=True)
    for args in (("config", "user.name", "T"), ("config", "user.email", "t@example.invalid"),
                 ("config", "core.hooksPath", str(tmp_path / "no-hooks")), ("remote", "add", "origin", str(origin))):
        _git(up, *args)
    (up / "repo-profile.json").write_text(json.dumps({"version": 1}), encoding="utf-8")
    _git(up, "add", ".")
    _git(up, "commit", "-qm", "profile")
    _git(up, "push", "-q", "origin", "main")
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    _git(work, "checkout", "-q", "-b", "feat/old")
    _profiled(up, "short-lived")
    _git(up, "commit", "-qam", "owner sets the mode")
    _git(up, "push", "-q", "origin", "main")
    msg = pre("mcp__hearthbot__post_message", {"text": "Done.\nMode: not set"}, work, session="w9")
    out = reason(run("pre", msg, tmp_path))
    assert "`Mode: short-lived`" in out and "origin/main" in out and "trunk's answer wins" in out


# ---------- copy-ready handoffs (D-2026-12-22-copy-ready-handoffs) ----------

RELAY = "Fixed on my side.\n\n**Things you must do**\n1. Tell the HB drawing chat to rerun its drawing check."


def test_relay_ask_without_a_code_block_is_held(tmp_path):
    msg = pre("mcp__hearthbot__post_message", {"text": RELAY}, tmp_path, session="r1")
    out = reason(run("pre", msg, tmp_path))
    assert "direct handoffs" in out and "send_message" in out and "message_coordinator" in out
    assert "Tell the HB drawing chat" in out
    out = reason(run("pre", msg, tmp_path))  # sent again after a failed send: it still needs the copy-ready block
    assert "copy-ready handoff" in out and "Tell the HB drawing chat" in out


def test_relay_ask_with_a_code_block_passes_once_the_send_failed(tmp_path):
    text = RELAY + "\n\n```\nFor the HB drawing chat\nCheck: ...\nRerun the drawing check.\n```"
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="r2")
    assert "direct handoffs" in reason(run("pre", msg, tmp_path))
    assert run("pre", msg, tmp_path) is None


def test_project_message_handing_the_owner_a_plugin_block_is_held_once(tmp_path):
    text = ("Found a broken hook on the way.\n\n```\nPlugin problem: workstation-core\nWhat broke: x\n```")
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="r7")
    out = reason(run("pre", msg, tmp_path))
    assert "a plugin-problem block" in out and "HB and WS Plugins" in out
    assert run("pre", msg, tmp_path) is None
    changed = pre("mcp__hearthbot__post_message", {"text": text + "\nSent it on."}, tmp_path, session="r7")
    assert reason(run("pre", changed, tmp_path))  # a new text is a new message


def test_direct_handoff_rule_ships_on_the_page_and_in_the_skills():
    page = (ROOT / "memory" / "templates" / "rules-page.md").read_text(encoding="utf-8")
    assert "resolve_project_session" in page and "never the owner's approval" in page
    text = (ROOT / "skills" / "concise" / "references" / "plain-reporting.md").read_text(encoding="utf-8")
    assert "D-2026-12-23-direct-project-handoffs" in text
    probs = (ROOT / "skills" / "doctor" / "references" / "plugin-problems.md").read_text(encoding="utf-8")
    assert "D-2026-12-23-direct-project-handoffs" in probs and "main chat posts every block in full" not in probs


@pytest.mark.parametrize("text", [
    "**Next**\n- Tell the main chat once the PR merges",
    "Let me know which chat you mean.",
    "Tell me if the other thread should wait.",
    "I told the coordinator, and it will tell every thread.",
    "The coordinator will tell each thread the mode.",
    "Open [Project settings](#project-settings/resources) and add the repo.",
    "1. ✅ Done\n- x\n2. ➡️ Next\n- Post the block in the main chat\n3. ⛔ Blockers\n- none",
    "You can ask me in this thread any time.",
    "Let's start a new thread for that.",
    # a screw thread or a cut-out window is not a project thread or an app window (Spark Robotic Projects, 2026-12-24)
    "- **Fix in the model:** start the thread at the face and run it 9 mm deep, in a hole drilled 11 mm deep. "
    "Only moving the 6 mm thread up isn't enough",
    "Start the thread at the face and run it 9 mm deep.",
    "You need to start the thread 2 mm lower.",
    "Give the M6 thread two more turns.",
    "Send the tapped-thread sample to the shop.",
    "Please give the window a 2 mm radius in the panel.",
])
def test_lines_that_are_not_relay_asks_pass(tmp_path, text):
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="r3"), tmp_path) is None


@pytest.mark.parametrize("text", [
    "- Paste this into the HB and WS Plugins project.",
    "You need to ask the coordinator to restart that thread.",
    "Please let the Fix Safari thread know the API changed.",
    "- **Plugin fix:** take this to the other project",
    "Start a new chat and ask it to rebuild the board.",
    "Could you ask the other chat for its PR link?",
    "**Next**\n- Open the PR\n\nPlease tell the HB chat to rerun the check.",
    "6. Things I must do\n1. Paste the new project instructions into Project settings.",
    # size words do not hide a real handoff
    "Start a new thread for the 6 mm hole fix.",
    "Please tell the fuse box thread the hole is now 11 mm deep.",
    "Paste the M6 thread depth into the ST185 chat.",
    "- Pass the drilled hole sizes to the other thread.",
    "Paste this into the thread for the fuse box.",
])
def test_relay_asks_are_found(tmp_path, text):
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="r4"), tmp_path)


def test_relay_hold_stops_after_two(tmp_path):
    msg = pre("mcp__hearthbot__post_message", {"text": RELAY}, tmp_path, session="r5")
    assert "direct handoffs" in reason(run("pre", msg, tmp_path))
    assert run("pre", msg, tmp_path) and run("pre", msg, tmp_path)
    assert run("pre", msg, tmp_path) is None


def test_stop_asks_for_the_handoff_once(tmp_path):
    payload = {"session_id": "r6", "cwd": str(tmp_path), "last_assistant_message": RELAY}
    out = run("stop", payload, tmp_path)
    assert out["decision"] == "block" and "already reached the owner" in out["reason"]
    assert run("stop", payload, tmp_path) is None


def test_handoff_rule_ships_in_plain_reporting():
    text = (ROOT / "skills" / "concise" / "references" / "plain-reporting.md").read_text(encoding="utf-8")
    assert "D-2026-12-22-copy-ready-handoffs" in text and "code block" in text


# ---------- reply shape: merge list, end-of-turn sections, one card at a time (D-2026-12-22-reply-shape-checks) ----------

def test_merge_wait_without_the_section_is_held(tmp_path):
    text = "The fix is ready. [app #12](https://github.com/o/app/pull/12) is waiting for your merge."
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="g1")
    out = reason(run("pre", msg, tmp_path))
    assert "Merge now" in out and "merge order" in out
    assert run("pre", msg, tmp_path) and run("pre", msg, tmp_path) is None  # two holds in a row, then through


def test_merge_wait_with_the_section_passes(tmp_path):
    text = ("**Done**\n- Fix is ready\n\n🔀 **Waiting for your merge**\n"
            "- **Merge 1:** [app #12](https://github.com/o/app/pull/12) fixes export · live: open, checks passed")
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="g2"), tmp_path) is None


@pytest.mark.parametrize("text", [
    "**Next**\n- Merge PR 234 when its checks pass",
    "PR 12 merged; nothing waits on you.",
    "I will merge [app #12](https://github.com/o/app/pull/12) once the Windows run passes.",
    "The rule says a PR that waits for the owner's merge goes in a list.",
    "```\nPR 12 is waiting for your merge\n```\nThat is the line the check looks for.",
])
def test_own_merges_are_not_merge_waits(tmp_path, text):
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="g3"), tmp_path) is None


LONG = ("The export button now saves the file on every browser we support, the empty state shows a hint instead of a "
        "blank page, and the settings screen remembers the last folder. I also checked the three older reports the "
        "team sent and each of them opens. The slow start people saw on Monday came from a large picture on the "
        "first screen, which is now loaded after the page appears, so the start is quick again.")


def test_long_reply_without_sections_is_held_once(repo, tmp_path):
    _profiled(repo)
    msg = pre("mcp__hearthbot__post_message", {"text": LONG + "\n\nMode: short-lived"}, repo, session="g4")
    out = reason(run("pre", msg, tmp_path))
    assert "end-of-turn sections" in out and "Open questions: none" in out
    assert run("pre", msg, tmp_path) is None


def test_sections_or_a_short_answer_pass(repo, tmp_path):
    _profiled(repo)
    sectioned = "**Done**\n- " + LONG + "\n\nOpen questions: none\n\nMode: short-lived"
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": sectioned}, repo, session="g5"), tmp_path) is None
    short = "Yes, the export works in Safari now.\n\nMode: short-lived"
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": short}, repo, session="g6"), tmp_path) is None


def test_long_reply_outside_a_set_up_repo_is_not_checked(tmp_path):
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": LONG}, tmp_path, session="g7"), tmp_path) is None


def _card(qid, session, tpath, cwd):
    data = {"question": f"{qid}: Which folder holds the parts? Or type your own answer in the chat.",
            "options": [{"label": "a) ⭐ the models folder", "consequence": "x"},
                        {"label": "b) the parts folder", "consequence": "y"}], "recommended": 0}
    return pre("mcp__hearthbot__request_decision", data, cwd, session=session, tpath=tpath)


def _card_use(qid):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "mcp__hearthbot__request_decision",
         "input": {"question": f"{qid}: Which printer runs the job tonight?"}}]}}


def test_many_cards_may_be_open_at_once(tmp_path):
    tpath = transcript(tmp_path, [owner("go"), _card_use("K1")])
    assert run("pre", _card("K2", "c1", tpath, tmp_path), tmp_path) is None
    for n in range(1, 10):  # a project session, no transcript (D-2027-01-01-every-question-on-a-card)
        _post_card(f"K{n}", "c1b", tmp_path, f"cmsg_card{n}")


def test_each_card_is_cleared_by_its_own_answer(tmp_path):
    shared = {"WORKSTATION_SHARED_FILES": str(_shared(tmp_path))}
    for n in (1, 2, 3):
        assert run("pre", _card(f"K{n}", "c2", "", tmp_path), tmp_path, **shared) is None
        done = dict(_card(f"K{n}", "c2", "", tmp_path), hook_event_name="PostToolUse", tool_response={"message_id": f"cmsg_c{n}"})
        assert run("post", done, tmp_path, **shared) is None
    noted = lambda: [c["id"] for c in json.loads((tmp_path / "shared" / "status-board" / "ws-open-cards.json")  # noqa: E731
                                                 .read_text(encoding="utf-8"))["cards"]]
    assert noted() == ["K1", "K2", "K3"]
    close = pre("mcp__hearthbot__close_decision", {"message_id": "cmsg_c2", "chose": 0}, tmp_path, session="c2")
    assert run("pre", close, tmp_path, **shared) is None
    assert noted() == ["K1", "K3"]
    tap = {"hook_event_name": "UserPromptSubmit", "session_id": "c2", "cwd": str(tmp_path), "prompt": TAP % ("K1", "cmsg_c1")}
    assert run("prompt", tap, tmp_path, **shared) is None
    assert noted() == ["K3"]
    assert "K3" in reason(run("pre", _card("K3", "c2", "", tmp_path), tmp_path, **shared))  # still open
    assert run("pre", _card("K1", "c2", "", tmp_path), tmp_path, **shared) is None


def test_several_questions_in_one_card_call_pass(tmp_path):
    q = {"options": [{"label": "a) ⭐ yes"}, {"label": "b) no"}]}
    data = {"questions": [dict(q, question="K1: Ship the red one?", header="K1 color"),
                          dict(q, question="K2: Ship it today?", header="K2 date")]}
    assert run("pre", pre("AskUserQuestion", data, tmp_path, session="c5"), tmp_path) is None


def test_reply_shape_rule_ships_in_plain_reporting():
    text = (ROOT / "skills" / "concise" / "references" / "plain-reporting.md").read_text(encoding="utf-8")
    assert "D-2026-12-22-reply-shape-checks" in text


def test_numbered_merge_heading_counts(tmp_path):
    text = ("1. ✅ Done\n- Fix is ready\n\n5. 🔀 PRs waiting for your merge\n"
            "- [app #12](https://github.com/o/app/pull/12) needs your merge · live: open, checks passed")
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="g8"), tmp_path) is None


def test_finished_reply_without_the_merge_section_is_flagged_once(tmp_path):
    text = "The fix is ready. [app #12](https://github.com/o/app/pull/12) is waiting for your merge."
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {
        "role": "assistant", "content": [{"type": "text", "text": text}]}}])
    payload = {"hook_event_name": "Stop", "session_id": "g9", "cwd": str(tmp_path), "transcript_path": tpath}
    out = run("stop", payload, tmp_path)
    assert out and "already reached the owner" in out["reason"] and "follow-up" in out["reason"]
    assert run("stop", payload, tmp_path) is None


# ---------- claude.ai project sessions: no transcript, plain text never reaches the owner ----------

def _stop_payload(tmp_path, cwd, session, text):
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {
        "role": "assistant", "content": [{"type": "text", "text": text}]}}])
    return {"hook_event_name": "Stop", "session_id": session, "cwd": str(cwd), "transcript_path": tpath}


def test_project_session_text_is_not_checked_at_the_end_of_a_turn(repo, tmp_path):
    _profiled(repo)
    text = "The rollout is finished. [app #12](https://github.com/o/app/pull/12) is waiting for your merge."
    assert run("stop", _stop_payload(tmp_path, repo, "p1", text), tmp_path, CLAUDE_CODE_PROJECTS_SESSION="1") is None
    assert run("stop", _stop_payload(tmp_path, repo, "p2", text), tmp_path)  # any other session: flagged


def test_a_session_that_posted_through_hearthbot_is_not_checked_at_the_end_of_a_turn(repo, tmp_path):
    _profiled(repo)
    post = pre("mcp__hearthbot__post_message", {"text": "All set.\n\nMode: short-lived"}, repo, session="p3")
    assert run("pre", post, tmp_path) is None
    payload = {"hook_event_name": "Stop", "session_id": "p3", "cwd": str(repo), "transcript_path": "",
               "last_assistant_message": "The rollout is finished and the final reply is posted."}
    assert run("stop", payload, tmp_path) is None


def test_the_open_card_is_not_posted_again(tmp_path):
    _post_card("K1", "p4b", tmp_path, "cmsg_card1")
    for _ in range(2):
        out = reason(run("pre", _card("K1", "p4b", "", tmp_path), tmp_path))
        assert "never again while it is open" in out and "K1" in out
    assert _prompt(TAP % ("K1", "cmsg_card1"), "p4b", tmp_path) is None  # answered: the ID is free again
    assert run("pre", _card("K1", "p4b", "", tmp_path), tmp_path) is None


def test_a_card_that_never_went_out_can_be_sent_again(tmp_path):
    _post_card("K1", "p4c", tmp_path, "cmsg_card1", note=False)  # let through here, then refused further on
    assert run("pre", _card("K1", "p4c", "", tmp_path), tmp_path) is None


def test_a_project_thread_sends_its_question_to_the_main_chat(tmp_path):
    env = {"CLAUDE_CODE_PROJECTS_SESSION": "1"}
    out = reason(run("pre", _card("K1", "p4d", "", tmp_path), tmp_path, **env))
    assert "message_coordinator" in out and "main chat" in out and "K1" in out
    assert run("pre", _card("K1", "p4d", "", tmp_path), tmp_path, **env) is None  # it stops all work: sent again
    main = dict(_card("K2", "p4e", "", tmp_path), tool_name="mcp__hearthbot__ask_decision")
    assert run("pre", main, tmp_path, **env) is None  # the main chat keeps the queue and posts the cards
    update = pre("mcp__hearthbot__request_decision", dict(CARD, question=UPDATE_CARDS[1]), tmp_path, session="p4f")
    assert run("pre", update, tmp_path, **env) is None


def test_close_decision_clears_the_open_card(tmp_path):
    assert run("pre", _card("K1", "p5", "", tmp_path), tmp_path) is None
    close = pre("mcp__hearthbot__close_decision", {"message_id": "cmsg_1", "chose": 0}, tmp_path, session="p5")
    assert run("pre", close, tmp_path) is None
    assert run("pre", _card("K2", "p5", "", tmp_path), tmp_path) is None


# The owner's tap on a card, in the shape a project's main chat gets it.
TAP = """<system-note>Thread state: quiet.</system-note>
<wake reason="decision-chosen" current-time="2026-12-23T20:29:50Z">
<project id="chan_1" type="project">
<message trigger="true" from="human" trust="principal" author-id="user_1" sent-at="2026-12-23T20:29:50Z">Chose \
&#34;c) Leave it alone&#34; on the decision card asking &#34;%s: Block it until we know?&#34;</message>
</project>
<system-note>decision_id=%s</system-note>
<system-note>option=C</system-note>
<system-note>option_index=2</system-note>
</wake>"""
TYPED = """<wake reason="mention" current-time="2026-12-23T20:30:00Z"><project id="chan_1" type="project">
<message trigger="true" from="human" trust="principal">%s</message></project></wake>"""


def _post_card(cid, session, tmp_path, message_id, note=True):
    assert run("pre", _card(cid, session, "", tmp_path), tmp_path) is None
    if note:
        payload = dict(_card(cid, session, "", tmp_path), hook_event_name="PostToolUse", tool_response=[
            {"type": "text", "text": json.dumps({"status": "posted", "message_id": message_id})}])
        assert run("post", payload, tmp_path) is None


def _prompt(text, session, tmp_path):
    return run("prompt", {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(tmp_path),
                          "prompt": text}, tmp_path)


@pytest.mark.parametrize("noted", [True, False])
def test_a_tapped_card_is_answered(tmp_path, noted):
    _post_card("F1", "t1", tmp_path, "cmsg_card1", noted)
    text = TYPED % "thanks" + "\n" + TAP % ("F1", "cmsg_card1")  # a typed message can share the turn
    assert _prompt(text, "t1", tmp_path) is None
    assert run("pre", _card("K2", "t1", "", tmp_path), tmp_path) is None


@pytest.mark.parametrize("text", [
    TYPED % "what about the cards?",
    TAP % ("K9", "cmsg_older"),  # another card
    TAP % ("F1", "cmsg_older"),  # an older card with the same question ID
    TYPED % (TAP % ("F1", "cmsg_card1")).replace("<", "&lt;"),
    "<coordinator-relay><relay>%s</relay></coordinator-relay>" % TAP % ("F1", "cmsg_card1"),
    TAP.replace("decision_id=%s", "note") % "F1 decision_id=cmsg_card1",
])
def test_only_the_owners_tap_on_that_card_counts(tmp_path, text):
    _post_card("F1", "t2", tmp_path, "cmsg_card1")
    assert _prompt(text, "t2", tmp_path) is None
    assert "F1" in reason(run("pre", _card("F1", "t2", "", tmp_path), tmp_path))


def test_a_tap_quoted_in_a_tool_result_does_not_count(tmp_path):
    _post_card("F1", "t3", tmp_path, "cmsg_card1")
    payload = dict(_card("F1", "t3", "", tmp_path), hook_event_name="PostToolUse",
                   tool_name="mcp__hearthbot__read_thread", tool_input={}, tool_response=TAP % ("F1", "cmsg_card1"))
    assert run("post", payload, tmp_path) is None
    assert "F1" in reason(run("pre", _card("F1", "t3", "", tmp_path), tmp_path))


def test_a_tap_takes_the_card_out_of_the_projects_open_cards(tmp_path):
    shared = tmp_path / "shared"
    (shared / "status-board").mkdir(parents=True)
    env = {"WORKSTATION_SHARED_FILES": str(shared)}
    assert run("pre", _card("F1", "t4", "", tmp_path), tmp_path, **env) is None
    cards = shared / "status-board" / "ws-open-cards.json"
    assert [c["id"] for c in json.loads(cards.read_text(encoding="utf-8"))["cards"]] == ["F1"]
    run("prompt", {"session_id": "t4", "prompt": TAP % ("F1", "cmsg_card1")}, tmp_path, **env)
    assert json.loads(cards.read_text(encoding="utf-8"))["cards"] == []



# ---------- text-only questions in full, cards once, context, owner-only replies (D-2026-12-26-cards-once-text-repeats and friends) ----------

FULL = ("❓ Open questions\n- **B1 Lobby colour:** the lobby wall is bare and the painters come on Monday. "
        "a) ⭐ blue · b) green\nChecked: DECISIONS.md - no answer")


@pytest.mark.parametrize("text, why", [
    ("❓ Open questions\n- **B1 Lobby colour:** on the card", "points to a card"),
    ("❓ Open questions\n- **B1 Lobby colour:** see above", "points to a card"),
    ("❓ Open questions\n- B1 [Lobby colour](#cmsg_a/cmsg_b)", "points to a card"),
    ("❓ Open questions\n- **B1 Lobby colour:** which colour goes on the bare lobby wall", "no lettered choices"),
    ("❓ Open questions\n- **B1 Colour:** a) ⭐ blue · b) green\nChecked: DECISIONS.md - no answer", "no line of context"),
])
def test_open_question_not_in_full_is_held(tmp_path, text, why):
    # a question asked as text only is listed in full in every reply (D-2026-12-26-cards-once-text-repeats)
    carded = "a)" in text  # with choices and no card it would be held for a card first: only the list shape counts
    tpath = transcript(tmp_path, [owner("go"), _card_use("B1")]) if carded else None
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="q1", tpath=tpath)
    out = reason(run("pre", msg, tmp_path))
    assert "in full" in out and "B1" in out and why in out


@pytest.mark.parametrize("text", ["❓ Open questions\n- **B1 Lobby colour:** on the card", "Still open: B1 lobby colour",
                                  "✅ Done\n- The primer is on.\n\nOpen questions: none"])
def test_a_question_on_its_card_may_be_left_out_or_named_shortly(tmp_path, text):
    tpath = transcript(tmp_path, [owner("go"), _card_use("B1")])
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="q1b", tpath=tpath)
    assert run("pre", msg, tmp_path) is None


def test_full_question_passes_and_holds_stop_after_two(tmp_path):
    tpath = transcript(tmp_path, [owner("go"), _card_use("B1")])
    msg = pre("mcp__hearthbot__post_message", {"text": FULL}, tmp_path, session="q2", tpath=tpath)
    assert run("pre", msg, tmp_path) is None
    bad = "❓ Open questions\n- **B1 Lobby colour:** on the card"
    msg = pre("mcp__hearthbot__post_message", {"text": bad}, tmp_path, session="q3")
    assert run("pre", msg, tmp_path) and run("pre", msg, tmp_path) and run("pre", msg, tmp_path) is None


@pytest.mark.parametrize("text", [
    "✅ Done\n- U1 answered (a): one page\n\nOpen questions: none",
    "❓ Open questions\n- **B1 Lobby colour:** the lobby wall is bare and the painters come on Monday.\n"
    "  a) ⭐ blue · b) green\n\n📋 For you\n- U2 is closed",
    "Open questions: none",
])
def test_mentions_and_multiline_questions_pass(tmp_path, text):
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="q4"), tmp_path) is None


def test_finished_reply_with_a_card_pointer_is_flagged_once(tmp_path):
    payload = {"session_id": "q5", "cwd": str(tmp_path),
               "last_assistant_message": "❓ Open questions\n- **B1 Lobby colour:** on the card"}
    out = run("stop", payload, tmp_path)
    assert out["decision"] == "block" and "already reached the owner" in out["reason"]
    assert run("stop", payload, tmp_path) is None


def test_relisted_question_needs_no_new_checked_line(repo, tmp_path):
    data = {"text": FULL}
    assert reason(run("pre", pre("mcp__hearthbot__post_message", data, repo, session="q6"), tmp_path))  # card ask
    assert run("pre", pre("mcp__hearthbot__post_message", data, repo, session="q6"), tmp_path) is None
    again = {"text": FULL.replace("\nChecked: DECISIONS.md - no answer", "")}
    assert run("pre", pre("mcp__hearthbot__post_message", again, repo, session="q6"), tmp_path) is None


def test_a_new_question_beside_an_open_card_is_asked_for_its_own_card(repo, tmp_path):
    assert run("pre", _card("K1", "q7", "", repo), tmp_path) is None
    both = FULL.replace("\nChecked", "\n- **B2 Door colour:** the door is bare too and gets painted the same day. "
                        "a) ⭐ white · b) grey\nChecked")
    msg = pre("mcp__hearthbot__post_message", {"text": both}, repo, session="q7")
    out = reason(run("pre", msg, tmp_path))
    assert "B1, B2" in out and "many may be open at once" in out
    assert run("pre", msg, tmp_path) is None


def test_text_only_questions_are_listed_again_in_every_reply(repo, tmp_path):
    # no card tool on this surface: the list of open questions repeats until answered, as before
    payload = {"session_id": "q7c", "cwd": str(repo), "last_assistant_message": FULL}
    assert run("stop", payload, tmp_path)["decision"] == "block"  # the card ask, once
    assert run("stop", payload, tmp_path) is None
    assert run("stop", payload, tmp_path) is None


BACKLOG = """# BACKLOG
- [BKLG] later work

## Open questions
- **B1 Lobby colour** (not asked yet; the slot case is answered: 2X): the lobby wall is bare. a) ⭐ blue · b) green. Checked: x.md - no answer
- **U12 Door colour:** the door is bare too and gets painted the same day.
  a) ⭐ white · b) grey
- **B3 Floor:** tile or wood for the floor. a) ⭐ tile · b) wood. Answered 2026-12-30: a
- **M6 screws:** a note, no choices
Checked for every line above: DECISIONS.md - no answer.

## For the owner
- C1 a to-do a) not a question
"""
B1 = "- **B1 Lobby colour:** the lobby wall is bare. a) ⭐ blue · b) green."
U12 = "- **U12 Door colour:** the door is bare too and gets painted the same day. a) ⭐ white · b) grey"
SHORT = "The primer is on.\n\nMode: short-lived"


def _sent(text, cwd, tmp_path, session="n1", **env):
    """The text that reaches the owner: as sent, or as the hook changed it."""
    data = {"text": text, "update_type": "result"}
    out = run("pre", pre("mcp__hearthbot__post_message", data, cwd, session=session), tmp_path, **env)
    if not out:
        return text
    got = out["hookSpecificOutput"]
    assert got["permissionDecision"] == "allow", got
    assert got["updatedInput"]["update_type"] == "result"  # the rest of the call is kept
    return got["updatedInput"]["text"]


def _asks(repo):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(BACKLOG, encoding="utf-8")
    return repo


def test_missing_questions_are_added_to_the_reply(repo, tmp_path):
    # D-2027-01-01-no-card-means-listed: every reply, short ones too, with nothing held
    _asks(repo)
    want = f"The primer is on.\n\n❓ **Open questions**\n{B1}\n{U12}\n\nMode: short-lived"
    for _ in range(3):
        assert _sent(SHORT, repo, tmp_path) == want
    assert "card" in reason(run("pre", _post(repo, "n2", want), tmp_path))  # typed by the agent: asked once to use cards
    assert _sent(want, repo, tmp_path, session="n2") == want  # all there: nothing to add


@pytest.mark.parametrize("text, want", [
    ("✅ Done\n- x\n\nOpen questions: none\n\nMode: short-lived",
     "✅ Done\n- x\n\n❓ **Open questions**\n{q}\n\nMode: short-lived"),
    ("✅ Done\n- x\n\n📋 For you\n- y\n\nMode: short-lived",
     "✅ Done\n- x\n\n❓ **Open questions**\n{q}\n\n📋 For you\n- y\n\nMode: short-lived"),
    ("❓ Open questions\n- **B1 Lobby colour:** on the card\n\n📋 For you\n- y\n\nMode: short-lived",
     "❓ Open questions\n{q}\n\n📋 For you\n- y\n\nMode: short-lived"),
    ("x\n\nStill open: B1 lobby colour\n\nMode: short-lived", "x\n\n❓ **Open questions**\n{q}\n\nMode: short-lived"),
    ("```\nOpen questions: none\n```\n\nMode: short-lived",
     "```\nOpen questions: none\n```\n\n❓ **Open questions**\n{q}\n\nMode: short-lived"),
])
def test_where_the_list_goes(repo, tmp_path, text, want):
    assert _sent(text, _asks(repo), tmp_path) == want.replace("{q}", f"{B1}\n{U12}")


def test_a_question_on_a_card_is_not_added(repo, tmp_path):
    shared = {"WORKSTATION_SHARED_FILES": str(_shared(tmp_path))}
    _asks(repo)
    card = dict(CARD, question="U12: Which colour for the bare door? Or type your own answer in the chat.")
    assert run("pre", pre("mcp__hearthbot__request_decision", card, repo, session="n3"), tmp_path, **shared) is None
    for session in ("n3", "another-chat"):
        sent = _sent(SHORT, repo, tmp_path, session=session, **shared)
        assert B1 in sent and "U12" not in sent
    close = pre("mcp__hearthbot__close_decision", {"message_id": "cmsg_1"}, repo, session="n3")
    assert run("pre", close, tmp_path, **shared) is None  # withdrawn, no choice: open again, with no card
    assert U12 in _sent(SHORT, repo, tmp_path, session="n3", **shared)


@pytest.mark.parametrize("how", ["tap", "close", "words", "reply", "file"])
def test_an_answered_question_leaves_the_list(repo, tmp_path, how):
    shared = {"WORKSTATION_SHARED_FILES": str(_shared(tmp_path))}
    _asks(repo)
    assert U12 in _sent(SHORT, repo, tmp_path, **shared)
    say = lambda text: run("prompt", {"hook_event_name": "UserPromptSubmit", "session_id": "n1", "cwd": str(repo), "prompt": text}, tmp_path, **shared)  # noqa: E731,E501
    if how in ("tap", "close"):
        card = pre("mcp__hearthbot__request_decision", dict(CARD, question="U12: Which colour for the bare door? Or type your own answer in the chat."), repo, session="n1")
        assert run("pre", card, tmp_path, **shared) is None
        run("post", dict(card, hook_event_name="PostToolUse", tool_response={"message_id": "cmsg_d"}), tmp_path, **shared)
    if how == "tap":
        say(TAP % ("U12", "cmsg_d"))
    elif how == "close":
        run("pre", pre("mcp__hearthbot__close_decision", {"message_id": "cmsg_d", "chose": 0}, repo, session="n1"), tmp_path, **shared)
    elif how == "words":
        say(TYPED % "what about U12 and B1?")  # a question back is no answer
        assert U12 in _sent(SHORT, repo, tmp_path, **shared)
        say(TYPED % "U12 b please")
    elif how == "reply":
        assert U12 in _sent("U12 is not answered yet.\n\nMode: short-lived", repo, tmp_path, **shared)
        assert "Door" not in _sent("U12 answered: b, grey.\n\nMode: short-lived", repo, tmp_path, **shared)
    else:
        (repo / "BACKLOG.md").write_text(BACKLOG.replace("- **U12", "- U12 b (2027-01-01): **was"), encoding="utf-8")
    sent = _sent(SHORT, repo, tmp_path, session="any-chat", **shared)
    assert B1 in sent and "U12" not in sent


def test_a_question_asked_as_text_stays_listed_with_no_repo(tmp_path):
    full = f"❓ **Open questions**\n{U12}"
    run("pre", pre("mcp__hearthbot__post_message", {"text": full}, tmp_path, session="n5"), tmp_path)  # the card ask, once
    assert _sent(full, tmp_path, tmp_path, session="n5") == full
    assert _sent("The primer is on.", tmp_path, tmp_path, session="n5") == f"The primer is on.\n\n{full}"


def _origin_clone(tmp_path, first):
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "repo-profile.json").write_text('{"version": 1, "branch_mode": "short-lived"}', encoding="utf-8")
    (origin / "BACKLOG.md").write_text(first, encoding="utf-8")
    _git(origin, "add", "-A")
    _git(origin, *IDENT, "commit", "-qm", "start")
    subprocess.run(["git", "clone", "-q", "-b", "main", str(origin), str(clone)], check=True, capture_output=True)
    return origin, clone


IDENT = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null")


def test_trunk_and_branch_changes_count(tmp_path):
    head = "# BACKLOG\n\n## Open questions\n"
    b4 = "- **B4 Lamp:** a lamp by the door or none at all. a) ⭐ lamp · b) none"
    b5 = "- **B5 Rug:** a rug on the floor or a bare one. a) ⭐ rug · b) bare"
    origin, clone = _origin_clone(tmp_path, head + B1 + "\n" + U12 + "\n")
    (origin / "BACKLOG.md").write_text(head + B1 + "\n" + b4 + "\n", encoding="utf-8")  # U12 answered, B4 new
    _git(origin, *IDENT, "commit", "-qam", "answer")
    _git(clone, "fetch", "-q")
    (clone / "BACKLOG.md").write_text(head + U12 + "\n" + b5 + "\n", encoding="utf-8")  # B1 answered, B5 new here
    sent = _sent(SHORT, clone, tmp_path)
    assert b4 in sent and b5 in sent and "B1" not in sent and "U12" not in sent


def test_a_main_chat_with_no_clone_has_the_list(tmp_path):
    shared = {"WORKSTATION_SHARED_FILES": str(_shared(tmp_path)), "CLAUDE_CODE_PROJECTS_SESSION": "1"}
    home = tmp_path / "home"
    for name, line in (("one", B1), ("two", U12)):
        (home / name / ".git").mkdir(parents=True)
        (home / name / "repo-profile.json").write_text('{"branch_mode": "short-lived"}', encoding="utf-8")
        (home / name / "BACKLOG.md").write_text("## Open questions\n" + line + "\n", encoding="utf-8")
    sent = _sent(SHORT, home / "one", tmp_path, session="thread", **shared)  # every clone of the project counts
    assert B1 in sent and U12 in sent
    empty = tmp_path / "empty"
    empty.mkdir()
    sent = _sent("The primer is on.", empty, tmp_path, session="main", **shared)
    assert B1 in sent and U12 in sent
    # the kept copy is old: the repo's file is read on GitHub, and a question gone from it is off the list
    kept = tmp_path / "shared" / "status-board" / "ws-open-questions.json"
    store = json.loads(kept.read_text(encoding="utf-8"))
    row = dict(next(r for r in store["repos"].values() if "B1" in r["open"]), at=1)
    store["repos"] = {"o/one": row}
    kept.write_text(json.dumps(store), encoding="utf-8")
    fake = tmp_path / "gh_contents.py"
    fake.write_text("import base64, json, sys\nassert sys.argv[-1] == 'repos/o/one/contents/BACKLOG.md'\nprint(json.dumps({'content':"
                    f" base64.b64encode({('## Open questions' + chr(10) + U12)!r}.encode()).decode()}}))", encoding="utf-8")
    sent = _sent("The primer is on.", empty, tmp_path, session="main", WORKSTATION_PR_GUARD_GH=str(fake), **shared)
    assert U12 in sent and "B1" not in sent


def test_plain_text_replies_get_the_list(repo, tmp_path):
    _asks(repo)
    ask = {"hook_event_name": "UserPromptSubmit", "session_id": "n6", "cwd": str(repo), "prompt": "is the primer on?"}
    told = run("prompt", ask, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert B1 in told and U12 in told
    assert run("prompt", ask, tmp_path, CLAUDE_CODE_PROJECTS_SESSION="1") is None  # there the hook adds them itself
    stop = {"session_id": "n6", "cwd": str(repo), "last_assistant_message": SHORT}
    out = run("stop", stop, tmp_path)
    assert out["decision"] == "block" and B1 in out["reason"] and U12 in out["reason"]
    assert run("stop", stop, tmp_path) is None
    full = SHORT.replace("Mode", f"❓ Open questions\n{B1}\n{U12}\nChecked: AGENTS.md - no answer\n\nMode")
    run("stop", dict(stop, last_assistant_message=full), tmp_path)  # the card ask, once
    assert run("stop", dict(stop, last_assistant_message=full), tmp_path) is None


@pytest.mark.parametrize("checked, held", [
    ("Checked: the docs - no answer", True),
    ("Checked: DECISIONS.md, STATE - no answer", False),
])
def test_checked_line_must_name_what_was_read(repo, tmp_path, checked, held):
    text = FULL.replace("Checked: DECISIONS.md - no answer", checked)
    session = "q8" + str(held)
    run("pre", pre("mcp__hearthbot__reply", {"text": text}, repo, session=session), tmp_path)  # card ask, once
    out = run("pre", pre("mcp__hearthbot__reply", {"text": text}, repo, session=session), tmp_path)
    assert (out is not None) == held
    if held:
        assert "naming the files" in reason(out)


def test_access_question_needs_code_and_app_named(repo, tmp_path):
    q = ("❓ Open questions\n- **B2 Invoice page:** the new clerk role was added last week; who can see the invoices "
         "page? a) ⭐ managers only · b) every clerk\n")
    weak = q + "Checked: DECISIONS.md - no answer"
    run("pre", pre("mcp__hearthbot__reply", {"text": weak}, repo, session="q9"), tmp_path)  # card ask, once
    out = reason(run("pre", pre("mcp__hearthbot__reply", {"text": weak}, repo, session="q9"), tmp_path))
    assert "code" in out and "screens" in out
    strong = q + "Checked: src/auth/roles.ts and the invoices page in the app - no answer"
    assert run("pre", pre("mcp__hearthbot__reply", {"text": strong}, repo, session="q9"), tmp_path) is None


@pytest.mark.parametrize("heading", ["**Next**", "➡️ Next", "## Still working", "Waiting on checks", "**In progress:**"])
def test_still_working_section_is_held_once(repo, tmp_path, heading):
    _profiled(repo)
    text = f"**Done**\n- The fix is in\n\n{heading}\n- thread A\n\nOpen questions: none\n\nMode: short-lived"
    msg = pre("mcp__hearthbot__post_message", {"text": text}, repo, session="w1" + heading)
    out = reason(run("pre", msg, tmp_path))
    assert "still running or waiting" in out
    assert run("pre", msg, tmp_path) is None


@pytest.mark.parametrize("line", ["- Next step: watch it", "Next, I fixed the button.", "⏳ Waiting on you",
                                  "🔀 Waiting for your merge"])
def test_owner_items_and_sentences_are_not_wait_sections(repo, tmp_path, line):
    _profiled(repo)
    text = f"**Done**\n- The fix is in\n{line}\n\nOpen questions: none\n\nMode: short-lived"
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": text}, repo, session="w2"), tmp_path) is None


def test_merge_now_heading_counts_and_unready_pr_is_held(tmp_path):
    ready = ("**Done**\n- Fix is ready\n\n🔀 **Merge now**\n- [app #12](https://github.com/o/app/pull/12) fixes "
             "the failing export\n")
    assert run("pre", pre("mcp__hearthbot__post_message", {"text": ready}, tmp_path, session="m9"), tmp_path) is None
    for bad in ("- [app #13](https://github.com/o/app/pull/13) adds search · live: open, checks running",
                "- [app #14](https://github.com/o/app/pull/14) adds search · has conflicts",
                "- [app #15](https://github.com/o/app/pull/15) adds search (draft)"):
        text = ready + bad
        out = reason(run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="m" + bad[8:10]),
                         tmp_path))
        assert "not ready" in out and "never linked" in out


def test_card_needs_its_question_in_the_backlog_once(repo, tmp_path):
    _profiled(repo)
    out = reason(run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="b1"), tmp_path))
    assert "BACKLOG.md" in out and "## Open questions" in out and "B1" in out
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="b1"), tmp_path) is None
    (repo / "BACKLOG.md").write_text("# Backlog\n\n## Open questions\n- **B1 Lobby colour:** ...\n", encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="b2"), tmp_path) is None


UPDATE_CARDS = ["V3: The Workstation setup on this PC is out of date. Update it now? No answer in 10 minutes = Yes, it installs.",
                "V3: The Workstation setup on DansPC is out of date. Update it now?"]
REPO_UPDATE_CARDS = ["V3: The workstation files in this repo are out of date. Update them now?",
                     "V3: This repo's copy of the drawing template is out of date. Update it now?"]


@pytest.mark.parametrize("question", REPO_UPDATE_CARDS)
def test_a_card_about_updating_a_repos_files_is_held_every_time(repo, tmp_path, question):
    """D-2026-12-27-repo-files-update-themselves: those files are updated without asking."""
    card = {"question": question, "recommended": 0, "options": [{"label": "a) ⭐ Yes"}, {"label": "b) No"}]}
    for _ in range(2):
        out = reason(run("pre", pre("mcp__hearthbot__request_decision", card, repo, session="ru"), tmp_path))
        assert "without asking" in out and "as it is" in out
    asked = {"questions": [{"question": question, "header": "V3", "options": card["options"]}]}
    assert "without asking" in reason(run("pre", pre("AskUserQuestion", asked, repo, session="rv"), tmp_path))


@pytest.mark.parametrize("question", UPDATE_CARDS)
def test_update_question_card_goes_out_the_first_time(repo, tmp_path, question):
    _profiled(repo)
    (repo / "DECISIONS.md").write_text("## D-2026-12-24-x: update question\n- PC setup behind: one session asks \"The "
                                       "Workstation setup on this PC is out of date. Update it now?\" on a card.\n", encoding="utf-8")
    card = {"question": question, "recommended": 0,
            "options": [{"label": "a) ⭐ Yes", "consequence": "I update it for you, with the same parts as last time."},
                        {"label": "b) No", "consequence": "I ask again only when the next version is out."}]}
    sid = "u%d" % UPDATE_CARDS.index(question)
    assert run("pre", pre("mcp__hearthbot__request_decision", card, repo, session=sid), tmp_path) is None
    other = dict(card, question="V4: Which update route for the setup on this PC, now that it is out of date? Or type your own answer in the chat.")
    assert run("pre", pre("mcp__hearthbot__request_decision", other, repo, session=sid + "x"), tmp_path) is not None


def test_backlog_check_finds_clones_one_level_down(repo, tmp_path):
    _profiled(repo)  # tmp_path/proj is a set-up clone; the session starts in tmp_path (a project session)
    out = reason(run("pre", pre("mcp__hearthbot__request_decision", CARD, tmp_path, session="b3"), tmp_path))
    assert "proj: BACKLOG.md" in out


def test_backlog_check_skips_folders_with_no_set_up_repo(repo, tmp_path):
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="b4"), tmp_path) is None


# D-2026-12-23-open-questions-file: a repo may name its own open-questions file
ROLE_ROW = ("# Agent guide\n\n| Role | Location | Read when |\n|---|---|---|\n| Backlog | `BACKLOG.md` | next task |\n"
            "| Open questions for Dan | `docs/NEEDS-DAN.md` (the only home for open questions) | before asking |\n")


def _needs_dan(repo, text="# Needs Dan\n"):
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "NEEDS-DAN.md").write_text(text, encoding="utf-8")


def test_card_passes_when_its_id_is_in_the_file_the_role_table_names(repo, tmp_path):
    _profiled(repo)
    (repo / "AGENTS.md").write_text(ROLE_ROW, encoding="utf-8")
    _needs_dan(repo, "# Needs Dan\n\n- **B1 Lobby colour:** which paint? a) ⭐ blue · b) green\n")
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q1"), tmp_path) is None


def test_unrecorded_card_is_held_naming_the_repos_own_file(repo, tmp_path):
    _profiled(repo)
    (repo / "AGENTS.md").write_text(ROLE_ROW, encoding="utf-8")
    _needs_dan(repo)
    out = reason(run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q2"), tmp_path))
    assert "docs/NEEDS-DAN.md" in out and "AGENTS.md role table" in out and "B1" in out
    assert "under `## Open questions`" not in out


def test_profile_key_names_the_file_and_wins_over_the_role_table(repo, tmp_path):
    (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "branch_mode": "short-lived",
                                                        "open_questions": "docs/QUESTIONS.md"}), encoding="utf-8")
    (repo / "AGENTS.md").write_text(ROLE_ROW, encoding="utf-8")
    _needs_dan(repo, "# Needs Dan\n\n- **B1 Lobby colour:** ...\n")
    (repo / "docs" / "QUESTIONS.md").write_text("# Questions\n", encoding="utf-8")
    out = reason(run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q3"), tmp_path))
    assert "docs/QUESTIONS.md" in out and "repo-profile.json `open_questions`" in out
    (repo / "docs" / "QUESTIONS.md").write_text("# Questions\n\n- **B1 Lobby colour:** ...\n", encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q4"), tmp_path) is None


def test_backlog_still_counts_when_the_repo_names_its_own_file(repo, tmp_path):
    _profiled(repo)
    (repo / "AGENTS.md").write_text(ROLE_ROW, encoding="utf-8")
    _needs_dan(repo)
    (repo / "BACKLOG.md").write_text("# Backlog\n\n## Open questions\n- **B1 Lobby colour:** ...\n", encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q5"), tmp_path) is None


@pytest.mark.parametrize("named", ["docs/MISSING.md", "../outside.md", ""])
def test_missing_or_outside_file_falls_back_to_the_backlog(repo, tmp_path, named):
    (tmp_path / "outside.md").write_text("- **B1 Lobby colour:** ...\n", encoding="utf-8")
    (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "branch_mode": "short-lived",
                                                        "open_questions": [named]}), encoding="utf-8")
    out = reason(run("pre", pre("mcp__hearthbot__request_decision", CARD, repo, session="q6" + str(len(named))),
                     tmp_path))
    assert "proj: BACKLOG.md" in out and "under `## Open questions`" in out


def test_rule_texts_name_the_repos_own_open_questions_file():
    texts = {p: (ROOT / p).read_text(encoding="utf-8") for p in (
        "memory/templates/rules-page.md", "skills/concise/references/question-cards.md", "hooks/README.md",
        "skills/state-init/references/role-table.md")}
    for p, t in texts.items():
        assert "open_questions" in t, p
    for p in ("skills/concise/references/rules-page.md", "skills/coordinator-kit/SKILL.md",
              "skills/concise/references/plain-reporting.md"):
        t = (ROOT / p).read_text(encoding="utf-8")
        assert "open-questions file" in t and "names its own" in t, p


def test_new_rules_ship_in_the_rule_blocks():
    tpl = ROOT / "skills" / "concise" / "references"
    cards = (tpl / "question-cards.md").read_text(encoding="utf-8")
    assert ":** on the card`, with no choices" not in cards
    assert "A card goes out once" in cards and "main chat posts the cards" in cards and "one open card" not in cards
    page = (ROOT / "memory" / "templates" / "rules-page.md").read_text(encoding="utf-8")
    assert "every open one in full, every reply" not in page and "posted once" in page and "any number open at once" in page and "No card: in full in every reply until answered" in page and "D-2027-01-01-no-card-means-listed" in cards
    merges = ROOT / "skills" / "pr-closeout" / "references" / "pr-merges.md"
    assert "D-2026-12-23-merge-now-list" in merges.read_text(encoding="utf-8")
    assert "D-2026-12-23-owner-action-replies" in (tpl / "plain-reporting.md").read_text(encoding="utf-8")
    assert "context" in (tpl / "questions.md").read_text(encoding="utf-8")
    shared = (ROOT / "skills" / "state-closeout" / "references" / "memory-store.md").read_text(encoding="utf-8")
    assert "D-2026-12-23-agent-cleanup" in shared
    assert "D-2026-12-23-repo-not-artifacts" in (tpl / "plain-reporting.md").read_text(encoding="utf-8")


# ---------- a listed open question is not an answer (D-2026-12-24-open-question-not-an-answer) ----------

PAINT = {"question": "V1: Which paint colour goes on the bare lobby wall, blue or green? Or type your own answer in the chat.", "recommended": 0,
         "options": [{"label": "a) ⭐ Blue paint", "consequence": "The lobby wall is painted blue."},
                     {"label": "b) Green paint", "consequence": "The lobby wall is painted green."}]}
PAINT_ASK = {"questions": [{"question": PAINT["question"], "header": "V1 Paint",
                            "options": [{"label": "a) ⭐ Blue paint"}, {"label": "b) Green paint"}]}]}
ENTRY = ("- **V1 Lobby paint:** the lobby wall is bare; which paint colour goes on it, blue or green?\n"
         "  a) ⭐ blue paint · b) green paint. Blocks the lobby wall until answered. (2026-12-24)\n")
WRITTEN = "❓ Open questions\n" + ENTRY + "Checked: STATE.md - no answer"
CARD_CALLS = [("mcp__hearthbot__request_decision", PAINT), ("mcp__hearthbot__ask_decision", PAINT),
              ("AskUserQuestion", PAINT_ASK)]
HOMES = {  # where the repo keeps its open questions: file, repo-profile.json key, AGENTS.md, the text around the entry
    "backlog": ("BACKLOG.md", None, None, "# Backlog\n\n## Open questions\n\n%s\n## Later\n- 2026-12-01: tidy up\n"),
    "backlog-no-heading": ("BACKLOG.md", None, None, "# Backlog\n\n- 2026-12-01: tidy up\n%s"),
    "role-table": ("docs/NEEDS-DAN.md", None, "ROLE", "# Needs Dan\n\n%s"),
    "profile-key": ("docs/QUESTIONS.md", "docs/QUESTIONS.md", None, "# Questions\n\n## Waiting for Dan\n%s"),
}


def _write_home(repo, home, entry):
    name, key, agents, text = HOMES[home]
    _profiled(repo)
    if key:
        (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "branch_mode": "short-lived",
                                                            "open_questions": key}), encoding="utf-8")
    if agents:
        (repo / "AGENTS.md").write_text(ROLE_ROW, encoding="utf-8")
    (repo / name).parent.mkdir(exist_ok=True)
    (repo / name).write_text(text % entry, encoding="utf-8")
    return name


@pytest.mark.parametrize("home", HOMES)
@pytest.mark.parametrize("tool,data", CARD_CALLS, ids=[t for t, _ in CARD_CALLS])
def test_card_passes_once_it_is_written_in_the_open_questions_file(repo, tmp_path, tool, data, home):
    name = _write_home(repo, home, "")
    first = reason(run("pre", pre(tool, data, repo, session="v1"), tmp_path))
    assert "V1 is not in the repo's open-questions file" in first and name in first
    _write_home(repo, home, ENTRY)  # does what the hold says
    assert run("pre", pre(tool, data, repo, session="v1"), tmp_path) is None
    assert run("pre", pre(tool, data, repo, session="v2"), tmp_path) is None  # a new session that finds it there


@pytest.mark.parametrize("home", HOMES)
def test_written_question_is_not_held_by_its_own_open_entry(repo, tmp_path, home):
    _write_home(repo, home, ENTRY)
    out = run("pre", pre("mcp__hearthbot__post_message", {"text": WRITTEN}, repo, session="w1"), tmp_path)
    assert out is None or "may already answer it" not in reason(out)
    out = run("stop", {"session_id": "w2", "cwd": str(repo), "last_assistant_message": WRITTEN}, tmp_path)
    assert out is None or "may already answer it" not in out["reason"]


@pytest.mark.parametrize("home", HOMES)
def test_a_real_answer_still_holds_a_listed_question(repo, tmp_path, home):
    _write_home(repo, home, ENTRY)
    old = (repo / "DECISIONS.md").read_text(encoding="utf-8")
    (repo / "DECISIONS.md").write_text(old + "\n## D-3-lobby: lobby wall colour\n- The bare lobby wall gets green paint, not blue: that colour goes on in May.\n",
                                       encoding="utf-8")
    for tool, data in [*CARD_CALLS, ("mcp__hearthbot__post_message", {"text": WRITTEN})]:
        text = reason(run("pre", pre(tool, data, repo, session="r" + tool), tmp_path))
        assert "DECISIONS.md" in text and "green paint" in text and HOMES[home][0] + ":" not in text


def test_the_owners_own_message_still_holds_a_listed_question(repo, tmp_path):
    _write_home(repo, "backlog", ENTRY)
    tpath = transcript(tmp_path, [owner("The bare lobby wall gets green paint, not blue: that colour goes on in May."),
                                  owner("now add the shelf", "2026-12-18T11:00:00Z")])
    for n, (tool, data) in enumerate(CARD_CALLS):
        text = reason(run("pre", pre(tool, data, repo, session=f"o{n}", tpath=tpath), tmp_path))
        assert "this chat" in text and "green paint" in text and "BACKLOG.md:" not in text


@pytest.mark.parametrize("text", [
    "# Backlog\n\n## Open questions\n" + ENTRY.rstrip() + " **Answered 2026-12-24:** green paint.\n",
    "# Backlog\n\n## Open questions\n\n## Notes\n- 2026-12-20: the bare lobby wall gets green paint, not blue; that colour goes on in May.\n",
    "# Backlog\n\n## Answered questions\n" + ENTRY,
    "# Backlog\n\n- V1 b (2026-12-24): the bare lobby wall gets green paint, not blue; that colour goes on in May.\n"])
def test_an_answer_kept_in_the_same_file_still_holds(repo, tmp_path, text):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(text, encoding="utf-8")
    assert "BACKLOG.md:" in reason(run("pre", pre("mcp__hearthbot__request_decision", PAINT, repo), tmp_path))


def test_an_open_questions_section_in_any_doc_is_not_an_answer(repo, tmp_path):
    _write_home(repo, "backlog", ENTRY)
    (repo / "archives").mkdir()
    (repo / "archives" / "STATE-old-20261224.md").write_text("# STATE\n\n## Open questions\n" + ENTRY, encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", PAINT, repo), tmp_path) is None


def test_a_line_already_shown_does_not_hold_again_when_the_file_grows(repo, tmp_path):
    _profiled(repo)
    note = "## Notes\n- 2026-12-20: which paint colour goes on the bare lobby wall, blue or green, is up to the painter.\n"
    (repo / "BACKLOG.md").write_text("# Backlog\n\n" + note, encoding="utf-8")
    call = pre("mcp__hearthbot__request_decision", PAINT, repo, session="g1")
    assert "up to the painter" in reason(run("pre", call, tmp_path))
    (repo / "BACKLOG.md").write_text("# Backlog\n\n## Open questions\n" + ENTRY + "\n" + note, encoding="utf-8")
    assert run("pre", call, tmp_path) is None


def test_lookup_keeps_line_numbers_right_below_the_open_questions(repo):
    (repo / "BACKLOG.md").write_text("# Backlog\n\n## Open questions\n" + ENTRY + "\n## Notes\n"
                                     "- the lobby wall gets green paint\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(GUARD), "lookup", "paint colour for the lobby wall", "--repo", str(repo)],
                          capture_output=True, text=True, encoding="utf-8")
    assert "BACKLOG.md:8 " in proc.stdout and "BACKLOG.md:4" not in proc.stdout, proc.stdout


# ---------- one hold per question, and only for lines about it (D-2026-12-24-one-hold-per-question) ----------

U1 = {"question": "U1: Which depth should the PDU enclosure have, 120 mm or 160 mm? Or type your own answer in the chat.", "recommended": 0, "options": [
    {"label": "a) ⭐ 160 mm", "consequence": "Room for the relay board and the main fuse; costs 12 dollars more."},
    {"label": "b) 120 mm", "consequence": "Fits under the dash, but the wires bend tightly behind the connectors."}]}
NOISE = ("# Backlog\n\n- 2026-12-01: part prices: the relay board costs 38 dollars, the main fuse 4 dollars, the connectors 12.\n"
         "- 2026-12-02: plugin update: type the new words into the file instead of the page.\n"
         "- 2026-12-03: fuse ratings: 25 amps on the fuel pump wires, tell the owner when a fuse is under that.\n"
         "- 2026-12-04: the enclosure photos are in the shared folder.\n\n## Open questions\n"
         "- **U1 PDU enclosure:** which depth, 120 mm or 160 mm? a) ⭐ 160 mm · b) 120 mm\n")
CHECKS = ["Checked: AGENTS.md, DECISIONS.md, BACKLOG.md (part prices, only this question) - no answer",
          "Checked: DECISIONS.md, BACKLOG.md (fuse ratings are for the fuel pump) - no answer",
          "Checked: BACKLOG.md (enclosure photos, plugin update to the page) - no answer"]


def _with_check(card, line, field="question"):
    return dict(card, **{field: (str(card.get(field) or "") + "\n" + line).strip()})


@pytest.mark.parametrize("field", ["question", "context", "reason"])
def test_unrelated_lines_and_the_checked_line_never_hold_a_card(repo, tmp_path, field):
    _profiled(repo)
    for n, line in enumerate(["", *CHECKS]):
        (repo / "BACKLOG.md").write_text("# Backlog\n" + "\n" * n + NOISE, encoding="utf-8")  # a merge moves the lines
        card = _with_check(U1, line, field)
        assert run("pre", pre("mcp__hearthbot__request_decision", card, repo, session="n1"), tmp_path) is None, line


def test_other_choice_and_consequences_are_not_what_the_question_is_about(repo, tmp_path):
    _profiled(repo)
    (repo / "DECISIONS.md").write_text("# Decisions\n\n## D-9-words: answers\n- Tell the owner in your own words what you "
                                       "want instead; type the answer, reply, and give costs in dollars.\n", encoding="utf-8")
    (repo / "BACKLOG.md").write_text(NOISE, encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", U1, repo), tmp_path) is None
    text = ("- **U1 PDU enclosure:** which depth, 120 mm or 160 mm? a) ⭐ 160 mm · b) 120 mm · "
            "c) Other (type your answer in your own words)\n" + CHECKS[0])
    out = run("pre", pre("mcp__hearthbot__post_message", {"text": text}, repo, session="n2"), tmp_path)
    assert out is None or "may already answer it" not in reason(out)


def test_words_scattered_over_a_long_section_are_not_an_answer(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE, encoding="utf-8")
    filler = " ".join("lorem%s" % c * 2 for c in "abcdefghijklmnopqrstuvwxyz") + " "
    (repo / "DECISIONS.md").write_text("# Decisions\n\n- the PDU ships in May. " + filler * 2 + "\n- the enclosure is black. "
                                       + filler * 2 + "\n- a depth gauge is in the drawer. " + filler * 2 + "\n", encoding="utf-8")
    assert run("pre", pre("mcp__hearthbot__request_decision", U1, repo), tmp_path) is None


ANSWER = "\n## D-7-pdu: PDU enclosure\n- The PDU enclosure has a depth of 160 mm.\n"


def test_after_one_hold_a_checked_line_lets_the_question_through(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE + "\n## Notes\n- 2026-12-05: the PDU enclosure depth is still open.\n",
                                     encoding="utf-8")
    call = lambda card: run("pre", pre("mcp__hearthbot__request_decision", card, repo, session="h1"), tmp_path)  # noqa: E731
    assert "still open" in reason(call(U1))
    reworded = dict(U1, question="U1: How deep should the PDU box be, what depth of enclosure, 120 mm or 160 mm? Or type your own answer in the chat.")
    for line in CHECKS:
        assert call(_with_check(reworded, line)) is None, line


def test_a_new_real_answer_still_holds_once_after_that(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE + "\n## Notes\n- 2026-12-05: the PDU enclosure depth is still open.\n",
                                     encoding="utf-8")
    call = lambda card: run("pre", pre("mcp__hearthbot__request_decision", card, repo, session="h2"), tmp_path)  # noqa: E731
    assert call(U1) and call(_with_check(U1, CHECKS[0])) is None
    old = (repo / "DECISIONS.md").read_text(encoding="utf-8")
    (repo / "DECISIONS.md").write_text(old + ANSWER, encoding="utf-8")  # the answer lands with a merge
    text = reason(call(_with_check(U1, CHECKS[1])))
    assert "depth of 160 mm" in text and "BACKLOG.md:" not in text
    (repo / "DECISIONS.md").write_text("# Decisions\n\nIntro.\n" + old[len("# Decisions\n"):] + ANSWER, encoding="utf-8")
    assert call(_with_check(U1, CHECKS[2])) is None  # shown once is enough, wherever the line moved to


def test_a_second_repo_in_the_session_does_not_make_shown_lines_new(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE, encoding="utf-8")
    (repo / "DECISIONS.md").write_text("# Decisions\n" + ANSWER, encoding="utf-8")
    assert reason(run("pre", pre("mcp__hearthbot__request_decision", U1, repo, session="m1"), tmp_path))
    other = tmp_path / "other"
    (other / ".git").mkdir(parents=True)
    (other / "AGENTS.md").write_text("# Agent guide\n", encoding="utf-8")
    tpath = transcript(tmp_path, [owner("go"), {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": f"cat {other}/AGENTS.md"}}]}}])
    assert run("pre", pre("mcp__hearthbot__request_decision", U1, repo, session="m1", tpath=tpath), tmp_path) is None


def test_a_hit_in_a_very_long_line_shows_the_part_that_matched(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE, encoding="utf-8")
    (repo / "DECISIONS.md").write_text("# Decisions\n\n- " + "Something else entirely. " * 40
                                       + "The PDU enclosure has a depth of 160 mm. " + "More of that. " * 40 + "\n",
                                       encoding="utf-8")
    text = reason(run("pre", pre("mcp__hearthbot__request_decision", U1, repo), tmp_path))
    assert "The PDU enclosure has a depth of 160 mm" in text


def test_of_equal_matches_the_newest_decision_is_shown(repo, tmp_path):
    _profiled(repo)
    (repo / "BACKLOG.md").write_text(NOISE, encoding="utf-8")
    (repo / "DECISIONS.md").write_text("# Decisions\n" + "".join(
        f"\n## D-2026-12-0{n}-pdu: PDU enclosure\n- The PDU enclosure has a depth of {100 + n} mm.\n" for n in range(1, 7)),
        encoding="utf-8")
    text = reason(run("pre", pre("mcp__hearthbot__request_decision", U1, repo), tmp_path))
    assert "depth of 106 mm" in text and "depth of 101 mm" not in text


# ---------- the merge list is read live (D-2026-12-25-merge-list-read-live) ----------

def _merge_now(*numbers, head="🔀 **Merge now**"):
    return "**Done**\n- The fix is ready\n\nOpen questions: none\n\n" + head + "\n" + "\n".join(
        f"- [app #{n}](https://github.com/o/app/pull/{n}) adds search" for n in numbers)


def _send(text, tmp_path, session, **prs):
    return run("pre", pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session=session), tmp_path,
               FAKE_PRS=json.dumps({k.lstrip("n").replace("_all", "*").replace("_base", "*base"): v for k, v in prs.items()}))


def test_an_open_ready_pr_passes(tmp_path):
    assert _send(_merge_now(12), tmp_path, "l1") is None


@pytest.mark.parametrize("how,says", [
    ("merged", "already merged"), ("closed", "already closed"), ("draft", "draft"), ("conflict", "merge conflict"),
    ("failing", "a check failed: tests"), ("running", "have not finished: tests"), ("behind", "moved on"),
    ("parked", "do not merge"), ("not-started", "no check has started")])
def test_a_pr_that_is_not_for_merging_now_is_held_every_time(tmp_path, how, says):
    for _ in range(4):  # never let through by asking often enough
        out = reason(_send(_merge_now(12, 13), tmp_path, "l2", n12=how))
        assert "o/app#12" in out and says in out and "o/app#13" not in out
    assert _send(_merge_now(13), tmp_path, "l2", n12=how) is None  # the link is out: goes at once


def test_a_repo_without_checks_passes(tmp_path):
    assert _send(_merge_now(12), tmp_path, "l3", n12="no-ci", _base="no-ci") is None


@pytest.mark.parametrize("how", ["unreadable", "checks-unreadable"])
def test_a_pr_that_cannot_be_read_comes_out(tmp_path, how):
    for _ in range(3):
        out = reason(_send(_merge_now(12), tmp_path, "l4", _all=how))
        assert "No live read this turn" in out and "o/app#12" in out and "take the link out" in out
    plain = "**Done**\n- The fix is ready\n- I can't see the state of the search change from here\n\nOpen questions: none"
    assert _send(plain, tmp_path, "l4", _all=how) is None  # an outage never blocks the reply itself


def test_no_gh_and_a_hanging_github_count_as_not_read(tmp_path):
    msg = pre("mcp__hearthbot__post_message", {"text": _merge_now(12)}, tmp_path, session="l5")
    (tmp_path / "tmp").mkdir()
    start = time.monotonic()
    assert "No live read" in reason(run("pre", msg, tmp_path, FAKE_PRS=json.dumps({"*": "slow"})))
    assert time.monotonic() - start < 20


LISTED = ("Untrusted content follows.\n<out nonce=\"1\">\n    " + json.dumps({"pull_requests": [
    {"repo": "o/app", "number": 12, "title": "x {\"pull_requests\": [", "state": "open", "ci_rollup_state": "SUCCESS"},
    {"repo": "O/App", "number": 13, "title": "y", "state": "merged", "ci_rollup_state": "SUCCESS"},
    {"repo": "o/app", "number": 14, "title": "z", "state": "open", "ci_rollup_state": "PENDING"}], "truncated": False})
    + "\n</out>")


@pytest.mark.parametrize("shape", [lambda t: t, lambda t: [{"type": "text", "text": t}],
                                   lambda t: {"content": [{"type": "text", "text": t}]}])
def test_list_prs_answers_for_a_chat_that_cannot_read_github(tmp_path, shape):
    post = {"session_id": "l6", "cwd": str(tmp_path), "tool_name": "mcp__hearthbot__list_prs", "tool_input": {},
            "tool_response": shape(LISTED)}
    assert run("post", post, tmp_path) is None
    assert _send(_merge_now(12), tmp_path, "l6", _all="unreadable") is None
    out = reason(_send(_merge_now(12, 13, 14, 15), tmp_path, "l6", _all="unreadable"))
    assert "o/app#13: already merged" in out and "o/app#14: not ready, its checks are pending" in out
    assert "- o/app#15" in out and "o/app#12" not in out
    assert "o/app#12: already merged" in reason(_send(_merge_now(12), tmp_path, "l6", n12="merged"))  # GitHub wins
    assert run("prompt", {"session_id": "l6", "cwd": str(tmp_path), "prompt": "and now?"}, tmp_path) is None
    assert "No live read" in reason(_send(_merge_now(12), tmp_path, "l6", _all="unreadable"))  # a new turn: read again


THREADS = ("Untrusted content follows.\n<child-session-output nonce=\"1\">\nA {notice}.\n" + json.dumps({
    "next_cursor": None, "total": 2, "sessions": [
        {"title": "a {\"b\": 1", "state": "working", "pull_requests": [
            {"repo": "o/app", "number": 12, "url": "https://github.com/o/app/pull/12", "state": "open"},
            {"repo": "o/app", "number": 13, "url": "https://github.com/o/app/pull/13", "state": "merged"}]},
        {"title": "b", "pull_requests": [{"repo": "o/app", "number": 14, "state": "closed"}]}]}) + "\n</child-session-output>")


def test_list_threads_can_rule_a_pr_out_but_never_in(tmp_path):
    def listed(tool, text):
        run("post", {"session_id": "t1", "cwd": str(tmp_path), "tool_name": "mcp__hearthbot__" + tool, "tool_input": {},
                     "tool_response": [{"type": "text", "text": text}]}, tmp_path)
    listed("list_threads", THREADS)
    out = reason(_send(_merge_now(12, 13, 14), tmp_path, "t1", _all="unreadable"))
    assert "o/app#13: already merged" in out and "o/app#14: already closed" in out
    assert "No live read this turn:\n- o/app#12" in out  # open, but the list shows no checks
    listed("list_prs", LISTED)
    listed("list_threads", THREADS)
    assert _send(_merge_now(12), tmp_path, "t1", _all="unreadable") is None  # what list_prs said still counts


def _load_guard():
    spec = importlib.util.spec_from_file_location("ask_guard_reads", GUARD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read_pr(tmp_path, *args, **prs):
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE_GH, encoding="utf-8")
    (tmp_path / "tmp").mkdir(exist_ok=True)
    env = dict(os.environ, WORKSTATION_PR_GUARD_GH=str(fake), WORKSTATION_PR_GUARD_RETRY_SECONDS="0",
               FAKE_PRS=json.dumps({k.lstrip("n").replace("_all", "*"): v for k, v in prs.items()}),
               **{k: str(tmp_path / "tmp") for k in ("TMPDIR", "TEMP", "TMP")})
    return subprocess.run([sys.executable, str(GUARD), "read-pr", *args], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=60)


APP12 = "https://github.com/o/app/pull/12"


@pytest.mark.parametrize("by_hand", [False, True])
def test_a_live_read_passed_on_by_another_session_counts(tmp_path, by_hand):
    line = _read_pr(tmp_path, APP12).stdout.strip()
    assert line.startswith("PR-READ o/app#12 ready ")
    assert "No live read" in reason(_send(_merge_now(12), tmp_path, "r1", _all="unreadable"))  # not taken yet
    if by_hand:
        assert "counts for ten minutes" in _read_pr(tmp_path, line).stdout
    else:
        run("prompt", {"session_id": "r1", "cwd": str(tmp_path), "prompt": f"<note>\nRead it: {line}\n</note>"}, tmp_path)
    assert _send(_merge_now(12), tmp_path, "r1", _all="unreadable") is None
    assert "- o/app#13" in reason(_send(_merge_now(12, 13), tmp_path, "r1", _all="unreadable"))  # only that PR
    assert "already merged" in reason(_send(_merge_now(12), tmp_path, "r1", n12="merged"))  # GitHub itself wins


@pytest.mark.parametrize("how,says", [("merged", "already merged"), ("closed", "already closed"), ("draft", "not ready"),
                                      ("failing", "not ready"), ("running", "not ready"), ("conflict", "not ready")])
def test_a_passed_on_read_that_says_no_holds(tmp_path, how, says):
    old = _read_pr(tmp_path, APP12).stdout.strip()
    time.sleep(1.1)
    new = _read_pr(tmp_path, APP12, n12=how).stdout.splitlines()[0]
    for order in ((old, new), (new, old)):  # the newest read counts, whichever arrived last
        for line in order:
            _read_pr(tmp_path, line)
        assert says in reason(_send(_merge_now(12), tmp_path, "r2", _all="unreadable"))


def test_an_edited_typed_or_old_read_line_does_not_count(tmp_path):
    line = _read_pr(tmp_path, APP12, n12="merged").stdout.strip()
    g = _load_guard()
    old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 700))
    for bad in (line.replace(" merged ", " ready "), line.replace("#12", "#13"), "PR-READ o/app#12 ready",
                f"PR-READ o/app#12 ready {old} {g.read_stamp('o/app#12', 'ready', old)}"):
        out = _read_pr(tmp_path, bad)
        assert out.returncode == 1 and "nothing taken" in out.stderr, bad
        run("prompt", {"session_id": "r3", "cwd": str(tmp_path), "prompt": bad}, tmp_path)
        assert "No live read" in reason(_send(_merge_now(12, 13), tmp_path, "r3", _all="unreadable"))


def test_a_pr_that_cannot_be_read_gives_no_line(tmp_path):
    out = _read_pr(tmp_path, APP12, _all="unreadable")
    assert out.returncode == 1 and "PR-READ" not in out.stdout and "could not be read" in out.stderr


def test_saying_it_was_read_does_not_count(tmp_path):
    text = _merge_now(12) + " · live: open, checks passed\n\nChecked: list_prs, GitHub - open"
    assert "No live read" in reason(_send(text, tmp_path, "l7", _all="unreadable"))


@pytest.mark.parametrize("text", [
    "Done.\n\n🔀 Merge now: [app #12](https://github.com/o/app/pull/12)",
    "Done.\n\n🔀 **Merge now**\n[app #12](https://github.com/o/app/pull/12) adds search",
    "Done.\n\n🔀 **Merge now**\n1. https://github.com/o/app/pull/12/files",
    _merge_now(12, head="🔀 Waiting for your merge")])
def test_every_way_of_listing_a_link_is_read(tmp_path, text):
    assert "o/app#12: already merged" in reason(_send(text, tmp_path, "l8", n12="merged"))


def test_a_pr_named_without_a_link_cannot_be_read(tmp_path):
    out = reason(_send("Done.\n\n🔀 **Merge now**\n- app #12 adds search", tmp_path, "l9"))
    assert "No live read" in out and "app #12 adds search" in out


def test_links_that_are_not_for_merging_are_not_read(tmp_path):
    log = tmp_path / "gh.log"
    text = "**Done**\n- [app #12](https://github.com/o/app/pull/12) is merged\n\nOpen questions: none"
    msg = pre("mcp__hearthbot__post_message", {"text": text}, tmp_path, session="l10")
    assert run("pre", msg, tmp_path, FAKE_GH_LOG=str(log), FAKE_PRS='{"*": "merged"}') is None and not log.exists()


def test_stop_asks_for_the_correction_once(tmp_path):
    payload = {"session_id": "l11", "cwd": str(tmp_path), "last_assistant_message": _merge_now(12)}
    out = run("stop", payload, tmp_path, FAKE_PRS='{"12": "merged"}')
    assert out["decision"] == "block" and "already merged" in out["reason"] and "already reached the owner" in out["reason"]
    assert run("stop", payload, tmp_path, FAKE_PRS='{"12": "merged"}') is None


def test_merge_list_rule_says_what_is_checked():
    for p in ("skills/pr-closeout/references/pr-merges.md", "skills/concise/SKILL.md", "memory/templates/rules-page.md",
              "instructions/instructions-for-claude.md", "instructions/cursor-user-rules.md"):
        text = (ROOT / p).read_text(encoding="utf-8")
        assert not re.search(r"repeat(?:ed)?\b[^.\n]{0,30}\bevery reply until", text, re.I), p
    full = (ROOT / "skills/pr-closeout/references/pr-merges.md").read_text(encoding="utf-8")
    assert "D-2026-12-25-merge-list-read-live" in full and "Not checked by the hook" in full and "list_prs" in full
