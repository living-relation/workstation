"""Tests for the Stop hooks: context-guard on large transcripts and 1M models, projects-root-report once per
session, pr-ci-guard past 10 repos and on PRs opened from worktrees, the auto-fix line in the PR nudge.

Temp profile, temp projects root and a fake gh only.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from test_pr_ci_guard import FAKE_GH, pr_fixture  # noqa: E402

GUARD = ROOT / "context" / "claude" / "context-guard.ps1"
REPORT = ROOT / "hooks" / "projects-root-report.ps1"
CI = ROOT / "hooks" / "pr-ci-guard.py"
NUDGE_PS = ROOT / "context" / "claude" / "pr-closeout-nudge.ps1"
FALLBACK = ROOT / "hooks" / "hook_fallback.py"
LAUNCHER = ROOT / "hooks" / "run-ps.sh"
SHELL = shutil.which("powershell") or shutil.which("pwsh")
SH = shutil.which("sh")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stophooks-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "tmp").mkdir()
        (self.tmp / ".claude").mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_CODE_DISABLE_1M_CONTEXT", "CURSOR_VERSION",
                                 # a cloud container owns its clones, so the guard would treat every branch as its
                                 # own there; the tests mean a PC session unless one sets these itself
                                 "CLAUDE_CODE_REMOTE", "CLAUDE_CODE_PROJECTS_SESSION")}
        self.env.update(USERPROFILE=str(self.tmp), HOME=str(self.tmp), TEMP=str(self.tmp / "tmp"),
                        TMP=str(self.tmp / "tmp"), TMPDIR=str(self.tmp / "tmp"),
                        CLAUDE_CONFIG_DIR=str(self.tmp / ".claude"))

    def run_cmd(self, cmd, payload, timeout=60, **env):
        return subprocess.run(cmd, input=json.dumps(payload), capture_output=True, text=True, timeout=timeout,
                              env=dict(self.env, **env))

    def ps(self, script, payload, *args, **env):
        return self.run_cmd([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
                            payload, **env)


class ContextGuard(Base):
    def transcript(self, used, big_lines=0):
        path = self.tmp / "t.jsonl"
        usage = {"type": "assistant", "message": {"model": "claude-opus-5-5", "usage": {
            "input_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": used - 1}}}
        big = json.dumps({"type": "user", "message": {"content": "x" * 2_000_000}})
        rows = [big] * big_lines + [json.dumps(usage)] + [big] * (1 if big_lines else 0)
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return path

    def fire(self, runner, session, path, **env):
        payload = {"session_id": session, "transcript_path": str(path), "hook_event_name": "Stop"}
        if runner == "ps":
            proc = self.ps(GUARD, payload, "-Mode", "stop", **env)
        elif runner == "hook":  # the command hooks.json runs
            proc = self.run_cmd([SH, str(LAUNCHER), str(GUARD), "-Mode", "stop", "-FromPlugin"], payload, **env)
        else:
            proc = self.run_cmd([sys.executable, str(FALLBACK), "context-guard"], payload, **env)
        return "CONTEXT PRESSURE" in proc.stdout

    def runners(self):
        return ["ps", "py"] if SHELL else ["py"]

    def test_large_lines_finish_inside_the_hook_timeout(self):
        # The whole hook command is timed as a PC runs it. The PowerShell script on its own is timed after one
        # PowerShell start: a cold start takes 4 to 10 s before the script begins (measured 2026-12-23), which is
        # why the hook runs Python first, and says nothing about how the script handles large lines.
        path = self.transcript(900_000, big_lines=8)
        if SHELL:
            self.run_cmd([SHELL, "-NoProfile", "-Command", "'{}' | ConvertFrom-Json"], {})
        for runner in (["hook"] if SH else []) + self.runners():
            start = time.monotonic()
            self.assertTrue(self.fire(runner, "big-" + runner, path), runner)
            self.assertLess(time.monotonic() - start, 10, runner)  # hooks.json timeout is 15 s

    @unittest.skipUnless(SH and os.name != "nt", "needs sh and a PATH of symlinks")
    def test_hook_runs_python_first_and_powershell_without_it(self):
        path = self.transcript(900_000)
        bins = self.tmp / "bin"
        bins.mkdir()
        for name in ("sh", "cat", "sleep", "kill", "mktemp", "rm", "uname", "dirname"):
            if shutil.which(name):
                (bins / name).symlink_to(shutil.which(name))
        fake = bins / "powershell"
        fake.write_text("#!/bin/sh\necho POWERSHELL RAN\n", encoding="utf-8")
        fake.chmod(0o755)
        payload = {"session_id": "first", "transcript_path": str(path), "hook_event_name": "Stop"}
        cmd = [SH, str(LAUNCHER), str(GUARD), "-Mode", "stop", "-FromPlugin"]
        self.assertIn("POWERSHELL RAN", self.run_cmd(cmd, payload, PATH=str(bins)).stdout)
        (bins / "python3").symlink_to(sys.executable)
        out = self.run_cmd(cmd, payload, PATH=str(bins)).stdout
        self.assertIn("CONTEXT PRESSURE", out)
        self.assertNotIn("POWERSHELL RAN", out)

    def test_statusline_numbers_win_over_the_transcript(self):
        path = self.transcript(900_000)
        state = self.tmp / ".claude" / "compaction-backups" / ".state"
        state.mkdir(parents=True)
        for runner in self.runners():
            (state / f"low{runner}.pct").write_text("100000,150000", encoding="utf-8")
            (state / f"high{runner}.pct").write_text("150000,150000", encoding="utf-8")
            self.assertFalse(self.fire(runner, "low" + runner, path), runner)
            self.assertTrue(self.fire(runner, "high" + runner, path), runner)

    def test_wording_fits_a_chat_with_no_repo(self):
        path = self.transcript(160_000)
        repo, scratch = self.tmp / "repo", self.tmp / "scratch"
        (repo / ".git").mkdir(parents=True)
        (repo / "sub").mkdir()
        scratch.mkdir()
        for runner in self.runners():
            for n, (cwd, no_repo) in enumerate([(repo / "sub", False), (scratch, True)]):
                with self.subTest(runner=runner, cwd=cwd.name):
                    payload = {"session_id": f"w{runner}{n}", "transcript_path": str(path),
                               "hook_event_name": "Stop", "cwd": str(cwd)}
                    cmd = ([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(GUARD), "-Mode", "stop"]
                           if runner == "ps" else [sys.executable, str(FALLBACK), "context-guard"])
                    out = self.run_cmd(cmd, payload).stdout
                    self.assertIn("CONTEXT PRESSURE", out)
                    self.assertEqual("not a git repo" in out, no_repo)

    def test_thresholds(self):
        cases = [  # used, env, fires
            (140_000, {}, False),
            (160_000, {}, True),
            (250_000, {}, False),
            (320_000, {}, True),
            (320_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "1000000"}, False),
            (500_000, {}, False),
            (800_000, {}, True),
        ]
        for n, (used, env, fires) in enumerate(cases):
            path = self.transcript(used)
            for runner in self.runners():
                with self.subTest(runner=runner, used=used, env=env):
                    self.assertEqual(self.fire(runner, f"c{n}{runner}", path, **env), fires)


@unittest.skipUnless(SHELL, "needs PowerShell")
class ProjectsRootReport(Base):
    def test_reports_each_stray_once_per_session(self):
        projects = self.tmp / "projects"
        (projects / "_backups").mkdir(parents=True)

        def out(session):
            return self.ps(REPORT, {"session_id": session}, WORKSTATION_PROJECTS_ROOT=str(projects)).stdout

        self.assertIn("_backups", out("s1"))
        self.assertEqual(out("s1").strip(), "")
        self.assertIn("_backups", out("s2"))
        (projects / "newthing").mkdir()
        again = out("s1")
        self.assertIn("newthing", again)
        self.assertNotIn("_backups", again)


class PrGuard(Base):
    def git(self, repo, *args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                       check=True, capture_output=True, env=self.env)

    def make_repo(self, path, slug, branch):
        path.mkdir(parents=True)
        self.git(path, "init", "-q", "-b", "main")
        self.git(path, "commit", "-q", "--allow-empty", "-m", "init")
        self.git(path, "remote", "add", "origin", f"https://github.com/{slug}.git")
        if branch != "main":
            self.git(path, "checkout", "-q", "-b", branch)

    def stop(self, cwd, transcript=None):
        fake = self.tmp / "fake_gh.py"
        fake.write_text(FAKE_GH, encoding="utf-8")
        fixture = self.tmp / "fixture.json"
        fixture.write_text(json.dumps(pr_fixture(checks=(("test", "completed", "failure"),))), encoding="utf-8")
        payload = {"session_id": "s", "cwd": str(cwd)}
        if transcript:
            payload["transcript_path"] = str(transcript)
        return self.run_cmd([sys.executable, str(CI), "stop"], payload, WORKSTATION_PR_GUARD_GH=str(fake),
                            FAKE_GH_LOG=str(self.tmp / "gh.log"), FAKE_GH_FIXTURE=str(fixture),
                            WORKSTATION_PR_GUARD_STATE_DIR=str(self.tmp / "state")).stdout

    def test_slow_github_stays_inside_the_hook_timeout(self):
        repo = self.tmp / "repo"
        self.make_repo(repo, "acme/widget", "main")
        uses, results = [], []
        for n in range(1, 31):
            uses.append({"type": "tool_use", "id": f"t{n}", "name": "Bash", "input": {"command": "gh pr create"}})
            results.append({"type": "tool_result", "tool_use_id": f"t{n}",
                            "content": f"https://github.com/acme/widget/pull/{n}"})
        transcript = self.tmp / "many.jsonl"
        transcript.write_text(json.dumps({"message": {"content": uses}}) + "\n" +
                              json.dumps({"message": {"content": results}}) + "\n", encoding="utf-8")
        slow = self.tmp / "slow_gh.py"
        slow.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
        start = time.monotonic()
        self.run_cmd([sys.executable, str(CI), "stop"],
                     {"session_id": "s", "cwd": str(repo), "transcript_path": str(transcript)},
                     WORKSTATION_PR_GUARD_GH=str(slow), WORKSTATION_PR_GUARD_BUDGET="4",
                     WORKSTATION_PR_GUARD_STATE_DIR=str(self.tmp / "state"))
        self.assertLess(time.monotonic() - start, 20)

    def pushed(self, slug="acme/widget", branch="feat/x"):
        """A session record that shows its own push of the branch to the repo (D-2026-12-23-guard-own-prs-only)."""
        use = {"message": {"content": [{"type": "tool_use", "id": "p1", "name": "Bash",
                                        "input": {"command": f"git push -u origin {branch}"}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "p1", "content":
                                           f"To https://github.com/{slug}.git\n * [new branch]      {branch} -> {branch}\n"}]}}
        path = self.tmp / "pushed.jsonl"
        path.write_text(json.dumps(use) + "\n" + json.dumps(result) + "\n", encoding="utf-8")
        return path

    def test_twelfth_repo_is_checked(self):
        root = self.tmp / "active"
        for i in range(11):
            self.make_repo(root / f"a{i:02d}", f"acme/other{i}", "main")
        self.make_repo(root / "workstation", "acme/widget", "feat/x")
        self.assertIn("acme/widget PR #7", self.stop(root, self.pushed()))

    def test_projects_root_finds_repos_under_active(self):
        root = self.tmp / "projects"
        (root / "_scratch").mkdir(parents=True)
        self.make_repo(root / "active" / "widget", "acme/widget", "feat/x")
        self.assertIn("acme/widget PR #7", self.stop(root, self.pushed()))

    def test_projects_root_is_quiet_about_repos_the_session_never_pushed_to(self):
        root = self.tmp / "projects"
        self.make_repo(root / "active" / "widget", "acme/widget", "feat/x")
        self.assertEqual(self.stop(root).strip(), "")
        self.assertEqual(self.stop(root, self.pushed("acme/elsewhere")).strip(), "")

    def transcript(self, command, sidechain=False):
        use = {"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                        "input": {"command": command}}]}}
        result = {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                           "content": "https://github.com/acme/widget/pull/7\n"}]}}
        shutil.rmtree(self.tmp / "sess", ignore_errors=True)
        main = self.tmp / "sess.jsonl"
        target = self.tmp / "sess" / "subagents" / "agent-1.jsonl" if sidechain else main
        target.parent.mkdir(parents=True, exist_ok=True)
        if sidechain:
            main.write_text("{}\n", encoding="utf-8")
        target.write_text(json.dumps(use) + "\n" + json.dumps(result) + "\n", encoding="utf-8")
        return main

    def test_pr_opened_from_a_worktree_or_subagent_is_checked(self):
        repo = self.tmp / "repo"
        self.make_repo(repo, "acme/widget", "main")  # the session folder stays on main
        self.assertEqual(self.stop(repo).strip(), "")
        for sidechain in (False, True):
            with self.subTest(sidechain=sidechain):
                shutil.rmtree(self.tmp / "state", ignore_errors=True)
                self.assertIn("acme/widget PR #7", self.stop(repo, self.transcript("gh pr create --fill", sidechain)))

    def test_pr_only_read_by_the_session_is_not_owned(self):
        repo = self.tmp / "repo"
        self.make_repo(repo, "acme/widget", "main")
        for command in ("gh pr view 7", "echo 'run gh pr create later'"):
            self.assertEqual(self.stop(repo, self.transcript(command)).strip(), "", command)


class Nudge(Base):
    def test_nudge_tells_the_agent_to_turn_on_auto_fix(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh pr create --fill"},
                   "tool_response": {"stdout": "https://github.com/acme/widget/pull/7"}}
        outputs = [self.run_cmd([sys.executable, str(FALLBACK), "pr-closeout-nudge"], payload).stdout]
        if SHELL:
            outputs.append(self.ps(NUDGE_PS, payload).stdout)
        for text in outputs:
            self.assertIn("set_monitor", text)
            self.assertIn("subscribe_pr_activity", text)
            self.assertIn("pr-closeout", text)


if __name__ == "__main__":
    unittest.main()
