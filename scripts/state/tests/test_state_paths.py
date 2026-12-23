import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from state_test_support import TempDirCase, git, make_repo, commit_file, run_tool

import state_paths


class SlugTests(unittest.TestCase):
    def test_branch_slug_replaces_non_alnum_and_lowercases(self):
        self.assertEqual(state_paths.slugify("Feature/Some_Thing.v2"), "feature-some-thing-v2")

    def test_slug_trims_dashes(self):
        self.assertEqual(state_paths.slugify("--a//b--"), "a-b")

    def test_trunk_uses_root_state(self):
        for branch in ("main", "master", None):
            self.assertEqual(state_paths.branch_state_name(branch), "STATE.md")

    def test_branch_uses_slug_state(self):
        self.assertEqual(state_paths.branch_state_name("team/w1-x"), "STATE-team-w1-x.md")


class RepoTrunkTests(TempDirCase):
    """A repo whose working trunk is not main/master/trunk names it (D-2026-12-12-state-fresh-gate)."""

    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp)
        self.env = {}

    def test_dev_is_a_branch_by_default(self):
        self.assertFalse(state_paths.is_trunk("dev", self.repo, env=self.env))
        self.assertEqual(state_paths.branch_state_name("dev", self.repo, env=self.env), "STATE-dev.md")

    def test_git_config_names_the_trunk(self):
        git(self.repo, "config", "workstation.trunk", "dev")
        self.assertTrue(state_paths.is_trunk("dev", self.repo, env=self.env))
        self.assertEqual(state_paths.branch_state_name("dev", self.repo, env=self.env), "STATE.md")
        self.assertFalse(state_paths.is_trunk("feat/x", self.repo, env=self.env))

    def test_repo_profile_base_branch_names_the_trunk(self):
        (self.repo / "repo-profile.json").write_text(json.dumps({"version": 1, "base_branch": "develop"}),
                                                     encoding="utf-8")
        self.assertTrue(state_paths.is_trunk("develop", self.repo, env=self.env))

    def test_env_wins_over_git_config(self):
        git(self.repo, "config", "workstation.trunk", "dev")
        env = {"WORKSTATION_TRUNK": "stable"}
        self.assertTrue(state_paths.is_trunk("stable", self.repo, env=env))
        self.assertFalse(state_paths.is_trunk("dev", self.repo, env=env))

    def test_main_stays_a_trunk(self):
        git(self.repo, "config", "workstation.trunk", "dev")
        self.assertTrue(state_paths.is_trunk("main", self.repo, env=self.env))

    def test_resolve_uses_the_repo_trunk(self):
        git(self.repo, "config", "workstation.trunk", "dev")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "root")
        git(self.repo, "checkout", "-q", "-b", "dev")
        info = state_paths.resolve(str(self.repo), env=self.env, home=self.tmp)
        self.assertTrue(info["state_file"].endswith("STATE.md"))


class LinkTargetFallbackTests(TempDirCase):
    def without_isjunction(self):
        return mock.patch.object(os.path, "isjunction", None, create=True)

    def test_plain_folder_is_not_a_link_without_isjunction(self):
        folder = self.tmp / "plain"
        folder.mkdir()
        with self.without_isjunction():
            self.assertIsNone(state_paths._link_target(folder))

    def test_plain_file_and_missing_path_are_not_links(self):
        target = self.tmp / "file.txt"
        target.write_text("x", encoding="utf-8")
        with self.without_isjunction():
            self.assertIsNone(state_paths._link_target(target))
            self.assertIsNone(state_paths._link_target(self.tmp / "missing"))

    @unittest.skipUnless(os.name == "nt", "directory junctions are Windows only")
    def test_junction_resolves_without_isjunction(self):
        real = self.tmp / "real-store"
        real.mkdir()
        link = self.tmp / "junction"
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True)
        if done.returncode != 0:
            self.skipTest("mklink /J failed")
        with self.without_isjunction():
            target = state_paths._link_target(link)
        self.assertIsNotNone(target)
        self.assertEqual(Path(os.path.normcase(str(target))).resolve(), Path(os.path.normcase(str(real))).resolve())

    def test_symlink_resolves_without_isjunction(self):
        real = self.tmp / "real"
        real.mkdir()
        link = self.tmp / "sym"
        try:
            os.symlink(str(real), str(link), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted here")
        with self.without_isjunction():
            self.assertEqual(Path(state_paths._link_target(link)).resolve(), real.resolve())


class StoreResolutionTests(TempDirCase):
    def test_env_overrides_everything(self):
        home = self.tmp / "home"
        (home / ".claude" / "hooks").mkdir(parents=True)
        (home / ".claude" / "hooks" / "memory-link-guard.config.json").write_text(
            json.dumps({"storePath": str(self.tmp / "config-store")}), encoding="utf-8")
        store = state_paths.find_store(env={"WORKSTATION_MEMORY_STORE": str(self.tmp / "env-store")}, home=home)
        self.assertEqual(store, self.tmp / "env-store")

    def test_config_store_path_beats_default(self):
        home = self.tmp / "home"
        (home / ".claude" / "hooks").mkdir(parents=True)
        (home / ".claude" / "hooks" / "memory-link-guard.config.json").write_text(
            json.dumps({"storePath": "~/custom-store"}), encoding="utf-8")
        self.assertEqual(state_paths.find_store(env={}, home=home), home / "custom-store")

    def test_auto_memory_link_target_is_used(self):
        home = self.tmp / "home"
        target = self.tmp / "real-store"
        target.mkdir()
        (home / ".claude").mkdir(parents=True)
        link = home / "memory-link"
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted here")
        (home / ".claude" / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(link)}),
                                                        encoding="utf-8")
        self.assertEqual(Path(os.path.realpath(state_paths.find_store(env={}, home=home))),
                         Path(os.path.realpath(target)))

    def test_auto_memory_plain_folder_is_the_store_when_default_is_missing(self):
        home = self.tmp / "home"
        custom = self.tmp / "custom-store"
        custom.mkdir()
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(custom)}),
                                                        encoding="utf-8")
        self.assertEqual(state_paths.find_store(env={}, home=home), custom)

    def test_auto_memory_plain_folder_yields_to_an_existing_default_store(self):
        home = self.tmp / "home"
        custom = self.tmp / "custom-store"
        custom.mkdir()
        home.joinpath(*state_paths.DEFAULT_STORE_PARTS).mkdir(parents=True)
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(custom)}),
                                                        encoding="utf-8")
        self.assertEqual(state_paths.find_store(env={}, home=home), home.joinpath(*state_paths.DEFAULT_STORE_PARTS))

    def test_default_store_under_home(self):
        home = self.tmp / "home"
        home.mkdir()
        store = state_paths.find_store(env={}, home=home)
        self.assertEqual(store, home.joinpath(*state_paths.DEFAULT_STORE_PARTS))

    def test_bad_config_json_falls_through(self):
        home = self.tmp / "home"
        (home / ".claude" / "hooks").mkdir(parents=True)
        (home / ".claude" / "hooks" / "memory-link-guard.config.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(state_paths.find_store(env={}, home=home), home.joinpath(*state_paths.DEFAULT_STORE_PARTS))


class WorktreeTests(TempDirCase):
    def test_worktree_resolves_main_repo_project(self):
        repo = make_repo(self.tmp, "My_Main.Repo")
        commit_file(repo, "README.md", "x\n")
        worktree = repo / ".claude" / "worktrees" / "w9"
        git(repo, "worktree", "add", "-q", "-b", "team/w9-tools", str(worktree))
        self.assertEqual(state_paths.project_name(worktree), "my-main-repo")
        self.assertEqual(state_paths.current_branch(worktree), "team/w9-tools")
        info = state_paths.resolve(worktree, env={"WORKSTATION_MEMORY_STORE": str(self.tmp / "store")})
        self.assertEqual(Path(info["state_file"]), worktree.resolve() / "STATE-team-w9-tools.md")
        self.assertEqual(Path(info["notes_dir"]), self.tmp / "store" / "my-main-repo")
        self.assertFalse(info["state_ready"])

    def test_state_ready_when_worktree_root_has_state(self):
        repo = make_repo(self.tmp, "Ready_Repo")
        commit_file(repo, "STATE.md", "x\n")
        (repo / "sub").mkdir()
        info = state_paths.resolve(repo / "sub", env={"WORKSTATION_MEMORY_STORE": str(self.tmp / "store")})
        self.assertTrue(info["state_ready"])
        self.assertEqual(Path(info["state_dir"]), repo.resolve())
        self.assertEqual(Path(info["state_file"]), repo.resolve() / "STATE.md")

    def test_dotgit_file_fallback_without_git(self):
        main = self.tmp / "Other-Repo"
        (main / ".git" / "worktrees" / "x").mkdir(parents=True)
        worktree = self.tmp / "wt"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: %s\n" % (main / ".git" / "worktrees" / "x"), encoding="utf-8")
        self.assertEqual(state_paths._main_root_from_dotgit(worktree).name, "Other-Repo")

    def test_cli_from_worktree_prints_main_project(self):
        repo = make_repo(self.tmp, "Cli_Repo")
        commit_file(repo, "README.md", "x\n")
        worktree = repo / ".claude" / "worktrees" / "a"
        git(repo, "worktree", "add", "-q", "-b", "feature/a", str(worktree))
        result = run_tool("state_paths.py", "--json", cwd=worktree,
                          env={"WORKSTATION_MEMORY_STORE": str(self.tmp / "store")})
        self.assertEqual(result.returncode, 0, result.stderr)
        info = json.loads(result.stdout)
        self.assertEqual(info["project"], "cli-repo")
        self.assertEqual(info["slug"], "feature-a")

    def test_non_repo_has_no_project(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertIsNone(state_paths.project_name(plain))


if __name__ == "__main__":
    unittest.main()


class LiveModeTests(TempDirCase):
    """The trunk's saved branch mode wins over an older branch copy (D-2026-12-22-live-branch-mode)."""

    def setUp(self):
        super().setUp()
        self.origin = Path(self.tmp) / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True,
                       capture_output=True)
        self.up = make_repo(self.tmp, "upstream")
        git(self.up, "remote", "add", "origin", str(self.origin))
        commit_file(self.up, "repo-profile.json", json.dumps({"version": 1}), "profile, no mode yet")
        commit_file(self.up, "STATE.md", "# STATE\n", "state")
        git(self.up, "push", "-q", "origin", "main")
        git(Path(self.tmp), "clone", "-q", str(self.origin), "work")
        self.work = Path(self.tmp) / "work"
        git(self.work, "config", "user.name", "Test")
        git(self.work, "config", "user.email", "test@example.invalid")
        git(self.work, "config", "core.hooksPath", str(Path(self.tmp) / "no-hooks"))
        git(self.work, "checkout", "-q", "-b", "feat/old")
        commit_file(self.work, "a.txt", "x\n", "branch work")

    def owner_sets(self, mode):
        commit_file(self.up, "repo-profile.json", json.dumps({"version": 1, "branch_mode": mode,
                                                                "base_branch": "main"}), "set mode " + mode)
        git(self.up, "push", "-q", "origin", "main")

    def test_branch_copy_counts_until_the_trunk_is_fetched(self):
        self.owner_sets("short-lived")
        info = state_paths.live_profile(self.work)
        self.assertEqual((info["mode"], info["source"]), (None, "this checkout"))

    def test_fetched_trunk_mode_wins_over_an_older_branch_copy(self):
        self.owner_sets("short-lived")
        info = state_paths.live_profile(self.work, fetch=True)
        self.assertEqual((info["mode"], info["source"]), ("short-lived", "origin/main"))
        self.assertIn("trunk's answer wins", info["note"])
        self.assertIn("Mode: short-lived", state_paths.resolve(str(self.work))["mode_line"])

    def test_fetch_runs_at_most_once_per_interval(self):
        self.owner_sets("short-lived")
        self.assertEqual(state_paths.live_profile(self.work, fetch=True)["mode"], "short-lived")
        self.owner_sets("integration")
        self.assertEqual(state_paths.live_profile(self.work, fetch=True)["mode"], "short-lived")
        with mock.patch.object(state_paths, "MODE_FETCH_EVERY", 0):
            self.assertEqual(state_paths.live_profile(self.work, fetch=True)["mode"], "integration")

    def test_a_branch_that_changed_the_mode_itself_keeps_its_answer(self):
        self.owner_sets("short-lived")
        state_paths.live_profile(self.work, fetch=True)
        commit_file(self.work, "repo-profile.json", json.dumps({"version": 1, "branch_mode": "integration",
                                                                  "integration_branch": "feat/old"}), "own pick")
        info = state_paths.live_profile(self.work)
        self.assertEqual((info["mode"], info["source"]), ("integration", "this checkout"))

    def test_an_unsaved_edit_here_keeps_its_answer(self):
        self.owner_sets("short-lived")
        state_paths.live_profile(self.work, fetch=True)
        (self.work / "repo-profile.json").write_text(json.dumps({"branch_mode": "integration"}), encoding="utf-8")
        self.assertEqual(state_paths.live_profile(self.work)["mode"], "integration")

    def test_parent_folder_lists_each_set_up_clone(self):
        self.owner_sets("short-lived")
        entries = state_paths.folder_modes(self.tmp, fetch=True)
        self.assertEqual([(name, info["mode"]) for name, info in entries],
                         [("upstream", "short-lived"), ("work", "short-lived")])
        self.assertEqual(state_paths.mode_footer(entries), "Mode: short-lived")
        self.assertIn("work short-lived", state_paths.folder_mode_text(entries))

    def test_repos_that_differ_are_named_in_the_footer(self):
        entries = [("ws", {"mode": "short-lived"}), ("hb", {"mode": None})]
        self.assertEqual(state_paths.mode_footer(entries), "Mode: ws short-lived · hb not set")
        self.assertEqual(state_paths.mode_footer([]), "")

    def test_a_projects_root_with_many_repos_gives_no_modes(self):
        for index in range(state_paths.MAX_FOLDER_REPOS + 1):
            repo = make_repo(Path(self.tmp) / "root", "r%d" % index)
            (repo / "repo-profile.json").write_text(json.dumps({"branch_mode": "short-lived"}), encoding="utf-8")
        self.assertEqual(state_paths.folder_modes(Path(self.tmp) / "root"), [])

    def test_modes_cli_prints_the_footer(self):
        self.owner_sets("short-lived")
        result = run_tool("state_paths.py", "--modes", "--fetch", "--json", "--repo", self.work)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["footer"], "Mode: short-lived")
        self.assertIn("Branch mode for this repo: short-lived", data["text"])
        empty = run_tool("state_paths.py", "--modes", "--repo", Path(self.tmp) / "nothing-here")
        self.assertEqual(empty.returncode, 1)
