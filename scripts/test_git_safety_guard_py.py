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
    ("git push origin :", "feat"),
    ("git push origin refs/heads/*:refs/heads/*", "main"),
    ("git push origin feat:heads/main", "main"),
    ("git push origin :main", "feat"),
    ("git push origin HEAD:refs/heads/master", ""),
    ("cd repo && git push --force", ""),
    ("git status; git push -f", ""),
    ("/usr/bin/git push --force origin x", ""),
    ("git commit -m x", "main"),
    ("git push origin", "master"),
    ('git push "--force"', ""),
    ('git push origin "HEAD:main"', ""),
    ('git commit "--no-verify" -m x', ""),
    ('git -c "core.hooksPath=/dev/null" commit -m x', ""),
    ("git push --mirror", ""),
    ("git push --all", ""),
    ("bash -c 'git push -f'", ""),
    ('pwsh -c "git push -f"', ""),
    ("FOO=1 git push -f", ""),
    ("command git push -f", ""),
    ("sudo git push -f", ""),
    ("(git push -f)", ""),
    ("if ($true) { git push -f }", ""),
    ("true & git push -f", ""),
    ('echo "$(git push -f)"', ""),
    ("git push \\\n  --force", ""),
    ("git push `\n  --force", ""),
    ("bash <<'EOF'\ngit push -f\nEOF", ""),
    ("git switch main && git commit -m x", "feat"),
    ("git push origin HEAD", "main"),
    ("git switch -c feat/n; git commit -m x", "main"),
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
    ("git status # git push --force is banned", ""),
    ("git commit -F - <<'EOF'\ndocs\n\ngit push --force is banned\nEOF", ""),
    ('git commit -m "$(cat <<\'EOF\'\nan odd " quote\ngit commit --no-verify\nEOF\n)"', ""),
    ("python - <<'EOF'\ngit push -f\nEOF", ""),
    ("$m = @'\nit's done\ngit push -f is banned\n'@\ngit commit -m $m", ""),
    ('git commit -m"note"', ""),
    ("git commit -uno -m x", ""),
    ("git stash push -m wip", "main"),
    ("git log --grep commit", "main"),
    ("git push -u origin feat/x", "main"),
    ("git switch -c feat/n && git commit -m x", "main"),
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
                   "it pushes to main/master; open a pull request instead",
                   "it removes core.hooksPath, which turns the commit checks off",
                   "it points core.hooksPath away from the hook pack, which turns the commit checks off",
                   "git init would turn a plain folder into a repo",
                   "A new repo is made with the new-repo skill", "a throwaway test repo belongs under the temp folder",
                   "It runs only on the owner's yes."):
        assert reason in ps1 and reason in py


PLAIN = "C:\\plain-folder-for-guard-test" if os.name == "nt" else "/srv/plain-folder-for-guard-test"


@pytest.mark.parametrize("cmd", [
    "git config core.hooksPath /dev/null",
    "git config --global core.hooksPath /srv/none",
    "git config --unset core.hooksPath",
    "git config --unset-all core.hookspath",
    "git config unset core.hooksPath",
    "git config set core.hooksPath /srv/none",
    'git config "core.hooksPath" "/dev/null"',
    "git status && git config core.hooksPath none",
])
def test_config_that_turns_the_commit_checks_off_is_denied(cmd):
    deny, _warn, ask = guard.find_git_safety_issues(cmd, "feat", cwd=PLAIN)
    assert "core.hooksPath" in deny and ask == ""


@pytest.mark.parametrize("cmd", [
    "git config core.hooksPath /c/projects/active/workstation/hooks/git",
    'git config core.hooksPath "$WS/hooks/git"',
    "git config core.hooksPath .githooks",
    "git config --get core.hooksPath",
    "git config core.hooksPath",
    "git config get core.hooksPath",
    "git config --list",
    "git config user.name x",
])
def test_config_that_keeps_the_commit_checks_is_allowed(cmd):
    assert guard.find_git_safety_issues(cmd, "feat", cwd=PLAIN) == ("", "", "")


def test_hooks_path_in_a_throwaway_place_is_left_alone(tmp_path):
    assert guard.find_git_safety_issues("git config core.hooksPath none", "feat", cwd=str(tmp_path))[0] == ""
    assert guard.find_git_safety_issues("git config --global core.hooksPath none", "feat", cwd=str(tmp_path))[0]


@pytest.mark.parametrize("cmd,word", [
    ("git init", "plain folder"),
    ("git init .", "plain folder"),
    ("git init -b main newthing", "newthing"),
    ("git init -q --initial-branch main", "plain folder"),
])
def test_git_init_in_a_plain_folder_asks(cmd, word):
    deny, warn, ask = guard.find_git_safety_issues(cmd, "feat", cwd=PLAIN)
    assert deny == "" and warn == "" and word in ask


def test_git_init_is_not_asked_in_a_throwaway_or_unknown_place(tmp_path):
    def ask(cmd, cwd=PLAIN):
        return guard.find_git_safety_issues(cmd, "feat", cwd=cwd)[2]
    assert ask("git init", str(tmp_path)) == ""
    assert ask('git init "%s"' % str(tmp_path / "x").replace("\\", "/")) == ""
    assert ask("git init", os.path.join(PLAIN, "_scratch", "try")) == ""
    assert ask('git init "$d"') == ""
    assert ask('d=$(mktemp -d); cd "$d"; git init -q') == ""
    assert ask("git -C $d init") == ""
    assert ask("git init", "") == ""
    assert ask("git status") == ""
    assert "plain folder" in ask('cd "%s" && git init' % PLAIN.replace("\\", "/"), str(tmp_path))
    if (ROOT / ".git").exists():
        assert ask("git init", str(ROOT)) == ""


def test_git_init_ask_has_both_shapes():
    out = guard.decide({"tool_name": "Bash", "cwd": PLAIN, "tool_input": {"command": "git init"}})
    assert out["permission"] == "ask"
    assert out["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert out["hookSpecificOutput"]["permissionDecisionReason"].endswith("It runs only on the owner's yes.")


def test_branch_is_read_from_the_folder_git_runs_in(tmp_path):
    main_repo, feat_repo = tmp_path / "on main", tmp_path / "on-feat"
    for repo, branch in ((main_repo, "main"), (feat_repo, "feat")):
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/" + branch], check=True)
        # A remote makes it a real repo; a temp repo with no remote is a throwaway (tested below).
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "https://example.invalid/r.git"], check=True)
    m, f = main_repo.as_posix(), feat_repo.as_posix()

    def deny(cmd, cwd):
        return guard.find_git_safety_issue(cmd, cwd=str(cwd), shell="bash")[0]

    assert deny(f'git -C "{m}" commit -m x', feat_repo)
    assert deny(f'cd "{m}" && git commit -m x', feat_repo)
    assert deny(f'(cd "{f}" && git status); git commit -m x', main_repo)
    assert not deny(f'git -C "{f}" commit -m x', main_repo)
    assert not deny(f'cd "{f}" && git commit -m x', main_repo)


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


def test_throwaway_temp_repo_allows_commit_and_push_on_main(tmp_path):
    """D-2026-12-18-throwaway-repos: a repo under the temp folder with no remote may commit and push on main."""
    repo = tmp_path / "scratch"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    assert guard.under_temp(str(repo))

    def deny(cmd):
        return guard.find_git_safety_issue(cmd, cwd=str(repo), shell="bash")[0]

    bare = (tmp_path / "bare.git").as_posix()
    assert not deny("git commit -m x")
    assert not deny("git push")
    assert not deny(f'git push "{bare}" main')
    assert deny("git push https://github.com/o/r.git main")
    assert deny("git push git@github.com:o/r.git")
    assert deny("git push --force")
    assert deny("git commit --no-verify -m x")
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "https://example.invalid/r.git"], check=True)
    assert deny("git commit -m x")
    assert deny("git push")


def test_repo_outside_temp_is_not_a_throwaway(tmp_path, monkeypatch):
    repo = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    monkeypatch.setattr(guard, "under_temp", lambda path: False)
    assert guard.find_git_safety_issue("git commit -m x", cwd=str(repo), shell="bash")[0]


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True)


def test_new_repo_starter_commit_and_first_push_of_main(tmp_path):
    """D-2026-12-19-new-repo-path: a repo with no commit yet whose remote has no branches may make its starter
    commit on main and push main once. Force pushes and hook skips stay denied."""
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    repo = tmp_path / "new"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(repo, "remote", "add", "origin", bare.as_posix())
    assert not guard.throwaway_repo(str(repo))

    def deny(cmd):
        return guard.find_git_safety_issue(cmd, cwd=str(repo), shell="bash")[0]

    assert not deny("git commit -m start")
    assert deny("git commit --no-verify -m start")
    assert deny("git commit -n -m start")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "start")
    # The starter commit exists: the next commit on main needs a feature branch.
    assert "make a feature branch" in deny("git commit -m second")
    # First push of main into the empty remote.
    assert not deny("git push -u origin main")
    assert not deny("git push")
    assert not deny("git push origin HEAD")
    assert not deny("git push origin HEAD:main")
    assert deny("git push --force -u origin main")
    assert deny("git push --force-with-lease origin main")
    assert deny("git push origin +main")
    assert deny("git push --no-verify origin main")
    assert deny("git push --all origin")
    assert deny("git push origin feat:main")
    _git(repo, "push", "-q", "origin", "main")
    # The remote has main now: every later push to main is denied.
    assert deny("git push origin main")
    assert deny("git push")


def test_unborn_repo_with_branches_on_the_remote_stays_denied(tmp_path):
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", str(seed)], check=True)
    _git(seed, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(seed, "commit", "-q", "--allow-empty", "-m", "x")
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(bare)], check=True)
    repo = tmp_path / "late"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(repo, "remote", "add", "origin", bare.as_posix())
    assert guard.find_git_safety_issue("git commit -m x", cwd=str(repo), shell="bash")[0]
    # An unreachable remote counts as not empty.
    _git(repo, "remote", "set-url", "origin", "https://example.invalid/r.git")
    assert guard.find_git_safety_issue("git commit -m x", cwd=str(repo), shell="bash")[0]
