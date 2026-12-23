"""status-board: every workstation-core project gets one status board from the template, remade when the template
changes (D-2026-12-23-status-board-everywhere). No network; the board record is a temp file."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "status-board.py"


def call(args, tmp_path, payload=None, cwd=None, **env):
    tmp = tmp_path / "tmp"
    tmp.mkdir(exist_ok=True)
    full = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp),
                WORKSTATION_BOARD_RECORD=str(tmp_path / "board.json"), **env)
    if "WORKSTATION_STATUS_BOARD" not in env:
        full.pop("WORKSTATION_STATUS_BOARD", None)
    return subprocess.run([sys.executable, str(HOOK), *args], input=json.dumps(payload or {}), capture_output=True,
                          text=True, encoding="utf-8", env=full, timeout=30, cwd=str(cwd or tmp_path))


def project(tmp_path):
    repo = tmp_path / "proj" / "repo-a"
    repo.mkdir(parents=True)
    (repo / "repo-profile.json").write_text('{"version": 1}', encoding="utf-8")
    return repo.parent


def start(tmp_path, cwd, session="s1", **env):
    proc = call(["start"], tmp_path, {"session_id": session, "cwd": str(cwd)}, **env)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"] if proc.stdout.strip() else None


def stop(tmp_path, session="s1"):
    proc = call(["stop"], tmp_path, {"session_id": session})
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def test_a_project_with_no_board_is_asked_to_make_one(tmp_path):
    text = start(tmp_path, project(tmp_path))
    assert "STATUS BOARD OWED" in text and "render" in text and "record --url" in text
    assert "same link" in text and "never delete" in text  # an older status page is replaced over its own link
    assert "plain page" in text and "leave it exactly as it is" in text  # a plain page is never published over


def test_a_folder_that_does_not_use_the_plugin_is_left_alone(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert start(tmp_path, plain) is None


def test_recording_the_link_settles_it(tmp_path):
    cwd = project(tmp_path)
    start(tmp_path, cwd)
    assert call(["record", "--url", "https://claude.ai/artifact/x", "--replaced", "Old status page"], tmp_path,
                cwd=cwd).returncode == 0
    record = json.loads((tmp_path / "board.json").read_text(encoding="utf-8"))
    assert record["url"].endswith("/x") and record["replaced"] == ["Old status page"] and "claim" not in record
    assert start(tmp_path, cwd) is None
    assert stop(tmp_path) is None
    assert call(["check"], tmp_path, cwd=cwd).returncode == 0


def test_a_changed_template_marks_the_board_behind(tmp_path):
    cwd = project(tmp_path)
    (tmp_path / "board.json").write_text(json.dumps({"url": "https://claude.ai/artifact/x", "template": "old"}),
                                         encoding="utf-8")
    text = start(tmp_path, cwd)
    assert "STATUS BOARD BEHIND" in text and "https://claude.ai/artifact/x" in text
    assert call(["check"], tmp_path, cwd=cwd).returncode == 1


def test_only_one_chat_of_a_project_is_asked(tmp_path):
    cwd = project(tmp_path)
    assert start(tmp_path, cwd, session="first") is not None
    assert start(tmp_path, cwd, session="second") is None
    assert start(tmp_path, cwd, session="first") is not None  # the claimer is reminded again after a restart


def test_the_end_of_the_turn_is_held_once_while_owed(tmp_path):
    start(tmp_path, project(tmp_path))
    held = stop(tmp_path)
    assert held["decision"] == "block" and "status board" in held["reason"]
    assert stop(tmp_path) is None
    assert stop(tmp_path, session="other") is None


def test_a_session_that_cannot_publish_hands_the_job_on(tmp_path):
    cwd = project(tmp_path)
    start(tmp_path, cwd, session="cursor")
    assert call(["record", "--cannot", "no page tool here"], tmp_path, cwd=cwd).returncode == 0
    assert stop(tmp_path, session="cursor") is None
    assert start(tmp_path, cwd, session="next") is not None  # the claim was released


def test_render_fills_the_names_and_stamps_the_template_version(tmp_path):
    out = tmp_path / "work" / "index.html"
    proc = call(["render", "--project", "Demo", "--repos", "AA and BB", "--out", str(out)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    page = out.read_text(encoding="utf-8")
    assert "Demo status board" in page and "left in AA and BB." in page and "{{" not in page
    assert page.startswith('<meta name="ws-board-template" content="')


def test_off_switch_and_bad_input_stay_quiet(tmp_path):
    cwd = project(tmp_path)
    assert start(tmp_path, cwd, WORKSTATION_STATUS_BOARD="off") is None
    proc = subprocess.run([sys.executable, str(HOOK), "start"], input="not json", capture_output=True, text=True,
                          timeout=30)
    assert proc.returncode == 0 and not proc.stdout.strip()


def test_the_hook_is_wired_for_session_start_and_stop():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    for event, mode in (("SessionStart", "start"), ("Stop", "stop")):
        commands = [h["command"] for entry in hooks[event] if not entry.get("matcher") for h in entry["hooks"]]
        assert any(c.endswith(f'status-board.py" {mode}') for c in commands), event
