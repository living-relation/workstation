"""coordinator-guard: the project's main chat loads the coordinator kit and follows its duties
(D-2026-12-22-coordinator-duties)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "hooks" / "coordinator-guard.py"
RUN_PY = ROOT / "hooks" / "run-py.sh"
sys.path.insert(0, str(ROOT / "hooks"))
import rules_fallback  # noqa: E402

GOOD_BRIEF = "Repo: workstation, Mode: short-lived. Please use question letter Z if you need one."


def run(mode, payload, tmp_path, **env):
    tmp = tmp_path / "tmp"
    tmp.mkdir(exist_ok=True)
    work = tmp_path / "work"  # the session's folder: no goal file unless a test puts one there
    work.mkdir(exist_ok=True)
    payload = dict({"cwd": str(work)}, **payload)
    full = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp),
                WORKSTATION_SHARED_FILES=str(tmp_path / "shared"), **env)
    if "WORKSTATION_COORDINATOR_GUARD" not in env:
        full.pop("WORKSTATION_COORDINATOR_GUARD", None)
    proc = subprocess.run([sys.executable, str(GUARD), mode], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", env=full, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def pre(tool, tool_input, tmp_path, session="s1", **env):
    return run("pre", {"session_id": session, "tool_name": f"mcp__hearthbot__{tool}", "tool_input": tool_input},
               tmp_path, **env)


def denied(out):
    return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"


def skill(name, tmp_path, session="s1"):
    return run("pre", {"session_id": session, "tool_name": "Skill",
                       "tool_input": {"skill": f"workstation-core:{name}"}}, tmp_path)


def load_kit(tmp_path, session="s1"):
    skill("session-start", tmp_path, session)
    return skill("coordinator-kit", tmp_path, session)


def reason(out):
    return out["hookSpecificOutput"]["permissionDecisionReason"]


def note(out):
    return out["hookSpecificOutput"].get("additionalContext", "") if out else ""


LONG_BRIEF = ("Please find out why the reply guard lets a stale footer through in long-running threads, fix the "
              "cause in the workstation repo and open a pull request for it. ")


# ---------- who is the coordinator ----------

def test_thread_post_message_is_never_checked(tmp_path):
    # a thread never calls start_thread or ask_decision, so its replies pass untouched
    assert pre("post_message", {"text": "Waiting on you for the merge.\nOpen questions\n- Z1 pick a colour"},
               tmp_path) is None
    assert pre("message_thread", {"text": "go"}, tmp_path) is None


def test_kit_is_asked_for_twice_then_never_blocks_again(tmp_path):
    out = pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path)
    assert denied(out) and "coordinator-kit" in reason(out) and "goes through" in reason(out)
    assert denied(pre("post_message", {"text": "Done."}, tmp_path))
    # the skill will not load: every later call goes through, replies to the owner included
    for _ in range(4):
        assert pre("post_message", {"text": "Done."}, tmp_path) is None
        assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None
        assert pre("ask_decision", {"question": "Z1 pick one"}, tmp_path) is None


def test_ask_decision_marks_coordinator_and_needs_kit(tmp_path):
    assert denied(pre("ask_decision", {"question": "Z1 pick one"}, tmp_path))
    # the session is now the coordinator: its replies need the kit too
    assert denied(pre("post_message", {"text": "Done."}, tmp_path))


def test_a_skill_call_counts_even_before_it_runs(tmp_path):
    # PreToolUse sees the attempt, so a skill that then errors can never leave the coordinator blocked
    pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path)
    load_kit(tmp_path)
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None
    assert pre("post_message", {"text": "Done."}, tmp_path) is None


def test_other_skills_do_not_count(tmp_path):
    run("pre", {"session_id": "s1", "tool_name": "Skill", "tool_input": {"skill": "workstation-core:concise"}},
        tmp_path)
    assert denied(pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path))


def test_compaction_asks_for_the_kit_again(tmp_path):
    load_kit(tmp_path)
    assert pre("post_message", {"text": "Done."}, tmp_path) is None
    run("compact", {"session_id": "s1", "source": "compact"}, tmp_path)
    assert denied(pre("post_message", {"text": "Done."}, tmp_path))
    load_kit(tmp_path)
    assert pre("post_message", {"text": "Done."}, tmp_path) is None


def test_restart_with_lost_marks_never_blocks_a_reply(tmp_path):
    # a restarted main chat has no mark yet: its replies pass until it starts a thread or posts a card
    load_kit(tmp_path, session="old")
    assert pre("post_message", {"text": "HB fix is waiting on you."}, tmp_path, session="new") is None
    assert denied(pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path, session="new"))
    load_kit(tmp_path, session="new")
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path, session="new") is None


def test_missing_skill_file_never_holds(tmp_path):
    copy = tmp_path / "plugin" / "hooks"
    copy.mkdir(parents=True)
    shutil.copy(GUARD, copy / GUARD.name)  # a plugin copy with no skills folder
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    payload = {"session_id": "s1", "tool_name": "mcp__hearthbot__start_thread", "tool_input": {"prompt": GOOD_BRIEF}}
    proc = subprocess.run([sys.executable, str(copy / GUARD.name), "pre"], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=30,
                          env=dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp),
                                   WORKSTATION_SHARED_FILES=str(tmp / "none")))
    assert proc.returncode == 0 and not proc.stdout.strip()


# ---------- thread briefs ----------

@pytest.mark.parametrize("brief,missing", [
    (LONG_BRIEF + "Please use question letter X.", "branch mode"),
    (LONG_BRIEF + "Repo: workstation, short-lived mode.", "question letter"),
    (LONG_BRIEF, "branch mode"),
])
def test_written_brief_without_mode_or_letter_is_held_once(tmp_path, brief, missing):
    load_kit(tmp_path)
    out = pre("start_thread", {"title": "Fix guard", "prompt": brief}, tmp_path)
    assert denied(out) and missing in reason(out)
    again = pre("start_thread", {"title": "Fix guard", "prompt": brief}, tmp_path)
    assert not denied(again) and "message_thread" in note(again)  # goes through, with a reminder


@pytest.mark.parametrize("data", [
    {"message_id": "cmsg_01Ez3yiLmfnDZaCZ6if6uvok2ZjPJKMFidsBWE8NJzkFFg", "title": "Enforce rules everywhere"},
    {"message_id": "cmsg_01", "prompt": ""},
    {"prompt": "See Dan's message."},
])
def test_thread_started_with_no_brief_is_reminded_not_held(tmp_path, data):
    load_kit(tmp_path)
    out = pre("start_thread", data, tmp_path)
    assert not denied(out) and "branch mode" in note(out) and "question letter" in note(out)


def test_mode_and_letter_may_follow_in_the_next_message(tmp_path):
    load_kit(tmp_path)
    pre("start_thread", {"message_id": "cmsg_01"}, tmp_path)
    wake = run("prompt", {"session_id": "s1", "prompt": "x"}, tmp_path)
    assert "1 thread(s) you started still lack" in wake["hookSpecificOutput"]["additionalContext"]
    assert pre("message_thread", {"thread_id": "cmsg_01", "text": GOOD_BRIEF}, tmp_path) is None
    wake = run("prompt", {"session_id": "s1", "prompt": "x"}, tmp_path)
    assert "still lack" not in wake["hookSpecificOutput"]["additionalContext"]


def test_owed_reminder_stops_after_three_wakes(tmp_path):
    load_kit(tmp_path)
    pre("start_thread", {"message_id": "cmsg_01"}, tmp_path)
    texts = [run("prompt", {"session_id": "s1", "prompt": "x"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
             for _ in range(4)]
    assert all("still lack" in t for t in texts[:3]) and "still lack" not in texts[3]


@pytest.mark.parametrize("brief", [
    GOOD_BRIEF,
    LONG_BRIEF + "Research only, no repo. Use letter Q for questions.",
    LONG_BRIEF + "Repo: sample-repo (integration). Questions: W1, W2 ...",
    LONG_BRIEF + "Mode: not set (this project's repo has no saved branch mode); letter: V",
])
def test_brief_shapes_that_pass(tmp_path, brief):
    load_kit(tmp_path)
    assert pre("start_thread", {"brief": {"text": brief}}, tmp_path) is None


# ---------- replies to the owner ----------

def coordinator(tmp_path):
    load_kit(tmp_path)
    pre("message_thread", {"text": "hello"}, tmp_path)


def test_wait_claim_without_link_is_held_once(tmp_path):
    coordinator(tmp_path)
    text = "- HB fix is waiting on you to merge it."
    out = pre("post_message", {"text": text}, tmp_path)
    assert denied(out) and "waits on the owner" in reason(out) and "send it again unchanged" in reason(out)
    assert pre("post_message", {"text": text}, tmp_path) is None  # the owner is never left with silence
    assert denied(pre("post_message", {"text": text}, tmp_path))  # a later reply is checked afresh


def test_wait_claim_with_link_passes(tmp_path):
    coordinator(tmp_path)
    text = ("- HB fix needs your merge: [HB #171](https://github.com/o/r/pull/171) · live: open, checks passed\n"
            "🔀 Waiting for your merge\n- **Merge 1:** [WS #230](https://github.com/o/r/pull/230)")
    assert pre("post_message", {"text": text}, tmp_path) is None


@pytest.mark.parametrize("line", [
    "Nothing is waiting on you.",
    "- WS #230 is not waiting on you: I merge it when checks pass.",
    "- That thread isn't blocked on you any more.",
    "- No thread needs you right now.",
    "It doesn't need your yes.",
])
def test_saying_it_does_not_wait_on_the_owner_passes(tmp_path, line):
    coordinator(tmp_path)
    assert pre("post_message", {"text": line}, tmp_path) is None


def test_open_questions_are_not_asked_for_card_links_here(tmp_path):
    """The ask-guard hook checks open questions (D-2026-12-26-cards-once-text-repeats); this
    guard no longer asks for a card link in their place."""
    coordinator(tmp_path)
    text = ("Done.\n\n❓ Open questions\n- **Z1 Logo colour:** the new sign goes up Friday and the old logo is "
            "red. a) ⭐ keep red · b) blue")
    assert pre("post_message", {"text": text}, tmp_path) is None
    assert pre("post_message", {"text": "W3 is on the card in the audit thread."}, tmp_path) is None


def test_reminder_asks_for_a_card_for_every_question(tmp_path):
    coordinator(tmp_path)
    out = run("prompt", {"session_id": "s1", "prompt": "a thread finished"}, tmp_path)
    text = out["hookSpecificOutput"]["additionalContext"]
    assert "Every open question gets its own card, many open at once" in text and "card links" not in text
    assert "questions sent to you and queued" in text and "written out in full" not in text
    assert "never a list of running or waiting threads" in text


def test_card_sent_on_the_same_message_passes(tmp_path):
    coordinator(tmp_path)
    data = {"text": "❓ Open questions\n- X4 pick: on the card", "decision_id": "cmsg_card"}
    assert pre("post_message", data, tmp_path) is None


def test_plain_reply_passes(tmp_path):
    coordinator(tmp_path)
    text = ("- ✅ WS #230 merged (close-out done)\n- B1 a was picked earlier\n- Version 1.2 is out\n"
            "Open questions: none\n✅ Done")
    assert pre("post_message", {"text": text}, tmp_path) is None


# ---------- wake reminder ----------

def test_prompt_reminder_only_for_the_coordinator(tmp_path):
    assert run("prompt", {"session_id": "s1", "prompt": "hi"}, tmp_path) is None
    pre("ask_decision", {"question": "Z1"}, tmp_path)
    out = run("prompt", {"session_id": "s1", "prompt": "a thread finished"}, tmp_path)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "coordinator" in ctx and "Load the coordinator kit first" in ctx
    load_kit(tmp_path)
    ctx = run("prompt", {"session_id": "s1", "prompt": "x"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "Load the coordinator kit first" not in ctx and "report check" in ctx


@pytest.mark.parametrize("prompt", [
    "<command-name>/workstation-core:coordinator-kit</command-name>",
    "/coordinator-kit",
    "/workstation-core:coordinator-kit please",
])
def test_slash_command_counts_as_loading_the_kit(tmp_path, prompt):
    run("prompt", {"session_id": "s1", "prompt": "/workstation-core:session-start"}, tmp_path)
    out = run("prompt", {"session_id": "s1", "prompt": prompt}, tmp_path)
    assert "Load the coordinator kit first" not in out["hookSpecificOutput"]["additionalContext"]
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None


# ---------- safety ----------

def test_off_switch(tmp_path):
    assert pre("start_thread", {"prompt": "x"}, tmp_path, WORKSTATION_COORDINATOR_GUARD="off") is None


def test_bad_input_fails_open(tmp_path):
    proc = subprocess.run([sys.executable, str(GUARD), "pre"], input="not json", capture_output=True, text=True)
    assert proc.returncode == 0 and not proc.stdout


def test_other_tools_are_ignored(tmp_path):
    out = run("pre", {"session_id": "s1", "tool_name": "mcp__hearthbot__react", "tool_input": {"emoji": "eyes"}},
              tmp_path)
    assert out is None


@pytest.mark.skipif(not shutil.which("sh"), reason="needs sh")
def test_runs_through_the_launcher(tmp_path):
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    payload = {"session_id": "s9", "tool_name": "mcp__hearthbot__start_thread", "tool_input": {"prompt": "x"}}
    proc = subprocess.run([shutil.which("sh"), str(RUN_PY), str(GUARD), "pre"], input=json.dumps(payload),
                          capture_output=True, text=True, env=dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp),
                                                                   TMP=str(tmp)), timeout=60)
    assert proc.returncode == 0 and "coordinator-kit" in proc.stdout


# ---------- wiring ----------

def test_hooks_json_wires_every_mode():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

    def commands(event):
        return [(g.get("matcher", ""), h["command"]) for g in hooks[event] for h in g["hooks"]]

    assert any(all(t in m for t in ("Skill", "start_thread", "ask_decision", "post_message", "message_thread"))
               and "coordinator-guard.py\" pre" in c for m, c in commands("PreToolUse"))
    assert not any("coordinator-guard" in c for _, c in commands("PostToolUse"))  # no cost on every Read
    assert any("compact" in m and "coordinator-guard.py\" compact" in c for m, c in commands("SessionStart"))
    assert any("coordinator-guard.py\" prompt" in c for _, c in commands("UserPromptSubmit"))


def test_duties_load_with_the_one_page_rules():
    text = (ROOT / "skills" / "coordinator-kit" / "references" / "coordinator.md").read_text(encoding="utf-8")
    assert "<!-- coordinator:v1 -->" in text and "coordinator-kit" in text and "start_thread" in text
    out = rules_fallback.rules_text(projects_root=None, user_home=str(Path("/nonexistent-home")))
    assert "Coordinator only" in out and "coordinator-kit" in out and "coordinator.md" in out
    assert len(out) < 9500  # Claude Code shows only a preview past 10,000 characters per hook
    assert rules_fallback.rules_text(projects_root=None, user_home=str(Path("/nonexistent-home")), part=3) is None


# ---------- new work names the finish-list line it serves (D-2026-12-27-new-work-names-its-goal-line) ----------

GOAL = """# Goal
Goal: Fusion to SR Drawing to vault to approval, live.

## Finish list
- F1: A Fusion model becomes an SR Drawing sheet with no hand edits
- F2: The sheet is filed in the vault with the right fasteners
- [x] F3: Approval stamps the rev letter
"""
GO = "Yes, go ahead and change the material in those 30 files."


def coordinator(tmp_path, goal=GOAL, session="s1"):
    load_kit(tmp_path, session)
    if goal:
        (tmp_path / "work").mkdir(exist_ok=True)
        (tmp_path / "work" / "GOAL.md").write_text(goal, encoding="utf-8")


def msg(text, tmp_path, **more):
    return pre("message_thread", dict({"thread_id": "cmsg_01", "text": text}, **more), tmp_path)


def test_replay_of_the_drift_stops_at_the_first_material_change(tmp_path):
    """The other project's afternoon, 2026-12-26 15:22 to 23:41 ET: the owner asked for the wrong fasteners to be
    fixed; the coordinator then said yes, step by step, to work no line of the goal asked for."""
    coordinator(tmp_path)
    # 15:22 the owner's own ask, attached: never held
    assert msg("Please fix the wrong fasteners found in testing.", tmp_path, context_message_ids=["cmsg_9"]) is None
    out = msg(GO, tmp_path)  # the first step that only followed from the last
    assert denied(out)
    why = reason(out)
    assert "Fusion to SR Drawing to vault to approval, live" in why and "F1 A Fusion model" in why and "F2" in why
    assert "F3" not in why  # a finished line is not offered
    assert "BACKLOG.md" in why and "parked" in why and "Do not ask the owner" in why
    for later in ("OK, update the two assembly files too.", "Sure, also make the plate pictures.",
                  "Good idea, run the strength check.", "Yes, run a crash test on it."):
        coordinator(tmp_path, session=later)
        assert denied(pre("message_thread", {"thread_id": "cmsg_01", "text": later}, tmp_path, session=later)), later


def test_a_serves_line_lets_new_work_through(tmp_path):
    coordinator(tmp_path)
    assert msg(GO + "\nServes: F2", tmp_path) is None
    assert msg(GO + "\n**Serves:** F1, F2", tmp_path) is None
    assert msg("That material change is parked in the backlog. Go ahead with the fasteners.\nServes: parked",
               tmp_path) is None
    assert msg(GO + "\nServes: owner's ask, 2026-12-26 15:22 ET: \"fix the wrong fasteners\"", tmp_path) is None


def test_a_line_that_is_done_or_not_in_the_list_is_held(tmp_path):
    coordinator(tmp_path)
    out = msg(GO + "\nServes: F3", tmp_path)
    assert denied(out) and "names no open line" in reason(out)
    assert denied(msg(GO + "\nServes: owner", tmp_path))  # no words of his, no time


def test_held_twice_then_it_goes_through_with_a_note(tmp_path):
    coordinator(tmp_path)
    assert denied(msg(GO, tmp_path)) and denied(msg(GO, tmp_path))
    third = msg(GO, tmp_path)
    assert not denied(third) and "without a `Serves:` line" in note(third)
    assert denied(msg(GO, tmp_path))  # the next piece of new work is asked again


def test_ordinary_replies_to_a_thread_are_never_held(tmp_path):
    coordinator(tmp_path)
    for text in ("Thanks, got it.", "Repo: workstation, Mode: short-lived. Use question letter Z.",
                 "PR 12 has no State line in its body; fix that and report again.",
                 "The owner answered Z1 = a. Carry on with your pick.", "What is the status of the PR?"):
        assert msg(text, tmp_path) is None, text


def test_a_new_thread_with_a_brief_needs_a_serves_line(tmp_path):
    coordinator(tmp_path)
    brief = LONG_BRIEF + GOOD_BRIEF
    assert denied(pre("start_thread", {"prompt": brief}, tmp_path))
    assert pre("start_thread", {"prompt": brief + " Serves: F1"}, tmp_path) is None
    # started straight on the owner's message, with or without words of our own: his ask, never held
    assert not denied(pre("start_thread", {"message_id": "cmsg_02", "prompt": brief}, tmp_path))
    assert not denied(pre("start_thread", {"message_id": "cmsg_02"}, tmp_path))


def test_no_goal_file_is_a_reminder_and_never_a_hold(tmp_path):
    coordinator(tmp_path, goal=None)
    assert msg(GO, tmp_path) is None
    wake = run("prompt", {"session_id": "s1", "prompt": "wake"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "no goal file" in wake and "do not ask him" in wake
    (tmp_path / "work" / "GOAL.md").write_text("Goal: ship it\n", encoding="utf-8")  # a goal, no finish list yet
    assert msg(GO, tmp_path) is None


def test_a_thread_is_never_checked_for_drift(tmp_path):
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "GOAL.md").write_text(GOAL, encoding="utf-8")
    assert msg(GO, tmp_path) is None  # not marked as the coordinator


def git_repo(folder, goal):
    folder.mkdir(parents=True)
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)

    def git(*args):
        subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, env=env)
    git("init", "-q", "-b", "main")
    (folder / "GOAL.md").write_text(goal, encoding="utf-8")
    git("add", "GOAL.md")
    git("commit", "-q", "-m", "goal")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    return git


@pytest.mark.skipif(not shutil.which("git"), reason="needs git")
def test_a_main_chat_with_no_checkout_reads_the_copy_a_thread_left(tmp_path):
    (tmp_path / "shared").mkdir()
    git = git_repo(tmp_path / "work" / "sr-tools", GOAL)
    # a thread (any session with the clone) wakes: the trunk's goal file is copied to the shared files
    assert run("prompt", {"session_id": "thread", "prompt": "hello"}, tmp_path) is None
    copy = tmp_path / "shared" / "status-board" / "goal-sr-tools.md"
    assert copy.is_file() and "F2: The sheet is filed" in copy.read_text(encoding="utf-8")
    # an edit on the thread's own branch does not count until it is on the trunk
    (tmp_path / "work" / "sr-tools" / "GOAL.md").write_text(GOAL + "- F9: crash test\n", encoding="utf-8")
    git("commit", "-q", "-am", "branch edit")
    run("prompt", {"session_id": "thread-2", "prompt": "hello"}, tmp_path)
    assert "F9" not in copy.read_text(encoding="utf-8")
    # the main chat has no clone at all: it still holds, from the copy
    empty = tmp_path / "nowhere"
    empty.mkdir()
    load_kit(tmp_path, "main")
    out = run("pre", {"session_id": "main", "cwd": str(empty), "tool_name": "mcp__hearthbot__message_thread",
                      "tool_input": {"text": GO}}, tmp_path)
    assert denied(out) and "F2 The sheet is filed" in reason(out)


def test_a_project_with_no_repo_keeps_its_goal_in_the_shared_files(tmp_path):
    board = tmp_path / "shared" / "status-board"
    board.mkdir(parents=True)
    (board / "goal.md").write_text("Goal: plan the move\n- A1: boxes packed\n", encoding="utf-8")
    coordinator(tmp_path, goal=None)
    out = msg(GO, tmp_path)
    assert denied(out) and "plan the move" in reason(out) and "A1 boxes packed" in reason(out)


def test_the_goal_is_printed_on_the_first_wake_and_every_tenth(tmp_path):
    coordinator(tmp_path)
    texts = [run("prompt", {"session_id": "s1", "prompt": "wake"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
             for _ in range(12)]
    shown = [i for i, t in enumerate(texts) if "Which running threads serve no line" in t]
    assert shown == [0, 10] and "F1 A Fusion model" in texts[0]


def test_drift_rule_is_in_the_duties_and_the_kit(tmp_path):
    duties = (ROOT / "skills" / "coordinator-kit" / "references" / "coordinator.md").read_text(encoding="utf-8")
    kit = (ROOT / "skills" / "coordinator-kit" / "SKILL.md").read_text(encoding="utf-8")
    page = (ROOT / "memory" / "templates" / "rules-page.md").read_text(encoding="utf-8")
    for text in (duties, kit, page):
        assert "Serves:" in text and "GOAL.md" in text
    assert "spec-drift" not in kit  # a plugin most sessions do not have is not relied on


# ---------- a main chat reads the repo first (D-2026-12-27-main-chat-reads-the-repo-first) ----------

def test_main_chat_that_never_ran_session_start_is_held(tmp_path):
    """Two main chats, 2026-12-26: neither had run session-start since its last restart, and nothing noticed."""
    skill("coordinator-kit", tmp_path)
    out = pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path)
    assert denied(out) and "workstation-core:session-start" in reason(out) and "coordinator-kit" not in reason(out)
    wake = run("prompt", {"session_id": "s1", "prompt": "wake"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "Run session-start" in wake
    skill("session-start", tmp_path)
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None
    wake = run("prompt", {"session_id": "s1", "prompt": "wake"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "Run session-start" not in wake


def test_session_start_is_asked_for_again_after_a_compaction_and_never_dead_ends(tmp_path):
    load_kit(tmp_path)
    run("compact", {"session_id": "s1"}, tmp_path)
    out = pre("post_message", {"text": "Done."}, tmp_path)
    assert denied(out) and "session-start" in reason(out) and "coordinator-kit" in reason(out)
    assert denied(pre("post_message", {"text": "Done."}, tmp_path))
    assert pre("post_message", {"text": "Done."}, tmp_path) is None  # asked twice, then replies go out


def test_each_session_start_run_is_noted_where_it_can_be_read(tmp_path):
    (tmp_path / "shared").mkdir()
    skill("session-start", tmp_path, "a-thread")
    load_kit(tmp_path, "main")
    skill("session-start", tmp_path, "main")
    runs = json.loads((tmp_path / "shared" / "status-board" / "ws-session-starts.json").read_text())["runs"]
    assert [r["who"] for r in runs] == ["chat or thread", "chat or thread", "main chat"]
    assert all(r["at"].endswith("Z") and "repos" in r for r in runs)


@pytest.mark.parametrize("question", [
    "C1 Should the vault link wait until the drawings are approved?",
    "Q2 Do you want the approval screen to be held until later?",
    "Can the fastener fix be deferred to next week?",
])
def test_a_card_asking_whether_his_ask_should_wait_is_held_once(tmp_path, question):
    load_kit(tmp_path)
    data = {"question": question, "options": [{"label": "a) wait"}, {"label": "b) now"}]}
    out = pre("ask_decision", data, tmp_path)
    assert denied(out) and "does not wait" in reason(out)
    assert pre("ask_decision", data, tmp_path) is None


def test_other_cards_are_not_held(tmp_path):
    load_kit(tmp_path)
    for question in ("C1 Which finish for the bracket?", "C2 Keep the old title block? It was changed later."):
        assert pre("ask_decision", {"question": question, "options": [{"label": "a) x"}]}, tmp_path) is None


def test_a_tapped_card_reminds_to_save_the_answer_in_the_repo(tmp_path):
    load_kit(tmp_path)
    tap = '<wake reason="decision-chosen" current-time="x"><system-note>decision_id=cmsg_1</system-note></wake>'
    out = run("prompt", {"session_id": "s1", "prompt": tap}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "saved in the repo this turn" in out
    out = run("prompt", {"session_id": "s1", "prompt": "hello"}, tmp_path)["hookSpecificOutput"]["additionalContext"]
    assert "saved in the repo this turn" not in out
