"""The hooks/git pack's pre-commit refuses a commit that adds a backup copy or a HANDOFF file.

Found 2026-12-22 (rule audit): "no backups, no .bak files" and "no HANDOFF files" were text only; nothing
stopped such a file from being committed. The pack now names each one and blocks the commit, in every repo.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "hooks" / "git"
sys.path.insert(0, str(ROOT / "scripts"))
from find_git_bash import NOT_FOUND, find_git_bash  # noqa: E402


def git(repo, *args, env=None, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], check=check, capture_output=True, text=True,
                          env=env)


@unittest.skipUnless(find_git_bash() and os.name != "nt", NOT_FOUND + " (the run test uses POSIX hook exec)")
class LeftoverFilesStepTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.repo = tmp / "r"
        own = tmp / "own-hooks"
        own.mkdir()
        git(tmp, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "config", "core.hooksPath", str(PACK))
        git(self.repo, "config", "workstation.chainHooksPath", str(own))
        git(self.repo, "config", "workstation.stateTools", str(ROOT / "scripts" / "state"))
        # No gitleaks: that step says it was skipped and never fails, so only the file step decides.
        self.env = dict(os.environ, WORKSTATION_GITLEAKS=str(tmp / "no-such-gitleaks"))

    def tearDown(self):
        self._tmp.cleanup()

    def commit(self, *names, add=True):
        for name in names:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")
            if add:
                git(self.repo, "add", "--", name)
        return git(self.repo, "commit", "-q", "-m", "c", env=self.env, check=False)

    def test_backup_copies_block_the_commit(self):
        for name in ("notes.md.bak", "src/app.bak.py", "data.backup", "merge.orig", "old~",
                     "docs/plan - Copy.md", "docs/plan - Copy (2).md", "Report - Copy"):
            with self.subTest(name=name):
                result = self.commit(name)
                self.assertNotEqual(result.returncode, 0, name)
                self.assertIn("%s is a backup copy" % name, result.stderr)
                self.assertIn("git restore --staged", result.stderr)
                git(self.repo, "rm", "-q", "--cached", "--", name)

    def test_handoff_files_block_the_commit(self):
        for name in ("HANDOFF.md", "handoff", "docs/HANDOFF-2026-12-22.md", "Handoff_notes.txt",
                     "handoffs/next.md", "docs/handoffs/a/b.json"):
            with self.subTest(name=name):
                result = self.commit(name)
                self.assertNotEqual(result.returncode, 0, name)
                self.assertIn("%s is a HANDOFF file" % name, result.stderr)
                git(self.repo, "rm", "-q", "--cached", "--", name)

    def test_ordinary_names_pass(self):
        result = self.commit("README.md", "context/cursor/handoff-at-80.py", "skills/agent-handoff-pack/SKILL.md",
                             "scripts/test_install_no_backups.py", "docs/backup-plan.md", "bakery.txt",
                             "commands/toolkit-patch-handoff.md", "copy.md")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_bad_file_is_named(self):
        result = self.commit("a.bak", "HANDOFF.md", "ok.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("a.bak is a backup copy", result.stderr)
        self.assertIn("HANDOFF.md is a HANDOFF file", result.stderr)
        self.assertNotIn("ok.md is", result.stderr)

    def test_guard_allow_lists_an_exception(self):
        (self.repo / ".guard-allow").write_text("fixtures/sample.bak\n", encoding="utf-8")
        git(self.repo, "add", ".guard-allow")
        self.assertEqual(self.commit("fixtures/sample.bak").returncode, 0)
        self.assertNotEqual(self.commit("fixtures/other.bak").returncode, 0)

    def test_a_file_already_in_the_repo_is_left_alone(self):
        (self.repo / ".guard-allow").write_text("legacy.bak\n", encoding="utf-8")
        git(self.repo, "add", ".guard-allow")
        self.assertEqual(self.commit("legacy.bak").returncode, 0)
        git(self.repo, "rm", "-q", ".guard-allow")
        git(self.repo, "commit", "-q", "-m", "drop the list", env=self.env)
        (self.repo / "legacy.bak").write_text("changed\n", encoding="utf-8")
        git(self.repo, "add", "legacy.bak")
        result = git(self.repo, "commit", "-q", "-m", "edit", env=self.env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_runs_in_a_repo_with_no_state_files(self):
        self.assertFalse((self.repo / "STATE.md").exists())
        self.assertNotEqual(self.commit("x.bak").returncode, 0)


if __name__ == "__main__":
    unittest.main()
