#!/usr/bin/env python3
"""Every Claude Code profile shares the one memory store (D-2026-12-22-memory-all-profiles).

- install.ps1 part memory sets autoMemoryDirectory in ~/.claude-personal to the same link value as ~/.claude,
  leaves a profile already set to another folder alone, and uninstall.ps1 takes back only what install set.
- scripts/wsl-memory-link.py (run inside WSL by install) links ~/.claude/projects/<key>/memory to the store and
  sets autoMemoryDirectory in each WSL profile; it never replaces a folder with notes, and --remove undoes it.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.ps1"
UNINSTALL = ROOT / "uninstall.ps1"
WSL_PY = ROOT / "scripts" / "wsl-memory-link.py"
PS = shutil.which("pwsh") or shutil.which("powershell")


def run_wsl(*args: str) -> str:
    r = subprocess.run([sys.executable, "-I", str(WSL_PY), *args], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


@unittest.skipIf(os.name == "nt", "symlinks need extra rights on Windows; the script runs inside WSL")
class WslMemoryLink(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.root = self.tmp / "Projects"
        self.store = self.root / "_claude" / "Claude Projects" / "Working Memory" / "memory"
        self.store.mkdir(parents=True)
        (self.store / "MEMORY.md").write_text("# memory\n", encoding="utf-8")
        self.key = "".join(c if c.isalnum() else "-" for c in str(self.root))
        self.link = self.home / ".claude" / "projects" / self.key / "memory"
        self.value = f"~/.claude/projects/{self.key}/memory"
        self.args = ["--store", str(self.store), "--projects-root", str(self.root), "--home", str(self.home)]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def settings(self, prof: str):
        p = self.home / prof / "settings.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def test_dry_run_changes_nothing(self):
        out = run_wsl(*self.args, "--dry-run")
        self.assertIn("WOULD link", out)
        self.assertFalse(self.link.exists() or self.link.is_symlink())
        self.assertIsNone(self.settings(".claude"))

    def test_links_both_profiles_and_rerun_is_quiet(self):
        (self.home / ".claude" / "settings.json").write_text('{"model": "x"}', encoding="utf-8")
        out = run_wsl(*self.args)
        self.assertIn("DONE link", out)
        self.assertTrue(self.link.is_symlink())
        self.assertTrue((self.link / "MEMORY.md").exists())
        self.assertEqual(self.settings(".claude"), {"model": "x", "autoMemoryDirectory": self.value})
        self.assertEqual(self.settings(".claude-personal"), {"autoMemoryDirectory": self.value})
        again = run_wsl(*self.args)
        self.assertNotIn("DONE", again)
        out = run_wsl(*self.args, "--remove")
        self.assertIn("DONE remove link", out)
        self.assertFalse(self.link.is_symlink())
        self.assertTrue((self.store / "MEMORY.md").exists(), "the notes stay in the store")
        self.assertEqual(self.settings(".claude"), {"model": "x"})
        self.assertIsNone(self.settings(".claude-personal"), "a settings file the script created is removed")

    def test_empty_folder_replaced_folder_with_notes_kept(self):
        self.link.mkdir(parents=True)
        run_wsl(*self.args)
        self.assertTrue(self.link.is_symlink())
        self.link.unlink()
        self.link.mkdir()
        (self.link / "note.md").write_text("x", encoding="utf-8")
        out = run_wsl(*self.args)
        self.assertIn("NOT replaced", out)
        self.assertTrue((self.link / "note.md").exists())

    def test_other_value_left_alone(self):
        p = self.home / ".claude-personal"
        p.mkdir()
        (p / "settings.json").write_text('{"autoMemoryDirectory": "/elsewhere"}', encoding="utf-8")
        out = run_wsl(*self.args)
        self.assertIn("left alone", out)
        self.assertEqual(self.settings(".claude-personal"), {"autoMemoryDirectory": "/elsewhere"})

    def test_no_claude_in_wsl_is_skipped(self):
        shutil.rmtree(self.home / ".claude")
        env_path = os.environ.get("PATH", "")
        if shutil.which("claude", path=env_path):
            self.skipTest("a claude command is on PATH here")
        out = run_wsl(*self.args)
        self.assertIn("SKIP no Claude Code", out)
        self.assertFalse((self.home / ".claude").exists())


@unittest.skipUnless(PS, "install.ps1 needs PowerShell")
class InstallSharesStoreWithSecondProfile(unittest.TestCase):
    def run_ps(self, script: Path, *args: str, env=None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
            capture_output=True, text=True, timeout=300, env=env)

    def test_personal_profile_gets_the_main_link_and_uninstall_takes_it_back(self):
        with tempfile.TemporaryDirectory() as home_s, tempfile.TemporaryDirectory() as tmp_s:
            home = Path(home_s)
            (home / ".claude").mkdir()
            (home / "Projects").mkdir()
            env = dict(os.environ, TEMP=tmp_s, TMP=tmp_s, TMPDIR=tmp_s)
            r = self.run_ps(INSTALL, "-UserHome", home_s, "-NoPopup", "-Pieces", "memory", env=env)
            out = r.stdout + r.stderr
            main = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8")).get("autoMemoryDirectory")
            if not main:
                self.skipTest("main profile not linked here (no junctions on this OS): " + out[-400:])
            pers = home / ".claude-personal" / "settings.json"
            self.assertTrue(pers.exists(), out[-1500:])
            self.assertEqual(json.loads(pers.read_text(encoding="utf-8")), {"autoMemoryDirectory": main})
            self.assertIn("test mode (-UserHome): WSL memory link not checked", out)
            r2 = self.run_ps(INSTALL, "-UserHome", home_s, "-NoPopup", "-Pieces", "memory", env=env)
            self.assertIn(".claude-personal uses the shared store", r2.stdout)
            u = self.run_ps(UNINSTALL, "-UserHome", home_s, env=env)
            self.assertFalse(pers.exists(), u.stdout[-1500:])

    def test_personal_profile_with_other_folder_left_alone(self):
        with tempfile.TemporaryDirectory() as home_s, tempfile.TemporaryDirectory() as tmp_s:
            home = Path(home_s)
            (home / ".claude").mkdir()
            (home / "Projects").mkdir()
            (home / ".claude-personal").mkdir()
            pers = home / ".claude-personal" / "settings.json"
            pers.write_text('{"autoMemoryDirectory": "D:/own"}', encoding="utf-8")
            env = dict(os.environ, TEMP=tmp_s, TMP=tmp_s, TMPDIR=tmp_s)
            r = self.run_ps(INSTALL, "-UserHome", home_s, "-NoPopup", "-Pieces", "memory", env=env)
            self.assertEqual(json.loads(pers.read_text(encoding="utf-8")), {"autoMemoryDirectory": "D:/own"})
            main = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8")).get("autoMemoryDirectory")
            if main:
                self.assertIn("left alone", r.stdout)


if __name__ == "__main__":
    unittest.main()
