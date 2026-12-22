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
    full = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp), **env)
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
    return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def load_kit(tmp_path, session="s1"):
    return run("post", {"session_id": session, "tool_name": "Skill",
                        "tool_input": {"skill": "workstation-core:coordinator-kit"}}, tmp_path)


# ---------- who is the coordinator ----------

def test_thread_post_message_is_never_checked(tmp_path):
    # a thread never calls start_thread or ask_decision, so its replies pass untouched
    assert pre("post_message", {"text": "Waiting on you for the merge.\nOpen questions\n- Z1 pick a colour"},
               tmp_path) is None


def test_start_thread_without_kit_is_held_then_let_through(tmp_path):
    out = pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path)
    assert denied(out) and "coordinator-kit" in out["hookSpecificOutput"]["permissionDecisionReason"]
    assert denied(pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path))
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None  # never traps a session


def test_ask_decision_marks_coordinator_and_needs_kit(tmp_path):
    assert denied(pre("ask_decision", {"question": "Z1 pick one"}, tmp_path))
    # the session is now the coordinator: its replies need the kit too
    assert denied(pre("post_message", {"text": "Done."}, tmp_path))


def test_kit_loaded_lets_a_good_brief_through(tmp_path):
    pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path)
    load_kit(tmp_path)
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None


def test_reading_the_kit_file_counts_as_loading_it(tmp_path):
    run("post", {"session_id": "s1", "tool_name": "Read",
                 "tool_input": {"file_path": "C:\\plugins\\workstation-core\\skills\\coordinator-kit\\SKILL.md"}},
        tmp_path)
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None


def test_compaction_forgets_the_kit(tmp_path):
    load_kit(tmp_path)
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None
    run("compact", {"session_id": "s1", "source": "compact"}, tmp_path)
    assert denied(pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path))


# ---------- thread briefs ----------

@pytest.mark.parametrize("brief,missing", [
    ("Fix the reply guard. Please use question letter X.", "branch mode"),
    ("Repo: workstation, short-lived mode. Fix the reply guard.", "question letter"),
    ("Fix the reply guard.", "branch mode"),
])
def test_brief_without_mode_or_letter_is_held(tmp_path, brief, missing):
    load_kit(tmp_path)
    out = pre("start_thread", {"title": "Fix guard", "prompt": brief}, tmp_path)
    assert denied(out) and missing in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("brief", [
    GOOD_BRIEF,
    "Research only, no repo. Use letter Q for questions.",
    "Repo: handbuilt-cad (integration). Questions: W1, W2 ...",
    "Mode: not set in that repo yet; letter: V",
])
def test_brief_shapes_that_pass(tmp_path, brief):
    load_kit(tmp_path)
    assert pre("start_thread", {"brief": {"text": brief}}, tmp_path) is None


def test_brief_check_lets_through_after_two_holds(tmp_path):
    load_kit(tmp_path)
    bad = {"prompt": "Do the thing."}
    assert denied(pre("start_thread", bad, tmp_path))
    assert denied(pre("start_thread", bad, tmp_path))
    assert pre("start_thread", bad, tmp_path) is None


# ---------- replies to the owner ----------

def coordinator(tmp_path):
    pre("ask_decision", {"question": "Z1"}, tmp_path)
    load_kit(tmp_path)


def test_wait_claim_without_link_is_held(tmp_path):
    coordinator(tmp_path)
    out = pre("post_message", {"text": "- HB fix is waiting on you to merge it."}, tmp_path)
    assert denied(out) and "waits on the owner" in out["hookSpecificOutput"]["permissionDecisionReason"]


def test_wait_claim_with_link_passes(tmp_path):
    coordinator(tmp_path)
    text = ("- HB fix needs your merge: [HB #171](https://github.com/o/r/pull/171) · live: open, checks passed\n"
            "🔀 Waiting for your merge\n- **Merge 1:** [WS #230](https://github.com/o/r/pull/230)")
    assert pre("post_message", {"text": text}, tmp_path) is None


def test_open_question_without_card_link_is_held(tmp_path):
    coordinator(tmp_path)
    text = "Done.\n\n❓ Open questions\n- Z1 colour of the logo: on the card\n- Z2 [size](#cmsg_a/cmsg_b)"
    out = pre("post_message", {"text": text}, tmp_path)
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert denied(out) and "Z1 colour" in reason and "Z2" not in reason


def test_card_mention_outside_the_list_needs_a_link(tmp_path):
    coordinator(tmp_path)
    assert denied(pre("post_message", {"text": "W3 is on the card in the audit thread."}, tmp_path))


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


def test_slash_command_counts_as_loading_the_kit(tmp_path):
    out = run("prompt", {"session_id": "s1",
                         "prompt": "<command-name>/workstation-core:coordinator-kit</command-name>"}, tmp_path)
    assert "Load the coordinator kit first" not in out["hookSpecificOutput"]["additionalContext"]
    assert pre("start_thread", {"prompt": GOOD_BRIEF}, tmp_path) is None


# ---------- safety ----------

def test_off_switch(tmp_path):
    assert pre("start_thread", {"prompt": "x"}, tmp_path, WORKSTATION_COORDINATOR_GUARD="off") is None


def test_bad_input_fails_open(tmp_path):
    proc = subprocess.run([sys.executable, str(GUARD), "pre"], input="not json", capture_output=True, text=True)
    assert proc.returncode == 0 and not proc.stdout


def test_other_tools_are_ignored(tmp_path):
    out = run("pre", {"session_id": "s1", "tool_name": "mcp__hearthbot__message_thread",
                      "tool_input": {"text": "go"}}, tmp_path)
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

    assert any("start_thread" in m and "ask_decision" in m and "post_message" in m and "coordinator-guard.py\" pre"
               in c for m, c in commands("PreToolUse"))
    assert any("Skill" in m and "Read" in m and "coordinator-guard.py\" post" in c for m, c in commands("PostToolUse"))
    assert any("compact" in m and "coordinator-guard.py\" compact" in c for m, c in commands("SessionStart"))
    assert any("coordinator-guard.py\" prompt" in c for _, c in commands("UserPromptSubmit"))


def test_duties_load_with_the_rules_part_3():
    text = (ROOT / "memory" / "templates" / "coordinator.md").read_text(encoding="utf-8")
    assert text.startswith("<!-- coordinator:v1 -->") and "coordinator-kit" in text and "start_thread" in text
    assert ("coordinator.md", "coordinator") in rules_fallback.PART3
    out = rules_fallback.rules_text(projects_root=None, user_home=str(Path("/nonexistent-home")), part=3)
    assert "<!-- coordinator:v1 -->" in out and "coordinator duties" in out
    assert len(out) < 10000  # Claude Code shows only a preview past 10,000 characters per hook
