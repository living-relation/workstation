"""hooks/cloud-git-hooks.py switches the git hook pack on in cloud clones (D-2026-12-22-cloud-git-hooks).

Found 2026-12-22: in a fresh cloud clone core.hooksPath was empty, so the pack's pre-commit (state lint,
source-of-truth check, secret scan) never ran. The hook sets it when it is empty or an older plugin copy,
keeps any other value, chains a repo's .githooks, and runs only in cloud sessions.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "cloud-git-hooks.py"
PACK = (ROOT / "hooks" / "git").resolve()

spec = importlib.util.spec_from_file_location("cloud_git_hooks", HOOK)
cgh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cgh)


def git(repo, *args, env=None, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], check=check, capture_output=True, text=True,
                          env=env)


def hooks_path(repo):
    return git(repo, "config", "--local", "--get", "core.hooksPath", check=False).stdout.strip()


class CloudGitHooksTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        # A clean git config: the runner's own global core.hooksPath (if any) must not leak in.
        self.env = mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(self.tmp / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
            "WORKSTATION_CLOUD_HOOKS_FETCH": "off", "WORKSTATION_CLOUD_HOOKS": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self._tmp.cleanup()

    def make_repo(self, name):
        repo = self.tmp / "clones" / name
        repo.parent.mkdir(exist_ok=True)
        git(self.tmp, "init", "-q", "-b", "main", str(repo))
        return repo

    def test_empty_path_is_set_to_this_pack(self):
        repo = self.make_repo("a")
        notes = cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)
        self.assertTrue(any("hooks path set" in n for n in notes))

    def test_session_folder_above_the_clones_wires_each_clone(self):
        a, b = self.make_repo("a"), self.make_repo("b")
        (self.tmp / "clones" / "not-a-repo").mkdir()
        cgh.run(self.tmp / "clones")
        self.assertEqual(Path(hooks_path(a)).resolve(), PACK)
        self.assertEqual(Path(hooks_path(b)).resolve(), PACK)

    def test_other_value_is_kept(self):
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", ".githooks")
        self.assertEqual(cgh.run(repo), [])
        self.assertEqual(hooks_path(repo), ".githooks")

    def test_older_plugin_copy_is_replaced(self):
        repo = self.make_repo("a")
        old = self.tmp / "plugins" / "synced" / "x" / "workstation-core~g1"
        (old / ".claude-plugin").mkdir(parents=True)
        (old / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "workstation-core"}))
        (old / "hooks" / "git").mkdir(parents=True)
        git(repo, "config", "core.hooksPath", str(old / "hooks" / "git"))
        notes = cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)
        self.assertIn("older plugin copy", notes[0])

    def test_gone_plugin_copy_is_replaced(self):
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", (self.home / ".claude/plugins/synced/x/gone-folder/hooks/git").as_posix())
        cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)

    def test_unreadable_path_does_not_crash(self):
        with mock.patch.object(Path, "is_file", side_effect=PermissionError(13, "denied")):
            self.assertTrue(cgh.is_old_plugin_pack("/x/workstation-core~g3/hooks/git"))
            self.assertFalse(cgh.is_old_plugin_pack("/root/.claude/plugins/synced/x/other/hooks/git"))

    def test_another_plugins_pack_is_kept(self):
        repo = self.make_repo("a")
        other = self.tmp / "other-plugin"
        (other / ".claude-plugin").mkdir(parents=True)
        (other / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "something-else"}))
        (other / "hooks" / "git").mkdir(parents=True)
        git(repo, "config", "core.hooksPath", str(other / "hooks" / "git"))
        self.assertEqual(cgh.run(repo), [])

    def test_githooks_folder_is_chained(self):
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        cgh.run(repo)
        chain = git(repo, "config", "--get", "workstation.chainHooksPath", check=False).stdout.strip()
        self.assertEqual(chain, ".githooks")

    def test_this_pack_already_set_is_silent(self):
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", str(PACK))
        self.assertEqual(cgh.run(repo), [])

    def test_repo_off_switch(self):
        repo = self.make_repo("a")
        git(repo, "config", "workstation.cloudHooks", "off")
        cgh.run(repo)
        self.assertEqual(hooks_path(repo), "")

    def test_hook_does_nothing_outside_the_cloud(self):
        repo = self.make_repo("a")
        env = dict(os.environ, CLAUDE_CODE_REMOTE="")
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(repo)}), text=True,
                           capture_output=True, env=env)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(hooks_path(repo), "")

    def test_hook_in_the_cloud_sets_the_path_and_says_so(self):
        repo = self.make_repo("a")
        env = dict(os.environ, CLAUDE_CODE_REMOTE="true")
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(repo)}), text=True,
                           capture_output=True, env=env)
        self.assertEqual(p.returncode, 0)
        self.assertIn("Cloud git hooks", p.stdout)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)

    def test_pin_matches_fetch_script(self):
        pin = cgh.pinned_gitleaks()
        self.assertIsNotNone(pin, "scripts/fetch-gitleaks.sh SHA line and .gitleaks-version must agree")
        self.assertEqual(pin[0], (ROOT / ".gitleaks-version").read_text().strip())

    def test_missing_gitleaks_is_fetched_once(self):
        repo = self.make_repo("a")
        dest = self.tmp / "bin"
        with mock.patch.dict(os.environ, {"WORKSTATION_CLOUD_HOOKS_FETCH": "on",
                                          "WORKSTATION_CLOUD_GITLEAKS_DIR": str(dest)}), \
                mock.patch.object(cgh, "gitleaks_found", return_value=False), \
                mock.patch.object(cgh, "fetch_gitleaks", return_value="") as fetch:
            notes = cgh.run(repo)
        fetch.assert_called_once_with(dest)
        self.assertTrue(any("gitleaks installed" in n for n in notes))

    def test_failed_fetch_is_a_note_not_an_error(self):
        repo = self.make_repo("a")
        with mock.patch.dict(os.environ, {"WORKSTATION_CLOUD_HOOKS_FETCH": "on"}), \
                mock.patch.object(cgh, "gitleaks_found", return_value=False), \
                mock.patch.object(cgh, "fetch_gitleaks", return_value="curl is missing"):
            notes = cgh.run(repo)
        self.assertTrue(any("curl is missing" in n for n in notes))

    def test_registered_once_at_session_start(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        cmds = [h["command"] for g in hooks["SessionStart"] for h in g["hooks"] if "cloud-git-hooks.py" in h["command"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/run-py.sh", cmds[0])


if __name__ == "__main__":
    unittest.main()
