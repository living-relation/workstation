"""hooks/git_safety_guard.py: the Python twin of git-safety-guard.ps1 for sessions with no PowerShell."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hooks"))
import git_safety_guard as guard  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from test_run_ps_launcher import SH, _empty, _python_only, _run, needs_posix, needs_sh  # noqa: E402

DENIED = [
    ("git commit --no-verify -m x", ""),
    ("git commit -n -m x", ""),
    ("git commit -am x -n", ""),
    ("git -c core.hooksPath=/dev/null commit -m x", ""),
    ("git push --force origin feat", ""),
    ("git push --force-with-lease origin feat", ""),
    ("git push --force-if-includes origin feat", ""),
    ("git push -f origin feat", ""),
    ("git push origin +feat", ""),
    ("git push origin main", ""),
    ("git push origin HEAD:main", ""),
    ("git push origin HEAD:refs/heads/master", ""),
    ("cd repo && git push --force", ""),
    ("git status; git push -f", ""),
    ("/usr/bin/git push --force origin x", ""),
    ("git commit -m x", "main"),
    ("git push origin", "master"),
]
ALLOWED = [
    ("git commit -m 'do not use --no-verify'", ""),
    ('git commit -m "never git push --force"', ""),
    ("git push -u origin claude/feature", ""),
    ("git push origin --delete old", "main"),
    ("git status", "main"),
    ("git log --oneline -n 5", ""),
    ("git pull --ff-only", ""),
    ("echo git push --force", ""),
]


@pytest.mark.parametrize("cmd,branch", DENIED)
def test_denied(cmd, branch):
    deny, _ = guard.find_git_safety_issue(cmd, branch)
    assert deny


@pytest.mark.parametrize("cmd,branch", ALLOWED)
def test_allowed(cmd, branch):
    deny, warn = guard.find_git_safety_issue(cmd, branch)
    assert deny == "" and warn == ""


def test_pull_without_ff_only_warns_only():
    deny, warn = guard.find_git_safety_issue("git pull origin main", "feat")
    assert deny == "" and "--ff-only" in warn


def test_decide_shapes_match_the_powershell_guard():
    out = guard.decide({"tool_name": "Bash", "tool_input": {"command": "git push --force"}})
    spec = out["hookSpecificOutput"]
    assert spec["hookEventName"] == "PreToolUse" and spec["permissionDecision"] == "deny"
    assert spec["permissionDecisionReason"].startswith("Blocked by git-safety-guard: it is a force push.")
    assert guard.decide({"tool_name": "Write", "tool_input": {"command": "git push -f"}}) is None
    assert guard.decide({"tool_name": "Bash", "tool_input": {"command": "ls"}}) is None
    assert guard.decide("not a dict") is None


def test_same_deny_reasons_as_the_powershell_guard():
    ps1 = (ROOT / "hooks" / "git-safety-guard.ps1").read_text(encoding="utf-8")
    py = (ROOT / "hooks" / "git_safety_guard.py").read_text(encoding="utf-8")
    for reason in ("it overrides core.hooksPath, which skips the repo hooks", "it uses --no-verify, which skips the repo hooks",
                   "git commit -n skips the repo hooks (same as --no-verify)", "it is a force push",
                   "it pushes to main/master; open a pull request instead"):
        assert reason in ps1 and reason in py


def test_bad_stdin_allows():
    r = subprocess.run([sys.executable, str(ROOT / "hooks" / "git_safety_guard.py")], input="{not json",
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and r.stdout == ""


@needs_sh
@needs_posix
def test_launcher_uses_the_python_guard_without_powershell(tmp_path):
    script = str(ROOT / "hooks" / "git-safety-guard.ps1")
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s-1",
                          "tool_input": {"command": "git push --force origin x"}})
    result = _run([_python_only(tmp_path)], payload, script=script, tmpdir=tmp_path)
    assert result.returncode == 0 and result.stderr == ""
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    ok = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}})
    assert _run([_python_only(tmp_path)], ok, script=script, tmpdir=tmp_path).stdout == ""


@needs_sh
def test_launcher_without_python_or_powershell_stays_silent(tmp_path):
    script = str(ROOT / "hooks" / "git-safety-guard.ps1")
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push -f"}})
    result = _run([_empty(tmp_path)], payload, script=script, tmpdir=tmp_path)
    assert result.returncode == 0 and result.stdout == ""


def test_force_branch_and_worktree_delete_warn_only():
    for cmd in ("git branch -D old", "git worktree remove --force ../wt", "git worktree remove -f ../wt"):
        deny, warn = guard.find_git_safety_issue(cmd, "feat")
        assert deny == "" and "clean_gone" in warn, cmd
    for cmd in ("git branch -d old", "git worktree remove ../wt"):
        assert guard.find_git_safety_issue(cmd, "feat") == ("", ""), cmd
