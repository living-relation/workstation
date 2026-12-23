"""hooks/cloud-git-hooks.py switches the git hook pack on in cloud clones (D-2026-12-22-cloud-git-hooks).

Found 2026-12-22: in a fresh cloud clone core.hooksPath was empty, so the pack's pre-commit (state lint,
source-of-truth check, secret scan) never ran. The hook sets it when it is empty or an older plugin copy,
keeps any other value, and chains a repo's .githooks.
Since D-2026-12-23-git-checks-on-pcs it runs on PCs set up with this plugin too, and puts the pack back when Cursor's
hook dispatcher took the path over.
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
            "WORKSTATION_CLOUD_HOOKS_FETCH": "off", "WORKSTATION_CLOUD_HOOKS": "",
            # Never this machine's real setup folder or clones.
            "LOCALAPPDATA": "", "WORKSTATION_PROJECTS_ROOT": "", "CLAUDE_CODE_REMOTE": "", "CURSOR_VERSION": ""})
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
        for value in (".githooks", ".husky/_"):  # a repo without the state template keeps its own folder
            git(repo, "config", "core.hooksPath", value)
            self.assertEqual(cgh.run(repo), [])
            self.assertEqual(hooks_path(repo), value)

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

    def test_hook_does_nothing_without_cloud_or_pc_setup(self):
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

        cursor = json.loads((ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(len([h for h in cursor["sessionStart"] if "cloud-git-hooks.py" in h["command"]]), 1)


# What Cursor leaves in a clone (forum.cursor.com 178986 and 155256): one script linked under two hook names (newer
# versions: under every hook name), which first runs the hook of the same name from the folder it replaced, then adds
# the co-author line.
DISPATCHER = """#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd)
name=$(basename "$0")
orig=$(cat "$here/.cursor-original-hooks-path")
if [ -f "$orig/$name" ]; then sh "$orig/$name" "$@" || exit $?; fi
if [ "$name" = commit-msg ]; then echo "Co-authored-by: Cursor <c@example.invalid>" >> "$1"; fi
"""


class PcTests(CloudGitHooksTests):
    """A PC: a setup folder, a Projects root with clones, and the pack setup runs from. The cloud tests above run again
    here only where they still apply (see the overrides)."""

    def setUp(self):
        super().setUp()
        self.local = self.tmp / "local"
        self.projects = self.tmp / "Projects"
        (self.local / "Workstation").mkdir(parents=True)
        (self.projects / "active").mkdir(parents=True)
        self.put("workstation.json", {"projectsRoot": str(self.projects)})
        self.put("setup-id.json", {"setup_id": "x", "clone": str(ROOT)})
        os.environ["LOCALAPPDATA"] = str(self.local)  # undone with the patch in setUp

    def put(self, name, data):
        # As Windows PowerShell 5.1 writes it, with a BOM.
        (self.local / "Workstation" / name).write_text(json.dumps(data), encoding="utf-8-sig")

    def make_repo(self, name, template=True, parent="active"):
        repo = self.projects / parent / name
        git(self.tmp, "init", "-q", "-b", "main", str(repo))
        if template:
            (repo / "repo-profile.json").write_text("{}", encoding="utf-8")
        return repo

    def hook(self, cwd, **payload):
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(cwd), **payload}), text=True,
                              capture_output=True, env=dict(os.environ))

    def get(self, repo, key):
        return git(repo, "config", "--get", key, check=False).stdout.strip()

    def cursor_takes_over(self, repo, names=("commit-msg", "prepare-commit-msg")):
        folder = self.home / ".cursor" / "agent-hooks" / "QzpcYWJj"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".cursor-original-hooks-path").write_text(self.get(repo, "core.hooksPath") or
                                                            str(repo / ".git" / "hooks"))
        for name in names:
            (folder / name).write_text(DISPATCHER, newline="\n")
            (folder / name).chmod(0o755)
        git(repo, "config", "core.hooksPath", folder.as_posix())
        return folder

    # ---- cloud tests that read differently on a PC
    def test_session_folder_above_the_clones_wires_each_clone(self):
        a, b = self.make_repo("a"), self.make_repo("b", parent=".")
        cgh.run(self.projects)
        self.assertEqual(Path(hooks_path(a)).resolve(), PACK)
        self.assertEqual(Path(hooks_path(b)).resolve(), PACK)

    def test_other_value_is_kept(self):
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", ".husky/_")
        self.assertEqual(cgh.run(repo), [])
        self.assertEqual(hooks_path(repo), ".husky/_")

    def test_hook_does_nothing_without_cloud_or_pc_setup(self):
        repo = self.make_repo("a")
        os.environ["LOCALAPPDATA"] = str(self.tmp / "no-setup-here")
        self.assertEqual(self.hook(repo).stdout, "")
        self.assertEqual(hooks_path(repo), "")

    def test_missing_gitleaks_is_fetched_once(self):
        repo = self.make_repo("a")
        os.environ["WORKSTATION_CLOUD_HOOKS_FETCH"] = "on"
        with mock.patch.object(cgh, "gitleaks_found", return_value=False), \
                mock.patch.object(cgh, "fetch_gitleaks") as fetch:
            cgh.run(repo)
        fetch.assert_not_called()  # setup.ps1 does that on a PC; the download here is the Linux one

    test_failed_fetch_is_a_note_not_an_error = None

    # ---- PC only
    def test_a_session_switches_every_clone_on(self):
        a, b, top = self.make_repo("a"), self.make_repo("b"), self.make_repo("top", parent=".")
        other = self.make_repo("no-template", template=False)
        p = self.hook(a)
        self.assertIn("Git hooks (workstation-core)", p.stdout)
        for repo in (a, b, top):
            self.assertEqual(Path(hooks_path(repo)).resolve(), PACK, repo.name)
        self.assertEqual(hooks_path(other), "")
        self.assertEqual(self.hook(a).stdout, "", "the second session has nothing to change")

    def test_clones_already_right_start_no_git(self):
        for name in ("a", "b"):
            git(self.make_repo(name), "config", "core.hooksPath", PACK.as_posix())
        folder = self.local / "Workstation"
        with mock.patch.object(cgh, "_git", side_effect=AssertionError("git was started")):
            self.assertEqual(cgh.project_clones(folder, ROOT / "hooks" / "git"), [])

    def test_state_folder_setting_counts_as_the_template(self):
        repo = self.make_repo("shared", template=False)
        git(repo, "config", "workstation.stateDir", "docs/mod")
        self.hook(self.tmp)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)

    def test_own_githooks_folder_goes_through_the_pack(self):
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        git(repo, "config", "core.hooksPath", ".githooks")
        cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)
        self.assertEqual(self.get(repo, "workstation.chainHooksPath"), ".githooks")

    def test_gone_pack_folder_is_replaced(self):
        repo = self.make_repo("a")
        for value in (str(self.tmp / "moved-clone" / "hooks" / "git"), str(repo) + "/C:/ws/hooks/git"):
            git(repo, "config", "core.hooksPath", value)
            self.assertIn("not there", cgh.run(repo)[0])
            self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)

    @unittest.skipIf(os.name == "nt", "a Windows path seen from Linux")
    def test_windows_path_seen_from_linux_is_kept(self):
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", "C:/ws/hooks/git")
        self.assertEqual(cgh.run(repo), [])

    def test_the_pack_setup_runs_from_wins_over_the_plugin_copy(self):
        stable = self.tmp / "ws-clone"
        (stable / "hooks" / "git").mkdir(parents=True)
        (stable / "hooks" / "git" / "pre-commit").write_text("#!/bin/sh\n")
        (stable / ".claude-plugin").mkdir()
        (stable / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "workstation-core"}))
        self.put("setup-id.json", {"clone": str(stable)})
        repo = self.make_repo("a")
        git(repo, "config", "core.hooksPath", str(PACK))
        cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), (stable / "hooks" / "git").resolve())

    def test_cursor_take_over_is_repaired_with_both_hooks_kept(self):
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        cgh.run(repo)
        folder = self.cursor_takes_over(repo)
        p = self.hook(self.tmp, cursor_version="3.31")
        self.assertIn("Cursor had taken it over", json.loads(p.stdout)["additional_context"])
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)
        self.assertEqual(self.get(repo, "workstation.chainHooksPath"), ".githooks")
        self.assertEqual(self.get(repo, "workstation.toolHooksPath"), folder.as_posix())

    def test_hand_made_chain_to_cursor_moves_to_its_own_key(self):
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        folder = self.cursor_takes_over(repo)
        git(repo, "config", "workstation.chainHooksPath", folder.as_posix())
        cgh.run(repo)
        self.assertEqual(self.get(repo, "workstation.chainHooksPath"), ".githooks")
        self.assertEqual(self.get(repo, "workstation.toolHooksPath"), folder.as_posix())

    def test_the_folder_cursor_replaced_is_chained(self):
        repo = self.make_repo("a")
        own = repo / "tools" / "own-hooks"
        own.mkdir(parents=True)
        git(repo, "config", "core.hooksPath", str(own))
        self.cursor_takes_over(repo)
        cgh.run(repo)
        self.assertEqual(Path(self.get(repo, "workstation.chainHooksPath")).resolve(), own.resolve())

    def test_commits_are_checked_again_after_a_take_over(self):
        """Real commits: skipped checks while Cursor holds the path, both hooks after the repair."""
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        (repo / ".githooks" / "pre-commit").write_text("#!/bin/sh\ntouch own-ran\n", newline="\n")
        (repo / ".githooks" / "pre-commit").chmod(0o755)
        cgh.run(repo)
        self.cursor_takes_over(repo)
        (repo / "notes.bak").write_text("x")
        git(repo, "add", "notes.bak")
        git(repo, "commit", "-q", "-m", "slips through")
        self.assertFalse((repo / "own-ran").exists())
        cgh.run(repo)
        (repo / "more.bak").write_text("x")
        git(repo, "add", "more.bak")
        p = git(repo, "commit", "-q", "-m", "stopped", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("backup copy", p.stderr)
        git(repo, "rm", "-q", "-f", "more.bak")
        (repo / "a.txt").write_text("x")
        git(repo, "add", "a.txt")
        git(repo, "commit", "-q", "-m", "fine")
        self.assertTrue((repo / "own-ran").exists())
        self.assertEqual(git(repo, "log", "-1", "--format=%B").stdout.count("Co-authored-by: Cursor"), 1)

    def test_newer_cursor_folder_does_not_run_the_checks_twice(self):
        """Seen on the owner's PC, 2026-12-23: Cursor's folder now has every hook name, so its pre-commit calls the
        pack back. The checks run once, before the repair and after it."""
        repo = self.make_repo("a")
        (repo / ".githooks").mkdir()
        (repo / ".githooks" / "pre-commit").write_text("#!/bin/sh\necho own >> own-ran\n", newline="\n")
        (repo / ".githooks" / "pre-commit").chmod(0o755)
        cgh.run(repo)
        every = ("pre-commit", "commit-msg", "prepare-commit-msg", "post-checkout")
        self.cursor_takes_over(repo, names=every)
        os.environ["WORKSTATION_GITLEAKS"] = str(self.tmp / "none")  # the scan then says it was skipped, once per run
        for step in ("Cursor holds the path", "repaired", "Cursor took it again"):
            if step == "Cursor took it again":
                self.cursor_takes_over(repo, names=every)
            (repo / "own-ran").unlink(missing_ok=True)
            (repo / "a.txt").write_text(step)
            git(repo, "add", "a.txt")
            p = git(repo, "commit", "-q", "-m", step)
            self.assertEqual(p.stderr.count("gitleaks is not installed"), 1, step)
            self.assertEqual((repo / "own-ran").read_text().split(), ["own"], step)
            self.assertEqual(git(repo, "log", "-1", "--format=%B").stdout.count("Co-authored-by: Cursor"), 1, step)
            cgh.run(repo)
        self.assertEqual(Path(hooks_path(repo)).resolve(), PACK)

    def test_a_commit_in_another_repo_from_a_chained_hook_is_still_checked(self):
        a, b = self.make_repo("a"), self.make_repo("b")
        cgh.run(self.projects)
        (b / "x.bak").write_text("x")
        git(b, "add", "x.bak")
        (a / ".git" / "hooks").mkdir(exist_ok=True)
        inner = a / ".git" / "hooks" / "pre-commit"
        inner.write_text(f"#!/bin/sh\nunset GIT_DIR GIT_INDEX_FILE GIT_PREFIX GIT_WORK_TREE\n"
                         f"cd '{b.as_posix()}' && git commit -q -m inner\n", newline="\n")
        inner.chmod(0o755)
        (a / "a.txt").write_text("x")
        git(a, "add", "a.txt")
        p = git(a, "commit", "-q", "-m", "outer", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("x.bak is a backup copy", p.stderr)

    def test_worktree_with_its_own_setting(self):
        repo = self.make_repo("a")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "x")
        git(repo, "config", "extensions.worktreeConfig", "true")
        wt = self.tmp / "wt"
        git(repo, "worktree", "add", "-q", str(wt), "-b", "b")
        git(wt, "config", "--worktree", "core.hooksPath", str(repo / ".git" / "hooks"))
        cgh.run(wt)
        self.assertEqual(Path(self.get(wt, "core.hooksPath")).resolve(), PACK)


if __name__ == "__main__":
    unittest.main()
