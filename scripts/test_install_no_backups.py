#!/usr/bin/env python3
"""install.ps1 and uninstall.ps1 keep no backups (D-2026-11-28-maintenance-auto-prune).

A real install and uninstall in a temp -UserHome (test mode: no scheduled task is registered, no shortcuts are
made) must leave no .bak copy and no <Projects>/_archive backup folder, and the temporary JSON copy in TEMP must
be gone. A dry run reports a remove when a fake Workstation-PruneCaches task is present. Needs PowerShell.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.ps1"
UNINSTALL = ROOT / "uninstall.ps1"
PS = shutil.which("pwsh") or shutil.which("powershell")


def backup_like(home: Path) -> list[str]:
    hits = []
    for p in home.rglob("*"):
        rel = p.relative_to(home).as_posix()
        if "/.cursor/plugins/local/" in "/" + rel:
            continue  # the Cursor plugin copy holds this repo's files (skills/backup-dryrun-apply etc.)
        name = p.name.lower()
        if ".bak" in name or "automation-install-backup" in name or "automation-uninstall-backup" in name:
            hits.append(rel)
    return hits


@unittest.skipUnless(PS, "install.ps1 needs PowerShell")
class InstallKeepsNoBackups(unittest.TestCase):
    def run_ps(self, script: Path, *args: str, env=None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
            capture_output=True, text=True, timeout=300, env=env)

    def test_source_has_no_backup_code(self):
        for script in (INSTALL, UNINSTALL):
            text = script.read_text(encoding="utf-8")
            self.assertNotIn("Backup-File", text, script.name)
            self.assertNotIn(".bak-$Stamp", text, script.name)
            self.assertNotIn("automation-install-backup", text, script.name)
            self.assertNotIn("automation-uninstall-backup-$Stamp", text, script.name)

    def test_real_install_and_uninstall_leave_no_backup(self):
        with tempfile.TemporaryDirectory() as home_s, tempfile.TemporaryDirectory() as tmp_s:
            home = Path(home_s)
            (home / ".claude").mkdir()
            (home / "Projects").mkdir()
            settings = home / ".claude" / "settings.json"
            settings.write_text('{\n  "model": "x"\n}\n', encoding="utf-8")
            (home / "Projects" / "AGENTS.md").write_text("# Projects\n", encoding="utf-8")
            env = dict(os.environ, TEMP=tmp_s, TMP=tmp_s, TMPDIR=tmp_s)

            r = self.run_ps(INSTALL, "-UserHome", home_s, "-NoPopup", env=env)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out)
            self.assertIn("autoMemoryDirectory", settings.read_text(encoding="utf-8"), out)
            self.assertIn("scheduled task Workstation-PruneCaches not checked", out)
            self.assertNotIn("register scheduled task", out)
            self.assertEqual(backup_like(home), [], out)
            self.assertFalse((home / "Projects" / "_archive").exists() and any((home / "Projects" / "_archive").iterdir()), out)
            self.assertEqual([p.name for p in Path(tmp_s).glob("workstation-json-*")], [], out)

            # An older manifest that lists a skill backup must not stop uninstall.
            manifest = home / "Projects" / "_claude" / "automation-installed-files.txt"
            with manifest.open("a", encoding="utf-8") as fh:
                fh.write('json|{"kind":"skill-link","path":"%s","target":"%s","backup":"%s"}\n' % (
                    (home / ".claude" / "skills" / "old").as_posix(), (ROOT / "skills" / "old").as_posix(),
                    (home / "gone-backup").as_posix()))

            r = self.run_ps(UNINSTALL, "-UserHome", home_s, "-ProjectsRoot", str(home / "Projects"), env=env)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out)
            self.assertNotIn("autoMemoryDirectory", settings.read_text(encoding="utf-8"), out)
            self.assertEqual(backup_like(home), [], out)
            archive = home / "Projects" / "_archive"
            self.assertFalse(archive.exists() and any(archive.iterdir()), out)
            self.assertEqual([p.name for p in Path(tmp_s).glob("workstation-json-*")], [], out)

    def test_source_does_not_register_the_prune_task(self):
        helper = ROOT / "workstation" / "maintenance" / "register-prune-task.ps1"
        for script in (INSTALL, helper):
            text = script.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"(?<!Un)Register-ScheduledTask", text), script.name)
            self.assertNotIn("New-ScheduledTaskTrigger", text, script.name)
            self.assertNotIn("DaysOfWeek Sunday", text, script.name)

    def test_dry_run_reports_removing_a_present_prune_task(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ)
            env["WORKSTATION_FAKE_PRUNE_TASK"] = '{"State":"Ready"}'
            r = self.run_ps(INSTALL, "-WhatIf", "-UserHome", home, "-NoPopup", env=env)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out)
            self.assertIn("WOULD] remove scheduled task Workstation-PruneCaches", out)
            self.assertNotIn("register scheduled task", out)


if __name__ == "__main__":
    unittest.main()
