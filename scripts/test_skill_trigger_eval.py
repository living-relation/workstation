"""Tests for scripts/skill_trigger_eval.py with a fake claude CLI (no model calls, no sign-in)."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "skill_trigger_eval.py"
sys.path.insert(0, str(ROOT / "scripts"))
import skill_trigger_eval as ste  # noqa: E402


def event(skill):
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}})


def test_split_is_stable_and_has_both_sides():
    queries = [f"query {i}" for i in range(50)]
    first = [ste.split_of(q) for q in queries]
    assert first == [ste.split_of(q) for q in queries]
    assert {"train", "validation"} <= set(first)


def test_skill_called_matches_plain_and_plugin_names_only():
    assert ste.skill_called(event("doctor"), "doctor")
    assert ste.skill_called("noise\n" + event("workstation-core:doctor"), "doctor")
    assert not ste.skill_called(event("workstation-core:other-doctor"), "doctor")
    assert not ste.skill_called(json.dumps({"type": "result", "result": "doctor"}), "doctor")


def test_a_failed_run_is_an_error_but_the_turn_cap_is_not():
    def result(**kw):
        return json.dumps({"type": "result", **kw})
    assert ste.run_error(result(is_error=True, subtype="success", result="usage limit reached")) == "usage limit reached"
    assert ste.run_error(result(is_error=True, subtype="error_max_turns")) == ""
    assert ste.run_error("noise\n" + event("doctor") + "\n" + result(is_error=False, subtype="success")) == ""


def test_every_trigger_file_in_this_repo_lists(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--list"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "train" in r.stdout and "validation" in r.stdout


def test_run_with_fake_claude_reports_pass_and_fail(tmp_path):
    plugin = tmp_path / "plugin"
    evals = plugin / "skills" / "demo" / "evals"
    evals.mkdir(parents=True)
    (evals / "trigger_queries.json").write_text(json.dumps([
        {"query": "please demo", "should_trigger": True},
        {"query": "something else", "should_trigger": False},
        {"query": "demo but should not", "should_trigger": False},
    ]), encoding="utf-8")
    fake = tmp_path / "fake_claude.py"
    fake.write_text(
        "import json, sys\n"
        "q = sys.argv[sys.argv.index('-p') + 1]\n"
        "if 'demo' in q:\n"
        "    print(json.dumps({'type': 'assistant', 'message': {'content': ["
        "{'type': 'tool_use', 'name': 'Skill', 'input': {'skill': 'demo'}}]}}))\n",
        encoding="utf-8")
    if os.name == "nt":
        launcher = tmp_path / "claude.cmd"
        launcher.write_text(f'@"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
    else:
        launcher = tmp_path / "claude"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o755)
    r = subprocess.run([sys.executable, str(SCRIPT), "demo", "--runs", "2", "--plugin-dir", str(plugin),
                        "--claude", str(launcher)], capture_output=True, text=True)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "PASS" in r.stdout and "FAIL" in r.stdout and "demo: 2/3 passed" in r.stdout
