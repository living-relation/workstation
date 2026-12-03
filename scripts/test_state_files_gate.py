"""Tests for the branch state gate (.github/state-files-gate.sh and its git-checker template)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from find_git_bash import NOT_FOUND, find_git_bash  # noqa: E402
GATE = ROOT / ".github" / "state-files-gate.sh"
TEMPLATE = ROOT / "skills" / "git-checker" / "hooks" / "state-files-gate.sh"

BASH = find_git_bash()


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


class GateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "r"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "core.hooksPath", str(Path(self._tmp.name) / "no-hooks"))

    def tearDown(self):
        self._tmp.cleanup()

    def commit(self, rel, text="x\n"):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", rel)
        git(self.repo, "commit", "-q", "-m", rel)

    def run_gate(self, *extra):
        if not BASH:
            self.fail(NOT_FOUND)
        return subprocess.run(
            [str(BASH), str(GATE), "HEAD", *extra],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )

    def test_template_and_copy_match(self):
        self.assertEqual(GATE.read_bytes(), TEMPLATE.read_bytes())

    @unittest.skipUnless(BASH, NOT_FOUND)
    def test_root_state_and_archives_pass(self):
        self.commit("STATE.md")
        self.commit("BACKLOG.md")
        self.commit("archives/STATE-feat-a-20261122.md")
        self.commit("docs/STATE-notes.md")
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(BASH, NOT_FOUND)
    def test_top_level_branch_state_fails(self):
        self.commit("STATE.md")
        self.commit("STATE-feat-a.md")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("STATE-feat-a.md", result.stdout)
        self.assertIn("archive-branch", result.stdout)

    @unittest.skipUnless(BASH, NOT_FOUND)
    def test_state_subfolder_branch_state_fails_and_archived_passes(self):
        self.commit("docs/mod/STATE.md")
        self.commit("STATE-unrelated.md")
        self.assertEqual(self.run_gate("docs/mod").returncode, 0)
        self.commit("docs/mod/STATE-feat-a.md")
        result = self.run_gate("docs/mod/")
        self.assertEqual(result.returncode, 1)
        self.assertIn("STATE-feat-a.md", result.stdout)
        self.assertIn("docs/mod", result.stdout)
        (self.repo / "docs" / "mod" / "archives").mkdir()
        git(self.repo, "mv", "docs/mod/STATE-feat-a.md", "docs/mod/archives/STATE-feat-a-20261202.md")
        git(self.repo, "commit", "-q", "-m", "archive")
        self.assertEqual(self.run_gate("docs/mod").returncode, 0)

    @unittest.skipUnless(BASH, NOT_FOUND)
    def test_state_subfolder_missing_passes_and_outside_path_errors(self):
        self.commit("README.md")
        self.assertEqual(self.run_gate("docs/none").returncode, 0)
        self.assertEqual(self.run_gate("../x").returncode, 2)
        self.assertEqual(self.run_gate("/abs").returncode, 2)


if __name__ == "__main__":
    unittest.main()
