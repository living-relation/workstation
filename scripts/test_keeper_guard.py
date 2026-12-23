"""keeper-guard: an artifact keeper's replies name only the artifacts that changed, and each wake reminds it to log lessons
(D-2026-12-23-keeper-guard)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "hooks" / "keeper-guard.py"
WITH_LIST = "Done.\n\nArtifacts in this project\n- [Status board](https://claude.ai/artifact/x): open items. Made 2026-12-22.\n\nMode: short-lived"
NO_LIST = "Done. The board is refreshed.\n\nMode: short-lived"


def run(mode, payload, tmp_path, **env):
    tmp = tmp_path / "tmp"
    tmp.mkdir(exist_ok=True)
    full = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp), **env)
    if "WORKSTATION_KEEPER_GUARD" not in env:
        full.pop("WORKSTATION_KEEPER_GUARD", None)
    proc = subprocess.run([sys.executable, str(GUARD), mode], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", env=full, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def post(text, tmp_path, session="s1", **env):
    return run("pre", {"session_id": session, "tool_name": "mcp__hearthbot__post_message",
                       "tool_input": {"text": text}}, tmp_path, **env)


def become_keeper(tmp_path, session="s1"):
    run("pre", {"session_id": session, "tool_name": "Skill",
                "tool_input": {"skill": "workstation-core:artifact-keeper"}}, tmp_path)


def denied(out):
    return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"


def test_other_sessions_are_never_touched(tmp_path):
    assert post(NO_LIST, tmp_path) is None
    assert run("prompt", {"session_id": "s1", "prompt": "hello"}, tmp_path) is None
    run("pre", {"session_id": "s1", "tool_name": "Skill", "tool_input": {"skill": "workstation-core:doctor"}}, tmp_path)
    assert post(NO_LIST, tmp_path) is None


FULL_LIST = ("Done.\n\n**Artifacts**\n" + "\n".join(f"- [Page {n}](https://claude.ai/artifact/p{n}): made 2026-12-2{n}"
                                                    for n in range(1, 6)) + "\n\nMode: short-lived")


def test_reply_with_the_full_list_is_held_once_then_goes_through(tmp_path):
    become_keeper(tmp_path)
    out = post(FULL_LIST, tmp_path)
    assert denied(out) and "only the artifacts that changed" in out["hookSpecificOutput"]["permissionDecisionReason"]
    assert post(FULL_LIST, tmp_path) is None          # sent again unchanged (the owner asked for the full list)
    assert denied(post(FULL_LIST, tmp_path))          # the next reply is checked afresh


def test_reply_with_no_list_or_only_the_changed_ones_passes(tmp_path):
    become_keeper(tmp_path)
    assert post(NO_LIST, tmp_path) is None
    assert post(WITH_LIST, tmp_path) is None
    assert post("I looked at the artifacts today.\nNothing changed.", tmp_path) is None


def test_keeper_mark_is_per_session(tmp_path):
    become_keeper(tmp_path, "s1")
    assert post(FULL_LIST, tmp_path, session="s2") is None


def test_slash_command_marks_the_session_and_each_wake_reminds(tmp_path):
    out = run("prompt", {"session_id": "s3", "prompt": "/workstation-core:artifact-keeper"}, tmp_path)
    assert "lesson" in out["hookSpecificOutput"]["additionalContext"]
    assert run("prompt", {"session_id": "s3", "prompt": "the list is too long"}, tmp_path) is not None
    assert denied(post(FULL_LIST, tmp_path, session="s3"))


def test_off_switch_and_bad_input_fail_open(tmp_path):
    become_keeper(tmp_path)
    assert post(FULL_LIST, tmp_path, WORKSTATION_KEEPER_GUARD="off") is None
    tmp = tmp_path / "tmp"
    proc = subprocess.run([sys.executable, str(GUARD), "pre"], input="not json", capture_output=True, text=True,
                          env=dict(os.environ, TMPDIR=str(tmp)), timeout=30)
    assert proc.returncode == 0 and not proc.stdout.strip()


def test_registered_in_hooks_json():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    def commands(event):
        return [(e.get("matcher", ""), h["command"]) for e in hooks[event] for h in e["hooks"]]
    assert any("Skill" in m and "post_message" in m and "keeper-guard.py\" pre" in c for m, c in commands("PreToolUse"))
    assert any("keeper-guard.py\" prompt" in c for _, c in commands("UserPromptSubmit"))
