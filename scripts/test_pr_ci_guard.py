"""Tests for hooks/pr-ci-guard.py and the pr-base-watch workflow template (D-2026-12-08-pr-ci-guard).

GitHub is faked: a small gh stand-in answers `gh api <path>` from a JSON fixture and logs every call. Temp git
repos only; nothing reaches the network.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "pr-ci-guard.py"
LAUNCHER = ROOT / "hooks" / "run-py.sh"
TEMPLATE = ROOT / "skills" / "git-checker" / "hooks" / "pr-base-watch.yml"
OWN_COPY = ROOT / ".github" / "workflows" / "pr-base-watch.yml"

def load_guard():
    spec = importlib.util.spec_from_file_location("pr_ci_guard", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FAKE_GH = textwrap.dedent('''
    import json, os, subprocess, sys
    args = sys.argv[1:]
    assert args and args[0] == "api", args
    method, path, jq, fields, i = "GET", None, None, [], 1
    while i < len(args):
        a = args[i]
        if a in ("-H", "-X", "--jq", "-f", "-F", "--method"):
            v = args[i + 1]
            if a in ("-X", "--method"): method = v
            elif a == "--jq": jq = v
            elif a in ("-f", "-F"): fields.append(v)
            i += 2
            continue
        path = a
        i += 1
    with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"method": method, "path": path, "fields": fields}) + "\\n")
    fixture = json.load(open(os.environ["FAKE_GH_FIXTURE"], encoding="utf-8"))
    key = path if method == "GET" else method + " " + path
    if key not in fixture:
        sys.stderr.write("gh: Not Found (HTTP 404)\\n")
        sys.exit(1)
    body = json.dumps(fixture[key])
    if jq:
        out = subprocess.run(["jq", "-r", jq], input=body, capture_output=True, text=True)
        sys.stdout.write(out.stdout)
        sys.exit(out.returncode)
    sys.stdout.write(body)
''')

O, R, N, SHA, BR = "acme", "widget", 7, "a" * 40, "feat/x"


def pr_fixture(*, checks=(("test", "completed", "success"),), statuses=(), mergeable=True, behind=0,
               base="main", state="open"):
    pre = f"repos/{O}/{R}"
    return {
        f"{pre}/pulls?state=open&head={O}:feat%2Fx&per_page=5": [{"number": N}] if state == "open" else [],
        f"{pre}/pulls/{N}": {
            "state": state, "number": N, "mergeable": mergeable,
            "mergeable_state": "dirty" if mergeable is False else "clean",
            "html_url": f"https://github.com/{O}/{R}/pull/{N}",
            "head": {"sha": SHA, "ref": BR}, "base": {"ref": base},
        },
        f"{pre}/commits/{SHA}/check-runs?per_page=100": {"check_runs": [
            {"name": n, "status": s, "conclusion": c if s == "completed" else None} for n, s, c in checks]},
        f"{pre}/commits/{SHA}/status": {"statuses": [{"context": n, "state": s} for n, s in statuses]},
        f"{pre}/compare/{base}...{SHA}": {"behind_by": behind},
    }


class GuardBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="prguard-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.fake = self.tmp / "fake_gh.py"
        self.fake.write_text(FAKE_GH, encoding="utf-8")
        self.log = self.tmp / "gh.log"
        self.fixture = self.tmp / "fixture.json"
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self._git("init", "-q", "-b", "main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        self._git("commit", "-q", "--allow-empty", "-m", "init")
        self._git("remote", "add", "origin", f"https://github.com/{O}/{R}.git")
        self._git("checkout", "-q", "-b", BR)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("WORKSTATION_PR_GUARD", "CURSOR_", "CLAUDE_CODE_PROJECTS_SESSION",
                                         "CLAUDE_CODE_REMOTE"))}
        self.env.update({
            "WORKSTATION_PR_GUARD_GH": str(self.fake), "FAKE_GH_LOG": str(self.log),
            "FAKE_GH_FIXTURE": str(self.fixture), "WORKSTATION_PR_GUARD_STATE_DIR": str(self.tmp / "state"),
            "WORKSTATION_PR_GUARD_RETRY_SECONDS": "0",
        })

    def _git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def set_fixture(self, data):
        self.fixture.write_text(json.dumps(data), encoding="utf-8")

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines() if x.strip()]

    def run_hook(self, mode, payload, env=None):
        e = dict(self.env, **(env or {}))
        p = subprocess.run([sys.executable, str(HOOK), mode], input=json.dumps(payload), capture_output=True,
                           text=True, env=e, timeout=60)
        return p.returncode, p.stdout.strip(), p.stderr.strip()

    def stop(self, session="s1", **extra):
        payload = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "Stop", **extra}
        return self.run_hook("stop", payload)

    PUSHED = f"To https://github.com/{O}/{R}.git\n * [new branch]      {BR} -> {BR}\n"

    def session_log(self, command="git push -u origin feat/x", output=None, cwd="", name="Bash", data=None):
        """A transcript with one tool call and its result; by default a push of the PR branch to the test repo."""
        path = self.tmp / f"log{len(list(self.tmp.glob('log*.jsonl')))}.jsonl"
        use = {"cwd": cwd, "message": {"content": [{"type": "tool_use", "id": "p1", "name": name,
                                                    "input": data if data is not None else {"command": command}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "p1",
                                           "content": self.PUSHED if output is None else output}]}}
        path.write_text(json.dumps(use) + "\n" + json.dumps(result) + "\n", encoding="utf-8")
        return str(path)


class StopMode(GuardBase):
    def test_green_up_to_date_pr_stops_quietly(self):
        self.set_fixture(pr_fixture())
        self.assertEqual(self.stop(), (0, "", ""))

    def test_failing_check_blocks_with_its_name(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"), ("lint", "completed", "success"))))
        code, out, _ = self.stop()
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIn("unit (failure)", data["reason"])
        self.assertNotIn("lint", data["reason"])

    def test_timed_out_check_and_failed_status_block(self):
        self.set_fixture(pr_fixture(checks=(("pdf", "completed", "timed_out"),), statuses=(("ci/legacy", "error"),)))
        reason = json.loads(self.stop()[1])["reason"]
        self.assertIn("pdf (timed_out)", reason)
        self.assertIn("ci/legacy (error)", reason)

    def test_conflict_blocks_with_merge_steps(self):
        self.set_fixture(pr_fixture(mergeable=False, behind=2))
        reason = json.loads(self.stop()[1])["reason"]
        self.assertIn("Merge conflict with main", reason)
        self.assertNotIn("update-branch", reason)

    def test_base_moved_blocks_green_pr(self):
        self.set_fixture(pr_fixture(behind=3))
        reason = json.loads(self.stop()[1])["reason"]
        self.assertIn("main moved 3 commit(s)", reason)
        self.assertIn(f"pulls/{N}/update-branch", reason)

    def test_pending_checks_do_not_block(self):
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),), statuses=(("ci", "pending"),)))
        self.assertEqual(self.stop(), (0, "", ""))

    def test_block_limit_then_one_notice_then_quiet(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        for _ in range(3):
            self.assertEqual(json.loads(self.stop()[1])["decision"], "block")
        notice = json.loads(self.stop()[1])
        self.assertNotIn("decision", notice)
        self.assertIn("after 3 tries", notice["systemMessage"])
        self.assertEqual(self.stop(), (0, "", ""))
        # another session gets its own count
        self.assertEqual(json.loads(self.stop(session="s2")[1])["decision"], "block")

    def test_new_head_or_new_base_move_resets_the_limit(self):
        self.set_fixture(pr_fixture(behind=1))
        for _ in range(3):
            self.stop()
        self.set_fixture(pr_fixture(behind=2))
        self.assertEqual(json.loads(self.stop()[1])["decision"], "block")

    def test_no_open_pr_or_unreachable_repo_is_quiet(self):
        self.set_fixture(pr_fixture(state="closed"))
        self.assertEqual(self.stop(), (0, "", ""))
        self.set_fixture({})  # every gh call fails (404)
        self.assertEqual(self.stop(), (0, "", ""))

    def test_trunk_branch_makes_no_github_calls(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        self._git("checkout", "-q", "main")
        self.assertEqual(self.stop(), (0, "", ""))
        self.assertEqual(self.calls(), [])

    def test_cwd_above_repos_scans_the_child_repo_it_pushed_to(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        payload = {"session_id": "s1", "cwd": str(self.tmp), "hook_event_name": "Stop",
                   "transcript_path": self.session_log()}
        self.assertEqual(json.loads(self.run_hook("stop", payload)[1])["decision"], "block")

    def test_cwd_above_repos_has_no_repo_cap(self):
        # A projects root holds dozens of repos; the one with the PR sorts after ten others.
        for i in range(12):
            d = self.tmp / f"a{i:02d}"
            d.mkdir()
            subprocess.run(["git", "-C", str(d), "init", "-q", "-b", "main"], check=True, capture_output=True)
        self.repo.rename(self.tmp / "zz-repo")
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        payload = {"session_id": "s1", "cwd": str(self.tmp), "hook_event_name": "Stop",
                   "transcript_path": self.session_log()}
        self.assertEqual(json.loads(self.run_hook("stop", payload)[1])["decision"], "block")

    def test_pr_branch_in_a_worktree_is_checked(self):
        # The main checkout sits on main; the PR branch is checked out in a worktree outside the projects root,
        # and this session pushed it from there.
        self._git("checkout", "-q", "main")
        wt = self.tmp / "elsewhere" / "wt"
        self._git("worktree", "add", "-q", str(wt), BR)
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        log = self.session_log(command="git push origin feat/x 2>&1 | tail -1",
                               output=f"   1234567..89abcde  {BR} -> {BR}\n", cwd=str(wt))
        self.assertEqual(json.loads(self.stop(transcript_path=log)[1])["decision"], "block")
        root = {"session_id": "s2", "cwd": str(self.tmp), "hook_event_name": "Stop", "transcript_path": log}
        self.assertEqual(json.loads(self.run_hook("stop", root)[1])["decision"], "block")

    def test_push_from_a_folder_recorded_under_another_spelling_still_counts(self):
        # A session can record its folder through a link or a Windows short name (RUNNER~1) while git prints the
        # long real path: the same folder must still match.
        self._git("checkout", "-q", "main")
        wt = self.tmp / "elsewhere" / "wt"
        self._git("worktree", "add", "-q", str(wt), BR)
        link = self.tmp / "elsewhere" / "link"
        try:
            os.symlink(wt, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no folder links on this machine")
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        log = self.session_log(command="git push 2>&1 | tail -1", output=f"   1234567..89abcde  {BR} -> {BR}\n",
                               cwd=str(link))
        root = {"session_id": "s1", "cwd": str(self.tmp), "hook_event_name": "Stop", "transcript_path": log}
        self.assertEqual(json.loads(self.run_hook("stop", root)[1])["decision"], "block")

    def test_spent_time_budget_makes_no_github_calls(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        payload = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "Stop"}
        self.assertEqual(self.run_hook("stop", payload, {"WORKSTATION_PR_GUARD_BUDGET": "-1"}), (0, "", ""))
        self.assertEqual(self.calls(), [])

    def test_cursor_gets_followup_message(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        payload = {"conversation_id": "c1", "cwd": str(self.repo), "loop_count": 0}
        data = json.loads(self.run_hook("stop", payload)[1])
        self.assertIn("unit (failure)", data["followup_message"])

    def test_off_switch(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        code, out, _ = self.run_hook("stop", {"session_id": "s", "cwd": str(self.repo)},
                                     env={"WORKSTATION_PR_GUARD": "off"})
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(self.calls(), [])

    def test_missing_gh_is_quiet(self):
        code, out, _ = self.run_hook("stop", {"cwd": str(self.repo)},
                                     env={"WORKSTATION_PR_GUARD_GH": str(self.tmp / "no-such-gh")})
        self.assertEqual((code, out), (0, ""))


class MergeMode(GuardBase):
    def merge(self, command=None, tool="Bash", tool_input=None):
        payload = {"cwd": str(self.repo), "hook_event_name": "PreToolUse", "tool_name": tool,
                   "tool_input": tool_input if tool_input is not None else {"command": command}}
        return self.run_hook("merge", payload)

    def test_api_merge_of_green_current_pr_passes(self):
        self.set_fixture(pr_fixture())
        code, _, err = self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge -f merge_method=squash")
        self.assertEqual((code, err), (0, ""))

    def test_api_merge_blocked_when_base_moved(self):
        self.set_fixture(pr_fixture(behind=1))
        code, _, err = self.merge(f"gh api --method PUT repos/{O}/{R}/pulls/{N}/merge -f sha={SHA}")
        self.assertEqual(code, 2)
        self.assertIn("merge blocked", err)
        self.assertIn("update-branch", err)

    def test_merge_blocked_while_checks_pending(self):
        self.set_fixture(pr_fixture(checks=(("unit", "queued", None),)))
        code, _, err = self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge")
        self.assertEqual(code, 2)
        self.assertIn("Checks still running: unit", err)

    def test_merge_blocked_when_ci_never_started(self):
        fx = pr_fixture(checks=())
        fx[f"repos/{O}/{R}/commits/main/check-runs?per_page=1"] = {"total_count": 3, "check_runs": [{"name": "t"}]}
        self.set_fixture(fx)
        code, _, err = self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge")
        self.assertEqual(code, 2)
        self.assertIn("No check has started", err)

    def test_merge_blocked_while_a_workflow_is_still_queued(self):
        data = pr_fixture()  # the checks that exist all passed, but a workflow has not started its jobs yet
        data[f"repos/{O}/{R}/actions/runs?head_sha={SHA}&per_page=100"] = {"workflow_runs": [
            {"name": "repo-tests", "status": "queued", "conclusion": None, "created_at": "2099-01-01T00:00:00Z"}]}
        self.set_fixture(data)
        command = f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge -f merge_method=merge"
        code, _, err = self.merge(command)
        self.assertEqual(code, 2)
        self.assertIn("workflow repo-tests (queued)", err)
        data[f"repos/{O}/{R}/actions/runs?head_sha={SHA}&per_page=100"]["workflow_runs"][0].update(
            status="completed", conclusion="success")
        self.set_fixture(data)
        self.assertEqual(self.merge(command), (0, "", ""))

    def test_repo_without_ci_can_merge(self):
        self.set_fixture(pr_fixture(checks=()))
        self.assertEqual(self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge")[0], 0)

    def test_stuck_check_is_named(self):
        fx = pr_fixture(checks=(("slow", "in_progress", None),))
        fx[f"repos/{O}/{R}/commits/{SHA}/check-runs?per_page=100"]["check_runs"][0]["started_at"] = \
            "2020-01-01T00:00:00Z"
        self.set_fixture(fx)
        code, _, err = self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge")
        self.assertEqual(code, 2)
        self.assertIn("Not finished after a long wait: slow", err)

    def test_turning_on_auto_merge_is_checked_like_a_merge(self):
        self.set_fixture(pr_fixture(checks=(("unit", "queued", None),)))
        code, _, err = self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/ccr/auto_merge -f merge_method=squash")
        self.assertEqual(code, 2)
        self.assertIn("Checks still running: unit", err)

    def test_pr_number_in_a_variable_is_blocked(self):
        self.set_fixture(pr_fixture())
        for command in (f"gh api -X PUT repos/{O}/{R}/pulls/$N/merge",
                        f"for n in 1 2; do gh api -X PUT repos/{O}/{R}/pulls/${{n}}/merge; done"):
            code, _, err = self.merge(command)
            self.assertEqual(code, 2, command)
            self.assertIn("shell variable", err)

    def test_read_only_merge_endpoint_is_not_checked(self):
        self.set_fixture(pr_fixture(behind=1))
        self.assertEqual(self.merge(f"gh api repos/{O}/{R}/pulls/{N}/merge")[0], 0)
        self.assertEqual(self.merge(f"gh api -X PUT repos/{O}/{R}/pulls/{N}/update-branch")[0], 0)
        self.assertEqual(self.calls(), [])

    def test_gh_pr_merge_uses_cwd_repo_and_branch(self):
        self.set_fixture(pr_fixture(mergeable=False))
        code, _, err = self.merge("gh pr merge --squash")
        self.assertEqual(code, 2)
        self.assertIn("Merge conflict", err)
        code, _, _ = self.merge(f"gh pr merge {N} -R {O}/{R} --squash")
        self.assertEqual(code, 2)

    def test_a_mention_of_merge_is_not_a_merge(self):
        guard = load_guard()
        for command in ('git commit -m "docs: run gh pr merge later"', 'grep -rn "gh pr merge" docs/',
                        "echo gh pr merge"):
            self.assertEqual(guard.merge_targets({"tool_name": "Bash", "tool_input": {"command": command}}), [],
                             command)

    def test_repo_option_before_pr_merge_is_a_merge(self):
        guard = load_guard()
        for command, want in ((f"gh -R {O}/{R} pr merge {N}", (O, R, N)), (f"gh.exe pr merge {N}", ("", "", N))):
            got = guard.merge_targets({"tool_name": "PowerShell", "tool_input": {"command": command}})
            self.assertEqual(got, [want], command)

    def test_github_mcp_merge_tool(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        code, _, err = self.merge(tool="mcp__github__merge_pull_request",
                                  tool_input={"owner": O, "repo": R, "pullNumber": N})
        self.assertEqual(code, 2)
        self.assertIn("unit (failure)", err)

    def test_other_commands_make_no_calls(self):
        self.set_fixture(pr_fixture(behind=1))
        self.assertEqual(self.merge("git merge origin/main")[0], 0)
        self.assertEqual(self.calls(), [])


@unittest.skipUnless(shutil.which("sh") and os.name != "nt", "needs a POSIX sh")
class Launcher(GuardBase):
    def test_launcher_passes_stdin_stdout(self):
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        payload = json.dumps({"session_id": "L", "cwd": str(self.repo)})
        p = subprocess.run(["sh", str(LAUNCHER), str(HOOK), "stop"], input=payload, capture_output=True,
                           text=True, env=self.env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["decision"], "block")

    def test_launcher_without_python_is_silent(self):
        empty = self.tmp / "emptybin"
        empty.mkdir()
        sh = shutil.which("sh")
        p = subprocess.run([sh, str(LAUNCHER), str(HOOK), "stop"], input="{}", capture_output=True, text=True,
                           env={"PATH": str(empty)}, timeout=30)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


class Wiring(unittest.TestCase):
    def test_hooks_json_runs_guard_on_stop_and_merge(self):
        claude = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        stop = [h["command"] for g in claude["Stop"] for h in g["hooks"] if "pr-ci-guard.py" in h["command"]]
        self.assertEqual(len(stop), 1)
        self.assertIn("run-py.sh", stop[0])
        self.assertTrue(stop[0].endswith(" stop"))
        pre = [(g.get("matcher"), h["command"]) for g in claude["PreToolUse"] for h in g["hooks"]
               if "pr-ci-guard.py" in h["command"]]
        self.assertEqual(len(pre), 1)
        self.assertIn("Bash", pre[0][0])
        self.assertTrue(pre[0][1].endswith(" merge"))
        import re as _re  # the same hook notes watch calls, so a session with no transcript can show them
        for tool in ("mcp__claude-code-remote__subscribe_pr_activity", "mcp__ccd_pr__set_monitor",
                     "mcp__claude-code-remote__send_later", "mcp__github__merge_pull_request", "Bash"):
            self.assertTrue(_re.search(pre[0][0], tool), tool)
        self.assertFalse(_re.search(pre[0][0], "Read"))
        cursor = json.loads((ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))["hooks"]
        cstop = [h for h in cursor["stop"] if "pr-ci-guard.py" in h["command"]]
        self.assertEqual(len(cstop), 1)
        self.assertTrue(cstop[0]["command"].endswith(" stop"))
        cpre = [h for h in cursor["preToolUse"] if "pr-ci-guard.py" in h["command"]]
        self.assertEqual(len(cpre), 1)
        self.assertTrue(cpre[0]["command"].endswith(" merge"))
        self.assertIn("Shell", cpre[0]["matcher"])

    def test_workflow_copy_matches_template(self):
        self.assertEqual(OWN_COPY.read_bytes(), TEMPLATE.read_bytes())


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq") and os.name != "nt", "needs bash and jq")
class BaseWatchWorkflow(GuardBase):
    """Runs the template's shell step against the fake gh (sleep removed)."""

    def run_step(self, fixture, head_pattern=""):
        import yaml  # dev dependency (pyproject); CI has it
        step = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))["jobs"]["watch"]["steps"][0]
        script = step["run"].replace("sleep 20", "true").replace("sleep 10", "true")
        bindir = self.tmp / "bin"
        bindir.mkdir(exist_ok=True)
        gh = bindir / "gh"
        gh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.fake}" "$@"\n', encoding="utf-8")
        gh.chmod(0o755)
        self.set_fixture(fixture)
        env = dict(self.env, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", REPO=f"{O}/{R}", BASE="main",
                   NEW_SHA="b" * 40, HEAD_PATTERN=head_pattern)
        work = self.tmp / "work"
        work.mkdir(exist_ok=True)
        p = subprocess.run(["bash", "-c", script], cwd=work, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [c for c in self.calls() if c["method"] == "POST"]

    def base_fixture(self, **kw):
        fx = pr_fixture(**kw)
        fx[f"repos/{O}/{R}/pulls?state=open&base=main&per_page=100"] = [{"number": N, "head": {"ref": BR}}]
        fx[f"repos/{O}/{R}/issues/{N}/comments?per_page=100"] = []
        fx[f"POST repos/{O}/{R}/issues/{N}/comments"] = {"id": 1}
        return fx

    def test_behind_pr_gets_one_comment(self):
        posts = self.run_step(self.base_fixture(behind=2))
        self.assertEqual(len(posts), 1)
        body = posts[0]["fields"][0]
        self.assertIn(f"<!-- pr-base-watch:behind:{SHA} -->", body)
        self.assertIn("update-branch", body)

    def test_conflict_comment(self):
        posts = self.run_step(self.base_fixture(mergeable=False, behind=1))
        self.assertIn(f"pr-base-watch:conflict:{SHA}", posts[0]["fields"][0])

    def test_up_to_date_pr_gets_nothing(self):
        self.assertEqual(self.run_step(self.base_fixture()), [])

    def test_existing_marker_is_not_repeated(self):
        fx = self.base_fixture(behind=2)
        fx[f"repos/{O}/{R}/issues/{N}/comments?per_page=100"] = [{"body": f"<!-- pr-base-watch:behind:{SHA} -->"}]
        self.assertEqual(self.run_step(fx), [])

    def test_head_pattern_skips_other_branches(self):
        self.assertEqual(self.run_step(self.base_fixture(behind=2), head_pattern="^claude/"), [])


class IntegrationMode(GuardBase):
    def profile(self, where=None):
        folder = self.repo / where if where else self.repo
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "repo-profile.json").write_text(json.dumps({
            "version": 1, "stores": ["code"], "branch_mode": "integration",
            "integration_branch": BR, "base_branch": "main"}), encoding="utf-8")

    def test_stop_checks_the_shared_pr_from_any_branch(self):
        self.profile()
        self._git("checkout", "-q", "main")
        self.set_fixture(pr_fixture(behind=2))
        reason = json.loads(self.stop()[1])["reason"]
        self.assertIn("integration PR", reason)
        self.assertIn("never a rebase", reason)

    def test_profile_in_state_subfolder(self):
        self.profile("docs/module")
        self._git("config", "workstation.stateDir", "docs/module")
        self._git("checkout", "-q", "main")
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        self.assertEqual(json.loads(self.stop()[1])["decision"], "block")

    def test_short_lived_profile_keeps_trunk_quiet(self):
        (self.repo / "repo-profile.json").write_text(json.dumps({"branch_mode": "short-lived"}), encoding="utf-8")
        self._git("checkout", "-q", "main")
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        self.assertEqual(self.stop(), (0, "", ""))

    def test_squash_merge_of_integration_pr_is_blocked(self):
        self.profile()
        self.set_fixture(pr_fixture())
        cmd = f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge -f merge_method=squash"
        payload = {"cwd": str(self.repo), "tool_name": "Bash", "tool_input": {"command": cmd}}
        code, _, err = self.run_hook("merge", payload)
        self.assertEqual(code, 2)
        self.assertIn("merge commit", err)
        payload["tool_input"]["command"] = cmd.replace("squash", "merge")
        self.assertEqual(self.run_hook("merge", payload)[0], 0)

    def test_squash_of_a_normal_pr_is_fine(self):
        self.set_fixture(pr_fixture())
        payload = {"cwd": str(self.repo), "tool_name": "Bash",
                   "tool_input": {"command": f"gh pr merge {N} --squash"}}
        self.assertEqual(self.run_hook("merge", payload)[0], 0)


if __name__ == "__main__":
    unittest.main()


class MergeWhenGreen(GuardBase):
    """Stop scan, PRs this session opened: green and still open, or opened and not watched (D-2026-12-22-merge-when-green)."""

    def transcript(self, *extra):
        path = self.tmp / "sess.jsonl"
        use = {"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                        "input": {"command": "gh pr create --fill"}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                           "content": f"https://github.com/{O}/{R}/pull/{N}\n"}]}}
        calls = [{"message": {"content": [{"type": "tool_use", "id": f"w{i}", "name": name, "input": data}]}}
                 for i, (name, data) in enumerate(extra)]
        path.write_text("\n".join(json.dumps(x) for x in (use, result, *calls)) + "\n", encoding="utf-8")
        return str(path)

    WATCH = ("mcp__claude-code-remote__subscribe_pr_activity", {"owner": O, "repo": R, "pullNumber": N})

    def profile(self, rung=3, **more):
        (self.repo / "repo-profile.json").write_text(json.dumps(
            {"branch_mode": "short-lived", "autopilot": {"trust_rung": rung}, **more}), encoding="utf-8")

    def reason(self, **kw):
        code, out, _ = self.stop(**kw)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def test_green_unmerged_pr_is_held_once(self):
        self.profile()
        self.set_fixture(pr_fixture())
        reason = self.reason(transcript_path=self.transcript(self.WATCH))
        self.assertIn("Every check has passed on the current base", reason)
        self.assertIn("Merge it now", reason)
        self.assertIn("One thing is left", reason)
        self.assertNotIn("stops asking after", reason)
        self.assertEqual(self.stop(transcript_path=self.transcript(self.WATCH)), (0, "", ""))  # asked once

    def test_green_pr_is_quiet_when_the_repo_keeps_merges_for_the_owner(self):
        self.set_fixture(pr_fixture())
        for rung in (1, 2):
            self.profile(rung)
            self.assertEqual(self.stop(session=f"r{rung}", transcript_path=self.transcript(self.WATCH)), (0, "", ""))
        (self.repo / "repo-profile.json").unlink()  # no profile at all: unknown repo, never push a merge
        self.assertEqual(self.stop(session="none", transcript_path=self.transcript(self.WATCH)), (0, "", ""))

    def test_green_pr_is_quiet_while_github_still_needs_something(self):
        self.profile()
        for i, change in enumerate(({"mergeable_state": "blocked"}, {"mergeable_state": "unstable"}, {"draft": True})):
            data = pr_fixture()
            data[f"repos/{O}/{R}/pulls/{N}"].update(change)
            self.set_fixture(data)
            self.assertEqual(self.stop(session=f"g{i}", transcript_path=self.transcript(self.WATCH)), (0, "", ""))

    def test_running_checks_and_no_checks_are_not_green(self):
        self.profile()
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),)))
        self.assertEqual(self.stop(transcript_path=self.transcript(self.WATCH)), (0, "", ""))
        self.set_fixture(pr_fixture(checks=()))
        self.assertEqual(self.stop(session="s2", transcript_path=self.transcript(self.WATCH)), (0, "", ""))

    def test_shared_integration_pr_is_not_pushed_to_merge(self):
        self.profile(branch_mode="integration", integration_branch=BR, base_branch="main")
        self.set_fixture(pr_fixture())
        self.assertEqual(self.stop(transcript_path=self.transcript(self.WATCH)), (0, "", ""))

    def test_a_pr_found_only_by_its_branch_is_never_pushed_to_merge(self):
        self.profile()
        self.set_fixture(pr_fixture())
        self.assertEqual(self.stop(), (0, "", ""))  # no transcript: this session did not open it

    def test_new_push_that_goes_green_is_asked_again(self):
        self.profile()
        self.set_fixture(pr_fixture())
        self.assertIn("Merge it now", self.reason(transcript_path=self.transcript(self.WATCH)))
        data = json.loads(json.dumps(pr_fixture()).replace(SHA, "c" * 40))
        self.set_fixture(data)
        self.assertIn("Merge it now", self.reason(transcript_path=self.transcript(self.WATCH)))

    def test_unwatched_pr_is_held_once(self):
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),)))
        reason = self.reason(transcript_path=self.transcript())
        self.assertIn("nothing in this session watches it", reason)
        self.assertIn("subscribe_pr_activity", reason)
        self.assertNotIn("Merge it now", reason)
        data = json.loads(json.dumps(pr_fixture(checks=(("unit", "in_progress", None),))).replace(SHA, "c" * 40))
        self.set_fixture(data)  # a later push does not ask again
        self.assertEqual(self.stop(transcript_path=self.transcript()), (0, "", ""))

    def test_watch_calls_that_count(self):
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),)))
        ways = (self.WATCH,
                ("mcp__ccd_session__set_monitor", {"auto_fix": True}),
                ("mcp__claude-code-remote__send_later", {"message": f"check https://github.com/{O}/{R}/pull/{N}"}),
                ("CronCreate", {"prompt": f"look at PR #{N}"}))
        for i, way in enumerate(ways):
            self.assertEqual(self.stop(session=f"w{i}", transcript_path=self.transcript(way)), (0, "", ""), way[0])

    def test_watch_calls_that_do_not_count(self):
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),)))
        ways = (("mcp__claude-code-remote__subscribe_pr_activity", {"owner": O, "repo": R, "pullNumber": N * 10 + 1}),
                ("mcp__claude-code-remote__send_later", {"message": "check the weather"}),
                ("Bash", {"command": f"echo subscribe_pr_activity {N}"}))
        for i, way in enumerate(ways):
            self.assertIn("nothing in this session watches it",
                          self.reason(session=f"n{i}", transcript_path=self.transcript(way)), way[0])

    def test_green_pr_asks_for_the_merge_not_the_watch(self):
        self.profile()
        self.set_fixture(pr_fixture())
        reason = self.reason(transcript_path=self.transcript())
        self.assertIn("Merge it now", reason)
        self.assertNotIn("nothing in this session watches it", reason)

    def test_failing_pr_keeps_the_usual_block(self):
        self.profile()
        self.set_fixture(pr_fixture(checks=(("unit", "completed", "failure"),)))
        reason = self.reason(transcript_path=self.transcript())
        self.assertIn("Failing checks: unit", reason)
        self.assertIn("stops asking after 3 tries", reason)
        self.assertNotIn("Merge it now", reason)

    def queued(self, data, status="queued", created="2099-01-01T00:00:00Z"):
        data[f"repos/{O}/{R}/actions/runs?head_sha={SHA}&per_page=100"] = {"workflow_runs": [
            {"name": "repo-tests", "status": status, "conclusion": None, "created_at": created},
            {"name": "state-check", "status": "completed", "conclusion": "success", "created_at": created}]}
        return data

    def test_queued_workflow_with_no_checks_yet_is_not_green(self):
        self.profile()
        self.set_fixture(self.queued(pr_fixture()))  # every visible check passed; the test workflow has not started
        self.assertEqual(self.stop(transcript_path=self.transcript(self.WATCH)), (0, "", ""))

    def test_missing_transcript_file_asks_nothing(self):
        self.profile()
        self.set_fixture(pr_fixture())
        self.assertEqual(self.stop(transcript_path=str(self.tmp / "gone.jsonl")), (0, "", ""))


class ProjectSession(GuardBase):
    """A claude.ai project session keeps no transcript: the checked-out branch's PR is its own, and watch calls are
    noted by the merge hook (D-2026-12-22-guard-own-record)."""

    PROJECT = {"CLAUDE_CODE_PROJECTS_SESSION": "1"}
    SUBSCRIBE = "mcp__claude-code-remote__subscribe_pr_activity"

    def profile(self, rung=3):
        (self.repo / "repo-profile.json").write_text(json.dumps(
            {"branch_mode": "short-lived", "autopilot": {"trust_rung": rung}}), encoding="utf-8")

    def stop_reason(self, session="p1", env=None):
        payload = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "Stop"}
        code, out, _ = self.run_hook("stop", payload, env=self.PROJECT if env is None else env)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def note(self, tool, data, session="p1"):
        payload = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "PreToolUse",
                   "tool_name": tool, "tool_input": data}
        self.assertEqual(self.run_hook("merge", payload, env=self.PROJECT), (0, "", ""))

    def test_green_pr_of_the_checked_out_branch_is_held_once(self):
        self.profile()
        self.set_fixture(pr_fixture())
        self.assertIn("Merge it now", self.stop_reason())
        self.assertEqual(self.stop_reason(), "")
        self.assertEqual(self.stop_reason(session="other", env={}), "")  # not a project session: not its own PR

    def test_unwatched_until_the_watch_call_is_noted(self):
        self.set_fixture(pr_fixture(checks=(("unit", "in_progress", None),)))
        self.assertIn("nothing in this session watches it", self.stop_reason())
        self.note(self.SUBSCRIBE, {"owner": O, "repo": R, "pullNumber": N}, session="p2")
        self.assertEqual(self.stop_reason(session="p2"), "")
        self.note("mcp__ccd_pr__set_monitor", {"auto_fix": True}, session="p3")
        self.assertEqual(self.stop_reason(session="p3"), "")
        self.note(self.SUBSCRIBE, {"owner": O, "repo": R, "pullNumber": N + 1}, session="p4")  # another PR
        self.assertIn("nothing in this session watches it", self.stop_reason(session="p4"))

    def test_merged_branch_left_behind_is_held(self):
        data = pr_fixture(state="closed")
        pr = data[f"repos/{O}/{R}/pulls/{N}"]
        pr["merged_at"] = "2026-12-22T10:00:00Z"
        pr["head"] = {"sha": SHA, "ref": BR, "repo": {"full_name": f"{O}/{R}"}}
        closed = f"repos/{O}/{R}/pulls?state=closed&head={O}:feat%2Fx&sort=updated&direction=desc&per_page=1"
        data[closed] = [{"number": N, "merged_at": "2026-12-22T10:00:00Z"}]
        data[f"repos/{O}/{R}/git/ref/heads/{BR}"] = {"object": {"sha": SHA}}
        self.set_fixture(data)
        reason = self.stop_reason()
        self.assertIn("close-out is not finished", reason)
        self.assertIn(f"its branch {BR} is still on GitHub", reason)
        self.assertEqual(self.stop_reason(session="other", env={}), "")  # elsewhere only the transcript's PRs count
        del data[f"repos/{O}/{R}/git/ref/heads/{BR}"]  # branch deleted: quiet
        self.set_fixture(data)
        self.assertEqual(self.stop_reason(session="p5"), "")
        data[closed] = [{"number": N, "merged_at": None}]  # closed without merging: not a leftover
        self.set_fixture(data)
        self.assertEqual(self.stop_reason(session="p6"), "")

    def test_watch_note_never_blocks_a_call(self):
        self.note("mcp__claude-code-remote__send_later", {"message": "check PR 7 later"})
        state = json.loads(next((self.tmp / "state").glob("*.json")).read_text(encoding="utf-8"))
        self.assertIn("7", state["watched"])


class OwnPrsOnly(GuardBase):
    """Stop scan: a checked-out branch alone does not make its PR the session's (D-2026-12-23-guard-own-prs-only).
    The report: a session started in the projects root was told it owned PRs of repos it never touched."""

    RED = (("unit", "completed", "failure"),)

    def above(self, session="s1", env=None, **extra):
        payload = {"session_id": session, "cwd": str(self.tmp), "hook_event_name": "Stop", **extra}
        code, out, _ = self.run_hook("stop", payload, env=env)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def inside(self, session="s1", **extra):
        code, out, _ = self.stop(session=session, **extra)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def test_folder_of_repos_the_session_never_touched_is_quiet(self):
        for fixture in (pr_fixture(checks=self.RED), pr_fixture(behind=3), pr_fixture(mergeable=False)):
            self.set_fixture(fixture)
            log = self.session_log(command="ls", output="repo\n")
            self.assertEqual(self.above(transcript_path=log), "")
        self.assertEqual(self.calls(), [])  # nothing of its own there: no GitHub lookup at all

    def test_folder_of_repos_with_no_transcript_is_quiet(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        self.assertEqual(self.above(), "")
        self.assertEqual(self.above(session="s2", transcript_path=str(self.tmp / "gone.jsonl")), "")
        self.assertEqual(self.calls(), [])

    def test_push_shown_by_its_output_makes_the_pr_its_own(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        reason = self.above(transcript_path=self.session_log(command="cd repo && git push -u origin HEAD"))
        self.assertIn("you own this PR", reason)
        self.assertIn("unit (failure)", reason)

    def test_push_of_the_same_branch_name_to_another_repo_does_not_count(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        other = f"To https://github.com/{O}/other.git\n   1234567..89abcde  {BR} -> {BR}\n"
        self.assertEqual(self.above(transcript_path=self.session_log(output=other)), "")

    def test_push_whose_output_names_no_repo_is_placed_by_its_folder(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        line = f"   1234567..89abcde  {BR} -> {BR}\n"
        short = "git push origin feat/x 2>&1 | tail -1"
        self.assertEqual(self.above(transcript_path=self.session_log(command=short, output=line)), "")
        self.assertEqual(self.above(session="s2", transcript_path=self.session_log(
            command=short, output=line, cwd=str(self.tmp / "elsewhere"))), "")
        self.assertIn("you own", self.above(session="s3", transcript_path=self.session_log(
            command=short, output=line, cwd=str(self.repo))))
        self.assertIn("you own", self.above(session="s4", transcript_path=self.session_log(
            command=f'git -C "{self.repo}" push origin feat/x -q', output="")))
        self.assertIn("you own", self.above(session="s5", transcript_path=self.session_log(
            command="cd repo; git push origin feat/x", output="Everything up-to-date\n", name="PowerShell")))

    def test_fetch_output_and_a_stash_are_not_pushes(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        fetched = f"From https://github.com/{O}/{R}\n   1234567..89abcde  {BR} -> origin/{BR}\n"
        self.assertEqual(self.above(transcript_path=self.session_log(command="cd repo && git fetch", output=fetched)), "")
        self.assertEqual(self.above(session="s2", transcript_path=self.session_log(
            command="cd repo && git stash push -m feat/x", output="Saved working directory\n")), "")

    def test_github_push_tool_makes_the_pr_its_own(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        log = self.session_log(name="mcp__github__push_files", output="ok",
                               data={"owner": O, "repo": R, "branch": BR, "files": [], "message": "m"})
        self.assertIn("you own", self.above(transcript_path=log))
        elsewhere = self.session_log(name="mcp__github__push_files", output="ok",
                                     data={"owner": O, "repo": "other", "branch": BR, "files": [], "message": "m"})
        self.assertEqual(self.above(session="s2", transcript_path=elsewhere), "")

    def test_one_repo_session_that_pushed_nothing_is_quiet(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        self.assertEqual(self.inside(transcript_path=self.session_log(command="git status", output="clean\n")), "")
        self.assertEqual(self.calls(), [])

    def test_one_repo_session_bare_push_counts_for_the_branch_it_sits_on(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        log = self.session_log(command="git push", output="Everything up-to-date\n")
        self.assertIn("you own", self.inside(transcript_path=log))

    def test_one_repo_other_worktrees_are_not_its_own(self):
        # The session sits in the main checkout on main; another session's worktree holds the PR branch.
        self._git("checkout", "-q", "main")
        wt = self.tmp / "elsewhere" / "wt"
        self._git("worktree", "add", "-q", str(wt), BR)
        self.set_fixture(pr_fixture(checks=self.RED))
        self.assertEqual(self.inside(), "")  # no transcript: only the branch it sits on, and that is main
        bare = self.session_log(command="git push", output="Everything up-to-date\n")  # from main, names nothing
        self.assertEqual(self.inside(session="s2", transcript_path=bare), "")
        sitting = {"session_id": "s3", "cwd": str(wt), "hook_event_name": "Stop"}
        self.assertEqual(json.loads(self.run_hook("stop", sitting)[1])["decision"], "block")

    def test_cloud_container_owns_its_clones(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        self.assertIn("you own", self.above(env={"CLAUDE_CODE_REMOTE": "true"}))

    def test_a_pr_it_opened_still_counts_wherever_it_sits(self):
        self.set_fixture(pr_fixture(checks=self.RED))
        path = self.tmp / "opened.jsonl"
        use = {"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                        "input": {"command": "gh pr create --fill"}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                           "content": f"https://github.com/{O}/{R}/pull/{N}\n"}]}}
        path.write_text(json.dumps(use) + "\n" + json.dumps(result) + "\n", encoding="utf-8")
        self.assertIn("unit (failure)", self.above(transcript_path=str(path)))

    def test_shared_integration_pr_counts_for_a_session_that_pushed_to_the_repo(self):
        (self.repo / "repo-profile.json").write_text(json.dumps({
            "version": 1, "stores": ["code"], "branch_mode": "integration",
            "integration_branch": BR, "base_branch": "main"}), encoding="utf-8")
        self._git("checkout", "-q", "main")
        self.set_fixture(pr_fixture(behind=2))
        quiet = self.session_log(command="git status", output="clean\n")
        self.assertEqual(self.inside(transcript_path=quiet), "")
        self.assertEqual(self.above(session="s2", transcript_path=quiet), "")
        side = f"To https://github.com/{O}/{R}.git\n * [new branch]      side -> side\n"
        pushed = self.session_log(command="git push -u origin side", output=side)
        self.assertIn("integration PR", self.inside(session="s3", transcript_path=pushed))
        self.assertIn("integration PR", self.above(session="s4", transcript_path=pushed))


class ParkedPr(GuardBase):
    """A draft, or a PR marked do not merge, cannot merge as it stands: a moved base does not block the stop."""

    def parked(self, draft=False, title="Add the thing", labels=(), **kw):
        data = pr_fixture(**kw)
        data[f"repos/{O}/{R}/pulls/{N}"].update({"draft": draft, "title": title,
                                                 "labels": [{"name": name} for name in labels]})
        return data

    def reason(self, **kw):
        code, out, _ = self.stop(**kw)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def test_base_moved_does_not_block_a_draft(self):
        self.set_fixture(self.parked(draft=True, behind=4))
        self.assertEqual(self.reason(), "")
        self.set_fixture(self.parked(behind=4))  # marked ready: the moved base counts again
        self.assertIn("main moved 4 commit(s)", self.reason(session="s2"))

    def test_base_moved_does_not_block_a_pr_marked_do_not_merge(self):
        for i, kw in enumerate(({"title": "DO NOT MERGE: trial of the new board"}, {"labels": ("do-not-merge",)},
                                {"title": "[WIP] sketch"}, {"labels": ("DNM",)}, {"title": "Don't merge yet"})):
            self.set_fixture(self.parked(behind=4, **kw))
            self.assertEqual(self.reason(session=f"p{i}"), "", kw)
        self.set_fixture(self.parked(behind=4, title="Merge the two notes lists", labels=("docs",)))
        self.assertIn("main moved", self.reason(session="plain"))

    def test_failed_check_and_conflict_still_block_a_draft(self):
        self.set_fixture(self.parked(draft=True, behind=4, checks=(("unit", "completed", "failure"),)))
        reason = self.reason()
        self.assertIn("unit (failure)", reason)
        self.assertNotIn("moved", reason)
        self.set_fixture(self.parked(draft=True, behind=4, mergeable=False))
        self.assertIn("Merge conflict with main", self.reason(session="s2"))

    def test_merge_call_is_still_judged_in_full(self):
        self.set_fixture(self.parked(behind=4, labels=("do-not-merge",)))
        payload = {"cwd": str(self.repo), "hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "tool_input": {"command": f"gh api -X PUT repos/{O}/{R}/pulls/{N}/merge"}}
        code, _, err = self.run_hook("merge", payload)
        self.assertEqual(code, 2)
        self.assertIn("main moved 4 commit(s)", err)

    def test_green_pr_marked_do_not_merge_is_never_asked_to_merge(self):
        (self.repo / "repo-profile.json").write_text(json.dumps(
            {"branch_mode": "short-lived", "autopilot": {"trust_rung": 3}}), encoding="utf-8")
        path = self.tmp / "opened.jsonl"
        lines = [{"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                           "input": {"command": "gh pr create --fill"}}]}},
                 {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                           "content": f"https://github.com/{O}/{R}/pull/{N}\n"}]}},
                 {"message": {"content": [{"type": "tool_use", "id": "w1",
                                           "name": "mcp__claude-code-remote__subscribe_pr_activity",
                                           "input": {"owner": O, "repo": R, "pullNumber": N}}]}}]
        path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
        self.set_fixture(self.parked(labels=("do not merge",)))
        self.assertEqual(self.reason(transcript_path=str(path)), "")
        self.set_fixture(self.parked())
        self.assertIn("Merge it now", self.reason(session="s2", transcript_path=str(path)))


class MergedBranchLeftBehind(GuardBase):
    """Stop scan: a PR this session opened has merged, but its branch is still on GitHub (D-2026-12-22-closeout-check)."""

    def transcript(self):
        path = self.tmp / "sess.jsonl"
        use = {"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                        "input": {"command": "gh pr create --fill"}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                           "content": f"https://github.com/{O}/{R}/pull/{N}\n"}]}}
        path.write_text(json.dumps(use) + "\n" + json.dumps(result) + "\n", encoding="utf-8")
        return str(path)

    def merged_fixture(self, branch_sha=SHA, ref=BR):
        data = pr_fixture(state="closed")
        pr = data[f"repos/{O}/{R}/pulls/{N}"]
        pr["merged_at"] = "2026-12-22T10:00:00Z"
        pr["head"] = {"sha": SHA, "ref": ref, "repo": {"full_name": f"{O}/{R}"}}
        if branch_sha:
            data[f"repos/{O}/{R}/git/ref/heads/{ref}"] = {"object": {"sha": branch_sha}}
        return data

    def test_branch_left_after_merge_blocks(self):
        self.set_fixture(self.merged_fixture())
        code, out, _ = self.stop(transcript_path=self.transcript())
        self.assertEqual(code, 0)
        reason = json.loads(out)["reason"]
        self.assertIn("close-out is not finished", reason)
        self.assertIn(f"its branch {BR} is still on GitHub", reason)
        self.assertIn("Remote Desktop Commander", reason)

    def test_renamed_repo_branch_is_still_held_and_a_fork_is_not(self):
        data = self.merged_fixture()  # the clone's remote still says O/R; GitHub answers under the new name
        now = {"full_name": f"{O}/renamed", "id": 5}
        data[f"repos/{O}/{R}/pulls/{N}"]["head"]["repo"] = now
        data[f"repos/{O}/{R}/pulls/{N}"]["base"] = dict(data[f"repos/{O}/{R}/pulls/{N}"].get("base") or {}, repo=now)
        self.set_fixture(data)
        out = self.stop(transcript_path=self.transcript())[1]
        self.assertIn(f"its branch {BR} is still on GitHub", json.loads(out)["reason"])
        data[f"repos/{O}/{R}/pulls/{N}"]["head"]["repo"] = {"full_name": f"mallory/{R}", "id": 9}  # a real fork
        self.set_fixture(data)
        self.assertEqual(self.stop(session="fork", transcript_path=self.transcript())[1], "")

    def test_deleted_or_reused_branch_is_quiet(self):
        self.set_fixture(self.merged_fixture(branch_sha=None))
        self.assertEqual(self.stop(transcript_path=self.transcript())[1], "")
        self.set_fixture(self.merged_fixture(branch_sha="b" * 40))
        self.assertEqual(self.stop(session="s2", transcript_path=self.transcript())[1], "")

    def test_kept_branches_are_quiet(self):
        self.set_fixture(self.merged_fixture(ref="release/2.0"))
        self.assertEqual(self.stop(transcript_path=self.transcript())[1], "")
        (self.repo / "repo-profile.json").write_text(json.dumps({"keep_branches": ["feat/*"]}), encoding="utf-8")
        self.set_fixture(self.merged_fixture())
        self.assertEqual(self.stop(session="s2", transcript_path=self.transcript())[1], "")

    def test_merged_pr_not_opened_by_the_session_is_quiet(self):
        self.set_fixture(self.merged_fixture())
        self.assertEqual(self.stop()[1], "")

    def test_block_limit_holds_for_a_left_branch(self):
        self.set_fixture(self.merged_fixture())
        outs = [self.stop(transcript_path=self.transcript())[1] for _ in range(5)]
        self.assertTrue(all('"decision": "block"' in o for o in outs[:3]))
        self.assertIn("merged branch left behind", outs[3])
        self.assertEqual(outs[4], "")
