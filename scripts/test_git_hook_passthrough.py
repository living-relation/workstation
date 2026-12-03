"""The hooks/git pack passes every client hook it has no steps for through to the repo's own hooks.

Found 2026-12-03: a clone whose old hooks folder had commit-msg and prepare-commit-msg (a co-author
line) would have lost them when core.hooksPath moved to the pack, because the pack only had
pre-commit, post-checkout and post-merge.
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

PASS_THROUGH = ("applypatch-msg", "pre-applypatch", "post-applypatch", "pre-merge-commit",
                "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-rewrite",
                "pre-push", "pre-auto-gc")
OWN_STEPS = ("pre-commit", "post-checkout", "post-merge")


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], check=check, capture_output=True, text=True)


class PassThroughFilesTests(unittest.TestCase):
    def test_every_pass_through_hook_is_the_same_script(self):
        first = (PACK / PASS_THROUGH[0]).read_bytes()
        for name in PASS_THROUGH:
            self.assertEqual((PACK / name).read_bytes(), first, name)
            self.assertIn(b'chain_hook "$(basename "$0")" "$@"', first)

    def test_pass_through_hooks_are_executable_in_git(self):
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "hooks/git"],
                             capture_output=True, text=True, check=True).stdout
        modes = {line.split()[3].rsplit("/", 1)[1]: line.split()[0] for line in out.splitlines()}
        for name in PASS_THROUGH + OWN_STEPS:
            self.assertEqual(modes.get(name), "100755", name)


@unittest.skipUnless(find_git_bash() and os.name != "nt", NOT_FOUND + " (the run test uses POSIX hook exec)")
class PassThroughRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.repo = tmp / "r"
        self.own = tmp / "own-hooks"
        self.own.mkdir()
        git(tmp, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "config", "core.hooksPath", str(PACK))
        git(self.repo, "config", "workstation.chainHooksPath", str(self.own))
        git(self.repo, "config", "workstation.stateTools", str(ROOT / "scripts" / "state"))

    def tearDown(self):
        self._tmp.cleanup()

    def own_hook(self, name, body):
        path = self.own / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(0o755)

    def test_commit_msg_and_prepare_commit_msg_still_run(self):
        self.own_hook("prepare-commit-msg", 'printf "\\nCo-authored-by: x <x@example.invalid>\\n" >> "$1"\n')
        self.own_hook("commit-msg", 'grep -q "Co-authored-by" "$1" && touch "$(git rev-parse --show-toplevel)/.cm-ok"\n')
        (self.repo / "a.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        result = git(self.repo, "commit", "-q", "-m", "first", check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.repo / ".cm-ok").exists())
        message = git(self.repo, "log", "-1", "--format=%B").stdout
        self.assertIn("Co-authored-by: x", message)

    def test_a_failing_own_commit_msg_still_blocks(self):
        self.own_hook("commit-msg", 'echo own-commit-msg-refused >&2\nexit 1\n')
        (self.repo / "a.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        result = git(self.repo, "commit", "-q", "-m", "first", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("own-commit-msg-refused", result.stderr)
        self.assertEqual(git(self.repo, "rev-list", "--all", "--count", check=False).stdout.strip() or "0", "0")

    def test_a_dispatcher_that_calls_the_pack_back_does_not_loop(self):
        self.own_hook("commit-msg", '"%s/commit-msg" "$@"\necho dispatched >> "$(git rev-parse --show-toplevel)/.count"\n'
                      % PACK.as_posix())
        (self.repo / "a.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        result = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                 "commit", "-q", "-m", "first"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / ".count").read_text(encoding="utf-8").count("dispatched"), 1)

    def test_no_own_hook_is_a_quiet_pass(self):
        (self.repo / "a.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        result = git(self.repo, "commit", "-q", "-m", "first", check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
