"""hooks/hook_fallback.py: the no-PowerShell Stop, PreCompact and PostToolUse hooks (cloud sessions)."""
import io
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hooks"))
import hook_fallback as hf  # noqa: E402

LAUNCHER = ROOT / "hooks" / "run-ps.sh"
SH = shutil.which("sh")


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _run(mode, payload):
    out, err = io.StringIO(), io.StringIO()
    code = hf.main(["hook_fallback.py", mode], stdin=io.StringIO(json.dumps(payload)), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def home(tmp_path, monkeypatch):
    config = tmp_path / "claude"
    config.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    monkeypatch.delenv("WORKSTATION_STATE_DIR", raising=False)
    monkeypatch.delenv("WORKSTATION_TRUNK", raising=False)
    return config


# --- pr-closeout-nudge ---


@pytest.mark.parametrize("command", [
    'grep -rn "gh pr create" docs/',
    'git log --grep="gh pr create"',
    'echo "run gh pr create later"; gh pr view 7',
])
def test_pr_nudge_ignores_a_mention(command):
    assert _hook_module().creates_pull_request(command, "bash") is False


@pytest.mark.parametrize("command", [
    "gh -R o/r pr create",
    "gh pr new --fill",
    "git push && gh pr create --fill",
    "gh api repos/o/r/pulls -X POST -f title=T",
])
def test_pr_nudge_sees_a_create(command):
    assert _hook_module().creates_pull_request(command, "bash") is True


def _hook_module():
    spec = importlib.util.spec_from_file_location("hook_fallback", ROOT / "hooks" / "hook_fallback.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

GOOD_RESPONSE = {"stdout": '{"html_url": "https://github.com/o/r/pull/12", "number": 12}'}


@pytest.mark.parametrize("command", [
    "gh pr create --title x --body y",
    "gh api repos/o/r/pulls -X POST -f title='T' -f head=b -f base=main",
    "gh api -X POST repos/o/r/pulls --input body.json",
    "gh api repos/o/r/pulls -f title=T -f head=b -f base=main --jq .html_url",
    "gh api --method POST repos/o/r/pulls -F title=@t.txt",
])
def test_nudge_fires_after_a_pr_is_opened(home, command):
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "Bash", "tool_input": {"command": command},
                                              "tool_response": GOOD_RESPONSE})
    assert code == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "https://github.com/o/r/pull/12" in ctx and "pr-closeout" in ctx


@pytest.mark.parametrize("command", [
    "gh api repos/o/r/pulls?state=open",
    "gh api repos/o/r/pulls/12/comments -f body=hi",
    "gh api -X PATCH repos/o/r/pulls/12 -f title=x",
    "git push -u origin b",
])
def test_nudge_stays_quiet_for_other_commands(home, command):
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "Bash", "tool_input": {"command": command},
                                              "tool_response": GOOD_RESPONSE})
    assert (code, out) == (0, "")


def test_nudge_needs_a_pr_url(home):
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "Bash", "tool_input": {"command": "gh pr create"},
                                              "tool_response": {"stderr": "error"}})
    assert (code, out) == (0, "")


def test_nudge_skips_when_wired_by_hand(home):
    (home / "settings.json").write_text(json.dumps(
        {"hooks": {"PostToolUse": [{"hooks": [{"command": "x/pr-closeout-nudge.ps1"}]}]}}), encoding="utf-8")
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "Bash", "tool_input": {"command": "gh pr create"},
                                              "tool_response": GOOD_RESPONSE})
    assert out == ""


# --- context-guard ---
def _transcript(tmp_path, used):
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps({"message": {"usage": {"input_tokens": used, "cache_read_input_tokens": 0}}}) + "\n",
                    encoding="utf-8")
    return path


def test_context_guard_blocks_once_past_the_trigger(home, tmp_path):
    payload = {"session_id": "s1", "hook_event_name": "Stop", "transcript_path": str(_transcript(tmp_path, 160000))}
    code, out, _ = _run("context-guard", payload)
    assert code == 0 and json.loads(out)["decision"] == "block"
    assert "state-closeout" in json.loads(out)["reason"]
    assert _run("context-guard", payload)[1] == ""          # fired once
    _run("context-guard", {"session_id": "s1", "hook_event_name": "PreCompact"})
    assert json.loads(_run("context-guard", payload)[1])["decision"] == "block"   # re-armed


def test_context_guard_quiet_below_the_trigger(home, tmp_path):
    payload = {"session_id": "s2", "hook_event_name": "Stop", "transcript_path": str(_transcript(tmp_path, 50000))}
    assert _run("context-guard", payload)[1] == ""


def test_context_guard_respects_stop_hook_active(home, tmp_path):
    payload = {"session_id": "s3", "hook_event_name": "Stop", "stop_hook_active": True,
               "transcript_path": str(_transcript(tmp_path, 190000))}
    assert _run("context-guard", payload)[1] == ""


# --- state-lint-stop ---
GOOD_STATE = (ROOT / "STATE.md").read_text(encoding="utf-8")


def _repo(tmp_path, state_text):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "STATE.md").write_text(state_text, encoding="utf-8")
    return repo


def test_state_lint_stop_passes_a_good_file(home, tmp_path):
    repo = _repo(tmp_path, GOOD_STATE)
    assert _run("state-lint-stop", {"hook_event_name": "Stop", "cwd": str(repo)}) == (0, "", "")


def test_state_lint_stop_blocks_a_bad_file_once(home, tmp_path):
    repo = _repo(tmp_path, GOOD_STATE + "\n".join("extra line %d" % i for i in range(40)) + "\n")
    code, out, err = _run("state-lint-stop", {"hook_event_name": "Stop", "cwd": str(repo)})
    assert code == 2 and "state-lint-stop" in err and out == ""
    assert _run("state-lint-stop", {"hook_event_name": "Stop", "cwd": str(repo), "stop_hook_active": True})[0] == 0


def test_state_lint_stop_skips_unmigrated_repo(home, tmp_path):
    repo = tmp_path / "plain"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    assert _run("state-lint-stop", {"hook_event_name": "Stop", "cwd": str(repo)}) == (0, "", "")


def test_unknown_mode_and_bad_payload_are_quiet(home):
    assert hf.main(["x", "nope"], stdin=io.StringIO("{}"), stdout=io.StringIO(), stderr=io.StringIO()) == 0
    out = io.StringIO()
    assert hf.main(["x", "context-guard"], stdin=io.StringIO("not json"), stdout=out, stderr=io.StringIO()) == 0
    assert out.getvalue() == ""


# --- through the launcher with no PowerShell on PATH ---
@pytest.mark.skipif(SH is None or os.name == "nt",
                    reason="needs sh and a PATH of symlinks; Windows hook commands always find PowerShell")
def test_launcher_routes_stop_to_the_fallback_and_passes_exit_2(home, tmp_path):
    repo = _repo(tmp_path, GOOD_STATE + "\n".join("extra line %d" % i for i in range(40)) + "\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(sys.executable)
    git_path = shutil.which("git")
    (bin_dir / "git").symlink_to(git_path)
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PATH",)}
    env["PATH"] = str(bin_dir)
    payload = json.dumps({"session_id": "x", "hook_event_name": "Stop", "cwd": str(repo)})
    result = subprocess.run([SH, str(LAUNCHER), str(ROOT / "hooks" / "state-lint-stop.ps1")], input=payload,
                            capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 2, result.stderr
    assert "state-lint-stop" in result.stderr


# --- pr-closeout-nudge after a merge (D-2026-12-22-closeout-check) ---
MERGED = '{"sha":"abc","merged":true,"message":"Pull Request successfully merged"}'


@pytest.mark.parametrize("command,response,expect", [
    ("gh api -X PUT repos/org/repo/pulls/9/merge -f merge_method=merge", MERGED, True),
    ("gh api repos/org/repo/pulls/9/merge --method PUT", MERGED, True),
    ("gh pr merge 9 --merge", "Merged pull request org/repo#9 https://github.com/org/repo/pull/9", True),
    ("gh api -X PUT repos/org/repo/pulls/9/merge", '{"message":"Pull Request is not mergeable"}', False),
    ("echo 'gh api -X PUT repos/org/repo/pulls/9/merge'", MERGED, False),
    ("gh api repos/org/repo/pulls/9/merge", MERGED, False),
])
def test_after_merge_nudge(home, command, response, expect):
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "Bash", "tool_input": {"command": command},
                                               "tool_response": {"stdout": response}})
    assert code == 0
    if expect:
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        assert "just merged" in ctx and "--repo org/repo --pr 9" in ctx and "pr-closeout-check.py" in ctx
        assert "Remote Desktop Commander" in ctx
    else:
        assert "just merged" not in out


def test_after_merge_nudge_for_the_mcp_tool(home):
    code, out, _ = _run("pr-closeout-nudge", {"tool_name": "mcp__github__merge_pull_request",
                                               "tool_input": {"owner": "org", "repo": "repo", "pullNumber": 9},
                                               "tool_response": {"merged": True}})
    assert code == 0 and "--repo org/repo --pr 9" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
