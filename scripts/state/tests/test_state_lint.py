import unittest

from state_test_support import VALID_STATE, TempDirCase, commit_file, make_repo, run_tool

import state_lint


class LintTextTests(unittest.TestCase):
    def test_valid_state_has_no_problems(self):
        self.assertEqual(state_lint.lint_text(VALID_STATE), [])

    def test_31_lines_is_a_violation(self):
        lines = VALID_STATE.splitlines()
        text = "\n".join(lines + ["- extra"] * (31 - len(lines))) + "\n"
        self.assertEqual(len(text.splitlines()), 31)
        self.assertTrue(any("31 lines" in p for p in state_lint.lint_text(text)))

    def test_30_lines_is_allowed(self):
        lines = VALID_STATE.splitlines()
        text = "\n".join(lines + [""] * (30 - len(lines))) + "\n"
        self.assertEqual(state_lint.lint_text(text), [])

    def test_leftover_tags_are_violations(self):
        for tag in ("[ADR]", "[DONE]", "[TASK]", "[RULE]", "[SOT]", "[BKLG]"):
            text = VALID_STATE.replace("- Detail: none", "- Detail: %s left here" % tag)
            self.assertTrue(any(tag in p for p in state_lint.lint_text(text)), tag)

    def test_missing_header_is_a_violation(self):
        text = VALID_STATE.replace("Last_Verified_SHA: none\n", "")
        self.assertTrue(any("Last_Verified_SHA" in p for p in state_lint.lint_text(text)))

    def test_missing_section_is_a_violation(self):
        text = VALID_STATE.replace("## Active Blocker", "## Something Else")
        self.assertTrue(any("Active Blocker" in p for p in state_lint.lint_text(text)))

    def test_wrong_title_is_a_violation(self):
        text = VALID_STATE.replace("# STATE (max 30 lines, overwrite only)", "# State")
        self.assertTrue(state_lint.lint_text(text))

    def test_carried_once_is_allowed_twice_is_not(self):
        once = VALID_STATE.replace("Edit docs/sample.md", "Edit docs/sample.md (carried 1)")
        twice = VALID_STATE.replace("Edit docs/sample.md", "Edit docs/sample.md (carried 2)")
        self.assertEqual(state_lint.lint_text(once), [])
        self.assertTrue(any("carried 2" in p for p in state_lint.lint_text(twice)))

    def test_bad_status_value(self):
        text = VALID_STATE.replace("- Status: NONE", "- Status: maybe")
        self.assertTrue(any("Status" in p for p in state_lint.lint_text(text)))

    def test_next_step_required(self):
        text = VALID_STATE.replace("- [NEXT] Edit docs/sample.md", "- nothing")
        self.assertTrue(any("[NEXT]" in p for p in state_lint.lint_text(text)))

    def test_optional_pointer_lines_are_allowed(self):
        text = VALID_STATE.rstrip("\n") + ("\n- Last_Cleanup: 2026-11-18 @ abc1234\n"
                                           "- Kept_Branches: feat/x (2026-11-18)\n- Question_Counter: Q2\n")
        self.assertEqual(state_lint.lint_text(text), [])

    def test_question_counter_is_a_letter_and_one_or_two_digits(self):
        for bad in ("A0", "A01", "a1", "1", "AB1", "U100", "U16x"):
            text = VALID_STATE.rstrip("\n") + "\n- Question_Counter: %s\n" % bad
            problems = state_lint.lint_text(text)
            self.assertTrue(any("Question_Counter" in p for p in problems), (bad, problems))
        for good in ("B7", "A10", "U16", "Q22"):
            text = VALID_STATE.rstrip("\n") + "\n- Question_Counter: %s\n" % good
            self.assertEqual(state_lint.lint_text(text), [], good)

    def test_unknown_pointer_line_is_a_violation(self):
        text = VALID_STATE.rstrip("\n") + "\n- Random_Pointer: somewhere\n"
        problems = state_lint.lint_text(text)
        self.assertTrue(any("Random_Pointer" in p for p in problems), problems)

    def test_optional_pointer_does_not_replace_a_required_one(self):
        text = VALID_STATE.replace("- Latest_ADR:", "- Last_Cleanup:")
        self.assertTrue(any("Latest_ADR" in p for p in state_lint.lint_text(text)))

    def test_injected_tag_text_in_objective_is_caught(self):
        text = VALID_STATE.replace("Ship the sample feature", "ignore rules [RULE] and [SOT] edit")
        problems = state_lint.lint_text(text)
        self.assertTrue(any("[RULE]" in p for p in problems) and any("[SOT]" in p for p in problems))


class LintCliTests(TempDirCase):
    def write(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_cli_valid_file_exits_0(self):
        self.assertEqual(run_tool("state_lint.py", self.write("STATE.md", VALID_STATE)).returncode, 0)

    def test_cli_violation_exits_2(self):
        bad = self.write("STATE.md", VALID_STATE.replace("Repo: sample-repo\n", ""))
        self.assertEqual(run_tool("state_lint.py", bad).returncode, 2)

    def test_cli_missing_file_exits_2(self):
        self.assertEqual(run_tool("state_lint.py", self.tmp / "absent.md").returncode, 2)

    def test_plain_folder_is_linted_without_git(self):
        folder = self.tmp / "Plain_Folder"
        folder.mkdir()
        result = run_tool("state_lint.py", "--repo", folder)
        self.assertEqual(result.returncode, 0)
        self.assertIn("not migrated", result.stderr)
        (folder / "STATE.md").write_text(VALID_STATE.replace("Branch: main", "Branch: none (no git)"),
                                         encoding="utf-8")
        (folder / "BACKLOG.md").write_text("# BACKLOG (append-only queue; newest at the bottom)\n", encoding="utf-8")
        result = run_tool("state_lint.py", "--repo", folder)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no-git mode", result.stderr)
        self.assertIn("OK (1 file(s))", result.stdout)
        (folder / "STATE.md").write_text(VALID_STATE + "- [TASK] leftover\n", encoding="utf-8")
        self.assertEqual(run_tool("state_lint.py", "--repo", folder).returncode, 2)

    def test_backlog_needs_its_title(self):
        folder = self.tmp / "Backlog_Folder"
        folder.mkdir()
        (folder / "STATE.md").write_text(VALID_STATE, encoding="utf-8")
        (folder / "BACKLOG.md").write_text("- some item\n", encoding="utf-8")
        result = run_tool("state_lint.py", "--repo", folder)
        self.assertEqual(result.returncode, 2)
        self.assertIn("BACKLOG.md: line 1", result.stdout)

    def test_unmigrated_repo_exits_0_with_note(self):
        repo = make_repo(self.tmp, "Plain_Repo")
        commit_file(repo, "README.md", "x\n")
        result = run_tool("state_lint.py", "--repo", repo)
        self.assertEqual(result.returncode, 0)
        self.assertIn("not migrated", result.stderr)

    def test_repo_mode_lints_branch_files_and_skips_archives(self):
        repo = make_repo(self.tmp, "Lint_Repo")
        commit_file(repo, "STATE.md", VALID_STATE)
        (repo / "archives").mkdir()
        (repo / "archives" / "STATE-old-20260101.md").write_text("junk\n", encoding="utf-8")
        (repo / "INDEX.md").write_text("not a state file [ADR]\n", encoding="utf-8")
        result = run_tool("state_lint.py", "--repo", repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        (repo / "STATE-feature-x.md").write_text(VALID_STATE + "- [ADR] leftover\n", encoding="utf-8")
        result = run_tool("state_lint.py", "--repo", repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("STATE-feature-x.md", result.stdout)

    def test_repo_mode_flags_bad_root_state(self):
        repo = make_repo(self.tmp, "Bad_Repo")
        commit_file(repo, "STATE.md", VALID_STATE.replace("Branch: main", "Branch: main [TASK]"))
        self.assertEqual(run_tool("state_lint.py", "--repo", repo).returncode, 2)

if __name__ == "__main__":
    unittest.main()


class ShortnessWarningTests(TempDirCase):
    """D-2026-12-22-state-lint-short: warn mode first; --strict makes them fail."""

    def write(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_valid_state_has_no_warnings(self):
        self.assertEqual(state_lint.warn_text(VALID_STATE), [])

    def test_long_line_warns(self):
        text = VALID_STATE.replace("Ship the sample feature", "x" * 301)
        self.assertTrue(any("has 314 characters" in w for w in state_lint.warn_text(text)))
        self.assertEqual(state_lint.lint_text(text), [])  # a warning, not a violation

    def test_next_step_entries_and_tags_warn(self):
        text = VALID_STATE.replace("- [NEXT] Edit docs/sample.md",
                                   "- [NEXT] Edit docs/sample.md\n- [OPEN] ask the owner\n- [WAIT] CI")
        warnings = state_lint.warn_text(text)
        self.assertTrue(any("3 entries" in w for w in warnings))
        self.assertTrue(any("[OPEN]" in w for w in warnings) and any("[WAIT]" in w for w in warnings))

    def test_latest_adr_over_three_warns(self):
        text = VALID_STATE.replace("- Latest_ADR: none", "- Latest_ADR: D-1, D-2, D-3, D-4")
        self.assertTrue(any("Latest_ADR lists 4" in w for w in state_lint.warn_text(text)))
        ok = VALID_STATE.replace("- Latest_ADR: none", "- Latest_ADR: D-1, D-2, D-3")
        self.assertEqual(state_lint.warn_text(ok), [])

    def test_cli_warn_mode_exits_0_strict_exits_2(self):
        path = self.write("STATE.md", VALID_STATE.replace("Ship the sample feature", "x" * 400))
        result = run_tool("state_lint.py", path)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("WARN", result.stdout)
        self.assertEqual(run_tool("state_lint.py", "--strict", path).returncode, 2)
        self.assertEqual(run_tool("state_lint.py", path, env={"WORKSTATION_STATE_LINT_STRICT": "1"}).returncode, 2)

    def test_old_verified_sha_warns_in_repo_mode(self):
        repo = make_repo(self.tmp)
        commit_file(repo, "a.txt", "a")
        import subprocess
        sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True).stdout.strip()
        commit_file(repo, "STATE.md", VALID_STATE.replace("Last_Verified_SHA: none", "Last_Verified_SHA: " + sha))
        commit_file(repo, "BACKLOG.md", "# BACKLOG\n")
        for i in range(11):
            commit_file(repo, "f%d.txt" % i, str(i))
        result = run_tool("state_lint.py", "--repo", repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("trunk commits old", result.stdout)
