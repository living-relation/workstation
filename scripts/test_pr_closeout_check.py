"""Tests for the PR close-out check (skills/git-checker/hooks/pr-closeout-check.py, D-2026-12-22-closeout-check).

CI mode runs on temp git repos with a fake event file; --repo mode answers `gh api` from a JSON fixture through a
small gh stand-in. Nothing reaches the network.
"""
from __future__ import annotations

import base64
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
CHECK = ROOT / "skills" / "git-checker" / "hooks" / "pr-closeout-check.py"
OWN_COPY = ROOT / ".github" / "pr-closeout-check.py"
WORKFLOW = ROOT / "skills" / "git-checker" / "hooks" / "pr-closeout.yml"
OWN_WORKFLOW = ROOT / ".github" / "workflows" / "pr-closeout.yml"
BR = "feat/x"
SLUG = "feat-x"

FAKE_GH = textwrap.dedent('''
    import json, os, sys
    args = sys.argv[1:]
    path = [a for i, a in enumerate(args) if i > 0 and args[i - 1] not in ("-H",) and a != "-H"][-1]
    fixture = json.load(open(os.environ["FAKE_GH_FIXTURE"], encoding="utf-8"))
    if fixture.get("__fail__"):
        sys.stderr.write("gh: HTTP 500 server error\\n")
        sys.exit(1)
    if path not in fixture:
        sys.stderr.write("gh: Not Found (HTTP 404)\\n")
        sys.exit(1)
    sys.stdout.write(json.dumps(fixture[path]))
''')


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="closeout-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("WORKSTATION_STATE_", "WORKSTATION_CLOSEOUT"))}

    def run_check(self, *args, cwd=None, env=None):
        p = subprocess.run([sys.executable, str(CHECK), *args], cwd=cwd or self.tmp, capture_output=True, text=True,
                           env=dict(self.env, **(env or {})), timeout=60)
        return p.returncode, p.stdout


class EventMode(Base):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "r"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "core.hooksPath", str(self.tmp / "no-hooks"))
        self.commit("STATE.md", "state\n")
        self.commit("app.py", "a = 1\n")
        git(self.repo, "checkout", "-q", "-b", BR)

    def commit(self, rel, text="x\n"):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", rel)
        git(self.repo, "commit", "-q", "-m", rel)

    def archive(self, name=f"STATE-{SLUG}.md", folder=""):
        pre = f"{folder}/" if folder else ""
        self.commit(f"{pre}{name}", "branch state\n")
        (self.repo / f"{pre}archives").mkdir(parents=True, exist_ok=True)
        git(self.repo, "mv", f"{pre}{name}", f"{pre}archives/{name[:-3]}-20261222.md")
        git(self.repo, "commit", "-q", "-m", "Archive the state file")

    def event(self, body="State: STATE.md updated; branch state archived.", labels=(), user_type="User", ref=BR):
        ev = self.tmp / "event.json"
        ev.write_text(json.dumps({"pull_request": {
            "number": 5, "body": body, "labels": [{"name": n} for n in labels], "user": {"type": user_type},
            "head": {"ref": ref}, "base": {"ref": "main"}}}), encoding="utf-8")
        return ev

    def check(self, *extra, **kw):
        return self.run_check("--event", str(self.event(**kw)), "--base", "main", *extra, cwd=self.repo)

    def test_complete_pr_passes(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", "state 2\n")
        self.archive()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("close-out: complete", out)
        self.assertIn(f"archives/STATE-{SLUG}-20261222.md", out)

    def test_missing_state_line_fails_with_annotation(self):
        self.commit("STATE.md", "state 2\n")
        self.archive()
        code, out = self.check(body="Fixes the thing.\n\nStatement: none")
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing state-line", out)
        self.assertIn("::error title=PR close-out: state-line::", out)

    def test_state_line_forms(self):
        self.commit("STATE.md", "state 2\n")
        self.archive()
        for body in ("**State:** no change", "- State: x", "> State : x", "## Summary\n`State`: x"):
            self.assertEqual(self.check(body=body)[0], 0, body)
        for body in ("The State: line is below", "Statement: x", ""):
            self.assertEqual(self.check(body=body)[0], 1, body)

    def test_code_without_trunk_state_fails(self):
        self.commit("app.py", "a = 2\n")
        self.archive()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing trunk-state", out)
        self.assertIn("app.py", out)

    def test_docs_only_needs_no_trunk_state(self):
        self.commit("README.md", "docs\n")
        self.archive()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("no code changed", out)

    def test_branch_state_left_at_top_fails(self):
        self.commit("STATE.md", "state 2\n")
        self.commit(f"STATE-{SLUG}.md", "branch\n")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("still at the top", out)

    def test_no_branch_state_fails(self):
        self.commit("STATE.md", "state 2\n")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"STATE-{SLUG}-<date>.md", out)

    def test_another_branch_archive_does_not_count(self):
        self.commit("STATE.md", "state 2\n")
        self.archive(name="STATE-goal-detail.md")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's", out)

    def test_label_skips_state_files_but_not_the_line(self):
        self.commit("app.py", "a = 2\n")
        self.assertEqual(self.check(labels=["no-state-change"], body="State: no change")[0], 0)
        code, out = self.check(labels=["no-state-change"], body="")
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing state-line", out)

    def test_bot_pr_is_skipped(self):
        code, out = self.check(user_type="Bot", body="")
        self.assertEqual(code, 0, out)
        self.assertIn("bot", out)

    def test_state_subfolder(self):
        self.commit("ops/STATE.md", "state\n")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--ff-only", BR)
        git(self.repo, "checkout", "-q", BR)
        self.commit("app.py", "a = 3\n")
        self.commit("ops/STATE.md", "state 2\n")
        self.archive(folder="ops")
        self.assertEqual(self.check("--state-dir", "ops")[0], 0)
        self.assertEqual(self.check()[0], 1)  # root STATE.md untouched, no root archive
        code, _ = self.run_check("--event", str(self.event()), "--base", "main", cwd=self.repo,
                                 env={"WORKSTATION_STATE_DIR": "ops"})
        self.assertEqual(code, 0)

    def test_bad_base_is_not_checked(self):
        code, out = self.run_check("--event", str(self.event()), "--base", "nope", cwd=self.repo)
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)


class RepoMode(Base):
    def setUp(self):
        super().setUp()
        fake = self.tmp / "fake_gh.py"
        fake.write_text(FAKE_GH, encoding="utf-8")
        self.fixture = self.tmp / "fixture.json"
        self.env.update({"WORKSTATION_CLOSEOUT_GH": str(fake), "FAKE_GH_FIXTURE": str(self.fixture)})

    def set_fixture(self, *, merged=True, branch_sha=None, profile=None, body="State: archived.", files=None,
                    ref=BR, fail=False):
        pre = "repos/acme/widget"
        data = {
            f"{pre}/pulls/7": {
                "number": 7, "state": "closed", "merged_at": "2026-12-22T10:00:00Z" if merged else None,
                "body": body, "labels": [], "user": {"type": "User"}, "html_url": "https://github.com/acme/widget/pull/7",
                "head": {"ref": ref, "sha": "a" * 40, "repo": {"full_name": "acme/widget"}}, "base": {"ref": "main"}},
            f"{pre}/pulls/7/files?per_page=100&page=1": files if files is not None else [
                {"filename": "app.py", "status": "modified"}, {"filename": "STATE.md", "status": "modified"},
                {"filename": f"archives/STATE-{SLUG}-20261222.md", "status": "renamed"}],
        }
        if branch_sha:
            data[f"{pre}/git/ref/heads/{ref}"] = {"object": {"sha": branch_sha}}
        if profile is not None:
            data[f"{pre}/contents/repo-profile.json?ref=main"] = {
                "content": base64.b64encode(json.dumps(profile).encode()).decode()}
        if fail:
            data["__fail__"] = True
        self.fixture.write_text(json.dumps(data), encoding="utf-8")

    def check(self):
        return self.run_check("--repo", "acme/widget", "--pr", "7")

    def test_merged_and_branch_deleted_is_complete(self):
        self.set_fixture()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn(f"branch {BR}: deleted", out)
        self.assertIn("(merged)", out)

    def test_branch_left_after_merge_fails(self):
        self.set_fixture(branch_sha="a" * 40)
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing branch-deleted", out)
        self.assertIn("Remote Desktop Commander", out)

    def test_reused_branch_passes(self):
        self.set_fixture(branch_sha="b" * 40)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("reused", out)

    def test_integration_and_kept_branches_pass(self):
        self.set_fixture(branch_sha="a" * 40, profile={"branch_mode": "integration", "integration_branch": BR})
        self.assertEqual(self.check()[0], 0)
        self.set_fixture(branch_sha="a" * 40, profile={"keep_branches": [BR]})
        self.assertEqual(self.check()[0], 0)
        self.set_fixture(branch_sha="a" * 40, ref="release/2.0", files=[
            {"filename": "STATE.md", "status": "modified"},
            {"filename": "archives/STATE-release-2-0-20261222.md", "status": "added"}])
        self.assertEqual(self.check()[0], 0)

    def test_open_pr_has_no_branch_mark(self):
        self.set_fixture(merged=False, branch_sha="a" * 40)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("branch feat/x", out)

    def test_missing_marks_are_listed_together(self):
        self.set_fixture(body="", files=[{"filename": "app.py", "status": "modified"}], branch_sha="a" * 40)
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing state-line, trunk-state, branch-state-archived, branch-deleted", out)

    def test_github_error_is_not_checked(self):
        self.set_fixture(fail=True)
        code, out = self.check()
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)

    def test_needs_repo_and_pr(self):
        code, _ = self.run_check("--repo", "acme/widget")
        self.assertEqual(code, 2)


class Copies(unittest.TestCase):
    def test_own_copies_match_templates(self):
        self.assertEqual(OWN_COPY.read_bytes(), CHECK.read_bytes())
        self.assertEqual(OWN_WORKFLOW.read_bytes(), WORKFLOW.read_bytes())

    def test_workflow_reruns_on_body_edits_and_names_the_job(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("edited", text)
        self.assertIn("  closeout:", text)
        self.assertIn("python3 .github/pr-closeout-check.py --event", text)
        self.assertNotIn("cancel-in-progress", text)  # a cancelled run reads as a failure to the merge guard


if __name__ == "__main__":
    unittest.main()
