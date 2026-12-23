"""Tests for the trunk STATE freshness gate (.github/state-fresh.sh and its git-checker template)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from find_git_bash import NOT_FOUND, find_git_bash  # noqa: E402
GATE = ROOT / ".github" / "state-fresh.sh"
TEMPLATE = ROOT / "skills" / "git-checker" / "hooks" / "state-fresh.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "state-fresh.yml"
WORKFLOW_TEMPLATE = ROOT / "skills" / "git-checker" / "hooks" / "state-fresh.yml"

BASH = find_git_bash()


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


class FreshTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "r"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "core.hooksPath", str(Path(self._tmp.name) / "no-hooks"))
        self.commit("STATE.md", "state\n")
        self.commit("app.py", "a = 1\n")
        git(self.repo, "checkout", "-q", "-b", "feat")

    def tearDown(self):
        self._tmp.cleanup()

    def commit(self, rel, text="x\n"):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", rel)
        git(self.repo, "commit", "-q", "-m", rel)

    def run_gate(self, *extra, env=None):
        if not BASH:
            self.fail(NOT_FOUND)
        full = {k: v for k, v in os.environ.items() if not k.startswith("WORKSTATION_STATE_")}
        full.update(env or {})
        return subprocess.run([str(BASH), str(GATE), "main", "HEAD", *extra], cwd=self.repo,
                              capture_output=True, text=True, env=full)

    def test_template_and_copy_match(self):
        self.assertEqual(GATE.read_bytes(), TEMPLATE.read_bytes())
        self.assertEqual(WORKFLOW.read_bytes(), WORKFLOW_TEMPLATE.read_bytes())

    def test_no_label_skips_the_check(self):
        # D-2026-12-23-state-fresh-no-label: the script says the label is no way round it, so the workflow has none
        text = WORKFLOW_TEMPLATE.read_text(encoding="utf-8")
        self.assertNotIn("labels", text)
        self.assertNotIn("no-state-change", text)

    def test_docs_only_passes(self):
        self.commit("README.md", "docs\n")
        self.commit("docs/guide.txt", "docs\n")
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("no code changed", result.stdout)

    def test_code_without_state_fails(self):
        self.commit("app.py", "a = 2\n")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("does not rewrite STATE.md", result.stdout)
        self.assertIn("app.py", result.stdout)
        self.assertIn("no-state-change", result.stdout)

    def test_code_with_state_passes(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", "state 2\n")
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("STATE.md rewritten", result.stdout)

    def test_branch_state_alone_is_not_enough(self):
        self.commit("app.py", "a = 2\n")
        self.commit("archives/STATE-feat-20261212.md", "branch\n")
        self.assertEqual(self.run_gate().returncode, 1)

    def test_state_subfolder(self):
        self.commit("app.py", "a = 2\n")
        self.commit("STATE.md", "root state is not the module's\n")
        self.assertEqual(self.run_gate("docs/mod").returncode, 1)
        self.commit("docs/mod/STATE.md", "module state\n")
        result = self.run_gate("docs/mod")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.run_gate(env={"WORKSTATION_STATE_DIR": "docs/mod"}).returncode, 0)

    def test_code_pattern_env_scopes_the_check(self):
        self.commit("other_team/x.py", "x\n")
        self.assertEqual(self.run_gate(env={"WORKSTATION_STATE_CODE": "^apps/mine/"}).returncode, 0)
        self.commit("apps/mine/y.py", "y\n")
        self.assertEqual(self.run_gate(env={"WORKSTATION_STATE_CODE": "^apps/mine/"}).returncode, 1)

    def test_bad_folder_is_refused(self):
        self.assertEqual(self.run_gate("../x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
