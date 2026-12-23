#!/usr/bin/env python3
"""install.ps1 -Unattended: the automatic PC setup re-run (D-2026-12-23-auto-pc-setup).

Temp homes only (-UserHome), a stand-in clone, and no real browser, editor or clipboard. Needs PowerShell.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.ps1"
PLUGINS = ROOT / "install-plugins.ps1"
PS = shutil.which("pwsh") or shutil.which("powershell")
OWN = (ROOT / "SETUP-ID").read_text(encoding="utf-8").strip()
OLD = (ROOT / "SETUP-ID-HISTORY").read_text(encoding="utf-8").split()[0]
FAKE_INSTALL = """param([string]$UserHome, [switch]$Unattended, [switch]$NoPopup, [string[]]$Pieces, [string]$ProjectsRoot)
Write-Host "CLONE RAN unattended=$Unattended"
exit 0
"""


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "-c", "core.hooksPath=", *args], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@unittest.skipUnless(PS, "needs PowerShell")
class Unattended(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._t.cleanup)
        self.tmp = Path(self._t.name)
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        (self.home / "Projects").mkdir()
        self.state = self.home / "AppData" / "Local" / "Workstation"
        self.state.mkdir(parents=True)

    def stamp(self, **kw):
        (self.state / "setup-id.json").write_text(json.dumps(kw), encoding="utf-8")

    def saved(self) -> dict:
        return json.loads((self.state / "setup-id.json").read_text(encoding="utf-8"))

    def cmd(self, *args: str) -> list[str]:
        return [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL), "-UserHome", str(self.home),
                "-ReportDir", str(self.tmp), "-Unattended", *args]

    def run_it(self, *args: str):
        r = subprocess.run(self.cmd(*args), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    def test_current_pc_does_nothing(self):
        self.stamp(setup_id=OWN, pieces=["memory"])
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("already up to date", out)
        self.assertNotIn("Preflight", out)

    def test_pc_set_up_by_a_newer_version_is_left_alone(self):
        self.stamp(setup_id="feedfeedfeed", pieces=["memory"])
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("newer version", out)
        self.assertEqual(self.saved()["setup_id"], "feedfeedfeed")

    def test_behind_pc_re_runs_the_saved_parts_only(self):
        self.stamp(setup_id=OLD, pieces=["memory", "paste"])
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("part cursor not chosen", out)
        self.assertIn("part cleanup not chosen", out)
        self.assertIn("part paste: texts not opened", out)
        self.assertEqual(self.saved()["setup_id"], OWN)
        self.assertEqual(self.saved()["pieces"], ["memory", "paste"], "the saved choice stays for the next run")

    def test_unknown_parts_mean_all(self):
        self.stamp(setup_id=OLD)
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved()["pieces"], ["memory", "shortcuts", "cursor", "cleanup", "paste"])

    def test_second_run_stops_while_one_is_running(self):
        flag = self.tmp / "held"
        holder = subprocess.Popen(
            [PS, "-NoProfile", "-Command",
             "$m = New-Object System.Threading.Mutex($false, 'Global\\workstation-core-setup'); [void]$m.WaitOne(); "
             "[IO.File]::WriteAllText('%s', 'x'); Start-Sleep 120" % flag], stdin=subprocess.DEVNULL)
        try:
            for _ in range(300):
                if flag.exists():
                    break
                time.sleep(0.1)
            self.assertTrue(flag.exists(), "the stand-in run never started")
            self.stamp(setup_id=OLD, pieces=["memory"])
            code, out = self.run_it()
        finally:
            holder.kill()
            holder.wait()
        self.assertEqual(code, 0, out)
        self.assertIn("Another session is already running", out)
        self.assertEqual(self.saved()["setup_id"], OLD)

    def clone(self) -> Path:
        """A clone one commit behind its remote; the newer commit adds NEW."""
        src, clone = self.tmp / "src", self.tmp / "clone"
        src.mkdir()
        git(src, "init", "-q", "-b", "main")
        (src / "install.ps1").write_text(FAKE_INSTALL, encoding="utf-8")
        git(src, "add", "-A")
        git(src, "commit", "-q", "-m", "one")
        git(self.tmp, "clone", "-q", str(src), str(clone))
        (src / "NEW").write_text("x", encoding="utf-8")
        git(src, "add", "-A")
        git(src, "commit", "-q", "-m", "two")
        self.stamp(setup_id=OLD, clone=str(clone), pieces=["memory"])
        return clone

    def test_clone_pc_updates_its_clone_and_runs_it(self):
        clone = self.clone()
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("CLONE RAN unattended=True", out)
        self.assertTrue((clone / "NEW").exists(), "pulled first")

    def test_clone_with_changes_or_on_a_branch_is_left_alone(self):
        clone = self.clone()
        (clone / "mine.txt").write_text("x", encoding="utf-8")
        code, out = self.run_it()
        self.assertEqual(code, 5, out)
        self.assertIn("uncommitted", out)
        (clone / "mine.txt").unlink()
        git(clone, "checkout", "-q", "-b", "work")
        code, out = self.run_it()
        self.assertEqual(code, 5, out)
        self.assertIn("on branch work", out)
        self.assertNotIn("CLONE RAN", out)
        self.assertFalse((clone / "NEW").exists())

    def test_cursor_copy_without_prompt_page_or_editor(self):
        """The owner's real case: the Cursor rules text changed. Without -NoPrompt this waits at "Press Enter"."""
        env = dict(os.environ, USERPROFILE=str(self.home), LOCALAPPDATA=str(self.home / "AppData" / "Local"))
        r = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PLUGINS), "-NoPrompt"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=env,
                           stdin=subprocess.DEVNULL)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("Unattended: no page, editor or prompt opened", out)
        self.assertNotIn("Opened http", out)
        self.assertNotIn("Copied to the clipboard", out)
        self.assertTrue((self.home / ".cursor" / "plugins" / "local" / "workstation-core" / "SETUP-ID").is_file()
                        or os.name != "nt")
        self.assertFalse((self.state / "cursor-user-rules.sha256").exists(), "the owner has not pasted it yet")


if __name__ == "__main__":
    unittest.main()
