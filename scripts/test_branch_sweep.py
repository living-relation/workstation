"""branch-sweep (D-2026-12-18-branch-sweep): deletes merged branches and old clean worktrees, keeps the rest."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "branch-sweep.py"
spec = importlib.util.spec_from_file_location("branch_sweep", HOOK)
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)

FAKE_GH = r'''
import json, os, subprocess, sys
args = sys.argv[1:]
path = args[-1]
data = json.load(open(os.environ["FAKE_GH_DATA"]))
if "-X" in args and args[args.index("-X") + 1] == "DELETE":
    branch = path.split("/git/refs/heads/", 1)[1]
    with open(os.environ["FAKE_GH_LOG"], "a") as f:
        f.write(branch + "\n")
    subprocess.run(["git", "-C", data["bare"], "update-ref", "-d", "refs/heads/" + branch], check=True)
    sys.exit(0)
if path == "user":
    print(json.dumps({"login": data.get("me", "me")}))
    sys.exit(0)
state = "open" if "state=open" in path else "closed"
page = int(path.rsplit("page=", 1)[1])
rows = [p for p in data["prs"] if p["state"] == state] if page == 1 else []
print(json.dumps(rows))
'''


def run(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bare = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.bare)], check=True)
        self.repo = self.tmp / "work"
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.repo)], check=True, capture_output=True)
        for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false"),
                     ("core.hooksPath", "/dev/null")):
            run(self.repo, "config", k, v)
        run(self.repo, "checkout", "-q", "-b", "main")
        self.commit("base")
        run(self.repo, "push", "-q", "-u", "origin", "main")
        run(self.repo, "remote", "set-head", "origin", "main")
        self.prs = []
        self.gh = self.tmp / "fake_gh.py"
        self.gh.write_text(FAKE_GH, encoding="utf-8")
        self.data = self.tmp / "gh.json"
        self.log = self.tmp / "gh.log"
        self.env = {"WORKSTATION_BRANCH_SWEEP_GH": str(self.gh), "FAKE_GH_DATA": str(self.data),
                    "FAKE_GH_LOG": str(self.log), "WORKSTATION_BRANCH_SWEEP_IDLE_HOURS": "0",
                    "WORKSTATION_BRANCH_SWEEP_IDLE_DAYS": "0", "WORKSTATION_BRANCH_SWEEP_TRIGGER": "0",
                    "WORKSTATION_BRANCH_OWNERS": "me,Research655"}
        self.old_env = {k: os.environ.get(k) for k in list(self.env) + ["WORKSTATION_BRANCH_SWEEP",
                                                                         "CLAUDE_CODE_REMOTE"]}
        os.environ.update(self.env)
        os.environ.pop("WORKSTATION_BRANCH_SWEEP", None)
        os.environ.pop("CLAUDE_CODE_REMOTE", None)
        bs.parse_slug = lambda url: ("o", "r")

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def commit(self, msg, cwd=None):
        cwd = cwd or self.repo
        (cwd / ("f-%s.txt" % msg)).write_text(msg, encoding="utf-8")
        run(cwd, "add", "-A")
        run(cwd, "commit", "-q", "-m", msg)
        return run(cwd, "rev-parse", "HEAD")

    def branch(self, name, push=True):
        run(self.repo, "checkout", "-q", "-b", name, "main")
        sha = self.commit(name.replace("/", "-"))
        if push:
            run(self.repo, "push", "-q", "origin", name)
        run(self.repo, "checkout", "-q", "main")
        return sha

    def pr(self, branch, sha, state="closed", merged=True, user="me", head_repo=None, base_repo=None):
        self.prs.append({"state": state, "merged_at": "2026-12-01T00:00:00Z" if merged else None,
                         "user": {"login": user},
                         "number": len(self.prs) + 1, "head": {"ref": branch, "sha": sha,
                                                               "repo": head_repo or {"full_name": "o/r"}},
                         **({"base": {"repo": base_repo}} if base_repo else {})})

    def sweep(self, dry=False, cwd=None):
        self.data.write_text(json.dumps({"prs": self.prs, "bare": str(self.bare)}), encoding="utf-8")
        run(self.repo, "fetch", "-q", "--prune", "origin")
        return bs.background_pass(self.repo, cwd, dry_run=dry)

    def remote_branches(self):
        return set(run(self.bare, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())

    def local_branches(self):
        return set(run(self.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())


class Branches(Base):
    def test_squash_merged_branch_is_deleted_local_and_remote(self):
        sha = self.branch("feat/a")
        self.pr("feat/a", sha)
        self.sweep()
        self.assertNotIn("feat/a", self.remote_branches())
        self.assertNotIn("feat/a", self.local_branches())

    def test_renamed_repo_counts_as_itself_and_a_fork_does_not(self):
        now = {"full_name": "o/renamed", "id": 5}  # the clone's remote still says o/r
        sha = self.branch("feat/renamed")
        self.pr("feat/renamed", sha, head_repo=now, base_repo=now)
        kept = self.branch("feat/forked")
        self.pr("feat/forked", kept, head_repo={"full_name": "mallory/r", "id": 9}, base_repo=now)
        self.sweep()
        self.assertNotIn("feat/renamed", self.remote_branches())
        self.assertIn("feat/forked", self.remote_branches())

    def test_commits_after_merge_are_kept_and_asked(self):
        sha = self.branch("feat/b")
        self.pr("feat/b", sha)
        run(self.repo, "checkout", "-q", "feat/b")
        self.commit("after")
        run(self.repo, "push", "-q", "origin", "feat/b")
        run(self.repo, "checkout", "-q", "main")
        state = self.sweep()
        self.assertIn("feat/b", self.remote_branches())
        self.assertIn("feat/b", self.local_branches())
        self.assertTrue(any("feat/b" in a for a in state["ask"]))

    def test_reused_branch_is_kept_and_asked(self):
        first = self.branch("feat/long")
        self.pr("feat/long", first)
        run(self.repo, "checkout", "-q", "feat/long")
        tip = self.commit("second-batch")
        run(self.repo, "push", "-q", "origin", "feat/long")
        run(self.repo, "checkout", "-q", "main")
        self.pr("feat/long", tip)
        state = self.sweep()
        self.assertIn("feat/long", self.remote_branches())
        self.assertIn("feat/long", self.local_branches())
        self.assertTrue(any("feat/long" in a and "long-lived" in a for a in state["ask"]))

    def reused(self, name="feat/long"):
        """Two merged pull requests from one branch; returns its tip (not in main yet)."""
        self.pr(name, self.branch(name))
        run(self.repo, "checkout", "-q", name)
        tip = self.commit("second-" + name.replace("/", "-"))
        run(self.repo, "push", "-q", "origin", name)
        run(self.repo, "checkout", "-q", "main")
        self.pr(name, tip)
        return tip

    def save_profile(self, **values):
        (self.repo / "repo-profile.json").write_text(json.dumps({"version": 1, **values}), encoding="utf-8")
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "-m", "profile")
        run(self.repo, "push", "-q", "origin", "main")

    def land(self, name):
        run(self.repo, "merge", "-q", "--no-ff", "-m", "merge " + name, name)
        run(self.repo, "push", "-q", "origin", "main")

    def test_reused_branch_goes_in_short_lived_mode(self):
        self.save_profile(branch_mode="short-lived", base_branch="main")
        self.reused()
        self.land("feat/long")
        state = self.sweep()
        self.assertNotIn("feat/long", self.remote_branches())
        self.assertNotIn("feat/long", self.local_branches())
        self.assertEqual(state["ask"], [])

    def test_reused_branch_stays_in_other_modes(self):
        for mode in ({"branch_mode": "integration", "integration_branch": "feat/hub"}, {"stores": ["code"]}):
            self.prs.clear()
            name = "feat/" + ("a" if "branch_mode" in mode else "b")
            self.save_profile(base_branch="main", **mode)
            self.reused(name)
            self.land(name)
            state = self.sweep()
            self.assertIn(name, self.remote_branches())
            self.assertIn(name, self.local_branches())
            self.assertTrue(any(name in a and "long-lived" in a for a in state["ask"]))

    def test_reused_short_lived_keeps_every_other_safeguard(self):
        self.save_profile(branch_mode="short-lived", base_branch="main", keep_branches=["feat/kept"])
        for name in ("feat/kept", "feat/open", "feat/theirs", "feat/new", "feat/squash"):
            self.reused(name)
            if name != "feat/squash":
                self.land(name)
        self.pr("feat/open", "0" * 40, state="open", merged=False)
        self.pr("feat/theirs", "1" * 40, user="someone-else")
        run(self.repo, "checkout", "-q", "feat/new")
        self.commit("pushed-after")
        run(self.repo, "push", "-q", "origin", "feat/new")
        run(self.repo, "checkout", "-q", "main")
        state = self.sweep()
        every = {"feat/kept", "feat/open", "feat/theirs", "feat/new", "feat/squash"}
        self.assertLessEqual(every, self.remote_branches())
        self.assertLessEqual(every, self.local_branches())
        self.assertEqual(len(state["ask"]), 2)
        self.assertTrue(any("feat/new" in a and "pushed to it after" in a for a in state["ask"]))
        self.assertTrue(any("feat/squash" in a and "not inside the base" in a for a in state["ask"]))

    def test_mode_and_kept_branches_come_from_the_trunk(self):
        self.save_profile(branch_mode="integration", integration_branch="feat/hub", base_branch="main")
        old = run(self.repo, "rev-parse", "HEAD")
        self.save_profile(branch_mode="short-lived", base_branch="main", keep_branches=["feat/kept"])
        for name in ("feat/long", "feat/kept"):
            self.reused(name)
            self.land(name)
        run(self.repo, "checkout", "-q", "-B", "work", old)  # an old working copy
        self.sweep()
        self.assertNotIn("feat/long", self.remote_branches())
        self.assertIn("feat/kept", self.remote_branches())
        # and the other way round: a copy that says short-lived does not count when the trunk says otherwise
        run(self.repo, "checkout", "-q", "main")
        self.save_profile(branch_mode="integration", integration_branch="feat/hub", base_branch="main")
        self.reused("feat/two")
        self.land("feat/two")
        run(self.repo, "checkout", "-q", "-B", "work", "main~2")
        (self.repo / "repo-profile.json").write_text(json.dumps({"branch_mode": "short-lived"}), encoding="utf-8")
        self.sweep()
        self.assertIn("feat/two", self.remote_branches())

    def test_push_between_plan_and_delete_is_kept(self):
        self.save_profile(branch_mode="short-lived", base_branch="main")
        self.reused()
        self.land("feat/long")
        self.data.write_text(json.dumps({"prs": self.prs, "bare": str(self.bare)}), encoding="utf-8")
        run(self.repo, "fetch", "-q", "--prune", "origin")
        planned = bs.plan(self.repo)
        self.assertEqual([b["branch"] for b in planned["delete_remote"]], ["feat/long"])
        run(self.bare, "update-ref", "refs/heads/feat/long", run(self.repo, "rev-parse", "main"))
        done = bs.apply(self.repo, planned)
        self.assertIn("feat/long", self.remote_branches())
        self.assertTrue(any("left GitHub branch feat/long" in d for d in done))

    def test_open_pr_and_no_pr_are_left_alone(self):
        sha = self.branch("feat/open")
        self.pr("feat/open", sha, state="open", merged=False)
        self.branch("feat/nopr")
        state = self.sweep()
        self.assertTrue({"feat/open", "feat/nopr"} <= self.remote_branches())
        self.assertTrue({"feat/open", "feat/nopr"} <= self.local_branches())
        self.assertEqual(state["ask"], [])

    def test_kept_branches_never_deleted(self):
        (self.repo / "repo-profile.json").write_text(json.dumps(
            {"branch_mode": "integration", "integration_branch": "integ", "base_branch": "main",
             "keep_branches": ["long/*"]}), encoding="utf-8")
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "-m", "profile")
        run(self.repo, "push", "-q", "origin", "main")
        for name in ("integ", "long/x", "release/1", "develop"):
            self.pr(name, self.branch(name))
        self.sweep()
        self.assertTrue({"integ", "long/x", "release/1", "develop", "main"} <= self.remote_branches())
        self.assertTrue({"integ", "long/x", "release/1", "develop", "main"} <= self.local_branches())

    def test_local_branch_inside_base_waits_for_idle_days(self):
        run(self.repo, "branch", "fresh", "main")
        os.environ["WORKSTATION_BRANCH_SWEEP_IDLE_DAYS"] = "7"
        self.sweep()
        self.assertIn("fresh", self.local_branches())
        os.environ["WORKSTATION_BRANCH_SWEEP_IDLE_DAYS"] = "0"
        self.sweep()
        self.assertNotIn("fresh", self.local_branches())

    def test_without_gh_only_local_inside_base_test_runs(self):
        sha = self.branch("feat/c")
        self.pr("feat/c", sha)
        run(self.repo, "branch", "old", "main")
        os.environ["WORKSTATION_BRANCH_SWEEP_GH"] = str(self.tmp / "missing-gh")
        state = self.sweep()
        self.assertIn("feat/c", self.remote_branches())
        self.assertIn("feat/c", self.local_branches())
        self.assertNotIn("old", self.local_branches())
        self.assertTrue(state["notes"])

    def test_failed_pr_page_deletes_nothing_on_github(self):
        sha = self.branch("feat/e")
        self.pr("feat/e", sha)
        self.gh.write_text("import sys\nsys.exit(0 if 'state=open' in sys.argv[-1] else 1)\n", encoding="utf-8")
        state = self.sweep()
        self.assertIn("feat/e", self.remote_branches())
        self.assertTrue(state["notes"])

    def test_other_users_branches_never_touched(self):
        sha = self.branch("feat/theirs")
        self.pr("feat/theirs", sha, user="someone-else")
        sha2 = self.branch("feat/work-pc")
        self.pr("feat/work-pc", sha2, user="research655")
        state = self.sweep()
        self.assertIn("feat/theirs", self.remote_branches())
        self.assertIn("feat/theirs", self.local_branches())
        self.assertNotIn("feat/work-pc", self.remote_branches())
        self.assertFalse(any("feat/theirs" in a for a in state["ask"]))

    def test_owner_defaults_to_signed_in_account(self):
        os.environ.pop("WORKSTATION_BRANCH_OWNERS")
        try:
            sha = self.branch("feat/me")
            self.pr("feat/me", sha)
            sha2 = self.branch("feat/other")
            self.pr("feat/other", sha2, user="other")
            self.sweep()
            self.assertNotIn("feat/me", self.remote_branches())
            self.assertIn("feat/other", self.remote_branches())
        finally:
            os.environ["WORKSTATION_BRANCH_OWNERS"] = self.env["WORKSTATION_BRANCH_OWNERS"]

    def test_waits_until_more_than_trigger_merged_branches(self):
        os.environ["WORKSTATION_BRANCH_SWEEP_TRIGGER"] = "2"
        try:
            for name in ("feat/t1", "feat/t2"):
                self.pr(name, self.branch(name))
            state = self.sweep()
            self.assertTrue({"feat/t1", "feat/t2"} <= self.remote_branches())
            self.assertTrue(any("more than 2" in n for n in state["notes"]))
            self.pr("feat/t3", self.branch("feat/t3"))
            self.sweep()
            self.assertFalse({"feat/t1", "feat/t2", "feat/t3"} & self.remote_branches())
            self.assertFalse({"feat/t1", "feat/t2", "feat/t3"} & self.local_branches())
        finally:
            os.environ["WORKSTATION_BRANCH_SWEEP_TRIGGER"] = "0"

    def test_profile_sets_trigger_and_owners(self):
        (self.repo / "repo-profile.json").write_text(json.dumps(
            {"branch_mode": "short-lived", "base_branch": "main", "sweep_trigger": 1,
             "branch_owners": ["pal"]}), encoding="utf-8")
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "-m", "profile")
        run(self.repo, "push", "-q", "origin", "main")
        os.environ.pop("WORKSTATION_BRANCH_SWEEP_TRIGGER")
        try:
            self.pr("feat/p1", self.branch("feat/p1"), user="pal")
            self.sweep()
            self.assertIn("feat/p1", self.remote_branches())
            self.pr("feat/p2", self.branch("feat/p2"), user="pal")
            self.sweep()
            self.assertFalse({"feat/p1", "feat/p2"} & self.remote_branches())
        finally:
            os.environ["WORKSTATION_BRANCH_SWEEP_TRIGGER"] = "0"

    def test_refused_github_delete_points_to_the_pc(self):
        sha = self.branch("feat/r")
        self.pr("feat/r", sha)
        fake = self.tmp / "refuse_gh.py"
        fake.write_text("import sys, runpy\nif 'DELETE' in sys.argv: sys.exit(1)\nsys.argv = [sys.argv[0]] + sys.argv[1:]\n"
                        "runpy.run_path(%r, run_name='__main__')\n" % str(self.gh), encoding="utf-8")
        os.environ["WORKSTATION_BRANCH_SWEEP_GH"] = str(fake)
        try:
            run(self.repo, "remote", "set-url", "--push", "origin", str(self.tmp / "no-such-remote.git"))
            self.sweep()
        finally:
            os.environ["WORKSTATION_BRANCH_SWEEP_GH"] = str(self.gh)
        self.assertIn("feat/r", self.remote_branches())
        note = bs.pending_note(self.repo)
        self.assertIn("Remote Desktop Commander", note)
        self.assertIn("feat/r", note)

    def test_git_push_delete_is_the_second_route(self):
        sha = self.branch("feat/g")
        self.pr("feat/g", sha)
        fake = self.tmp / "refuse_gh2.py"
        fake.write_text("import sys, runpy\nif 'DELETE' in sys.argv: sys.exit(1)\n"
                        "runpy.run_path(%r, run_name='__main__')\n" % str(self.gh), encoding="utf-8")
        os.environ["WORKSTATION_BRANCH_SWEEP_GH"] = str(fake)
        try:
            self.sweep()
        finally:
            os.environ["WORKSTATION_BRANCH_SWEEP_GH"] = str(self.gh)
        self.assertNotIn("feat/g", self.remote_branches())

    def test_dry_run_changes_nothing(self):
        sha = self.branch("feat/d")
        self.pr("feat/d", sha)
        self.sweep(dry=True)
        self.assertIn("feat/d", self.remote_branches())
        self.assertIn("feat/d", self.local_branches())


class Worktrees(Base):
    def add_wt(self, name):
        sha = self.branch(name)
        path = self.tmp / ("wt-" + name.replace("/", "-"))
        run(self.repo, "worktree", "add", "-q", str(path), name)
        return sha, path

    def test_clean_merged_worktree_removed_with_branch(self):
        sha, path = self.add_wt("feat/w")
        self.pr("feat/w", sha)
        self.sweep()
        self.assertFalse(path.exists())
        self.assertNotIn("feat/w", self.local_branches())

    def test_dirty_or_task_worktree_kept_and_asked(self):
        sha, path = self.add_wt("feat/dirty")
        self.pr("feat/dirty", sha)
        (path / "notes.txt").write_text("unsaved", encoding="utf-8")
        sha2, path2 = self.add_wt("feat/task")
        self.pr("feat/task", sha2)
        (path2 / ".git").exists()
        excl = Path(run(path2, "rev-parse", "--git-path", "info/exclude"))
        excl = excl if excl.is_absolute() else path2 / excl
        excl.parent.mkdir(parents=True, exist_ok=True)
        excl.write_text("TASK.md\n", encoding="utf-8")
        (path2 / "TASK.md").write_text("- later", encoding="utf-8")
        state = self.sweep()
        self.assertTrue(path.exists() and path2.exists())
        self.assertIn("feat/dirty", self.local_branches())
        self.assertEqual(len([a for a in state["ask"] if "worktree" in a]), 2)

    def test_worktree_with_ignored_local_files_kept_and_asked(self):
        (self.repo / ".gitignore").write_text(".env\n*.local.json\nnotes/\n", encoding="utf-8")
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "-m", "ignore")
        for i, name in enumerate((".env", "app.local.json", "notes/plan.txt")):
            sha, wt = self.add_wt("feat/local%d" % i)
            self.pr("feat/local%d" % i, sha)
            (wt / name).parent.mkdir(exist_ok=True)
            (wt / name).write_text("only copy", encoding="utf-8")
        state = self.sweep()
        for i, name in enumerate((".env", "app.local.json", "notes/plan.txt")):
            self.assertTrue((self.tmp / ("wt-feat-local%d" % i) / name).is_file(), name)
            self.assertIn("feat/local%d" % i, self.local_branches())
            self.assertTrue(any("feat/local%d" % i in a and name.split("/")[0] in a for a in state["ask"]), name)

    def ignored(self, name, ignore, **files):
        """A merged worktree with these ignored files in it (path -> text)."""
        (self.repo / ".gitignore").write_text(ignore, encoding="utf-8")
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "--allow-empty", "-m", "ignore")
        sha, wt = self.add_wt(name)
        self.pr(name, sha)
        for f, text in files.pop("files").items():
            (wt / f).parent.mkdir(parents=True, exist_ok=True)
            (wt / f).write_text(text, encoding="utf-8")
        return wt

    def test_rebuildable_and_empty_ignored_files_do_not_keep_it(self):
        wt = self.ignored("feat/r", "node_modules/\n__pycache__/\ndist/\n.venv/\n*.pyc\nTASK.md\ntools/\n", files={
            "node_modules/a/index.js": "x", "pkg/__pycache__/m.pyc": "x", "dist/app.js": "x", ".venv/pyvenv.cfg": "x",
            "TASK.md": "", "tools/node_modules/b.js": "x"})
        state = self.sweep()
        self.assertFalse(wt.exists())
        self.assertEqual(state["ask"], [])

    def test_a_tracked_folder_with_a_tool_name_is_not_rebuildable(self):
        (self.repo / "build").mkdir()
        (self.repo / "build" / "make.sh").write_text("echo", encoding="utf-8")
        held = self.ignored("feat/src", "*.env\n", files={"build/local.env": "only copy"})
        gone = self.ignored("feat/venv", "*.env\n", files={".venv/.gitignore": "*\n", ".venv/lib/a.py": "x"})
        self.sweep()
        self.assertTrue((held / "build/local.env").is_file())
        self.assertFalse(gone.exists())

    def test_copy_of_the_main_folders_file_does_not_keep_it_but_a_changed_one_does(self):
        for f, text in ((".env", "KEY=1"), ("cfg/a.json", "1"), ("cfg/b.json", "2")):
            (self.repo / f).parent.mkdir(exist_ok=True)
            (self.repo / f).write_text(text, encoding="utf-8")
        same = self.ignored("feat/same", ".env\ncfg/\n", files={".env": "KEY=1", "cfg/a.json": "1"})
        changed = self.ignored("feat/changed", ".env\ncfg/\n", files={".env": "KEY=2", "cfg/a.json": "1"})
        inside = self.ignored("feat/inside", ".env\ncfg/\n", files={"cfg/a.json": "1", "cfg/b.json": "changed"})
        state = self.sweep()
        self.assertFalse(same.exists())
        self.assertTrue(changed.exists() and inside.exists())
        self.assertEqual(len(state["ask"]), 2)

    def test_big_ignored_folder_is_kept_without_reading_it_all(self):
        files = {"data/%03d.txt" % i: "" for i in range(bs.IGNORED_WALK + 1)}
        wt = self.ignored("feat/big", "data/\n", files=files)
        self.sweep()
        self.assertTrue(wt.exists())

    def test_untracked_files_count_even_when_git_is_told_to_hide_them(self):
        run(self.repo, "config", "status.showUntrackedFiles", "no")
        sha, wt = self.add_wt("feat/hidden")
        self.pr("feat/hidden", sha)
        (wt / "notes.txt").write_text("unsaved", encoding="utf-8")
        state = self.sweep()
        self.assertTrue((wt / "notes.txt").is_file())
        self.assertTrue(any("uncommitted work" in a for a in state["ask"]))

    def test_session_worktree_and_open_pr_worktree_kept(self):
        sha, path = self.add_wt("feat/mine")
        self.pr("feat/mine", sha)
        sha2, path2 = self.add_wt("feat/wip")
        self.pr("feat/wip", sha2, state="open", merged=False)
        self.sweep(cwd=path)
        self.assertTrue(path.exists() and path2.exists())

    def test_git_status_does_not_reset_idle_clock(self):
        sha, path = self.add_wt("feat/st")
        self.pr("feat/st", sha)
        old = 1_000_000_000
        for root, dirs, files in os.walk(path):
            for n in files + dirs:
                os.utime(os.path.join(root, n), (old, old))
        os.utime(path, (old, old))
        gitdir = Path(run(path, "rev-parse", "--absolute-git-dir"))
        for n in ("HEAD", "logs/HEAD"):
            os.utime(gitdir / n, (old, old))
        run(path, "status", "--porcelain")
        self.assertLess(bs.newest_change(path), old + 10)

    def test_recent_worktree_waits(self):
        sha, path = self.add_wt("feat/new")
        self.pr("feat/new", sha)
        os.environ["WORKSTATION_BRANCH_SWEEP_IDLE_HOURS"] = "24"
        self.sweep()
        self.assertTrue(path.exists())

    def test_detached_worktree_at_merged_head_removed(self):
        sha = self.branch("feat/det")
        self.pr("feat/det", sha)
        path = self.tmp / "wt-det"
        run(self.repo, "worktree", "add", "-q", "--detach", str(path), sha)
        self.sweep()
        self.assertFalse(path.exists())

    def test_gone_folder_is_pruned(self):
        sha, path = self.add_wt("feat/gone")
        self.pr("feat/gone", sha, state="open", merged=False)
        import shutil
        shutil.rmtree(path)
        self.sweep()
        self.assertNotIn(str(path), run(self.repo, "worktree", "list"))


class Hook(Base):
    def test_note_shown_once_and_off_switch(self):
        sha = self.branch("feat/n")
        self.pr("feat/n", sha)
        self.sweep()
        note = bs.pending_note(self.repo)
        self.assertIn("feat/n", note)
        self.assertEqual(bs.pending_note(self.repo), "")
        self.assertFalse(bs.due(self.repo))
        self.assertFalse(bs.disabled(self.repo))
        os.environ["CLAUDE_CODE_REMOTE"] = "true"
        self.assertFalse(bs.disabled(self.repo))  # cloud sessions sweep too (D-2026-12-18-cloud-full-capability)
        os.environ.pop("CLAUDE_CODE_REMOTE")
        run(self.repo, "config", "workstation.branchSweep", "off")
        self.assertTrue(bs.disabled(self.repo))

    def test_hook_registered(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        cmds = [h["command"] for g in hooks["hooks"]["SessionStart"] for h in g["hooks"]]
        self.assertTrue(any("branch-sweep.py" in c for c in cmds))


if __name__ == "__main__":
    unittest.main()
