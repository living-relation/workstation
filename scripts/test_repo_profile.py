#!/usr/bin/env python3
"""repo_profile.py proposes stores and keeps a saved profile on rerun."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "repo_profile.py"


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


class SharedFiles(unittest.TestCase):
    """A repo can keep none of the shared files (D-2026-12-24-repo-keeps-no-shared-files)."""

    def test_on_by_default_then_off_then_on_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            prof = Path(tmp) / "repo-profile.json"
            self.assertIn("shared files: on", run("shared-files", "--repo", tmp).stdout)
            self.assertFalse(prof.exists())  # showing it writes nothing
            prof.write_text(json.dumps({"version": 1, "stores": ["code"], "branch_mode": "short-lived", "auto_update": "on",
                                        "template_id": "000000000000", "template_refresh_deferred": "1"}))
            self.assertIn("shared files: off", run("shared-files", "--repo", tmp, "--off").stdout)
            self.assertEqual(json.loads(prof.read_text()), {"version": 1, "stores": ["code"], "branch_mode": "short-lived",
                                                            "shared_files": "off"})
            self.assertIn("shared files: off", run("shared-files", "--repo", tmp).stdout)
            self.assertIn("shared files: on", run("shared-files", "--repo", tmp, "--on").stdout)
            self.assertNotIn("shared_files", json.loads(prof.read_text()))

    def test_a_broken_profile_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "repo-profile.json").write_text("{oops")
            self.assertEqual(run("shared-files", "--repo", tmp, "--off").returncode, 1)
            self.assertEqual((Path(tmp) / "repo-profile.json").read_text(), "{oops")


class Autopilot(unittest.TestCase):
    def test_not_set_then_saved_and_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run("autopilot", "--repo", tmp).returncode, 2)
            bad = run("autopilot", "--repo", tmp, "--rung", "9")
            self.assertEqual(bad.returncode, 2)
            saved = run("autopilot", "--repo", tmp, "--rung", "1", "--test", "pytest -q")
            self.assertEqual(saved.returncode, 0, saved.stderr)
            data = json.loads((Path(tmp) / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["autopilot"]["trust_rung"], 1)
            self.assertEqual(data["autopilot"]["test"], "pytest -q")
            self.assertEqual(data["autopilot"]["spec_home"], "github-issues")
            shown = run("autopilot", "--repo", tmp)
            self.assertEqual(shown.returncode, 0)
            self.assertIn("trust rung 1", shown.stdout)
            # a later save keeps the other answers and saving stores keeps the block
            run("autopilot", "--repo", tmp, "--ui", "npx playwright test")
            run("save", "--repo", tmp, "--stores", "code")
            data = json.loads((Path(tmp) / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["autopilot"]["test"], "pytest -q")
            self.assertEqual(data["autopilot"]["ui"], "npx playwright test")
            self.assertEqual(data["stores"], ["code"])


class AutopilotDefault(unittest.TestCase):
    def test_shipped_template_is_rung_3(self):
        data = json.loads((ROOT / "templates" / "autopilot-profile.json").read_text(encoding="utf-8"))
        self.assertEqual(data["trust_rung"], 3)
        self.assertEqual(data["tracker"], "github")
        self.assertIn("ready-for-agent", data["labels"])

    def test_default_adds_block_and_reads_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({"scripts": {"test": "vitest", "typecheck": "tsc"}}),
                                               encoding="utf-8")
            (root / "pnpm-lock.yaml").write_text("", encoding="utf-8")
            proc = run("autopilot", "--repo", tmp, "--default")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            block = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))["autopilot"]
            self.assertEqual(block["trust_rung"], 3)
            self.assertEqual(block["test"], "pnpm test")
            self.assertEqual(block["typecheck"], "pnpm typecheck")
            self.assertIsNone(block["ui"])

    def test_default_keeps_saved_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text("[tool.pytest.ini_options]\n", encoding="utf-8")
            run("autopilot", "--repo", tmp, "--rung", "2", "--test", "make check")
            proc = run("autopilot", "--repo", tmp, "--default")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            block = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))["autopilot"]
            self.assertEqual(block["trust_rung"], 2)
            self.assertEqual(block["test"], "make check")

    def test_default_pytest_and_no_guess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run("autopilot", "--repo", tmp, "--default")
            block = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))["autopilot"]
            self.assertIsNone(block["test"])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
            run("autopilot", "--repo", tmp, "--default")
            block = json.loads((Path(tmp) / "repo-profile.json").read_text(encoding="utf-8"))["autopilot"]
            self.assertEqual(block["test"], "python -m pytest -q")


class RepoProfile(unittest.TestCase):
    def test_clear_code_and_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print(1)\n", encoding="utf-8")
            (root / "README.md").write_text("# hi\n", encoding="utf-8")
            proc = run("scan", "--repo", str(root))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("code: yes", proc.stdout)
            self.assertIn("docs: yes", proc.stdout)
            self.assertIn("cad: no", proc.stdout)
            self.assertIn("harness: no", proc.stdout)
            self.assertIn("unclear: none", proc.stdout)
            saved = run("save", "--repo", str(root), "--stores", "docs,code")
            self.assertEqual(saved.returncode, 0, saved.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["stores"], ["code", "docs"])
            again = run("scan", "--repo", str(root))
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("rerun uses the saved profile", again.stdout)
            self.assertEqual((root / "repo-profile.json").read_text(encoding="utf-8"), json.dumps(
                {"version": 1, "stores": ["code", "docs"]}, indent=2
            ) + "\n")

    def test_cad_and_harness_files_are_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bracket.f3d").write_bytes(b"x")
            (root / "main.harness.json").write_text("{}\n", encoding="utf-8")
            proc = run("scan", "--repo", str(root))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("cad: yes", proc.stdout)
            self.assertIn("harness: yes", proc.stdout)
            self.assertIn("unclear: none", proc.stdout)

    def test_harness_design_files_count_as_harness(self):
        for name in ("loom.harness", "Parts.HARNESSLIB"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                harness = root / "harness"
                harness.mkdir()
                (harness / name).write_text("{}\n", encoding="utf-8")
                proc = run("scan", "--repo", str(root))
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("harness: yes", proc.stdout)
                self.assertNotIn("harness", proc.stdout.split("unclear:", 1)[1].splitlines()[0])

    def test_named_folder_without_files_of_that_kind_is_unclear(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cad = root / "cad"
            cad.mkdir()
            (cad / "notes.txt").write_text("later\n", encoding="utf-8")
            harness = root / "harnesses"
            harness.mkdir()
            (harness / "readme.txt").write_text("later\n", encoding="utf-8")
            (root / "app.py").write_text("print(1)\n", encoding="utf-8")
            proc = run("scan", "--repo", str(root))
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("unclear: cad, harness", proc.stdout)
            self.assertFalse((root / "repo-profile.json").exists())

    def test_save_does_not_replace_a_profile_unless_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print(1)\n", encoding="utf-8")
            first = run("save", "--repo", str(root), "--stores", "code")
            self.assertEqual(first.returncode, 0, first.stderr)
            blocked = run("save", "--repo", str(root), "--stores", "code,docs")
            self.assertEqual(blocked.returncode, 3, blocked.stdout + blocked.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["stores"], ["code"])
            replaced = run("save", "--repo", str(root), "--stores", "code,docs", "--replace")
            self.assertEqual(replaced.returncode, 0, replaced.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["stores"], ["code", "docs"])

    def test_this_repo_scan_matches_its_saved_profile(self):
        proc = run("scan", "--repo", str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unclear: none", proc.stdout)
        saved = json.loads((ROOT / "repo-profile.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["stores"], ["code", "docs"])


class BranchMode(unittest.TestCase):
    def test_not_chosen_in_git_names_integration_default(self):
        # D-2026-12-19-default-integration: the question stars integration.
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            proc = run("branch-mode", "--repo", tmp)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("integration is the starred default", proc.stdout)

    def test_not_chosen_then_integration_then_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(run("branch-mode", "--repo", str(root)).returncode, 2)
            self.assertEqual(run("save", "--repo", str(root), "--stores", "code").returncode, 0)
            bad = run("branch-mode", "--repo", str(root), "--mode", "integration")
            self.assertEqual(bad.returncode, 2, bad.stderr)
            ok = run("branch-mode", "--repo", str(root), "--mode", "integration", "--branch", "feat/x", "--base", "dev")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            owners = data.pop("branch_owners")
            self.assertIsInstance(owners, list)
            self.assertEqual(data, {"version": 1, "stores": ["code"], "branch_mode": "integration",
                                    "integration_branch": "feat/x", "base_branch": "dev", "sweep_trigger": 2})
            show = run("branch-mode", "--repo", str(root))
            self.assertEqual(show.returncode, 0)
            self.assertIn("integration (integration branch feat/x), base dev", show.stdout)
            blocked = run("branch-mode", "--repo", str(root), "--mode", "short-lived")
            self.assertEqual(blocked.returncode, 3)
            switched = run("branch-mode", "--repo", str(root), "--mode", "short-lived", "--base", "main", "--replace")
            self.assertEqual(switched.returncode, 0, switched.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["branch_mode"], "short-lived")
            self.assertNotIn("integration_branch", data)
            # saving stores again keeps the branch mode
            self.assertEqual(run("save", "--repo", str(root), "--stores", "code,docs", "--replace").returncode, 0)
            self.assertEqual(json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))["branch_mode"],
                             "short-lived")

    def test_plain_folder_hints_and_saves_no_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            show = run("branch-mode", "--repo", str(root))
            self.assertEqual(show.returncode, 2)
            self.assertIn("--mode no-git", show.stdout)
            bad = run("branch-mode", "--repo", str(root), "--mode", "no-git", "--base", "main")
            self.assertEqual(bad.returncode, 2, bad.stderr)
            ok = run("branch-mode", "--repo", str(root), "--mode", "no-git")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data, {"version": 1, "branch_mode": "no-git"})
            show = run("branch-mode", "--repo", str(root))
            self.assertEqual(show.returncode, 0)
            self.assertIn("branch mode: no-git", show.stdout)

    def test_no_git_refused_inside_a_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            bad = run("branch-mode", "--repo", str(root), "--mode", "no-git")
            self.assertEqual(bad.returncode, 2)
            self.assertIn("git repo", bad.stderr)


class Cleanup(unittest.TestCase):
    """Per-mode branch clean-up options (D-2026-12-18-sweep-owners-trigger)."""

    def test_missing_then_default_then_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "workstation.branchOwners", "Alpha, beta"], check=True)
            (root / "repo-profile.json").write_text(json.dumps({"version": 1, "branch_mode": "short-lived"}),
                                                    encoding="utf-8")
            self.assertEqual(run("cleanup", "--repo", str(root)).returncode, 2)
            self.assertEqual(run("cleanup", "--repo", str(root), "--default").returncode, 0)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(data["sweep_trigger"], 2)
            self.assertTrue({"alpha", "beta"} <= set(data["branch_owners"]))
            show = run("cleanup", "--repo", str(root))
            self.assertEqual(show.returncode, 0)
            self.assertIn("more than 2", show.stdout)
            self.assertIn("short-lived mode", show.stdout)
            self.assertEqual(run("cleanup", "--repo", str(root), "--owners", "Gamma", "--trigger", "3").returncode, 0)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual((data["sweep_trigger"], data["branch_owners"]), (3, ["gamma"]))
            self.assertEqual(run("cleanup", "--repo", str(root), "--default").returncode, 0)
            data = json.loads((root / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertEqual((data["sweep_trigger"], data["branch_owners"]), (3, ["gamma"]))

    def test_no_git_folder_has_nothing_to_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run("branch-mode", "--repo", tmp, "--mode", "no-git").returncode, 0)
            out = run("cleanup", "--repo", tmp)
            self.assertEqual(out.returncode, 0)
            self.assertIn("not used", out.stdout)
            data = json.loads((Path(tmp) / "repo-profile.json").read_text(encoding="utf-8"))
            self.assertNotIn("sweep_trigger", data)


class SuggestionsUseTheFullPath(unittest.TestCase):
    """Printed commands work from another repo: they name the plugin script by its full path."""

    def test_scan_and_autopilot_print_the_full_script_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "main.py").write_text("print(1)\n", encoding="utf-8")
            scan = run("scan", "--repo", tmp)
            auto = run("autopilot", "--repo", tmp)
            for out in (scan.stdout, auto.stdout):
                self.assertNotIn("python3 scripts/repo_profile.py", out)
            self.assertIn(str(SCRIPT.resolve()), scan.stdout + auto.stdout)
            self.assertIn(str(SCRIPT.resolve()), auto.stdout)

    def test_usage_text_names_no_relative_path(self):
        self.assertNotIn("python3 scripts/repo_profile.py", SCRIPT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
