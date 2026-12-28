"""Tests for the PR close-out check (skills/git-checker/hooks/pr-closeout-check.py, D-2026-12-22-closeout-check).

CI mode runs on temp git repos with a fake event file; --repo mode answers `gh api` from a JSON fixture through a
small gh stand-in. Nothing reaches the network.
"""
from __future__ import annotations

import base64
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
CHECK = ROOT / "skills" / "git-checker" / "hooks" / "pr-closeout-check.py"
OWN_COPY = ROOT / ".github" / "pr-closeout-check.py"
WORKFLOW = ROOT / "skills" / "git-checker" / "hooks" / "pr-closeout.yml"
OWN_WORKFLOW = ROOT / ".github" / "workflows" / "pr-closeout.yml"
BR = "feat/x"
SLUG = "feat-x"


def good_state(note="one"):
    """A STATE.md that passes the state format; note varies it so a commit changes the file."""
    return textwrap.dedent(f"""\
        # STATE (max 30 lines, overwrite only)
        Repo: widget
        Branch: main
        Last_Verified_SHA: abc1234
        Updated: 2026-12-22 -- Claude ({note})

        ## Current Goal
        - Objective: ship the widget
        - Spec_Ref: none

        ## Active Blocker
        - Status: NONE
        - Detail: none

        ## Next Single Step
        - [NEXT] build the next part

        ## Pointers
        - Branch_States: none
        - Backlog: BACKLOG.md
        - Latest_ADR: none
        """)


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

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
    if path in fixture.get("__empty__", []):  # gh worked, but nothing came out
        sys.exit(0)
    sys.stdout.buffer.write(json.dumps(fixture[path], ensure_ascii=False).encode("utf-8"))  # as the real gh does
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
        p = subprocess.run([sys.executable, str(CHECK), *args], cwd=cwd or self.tmp, capture_output=True, text=True, encoding="utf-8",
                           env=dict(self.env, **(env or {})), timeout=60)
        return p.returncode, p.stdout


class RepoBase(Base):
    """A temp repo with a trunk and the PR's branch."""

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


class EventMode(RepoBase):
    def test_complete_pr_passes(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", good_state("two"))
        self.archive()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("close-out: complete", out)
        self.assertIn(f"archives/STATE-{SLUG}-20261222.md", out)

    def test_missing_state_line_fails_with_annotation(self):
        self.commit("STATE.md", good_state("two"))
        self.archive()
        code, out = self.check(body="Fixes the thing.\n\nStatement: none")
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing state-line", out)
        self.assertIn("::error title=PR close-out: state-line::", out)

    def test_state_line_forms(self):
        self.commit("STATE.md", good_state("two"))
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
        self.assertIn("format: not changed by this PR", out)  # main's own STATE.md is not this PR's to fix

    def test_broken_trunk_state_fails(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", good_state("two") + "- [DONE] built the first part\n" + "filler\n" * 25)
        self.archive()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing trunk-state-format", out)
        self.assertIn("has 47 lines; the maximum is 30", out)
        self.assertIn("leftover tag [DONE]", out)
        self.assertIn("::error title=PR close-out: trunk-state-format::", out)

    def test_label_does_not_skip_the_format_of_a_changed_state(self):
        self.commit("STATE.md", "not a state file\n")
        code, out = self.check(labels=["no-state-change"], body="State: no change")
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing trunk-state-format, branch-state-archived", out)
        self.assertIn("line 1 must be the title", out)

    def test_branch_state_left_at_top_fails(self):
        self.commit("STATE.md", good_state("two"))
        self.commit(f"STATE-{SLUG}.md", "branch\n")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("still at the top", out)

    def test_no_branch_state_fails(self):
        self.commit("STATE.md", good_state("two"))
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"STATE-{SLUG}-<date>.md", out)

    def test_another_branch_archive_does_not_count(self):
        self.commit("STATE.md", good_state("two"))
        self.archive(name="STATE-goal-detail.md")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's", out)

    def test_label_waives_the_branch_notes_of_a_docs_only_pr_and_says_so(self):
        self.commit("README.md", "a typo fixed\n")
        code, out = self.check(labels=["no-state-change"], body="State: no change")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: complete (waived: no state change)")
        self.assertIn("branch state file: waived", out)
        self.assertNotIn("NOTE", out)
        code, out = self.check(labels=["no-state-change"], body="")  # never the State line
        self.assertEqual(code, 1, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: missing state-line")
        code, out = self.check(body="State: no change")  # same PR without the label: the notes are needed
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing branch-state-archived", out)

    def test_label_is_ignored_when_code_changed(self):
        self.commit("app.py", "a = 2\n")
        code, out = self.check(labels=["no-state-change"], body="State: no change")
        self.assertEqual(code, 1, out)
        self.assertIn("NOTE    label no-state-change ignored: the PR changes code (app.py)", out)
        self.assertIn("::notice title=PR close-out::label no-state-change ignored", out)
        self.assertIn("close-out: missing trunk-state, branch-state-archived", out)

    def test_label_is_ignored_when_the_trunk_state_changed(self):
        self.commit("README.md", "docs\n")
        self.commit("STATE.md", good_state("two"))
        code, out = self.check(labels=["no-state-change"], body="State: no change")
        self.assertEqual(code, 1, out)
        self.assertIn("label no-state-change ignored: the PR changes a state file (STATE.md)", out)
        self.assertIn("close-out: missing branch-state-archived", out)

    def test_label_is_ignored_when_a_branch_state_file_changed(self):
        self.commit("README.md", "docs\n")
        self.commit(f"STATE-{SLUG}.md", "branch\n")
        code, out = self.check(labels=["no-state-change"], body="State: no change")
        self.assertEqual(code, 1, out)
        self.assertIn(f"label no-state-change ignored: the PR changes a state file (STATE-{SLUG}.md)", out)
        self.assertIn("still at the top", out)

    def test_ignored_label_on_a_closed_out_pr_is_complete_without_the_waiver(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", good_state("two"))
        self.archive()
        code, out = self.check(labels=["no-state-change"])
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: complete")
        self.assertIn("label no-state-change ignored", out)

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
        self.commit("ops/STATE.md", good_state("two"))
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


class BatchPr(EventMode):
    """The batch PR of an integration-mode repo: its head is the integration branch, and the branches merged into it
    archived their own state files (D-2026-12-23-closeout-batch-pr)."""
    INT = "feat/int"
    SAME = {"head": {"full_name": "acme/widget", "id": 5}, "base": {"full_name": "acme/widget", "id": 5}}

    def setUp(self):
        super().setUp()
        self.profile("main")
        git(self.repo, "checkout", "-q", "-b", self.INT)

    def profile(self, on, data=None):
        git(self.repo, "checkout", "-q", on)
        self.commit("repo-profile.json", json.dumps(
            {"branch_mode": "integration", "integration_branch": self.INT} if data is None else data))

    def batch_event(self, ref=None, repos=None):
        repos = repos or self.SAME
        ev = self.tmp / "event.json"
        ev.write_text(json.dumps({"pull_request": {
            "number": 6, "body": "State: STATE.md updated in the batch.", "labels": [], "user": {"type": "User"},
            "head": {"ref": ref or self.INT, "repo": repos["head"]},
            "base": {"ref": "main", "repo": repos["base"]}}}), encoding="utf-8")
        return ev

    def batch(self, **kw):
        return self.run_check("--event", str(self.batch_event(**kw)), "--base", "main", cwd=self.repo)

    def work(self, *archives):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", good_state("two"))
        for name in archives:
            self.commit(f"archives/{name}", "branch state\n")

    def test_feeder_archives_close_out_the_batch(self):
        self.work("STATE-living-relation-project-thread-one-20261223.md", "STATE-claude-two-20261223.md")
        code, out = self.batch()
        self.assertEqual(code, 0, out)
        self.assertIn("close-out: complete", out)
        self.assertIn(f"batch from the integration branch {self.INT}: 2 branch state file(s)", out)

    def test_the_integration_branch_own_archive_still_counts(self):
        self.work("STATE-feat-int-20261223.md")
        code, out = self.batch()
        self.assertEqual(code, 0, out)
        self.assertIn("branch state file archived: archives/STATE-feat-int-20261223.md", out)

    def test_batch_with_nothing_archived_fails(self):
        self.work()
        code, out = self.batch()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing branch-state-archived", out)
        self.assertIn(f"in this batch from the integration branch {self.INT}", out)

    def test_batch_with_a_state_file_left_at_the_top_fails(self):
        self.work("STATE-claude-two-20261223.md")
        self.commit("STATE-claude-three.md", "branch state\n")
        code, out = self.batch()
        self.assertEqual(code, 1, out)
        self.assertIn("still at the top, not archived: STATE-claude-three.md", out)

    def test_another_branch_into_the_trunk_still_needs_its_own(self):
        git(self.repo, "checkout", "-q", "-b", "feat/other")
        self.work("STATE-claude-two-20261223.md")
        code, out = self.batch(ref="feat/other")
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's (STATE-feat-other.md)", out)

    def test_a_fork_branch_with_the_same_name_is_not_the_batch(self):
        self.work("STATE-claude-two-20261223.md")
        fork = {"head": {"full_name": "mallory/widget", "id": 9}, "base": self.SAME["base"]}
        code, out = self.batch(repos=fork)
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's", out)

    def test_short_lived_repo_gets_no_batch_rule(self):
        self.profile("main", {"branch_mode": "short-lived", "integration_branch": self.INT})
        git(self.repo, "checkout", "-q", self.INT)
        git(self.repo, "merge", "-q", "main")
        self.work("STATE-claude-two-20261223.md")
        code, out = self.batch()
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's", out)

    def test_the_trunk_mode_wins_over_the_branch_copy(self):
        self.commit("repo-profile.json", json.dumps({"branch_mode": "short-lived"}))  # an older copy on the branch
        self.work("STATE-claude-two-20261223.md")
        self.assertEqual(self.batch()[0], 0)

    def test_first_batch_of_a_repo_that_just_chose_the_mode(self):
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "rm", "-q", "repo-profile.json")
        git(self.repo, "commit", "-q", "-m", "no profile on the trunk yet")
        git(self.repo, "checkout", "-q", "-B", self.INT, "main")
        self.commit("repo-profile.json", json.dumps({"branch_mode": "integration", "integration_branch": self.INT}))
        self.work("STATE-claude-two-20261223.md")
        code, out = self.batch()
        self.assertEqual(code, 0, out)
        self.assertIn("batch from the integration branch", out)


class RepoMode(Base):
    def setUp(self):
        super().setUp()
        fake = self.tmp / "fake_gh.py"
        fake.write_text(FAKE_GH, encoding="utf-8")
        self.fixture = self.tmp / "fixture.json"
        self.env.update({"WORKSTATION_CLOSEOUT_GH": str(fake), "FAKE_GH_FIXTURE": str(self.fixture)})

    def set_fixture(self, *, merged=True, branch_sha=None, profile=None, body="State: archived.", files=None,
                    ref=BR, fail=False, state=good_state(), labels=(), label_events=None, asked="acme/widget",
                    head_repo=None, base_repo=None, own_profile=None):
        pre = f"repos/{asked}"
        data = {
            f"{pre}/pulls/7": {
                "number": 7, "state": "closed", "merged_at": "2026-12-22T10:00:00Z" if merged else None,
                "merge_commit_sha": "c" * 40 if merged else "d" * 40,
                "body": body, "labels": [{"name": n} for n in labels], "user": {"type": "User"},
                "html_url": "https://github.com/acme/widget/pull/7",
                "head": {"ref": ref, "sha": "a" * 40,
                         "repo": {"full_name": "acme/widget"} if head_repo is None else (head_repo or None)},
                "base": dict({"ref": "main"}, **({"repo": base_repo} if base_repo else {}))},
            f"{pre}/pulls/7/files?per_page=100&page=1": files if files is not None else [
                {"filename": "app.py", "status": "modified"}, {"filename": "STATE.md", "status": "modified"},
                {"filename": f"archives/STATE-{SLUG}-20261222.md", "status": "renamed"}],
        }
        if state is not None:  # a merged PR is read at its merge commit, an open one at its head
            data[f"{pre}/contents/STATE.md?ref={('c' if merged else 'a') * 40}"] = {
                "content": base64.b64encode(state.encode()).decode()}
        if label_events is not None:  # GitHub's event log for the PR: (event, label, time)
            data[f"{pre}/issues/7/events?per_page=100&page=1"] = [
                {"event": e, "label": {"name": n}, "created_at": t} for e, n, t in label_events]
        if branch_sha:
            data[f"{pre}/git/ref/heads/{ref}"] = {"object": {"sha": branch_sha}}
        if profile is not None:
            data[f"{pre}/contents/repo-profile.json?ref=main"] = {
                "content": base64.b64encode(json.dumps(profile).encode()).decode()}
        if own_profile is not None:  # the PR's own copy, read at its merge commit (or head) when the base has no mode
            data[f"{pre}/contents/repo-profile.json?ref={('c' if merged else 'a') * 40}"] = {
                "content": base64.b64encode(json.dumps(own_profile).encode()).decode()}
        if fail:
            data["__fail__"] = True
        self.fixture.write_text(json.dumps(data), encoding="utf-8")

    def check(self, asked="acme/widget"):
        return self.run_check("--repo", asked, "--pr", "7")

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

    BATCH_FILES = [{"filename": "app.py", "status": "modified"}, {"filename": "STATE.md", "status": "modified"},
                   {"filename": "archives/STATE-living-relation-project-thread-one-20261223.md", "status": "added"},
                   {"filename": "archives/STATE-claude-two-20261223.md", "status": "added"}]
    INTEGRATION = {"branch_mode": "integration", "integration_branch": BR}

    def test_merged_batch_pr_passes_with_its_feeders_archives(self):
        self.set_fixture(branch_sha="a" * 40, profile=self.INTEGRATION, files=self.BATCH_FILES)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn(f"batch from the integration branch {BR}: 2 branch state file(s)", out)
        self.assertIn(f"branch {BR}: kept (long-lived)", out)
        self.assertIn("close-out: complete", out)

    def test_feeder_archives_do_not_count_outside_integration_mode(self):
        for profile in (None, {"branch_mode": "short-lived"}, {"branch_mode": "integration", "integration_branch": "dev"}):
            self.set_fixture(profile=profile, files=self.BATCH_FILES)
            code, out = self.check()
            self.assertEqual(code, 1, out)
            self.assertIn("close-out: missing branch-state-archived", out)

    def test_batch_pr_reads_its_own_profile_when_the_base_has_no_mode(self):
        self.set_fixture(branch_sha="a" * 40, profile={"repo": "widget"}, own_profile=self.INTEGRATION,
                         files=self.BATCH_FILES)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("batch from the integration branch", out)

    def test_renamed_repo_is_not_taken_for_a_fork(self):
        now = {"full_name": "acme/widget", "id": 5}
        self.set_fixture(asked="acme/old-name", branch_sha="a" * 40, head_repo=now, base_repo=now)
        code, out = self.check(asked="acme/old-name")
        self.assertEqual(code, 1, out)  # its own branch, still on GitHub: asked to delete it
        self.assertNotIn("from a fork", out)
        self.assertIn("close-out: missing branch-deleted", out)
        self.assertIn("GitHub now calls this repo acme/widget (asked as acme/old-name)", out)
        self.set_fixture(asked="acme/old-name", branch_sha="a" * 40, head_repo=now, base_repo=now,
                         profile=self.INTEGRATION, files=self.BATCH_FILES)
        code, out = self.check(asked="acme/old-name")
        self.assertEqual(code, 0, out)
        self.assertIn(f"branch {BR}: kept (long-lived)", out)

    def test_fork_is_told_by_repo_id(self):
        base = {"full_name": "acme/widget", "id": 5}
        self.set_fixture(branch_sha="a" * 40, head_repo={"full_name": "mallory/widget", "id": 9}, base_repo=base)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("from a fork", out)
        self.set_fixture(branch_sha="a" * 40, head_repo={}, base_repo=base)  # the fork was deleted
        self.assertIn("from a fork", self.check()[1])
        self.set_fixture(branch_sha="a" * 40, head_repo={"full_name": "mallory/widget", "id": 9}, base_repo=base,
                         profile=self.INTEGRATION, files=self.BATCH_FILES)  # a fork's branch named like the batch
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("but not this branch's", out)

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

    def test_broken_trunk_state_on_github_fails(self):
        self.set_fixture(state=good_state() + "- [TASK] later work\n")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing trunk-state-format", out)
        self.assertIn("leftover tag [TASK]", out)
        self.set_fixture(merged=False, state=good_state() + "- [TASK] later work\n")
        self.assertEqual(self.check()[0], 1)  # an open PR is read at its head commit

    def test_unreadable_trunk_state_is_not_checked(self):
        self.set_fixture(state=None)
        code, out = self.check()
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)

    DOCS_ONLY = [{"filename": "README.md", "status": "modified"}]
    LABEL = ("no-state-change",)

    def test_label_put_on_before_the_merge_waives_a_docs_only_pr(self):
        self.set_fixture(files=self.DOCS_ONLY, labels=self.LABEL, state=None, label_events=[
            ("labeled", "bug", "2026-12-22T11:00:00Z"), ("labeled", "no-state-change", "2026-12-22T09:00:00Z")])
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: complete (waived: no state change)")

    def test_label_put_on_after_the_merge_is_ignored(self):
        self.set_fixture(files=self.DOCS_ONLY, labels=self.LABEL, state=None, label_events=[
            ("labeled", "no-state-change", "2026-12-22T09:00:00Z"), ("unlabeled", "no-state-change", "2026-12-22T09:30:00Z"),
            ("labeled", "no-state-change", "2026-12-22T10:00:01Z")])
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("label no-state-change ignored: it was put on after the merge", out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: missing branch-state-archived")

    def test_label_with_no_record_of_when_is_ignored(self):
        self.set_fixture(files=self.DOCS_ONLY, labels=self.LABEL, state=None, label_events=[])
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("label no-state-change ignored: cannot tell when it was put on", out)

    def test_label_on_a_merged_pr_that_changed_state_is_ignored(self):
        self.set_fixture(labels=self.LABEL, files=[{"filename": "app.py", "status": "modified"},
                                                   {"filename": "STATE.md", "status": "modified"}])
        code, out = self.check()  # the two real PRs this was used on: STATE.md rewritten, no notes filed
        self.assertEqual(code, 1, out)
        self.assertIn("label no-state-change ignored: the PR changes a state file (STATE.md)", out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: missing branch-state-archived")

    def test_label_on_an_open_docs_only_pr_waives_without_the_event_log(self):
        self.set_fixture(merged=False, files=self.DOCS_ONLY, labels=self.LABEL, state=None)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: complete (waived: no state change)")

    def test_github_error_is_not_checked(self):
        self.set_fixture(fail=True)
        code, out = self.check()
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)

    def test_text_windows_cannot_read_in_its_own_code_page_is_complete(self):
        # GitHub answers in UTF-8. "\u0410" has the byte 0x90, which Windows' cp1252 can't read: the output was lost and
        # the archived state file looked missing (workstation PR 269, 2026-12-23).
        self.set_fixture(body="State: archived. \u0410 \u2192 \u274f", files=[
            {"filename": "app.py", "status": "modified", "patch": "+ \u0410 \u274f"},
            {"filename": "STATE.md", "status": "modified"},
            {"filename": f"archives/STATE-{SLUG}-20261222.md", "status": "renamed"}])
        self.env.update(PYTHONIOENCODING="cp1252", PYTHONUTF8="0")  # a plain Windows PC, whatever this machine is set to
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "close-out: complete")

    def test_lost_output_is_not_checked_never_missing(self):
        self.set_fixture()
        data = json.loads(self.fixture.read_text(encoding="utf-8"))
        data["__empty__"] = ["repos/acme/widget/pulls/7/files?per_page=100&page=1"]
        self.fixture.write_text(json.dumps(data), encoding="utf-8")
        code, out = self.check()
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)
        self.assertNotIn("MISSING", out)

    def test_needs_repo_and_pr(self):
        code, _ = self.run_check("--repo", "acme/widget")
        self.assertEqual(code, 2)


class SameFormatRulesAsTheStateLint(unittest.TestCase):
    """The check carries its own copy of the state format (a repo has no plugin scripts in CI); it must never
    drift from scripts/state/state_lint.py."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts" / "state"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts" / "state"))
        self.check = load(CHECK)
        self.lint = load(ROOT / "scripts" / "state" / "state_lint.py")

    def test_same_problems_on_the_same_samples(self):
        good = good_state()
        broken = [
            good + "filler\n" * 20,
            good.replace("# STATE (max 30 lines, overwrite only)", "# STATE"),
            good.replace("Last_Verified_SHA: abc1234\n", ""),
            good.replace("Updated: 2026-12-22 -- Claude (one)", "Updated: yesterday"),
            good.replace("## Active Blocker", "## Blockers"),
            good.replace("- Spec_Ref: none\n", ""),
            good.replace("- Status: NONE", "- Status: maybe"),
            good.replace("- [NEXT] build the next part", "- build the next part"),
            good.replace("- [NEXT] build the next part", "- [NEXT] build (carried 2)"),
            good + "- [DONE] shipped\n- [BKLG] later\n- [ADR] why\n",
            good + "- Owner_Notes: none\n",
            good + "- Question_Counter: A01\n",
            "", "state\n",
        ]
        fine = [good, (ROOT / "STATE.md").read_text(encoding="utf-8"),
                good + "- Question_Counter: U16\n- Last_Cleanup: 2026-12-22 @ abc1234\n- Kept_Branches: none\n"]
        for text in broken + fine:
            self.assertEqual(self.check.state_problems(text), self.lint.lint_text(text), text[:80])
        for text in broken:
            self.assertTrue(self.check.state_problems(text), text[:80])
        for text in fine:
            self.assertEqual(self.check.state_problems(text), [], text[:80])

    def test_same_constants(self):
        for name in ("MAX_LINES", "TITLE", "HEADER_KEYS", "SECTIONS", "SECTION_KEYS", "OPTIONAL_POINTER_KEYS",
                     "ALLOWED_TAG", "TAGS"):
            self.assertEqual(getattr(self.check, name), getattr(self.lint, name), name)
        for name in ("POINTER_LINE", "CARRIED", "STATUS", "UPDATED", "QUESTION_COUNTER"):
            self.assertEqual(getattr(self.check, name).pattern, getattr(self.lint, name).pattern, name)
            self.assertEqual(getattr(self.check, name).flags, getattr(self.lint, name).flags, name)


class RuleMarks(RepoBase):
    """D-2026-12-26-new-rules-name-their-test: only what a PR adds is held, never what the repo already holds."""

    OLD = "# Decisions\n\n## D-2026-01-01-old: an old one\n- **Decision:** x\n"
    LONG_RULE = "- Every bracket drawing shows the bend radius in the title block and never in a loose note.\n"

    def setUp(self):
        super().setUp()
        git(self.repo, "checkout", "-q", "main")
        self.commit("DECISIONS.md", self.OLD)
        self.commit("tests/test_bend.py", "x\n")
        self.commit("AGENTS.md", "# Guide\n" + self.LONG_RULE)
        git(self.repo, "branch", "-q", "-f", BR, "main")
        git(self.repo, "checkout", "-q", BR)

    def rules(self, *extra):
        return self.run_check("--rules", "main", *extra, cwd=self.repo)

    def entry(self, tail, ident="D-2026-02-02-new"):
        self.commit("DECISIONS.md", f"{self.OLD}\n## {ident}: a new one\n- **Decision:** y\n{tail}")
        return self.rules()

    def test_new_decision_without_a_test_fails_and_the_old_one_does_not(self):
        code, out = self.entry("")
        self.assertEqual(code, 1, out)
        self.assertIn("D-2026-02-02-new names no test and gives no reason", out)
        self.assertNotIn("D-2026-01-01-old", out)
        self.assertIn("close-out: missing decision-test", out)

    # one-line decisions (reported from two repos, 2026-12-27: four new ones read as "new decisions: none")
    def line(self, text):
        lines = ("# Decisions\n\n## 2026\n\n- 2026-01-01 ADR-2026-01-01-old-line (owner): kept as it was.\n\n"
                 "- 2026-01-02: an old dated line with no id at all.\n")
        self.commit("DECISIONS.md", lines)
        git(self.repo, "branch", "-q", "-f", "main", BR)
        self.commit("DECISIONS.md", f"{lines}\n{text}")
        return self.rules()

    def test_one_line_decision_with_an_id_is_read(self):
        code, out = self.line("- 2026-02-02 ADR-2026-02-02-fuse-map (owner): fuses follow the map.\n")
        self.assertEqual(code, 1, out)
        self.assertIn("ADR-2026-02-02-fuse-map names no test and gives no reason", out)
        self.assertNotIn("old-line", out)
        self.assertNotIn("2026-01-02", out)

    def test_one_line_decision_forms_that_pass(self):
        for text in ("- 2026-02-02 ADR-2026-02-02-fuse-map (owner): fuses follow the map. Check: tests/test_bend.py.\n",
                     "- 2026-02-02 ADR-2026-02-02-fuse-map: fuses follow the map. Test: `test_bend` holds it.\n",
                     "- **D-2026-02-02-fuse-map**: fuses follow the map. No test: only a person can judge it.\n",
                     "- 2026-02-02: Fuses follow the map (the owner).\n  - **Tests:** `tests/test_bend.py`\n",
                     "- 2026-02-02: Fuses follow the map.\n\n  - **No test:** only a person can judge the wording\n"):
            code, out = self.line(text)
            self.assertEqual(code, 0, text + out)
            self.assertIn("new decisions name their test or say why none can hold them: 1", out)

    def test_dated_line_with_no_id_is_read_and_held(self):
        code, out = self.line("- 2026-02-02: Fuses follow the map (the owner).\n  - why: the map is the source.\n")
        self.assertEqual(code, 1, out)
        self.assertIn("2026-02-02 fuses follow the map the owner names no test and gives no reason", out)

    def test_two_dated_adr_headings_are_two_decisions(self):
        self.commit("DECISIONS.md", f"{self.OLD}\n## ADR-2026-02-02-a: one\n- **Tests:** `tests/test_bend.py`\n"
                                    "\n## ADR-2026-02-03-b: two\n- **Decision:** y\n")
        code, out = self.rules()
        self.assertEqual(code, 1, out)
        self.assertIn("ADR-2026-02-03-b names no test", out)
        self.assertNotIn("ADR-2026-02-02-a", out)

    def test_ids_with_no_readable_entry_get_a_note(self):
        self.commit("DECISIONS.md", "# Decisions\n\n| id | what |\n|---|---|\n| ADR-2026-02-02-a | fuses |\n")
        code, out = self.rules()
        self.assertIn("NOTE", out)
        self.assertIn("holds decision IDs but no entry this check can read", out)

    def test_ci_runs_the_rule_marks_and_no_label_waives_them(self):
        self.entry("")
        self.archive()
        code, out = self.check(labels=["no-state-change"])
        self.assertEqual(code, 1, out)
        self.assertIn("::error title=PR close-out: decision-test::", out)

    def test_forms_that_pass(self):
        for tail in ("- **Tests:** `tests/test_bend.py` (both sides).\n", "- Tests: test_bend.py\n",
                     "- **Test:** new cases in\n  `tests/test_bend.py`\n", "- **Tests:** the `test_bend` check\n",
                     "- **No test:** only a person can judge the wording\n", "- No test: only a person can judge it\n"):
            code, out = self.entry(tail)
            self.assertEqual(code, 0, tail + out)
            self.assertIn("say why none can hold them: 1", out)

    def test_forms_that_fail(self):
        for tail, why in (("- **Tests:** yes, all pass\n", "names no file or check"),
                          ("- **Tests:** `tests/test_gone.py`\n", "names no file or check"),
                          ("- **No test:** none\n", "not why"), ("- **No test:**\n", "not why"),
                          ("- **Rejected:** a test in tests/test_bend.py\n", "names no test")):
            code, out = self.entry(tail)
            self.assertEqual(code, 1, tail + out)
            self.assertIn(why, out)

    def test_adr_numbers_and_code_blocks(self):
        code, out = self.entry("", ident="ADR-349")
        self.assertEqual(code, 1, out)
        self.assertIn("ADR-349", out)
        self.commit("DECISIONS.md", self.OLD + "\n```\n## D-2026-02-02-sample: only an example\n```\n")
        self.assertEqual(self.rules()[0], 0)

    def test_moving_or_editing_an_old_entry_is_not_new(self):
        self.commit("DECISIONS.md", "# Decisions\n")
        self.commit("archives/DECISIONS-20260301.md", self.OLD.replace("- **Decision:** x", "- **Decision:** x, moved"))
        code, out = self.rules()
        self.assertEqual(code, 0, out)
        self.assertIn("new decisions: none", out)

    def test_entries_from_before_the_check_arrived_pass(self):
        self.entry("")  # already on a long-lived branch when the check comes
        self.commit(".github/pr-closeout-check.py", CHECK.read_text(encoding="utf-8"))
        code, out = self.rules()
        self.assertEqual(code, 0, out)
        with (self.repo / "DECISIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## D-2026-03-03-later: after the check\n- **Decision:** z\n")
        git(self.repo, "commit", "-q", "-am", "later")
        code, out = self.rules()
        self.assertEqual(code, 1, out)
        self.assertIn("D-2026-03-03-later", out)
        self.assertNotIn("D-2026-02-02-new", out)

    def test_a_rule_written_twice_fails(self):
        self.commit(".claude/rules/drawings.md", "# Drawings\n" + self.LONG_RULE.replace("bend radius", "**bend\n  radius**"))
        code, out = self.rules()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing rule-once", out)
        self.assertIn("AGENTS.md:2", out)

    def test_a_double_the_repo_already_holds_passes_and_a_move_passes(self):
        git(self.repo, "checkout", "-q", "main")
        self.commit(".claude/rules/drawings.md", self.LONG_RULE)
        git(self.repo, "checkout", "-q", "-B", BR)
        self.commit(".claude/rules/drawings.md", self.LONG_RULE + "- Another rule about something else entirely, on its own line.\n")
        self.assertEqual(self.rules()[0], 0)
        self.commit("AGENTS.md", "# Guide\n")
        self.commit(".claude/rules/drawings.md", self.LONG_RULE)
        self.assertEqual(self.rules()[0], 0)

    def test_a_close_rule_is_only_a_note(self):
        self.commit(".claude/rules/drawings.md", self.LONG_RULE.replace("bracket", "panel"))
        code, out = self.rules()
        self.assertEqual(code, 0, out)
        self.assertIn("NOTE", out)
        self.assertIn("almost the same as AGENTS.md:2", out)

    def test_the_shipped_rule_file_is_never_held(self):
        self.commit(".claude/rules/00-state-protocol.md", self.LONG_RULE + "filler\n" * 300)
        code, out = self.rules()
        self.assertEqual(code, 0, out)

    def test_rule_file_length(self):
        self.commit(".claude/rules/big.md", "short\n" * 201)
        code, out = self.rules()
        self.assertEqual(code, 1, out)
        self.assertIn("close-out: missing rule-length", out)
        self.commit(".claude/rules/big.md", "short\n" * 200)
        self.assertEqual(self.rules()[0], 0)

    def test_a_file_already_too_long_may_change_but_not_grow(self):
        git(self.repo, "checkout", "-q", "main")
        self.commit("AGENTS.md", "filler words\n" * 400)
        git(self.repo, "checkout", "-q", "-B", BR)
        self.commit("AGENTS.md", "filler words\n" * 400 + "- One pointer: see .claude/rules/big.md\n")
        self.assertEqual(self.rules()[0], 0)
        self.commit("AGENTS.md", "filler words\n" * 450)
        self.assertEqual(self.rules()[0], 1)

    def test_state_in_a_subfolder_reads_that_folder_only(self):
        self.commit("DECISIONS.md", self.OLD + "\n## D-2026-02-02-theirs: not ours\n- **Decision:** y\n")
        self.commit("mod/DECISIONS.md", "## D-2026-02-02-ours: ours\n- **Decision:** y\n")
        code, out = self.rules("--state-dir", "mod")
        self.assertEqual(code, 1, out)
        self.assertIn("D-2026-02-02-ours", out)
        self.assertNotIn("theirs", out)

    def test_unknown_base_is_not_a_pass(self):
        code, out = self.run_check("--rules", "origin/gone", cwd=self.repo)
        self.assertEqual(code, 2, out)
        self.assertIn("close-out: not checked", out)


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
