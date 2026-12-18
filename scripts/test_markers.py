"""Two markers (D-2026-12-14-two-markers): committed ids are fresh; the SessionStart check speaks only on drift."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import markers  # noqa: E402

HOOK = ROOT / "hooks" / "markers-check.py"
DOCTOR = ROOT / "scripts" / "doctor.py"


def git_repo(path: Path, profile: dict | None):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if profile is not None:
        (path / "repo-profile.json").write_text(json.dumps(profile), encoding="utf-8")


def hook(cwd: Path, local: Path | None = None):
    env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "WORKSTATION_MARKERS")}
    if local is not None:
        env["LOCALAPPDATA"] = str(local)
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(cwd)}), capture_output=True,
                       text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else None


class CommittedIds(unittest.TestCase):
    def test_files_match_content(self):
        self.assertEqual(markers.committed(ROOT, "TEMPLATE-ID"), markers.template_id(),
                         "a template changed: run python scripts/markers.py write")
        self.assertEqual(markers.committed(ROOT, "SETUP-ID"), markers.setup_id(),
                         "a setup file changed: run python scripts/markers.py write")

    def test_line_endings_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t, "a"), Path(t, "b")
            for d, nl in ((a, b"\n"), (b, b"\r\n")):
                d.mkdir()
                for rel in markers.SETUP_FILES:
                    (d / rel).parent.mkdir(parents=True, exist_ok=True)
                    (d / rel).write_bytes(b"x" + nl + b"y" + nl)
            self.assertEqual(markers.setup_id(a), markers.setup_id(b))

    def test_content_change_changes_id(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for rel in markers.SETUP_FILES:
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text("one\n")
            before = markers.setup_id(d)
            (d / "install.ps1").write_text("two\n")
            self.assertNotEqual(before, markers.setup_id(d))


class RepoCheck(unittest.TestCase):
    def test_unstamped_then_stamped_then_behind(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1, "stores": ["code"]})
            out = hook(repo)
            self.assertIn("not stamped yet", out["systemMessage"])
            self.assertIn("hookSpecificOutput", out)
            markers.stamp_repo(repo)
            self.assertIsNone(hook(repo))
            (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "template_id": "000000000000"}))
            self.assertIn("behind", hook(repo)["systemMessage"])

    def test_no_profile_is_silent(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, None)
            self.assertIsNone(hook(repo))

    def test_stamp_keeps_other_keys(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1, "stores": ["cad"], "branch_mode": "short-lived"})
            markers.stamp_repo(repo)
            data = json.loads((repo / "repo-profile.json").read_text())
            self.assertEqual(data["stores"], ["cad"])
            self.assertEqual(data["branch_mode"], "short-lived")
            self.assertEqual(data["template_id"], markers.template_id())

    def test_off_switch(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1})
            env = dict(os.environ, WORKSTATION_MARKERS="off")
            r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(repo)}),
                               capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual((r.returncode, r.stdout), (0, ""))


class PcCheck(unittest.TestCase):
    def test_pc_stamp(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as r:
            local, repo = Path(t), Path(r)
            git_repo(repo, None)
            folder = local / "Workstation"
            folder.mkdir()
            self.assertIsNone(hook(repo, local), "no workstation.json: not a set-up PC, silent")
            (folder / "workstation.json").write_text(json.dumps({"projectsRoot": "C:\\p"}))
            out = hook(repo, local)
            self.assertIn("PC setup is behind", out["systemMessage"])
            self.assertIn("workstation-core:pc-setup", out["systemMessage"])
            self.assertIn(str(ROOT / "install.ps1"), out["systemMessage"], "runs from this plugin copy, no clone")
            self.assertNotIn("pull --ff-only", out["systemMessage"])
            self.assertIn("once per PC", out["systemMessage"])
            (folder / "setup-id.json").write_text(json.dumps({"setup_id": markers.committed(ROOT, "SETUP-ID"), "clone": "C:\\c"}))
            self.assertIsNone(hook(repo, local))
            (folder / "setup-id.json").write_text(json.dumps({"setup_id": "old", "clone": "C:\\c",
                                                              "pieces": ["memory", "paste"]}))
            self.assertIn("last time: memory, paste", hook(repo, local)["systemMessage"])

    def test_plugin_repo_itself_skips_repo_files(self):
        self.assertIsNone(hook(ROOT))


class Doctor(unittest.TestCase):
    def test_report_for_unstamped_repo(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1})
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo), "--strict"], capture_output=True,
                               text=True, timeout=120)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("Repo files", r.stdout)
            self.assertIn("Not up to date", r.stdout)
            markers.stamp_repo(repo)
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo)], capture_output=True, text=True,
                               timeout=120)
            self.assertEqual(r.returncode, 0)
            self.assertIn("matches the plugin", r.stdout)

    def test_autopilot_missing_then_ok(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1})
            markers.stamp_repo(repo)
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo), "--strict"], capture_output=True,
                               text=True, timeout=120)
            self.assertIn("[MISSING] Autopilot", r.stdout)
            self.assertIn("--default", r.stdout)
            self.assertEqual(r.returncode, 1, r.stdout)
            subprocess.run([sys.executable, str(ROOT / "scripts" / "repo_profile.py"), "autopilot", "--repo", str(repo),
                            "--default"], check=True, capture_output=True, timeout=30)
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo)], capture_output=True, text=True,
                               timeout=120)
            self.assertIn("[OK    ] Autopilot  trust rung 1", r.stdout)
            self.assertNotIn("MISSING", r.stdout)


class DoctorFromAnywhere(unittest.TestCase):
    def test_subfolder_and_state_subdir_and_runnable_fix_commands(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t, "r")
            git_repo(repo, {"template_id": "old"})
            (repo / "src").mkdir()
            (repo / "mod").mkdir()
            (repo / "mod" / "STATE.md").write_text("junk\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "config", "workstation.stateDir", "mod"], check=True)
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo / "src")],
                               capture_output=True, text=True, encoding="utf-8", timeout=90)
            self.assertRegex(r.stdout, r"\[BEHIND\s*\] Repo files")
            self.assertRegex(r.stdout, r"\[FAIL\s*\] State")
            self.assertNotIn("python scripts/", r.stdout)
            self.assertNotIn("<workstation>/", r.stdout)


if __name__ == "__main__":
    unittest.main()
