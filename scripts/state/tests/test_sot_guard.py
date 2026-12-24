"""sot_guard.py: the .claude/sot.json registry, after-edit checks, CSV cell report, commit-time check, lint."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from state_test_support import TOOLS, VALID_STATE, git, make_repo, run_tool

PACK = TOOLS.parents[1] / "hooks" / "git"

CHECKER = """import csv, sys
rows = list(csv.reader(open(sys.argv[1], encoding="utf-8")))
bad = [r for r in rows[1:] if "BAD" in r]
print("bad rows: %d" % len(bad))
sys.exit(1 if bad else 0)
"""
GOOD_CSV = "circuit,from,to\nC1,A1,B1\nC2,A2,B2\n"


def py_command(*args):
    return " ".join(['"%s"' % sys.executable] + list(args))


def registry(**overrides):
    entry = {
        "name": "wirelist",
        "paths": ["data/master.csv"],
        "checks": [{"run": py_command("tools/check_csv.py", "data/master.csv"), "fast": True}],
        "regenerate": [py_command("tools/build.py")],
        "derived": ["generated/**"],
        "report": "cells",
    }
    entry.update(overrides)
    return {"entries": [entry]}


class SotRepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = make_repo(self.tmp.name, "sot-repo")
        self.write("tools/check_csv.py", CHECKER)
        self.write("tools/build.py", "print('built')\n")
        self.write("data/master.csv", GOOD_CSV)
        self.write("generated/list.txt", "C1\nC2\n")
        self.write_registry(registry())
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def write_registry(self, data):
        self.write(".claude/sot.json", json.dumps(data, indent=2))

    def sot(self, *args):
        return run_tool("sot_guard.py", "--repo", self.repo, *args, cwd=self.repo)


class SotGuardTest(SotRepoCase):
    def test_match_names_the_entry_and_its_fast_checks(self):
        r = self.sot("match", self.repo / "data" / "master.csv")
        out = json.loads(r.stdout)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(out["kind"], "sot")
        self.assertEqual(out["entry"], "wirelist")
        self.assertTrue(out["fast_checks"])

    def test_match_derived_and_unlisted(self):
        self.assertEqual(json.loads(self.sot("match", "generated/list.txt").stdout)["kind"], "derived")
        self.assertIsNone(json.loads(self.sot("match", "notes.md").stdout)["kind"])

    def test_after_edit_good_value_passes_and_lists_changed_cells(self):
        self.write("data/master.csv", "circuit,from,to\nC1,A1,B9\nC2,A2,B2\n")
        r = self.sot("after-edit", self.repo / "data" / "master.csv")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("PASS", r.stdout)
        self.assertIn("row 2 to: 'B1' -> 'B9'", r.stdout)
        self.assertIn("Changed vs HEAD (1)", r.stdout)

    def test_after_edit_bad_value_fails_loudly(self):
        self.write("data/master.csv", "circuit,from,to\nC1,A1,BAD\nC2,A2,B2\n")
        r = self.sot("after-edit", self.repo / "data" / "master.csv")
        self.assertEqual(r.returncode, 2)
        self.assertIn("FAIL", r.stdout)
        self.assertIn("SOT CHECK FAILED", r.stdout)
        self.assertIn("'B1' -> 'BAD'", r.stdout)

    def test_after_edit_added_row_is_reported(self):
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        r = self.sot("after-edit", "data/master.csv")
        self.assertIn("row 4 added: C3,A3,B3", r.stdout)

    def test_after_edit_of_derived_file_warns(self):
        self.write("generated/list.txt", "hand edit\n")
        r = self.sot("after-edit", "generated/list.txt")
        self.assertEqual(r.returncode, 2)
        self.assertIn("SOT WARNING", r.stdout)
        self.assertIn("build.py", r.stdout)

    def test_after_edit_unlisted_file_is_silent(self):
        self.write("notes.md", "x\n")
        r = self.sot("after-edit", "notes.md")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_check_passes_on_good_change_and_fails_on_bad(self):
        self.write("data/master.csv", "circuit,from,to\nC1,A1,B7\nC2,A2,B2\n")
        self.assertEqual(self.sot("check", "--base", "HEAD").returncode, 0)
        self.write("data/master.csv", "circuit,from,to\nC1,A1,BAD\nC2,A2,B2\n")
        r = self.sot("check", "--base", "HEAD")
        self.assertEqual(r.returncode, 2)
        self.assertIn("sot check: 1 failure", r.stdout)

    def test_check_sees_committed_changes_since_the_merge_base(self):
        git(self.repo, "checkout", "-q", "-b", "feat/x")
        self.write("data/master.csv", "circuit,from,to\nC1,BAD,B1\nC2,A2,B2\n")
        git(self.repo, "commit", "-q", "-am", "bad value")
        self.assertEqual(self.sot("check", "--base", "main").returncode, 2)
        self.assertEqual(self.sot("check").returncode, 2)

    def test_check_fails_on_hand_edited_derived_file(self):
        self.write("generated/list.txt", "hand edit\n")
        r = self.sot("check", "--base", "HEAD")
        self.assertEqual(r.returncode, 2)
        self.assertIn("never hand-edited", r.stdout)

    def test_check_allows_derived_change_with_its_sot_change(self):
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        self.write("generated/list.txt", "C1\nC2\nC3\n")
        self.assertEqual(self.sot("check", "--base", "HEAD").returncode, 0)

    def test_check_with_no_changes_is_quiet(self):
        r = self.sot("check", "--base", "HEAD")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_entry_without_checks_fails_check(self):
        self.write_registry(registry(checks=[]))
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        r = self.sot("check", "--base", "HEAD")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no checks", r.stdout)

    def test_slow_checks_run_only_at_commit(self):
        slow = py_command("-c", '"import sys; sys.exit(1)"')
        fast = py_command("tools/check_csv.py", "data/master.csv")
        self.write_registry(registry(checks=[{"run": slow, "fast": False}, {"run": fast, "fast": True}]))
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        after = self.sot("after-edit", "data/master.csv")
        self.assertEqual(after.returncode, 0, after.stdout)
        self.assertIn("At commit", after.stdout)
        self.assertEqual(self.sot("check", "--base", "HEAD").returncode, 2)

    def test_lint_warns_on_no_checks_and_overlap(self):
        self.write_registry(registry(checks=[], derived=["data/**"]))
        r = self.sot("lint-registry")
        self.assertEqual(r.returncode, 0)
        self.assertIn("has no checks", r.stdout)
        self.assertIn("overlaps SoT paths", r.stdout)

    def test_lint_clean_registry_has_no_warnings(self):
        r = self.sot("lint-registry")
        self.assertEqual(r.returncode, 0)
        self.assertIn("0 warning(s)", r.stdout)

    def test_lint_warns_on_path_matching_no_file(self):
        self.write_registry(registry(paths=["data/missing.csv"]))
        self.assertIn("matches no tracked file", self.sot("lint-registry").stdout)

    def test_invalid_registry_exits_2(self):
        self.write(".claude/sot.json", "{not json")
        self.assertEqual(self.sot("lint-registry").returncode, 2)
        self.write_registry({"entries": [{"paths": ["a"], "bogus": 1}]})
        r = self.sot("check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown keys bogus", r.stdout)
        self.write_registry({"entries": [{"paths": ["a"], "report": "pixels"}]})
        self.assertEqual(self.sot("lint-registry").returncode, 2)

    def test_no_registry_is_a_no_op(self):
        (self.repo / ".claude" / "sot.json").unlink()
        self.assertEqual(self.sot("check").returncode, 0)
        self.assertEqual(self.sot("after-edit", "data/master.csv").returncode, 0)
        self.assertIsNone(json.loads(self.sot("match", "data/master.csv").stdout)["kind"])

    def test_glob_rules(self):
        import sot_guard
        self.assertTrue(sot_guard.matches("sot/a/b.csv", ["sot/**"]))
        self.assertTrue(sot_guard.matches("sot/a/b.csv", ["sot/"]))
        self.assertFalse(sot_guard.matches("sot/a/b.csv", ["sot/*.csv"]))
        self.assertTrue(sot_guard.matches("Docs/X.CSV", ["docs/x.csv"]))
        self.assertTrue(sot_guard.matches("a/b/c.csv", ["**/c.csv"]))

    def test_path_outside_the_repo_is_not_matched(self):
        outside = Path(self.tmp.name) / "loose.csv"
        outside.write_text("x\n", encoding="utf-8")
        self.assertIsNone(json.loads(self.sot("match", outside).stdout)["kind"])


class CommitTest(SotRepoCase):
    """check --staged and real commits through the hook pack (D-2026-12-23-sot-check-per-commit). `main` is the trunk,
    `dev` the integration branch, `feat/x` a branch cut from it."""

    def setUp(self):
        super().setUp()
        self.ran = Path(self.tmp.name) / "ran.txt"  # one line per run of the entry's check
        self.write("tools/count.py", "import sys\nopen(sys.argv[1], 'a').write('x\\n')\n"
                   "sys.exit('BAD' in open('data/master.csv').read())\n")
        self.write_registry(registry(checks=[py_command("tools/count.py", '"%s"' % self.ran.as_posix())]))
        self.commit("count the runs")

    def commit(self, message, *paths):
        git(self.repo, "add", *(paths or ["-A"]))
        git(self.repo, "commit", "-q", "-m", message)

    def pack_on(self):
        git(self.repo, "config", "core.hooksPath", PACK.as_posix())
        self.write("STATE.md", VALID_STATE)

    def hooked_commit(self, message="work"):
        env = dict(os.environ, WORKSTATION_GITLEAKS="", WORKSTATION_STATE_TOOLS=str(TOOLS))
        return subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "-m", message], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", env=env)

    def runs(self):
        return len(self.ran.read_text().split()) if self.ran.exists() else 0

    def profile(self, mode):
        data = {"version": 1, "branch_mode": mode}
        if mode == "integration":
            data.update(integration_branch="dev", base_branch="main")
        self.write("repo-profile.json", json.dumps(data))
        self.commit("profile", "repo-profile.json")

    def branch_after_a_source_change(self, mode):
        """A branch whose history already holds a source change that the trunk does not have."""
        self.profile(mode)
        git(self.repo, "checkout", "-q", "-b", "dev")
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        self.commit("source changed earlier")
        if mode == "integration":
            git(self.repo, "checkout", "-q", "-b", "feat/x")

    def test_unrelated_commit_is_not_held_up_by_an_earlier_source_change(self):
        for mode in ("short-lived", "integration"):
            with self.subTest(mode=mode):
                self.tearDown()
                self.setUp()
                self.branch_after_a_source_change(mode)
                self.pack_on()
                self.write("notes.md", "x\n")
                git(self.repo, "add", "notes.md")
                p = self.hooked_commit()
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(self.runs(), 0, p.stderr)

    def test_commit_that_touches_a_source_is_checked(self):
        for mode in ("short-lived", "integration"):
            with self.subTest(mode=mode):
                self.tearDown()
                self.setUp()
                self.branch_after_a_source_change(mode)
                self.pack_on()
                self.write("data/master.csv", GOOD_CSV + "C3,BAD,B3\n")
                git(self.repo, "add", "data/master.csv")
                p = self.hooked_commit()
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("a source-of-truth check failed", p.stderr)
                self.write("data/master.csv", GOOD_CSV + "C3,A3,B4\n")
                git(self.repo, "add", "data/master.csv")
                self.assertEqual(self.hooked_commit().returncode, 0)
                self.assertEqual(self.runs(), 2)

    def test_full_check_still_covers_the_whole_branch(self):
        for mode in ("short-lived", "integration"):
            with self.subTest(mode=mode):
                self.tearDown()
                self.setUp()
                self.branch_after_a_source_change(mode)
                self.assertEqual(self.sot("check").returncode, 0)
                self.assertEqual(self.sot("check", "--base", "main").returncode, 0)
                self.assertEqual(self.runs(), 2)

    def test_staged_ignores_a_source_edit_that_is_not_in_the_commit(self):
        self.write("data/master.csv", GOOD_CSV + "C3,BAD,B3\n")
        self.write("notes.md", "x\n")
        git(self.repo, "add", "notes.md")
        r = self.sot("check", "--staged")
        self.assertEqual((r.returncode, r.stdout, self.runs()), (0, "", 0))

    def test_staged_sees_a_moved_and_a_deleted_source(self):
        git(self.repo, "mv", "data/master.csv", "data/old.csv")
        self.assertIn("SoT 'wirelist' changed", self.sot("check", "--staged").stdout)
        git(self.repo, "reset", "-q", "--hard")
        git(self.repo, "rm", "-q", "data/master.csv")
        self.assertEqual(self.sot("check", "--staged").returncode, 2)

    def test_generated_file_in_a_later_commit_than_its_source(self):
        """Source first, generated file in the next commit: allowed, and the entry's checks run."""
        self.branch_after_a_source_change("integration")
        self.write("generated/list.txt", "hand edit\n")
        git(self.repo, "add", "generated/list.txt")
        r = self.sot("check", "--staged")  # the source changed on dev, not on this branch
        self.assertEqual(r.returncode, 2)
        self.assertIn("never hand-edited", r.stdout)
        git(self.repo, "reset", "-q", "--hard")
        self.write("data/master.csv", GOOD_CSV + "C4,A4,B4\n")
        self.commit("source")
        self.write("generated/list.txt", "C1\nC2\nC4\n")
        git(self.repo, "add", "generated/list.txt")
        self.assertEqual(self.sot("check", "--staged").returncode, 0)
        self.assertEqual(self.runs(), 1)

    def test_generated_file_committed_on_the_integration_branch_itself(self):
        self.branch_after_a_source_change("integration")
        git(self.repo, "checkout", "-q", "dev")
        self.write("generated/list.txt", "C1\nC2\nC3\n")
        git(self.repo, "add", "generated/list.txt")
        self.assertEqual(self.sot("check", "--staged").returncode, 0)

    def test_merging_the_trunk_in_does_not_recheck_its_sources(self):
        git(self.repo, "checkout", "-q", "-b", "feat/y")
        self.write("notes.md", "mine\n")
        self.commit("mine")
        git(self.repo, "checkout", "-q", "main")
        self.write("notes.md", "theirs\n")
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        self.write("generated/list.txt", "C1\nC2\nC3\n")
        self.commit("theirs")
        git(self.repo, "checkout", "-q", "feat/y")
        subprocess.run(["git", "-C", str(self.repo), "merge", "-q", "main"], capture_output=True)  # notes.md conflicts
        self.write("notes.md", "both\n")
        git(self.repo, "add", "notes.md")
        self.assertEqual((self.sot("check", "--staged").returncode, self.runs()), (0, 0))
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B9\n")  # changed while merging: neither side has it
        git(self.repo, "add", "data/master.csv")
        self.assertEqual((self.sot("check", "--staged").returncode, self.runs()), (0, 1))

    def test_entry_sets_its_own_time_limit(self):
        slow = py_command("-c", '"import time; time.sleep(3)"')
        self.write_registry(registry(checks=[slow], timeout=1))
        self.write("data/master.csv", GOOD_CSV + "C3,A3,B3\n")
        r = self.sot("check", "--base", "HEAD")
        self.assertEqual(r.returncode, 2)
        self.assertIn("timed out after 1s", r.stdout)
        self.write_registry(registry(checks=[slow], timeout=60))
        self.assertEqual(self.sot("check", "--base", "HEAD").returncode, 0)
        for bad in (0, -1, True, "600"):
            self.write_registry(registry(timeout=bad))
            self.assertIn("timeout must be", self.sot("lint-registry").stdout)

    def test_pack_works_with_older_state_tools(self):
        """workstation.stateTools can point at a copy without --staged: the full check runs instead."""
        old = Path(self.tmp.name) / "old-tools"
        old.mkdir()
        for name in ("state_paths.py", "state_lint.py"):
            (old / name).write_text((TOOLS / name).read_text(encoding="utf-8"), encoding="utf-8")
        (old / "sot_guard.py").write_text("import sys\nprint('old tool', sys.argv[3:])\n"
                                          "sys.exit(0 if sys.argv[3:] == ['check'] else 2)\n", encoding="utf-8")
        self.pack_on()
        self.write("notes.md", "x\n")
        git(self.repo, "add", "notes.md")
        env = dict(os.environ, WORKSTATION_GITLEAKS="", WORKSTATION_STATE_TOOLS=str(old))
        p = subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "-m", "x"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("old tool", p.stderr)


if __name__ == "__main__":
    unittest.main()
