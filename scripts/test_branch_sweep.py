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
                    "WORKSTATION_BRANCH_SWEEP_IDLE_DAYS": "0"}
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

    def pr(self, branch, sha, state="closed", merged=True):
        self.prs.append({"state": state, "merged_at": "2026-12-01T00:00:00Z" if merged else None,
                         "number": len(self.prs) + 1, "head": {"ref": branch, "sha": sha,
                                                               "repo": {"full_name": "o/r"}}})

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
        self.assertTrue(bs.disabled())
        os.environ.pop("CLAUDE_CODE_REMOTE")
        run(self.repo, "config", "workstation.branchSweep", "off")
        self.assertTrue(bs.disabled(self.repo))

    def test_hook_registered(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        cmds = [h["command"] for g in hooks["hooks"]["SessionStart"] for h in g["hooks"]]
        self.assertTrue(any("branch-sweep.py" in c for c in cmds))


if __name__ == "__main__":
    unittest.main()
