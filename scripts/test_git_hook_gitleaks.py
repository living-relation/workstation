"""The hooks/git pack's pre-commit runs gitleaks on the staged changes.

Found 2026-12-15: a repo with the template's gitleaks files (.gitleaks.toml, scripts/run-gitleaks.sh)
and core.hooksPath on the pack, but no .githooks/pre-commit, never ran gitleaks, so a secret could be
committed. The pack now scans, says so and skips when gitleaks is missing, and does not scan twice
when the repo's own pre-commit already runs gitleaks.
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

# A stand-in gitleaks: fails when the staged diff holds the marker, logs each run.
FAKE = """#!/bin/sh
if [ "$1" = version ]; then echo 8.30.1; exit 0; fi
echo run >> "$FAKE_GITLEAKS_LOG"
git diff --cached | grep -q FAKE_SECRET_MARKER && { echo "leaks found: 1"; exit 1; }
echo "no leaks found"; exit 0
"""


def git(repo, *args, env=None, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], check=check, capture_output=True, text=True,
                          env=env)


@unittest.skipUnless(find_git_bash() and os.name != "nt", NOT_FOUND + " (the run test uses POSIX hook exec)")
class GitleaksStepTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.repo = tmp / "r"
        self.own = tmp / "own-hooks"
        self.own.mkdir()
        self.log = tmp / "gl.log"
        self.fake = tmp / "gitleaks"
        self.fake.write_text(FAKE, encoding="utf-8")
        self.fake.chmod(0o755)
        git(tmp, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "config", "core.hooksPath", str(PACK))
        git(self.repo, "config", "workstation.chainHooksPath", str(self.own))
        git(self.repo, "config", "workstation.stateTools", str(ROOT / "scripts" / "state"))
        self.env = dict(os.environ, WORKSTATION_GITLEAKS=str(self.fake), FAKE_GITLEAKS_LOG=str(self.log))

    def tearDown(self):
        self._tmp.cleanup()

    def commit(self, text, env=None):
        (self.repo / "a.txt").write_text(text, encoding="utf-8")
        git(self.repo, "add", "a.txt")
        return git(self.repo, "commit", "-q", "-m", "c", env=env or self.env, check=False)

    def runs(self):
        return self.log.read_text(encoding="utf-8").count("run") if self.log.exists() else 0

    def test_a_staged_secret_blocks_the_commit(self):
        result = self.commit("token = FAKE_SECRET_MARKER\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gitleaks found a secret", result.stderr)
        self.assertEqual(self.runs(), 1)

    def test_a_clean_commit_passes(self):
        result = self.commit("hello\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.runs(), 1)

    def test_missing_gitleaks_skips_and_says_so(self):
        env = dict(self.env, WORKSTATION_GITLEAKS=str(self.repo / "no-such-gitleaks"))
        result = self.commit("token = FAKE_SECRET_MARKER\n", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gitleaks is not installed, so the secret scan was skipped", result.stderr)

    def test_no_double_scan_when_the_repo_hook_runs_gitleaks(self):
        hook = self.own / "pre-commit"
        hook.write_text('#!/bin/sh\n# runs sh scripts/run-gitleaks.sh in the real repo\nexit 0\n', encoding="utf-8")
        hook.chmod(0o755)
        result = self.commit("token = FAKE_SECRET_MARKER\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.runs(), 0)

    def test_version_mismatch_warns_but_still_scans(self):
        (self.repo / ".gitleaks-version").write_text("9.9.9\n", encoding="utf-8")
        result = self.commit("token = FAKE_SECRET_MARKER\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("9.9.9 pinned", result.stderr)

    def test_real_gitleaks_blocks_a_fake_key(self):
        real = next((p for p in (ROOT / ".tools" / "gitleaks", ROOT / ".tools" / "gitleaks.exe") if p.is_file()), None)
        if real is None:
            self.skipTest("no pinned gitleaks in .tools (run scripts/fetch-gitleaks.sh)")
        env = dict(self.env, WORKSTATION_GITLEAKS=str(real))
        key = "AKIA" + "QYLPMN5HHHFPZAM2"  # split so this file holds no scannable key
        result = self.commit(f'aws_access_key_id = "{key}"\n', env=env)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("leaks found", result.stderr)


if __name__ == "__main__":
    unittest.main()
