#!/usr/bin/env python3
"""install.ps1 adds no command-line plugin copy (claude.ai sync only), removes the old one where safe, and can paste
instructions.
The paste helper is sealed in tests: it must not open an editor or write the clipboard.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RETIRE = ROOT / "scripts" / "retire-cli-copy.ps1"
PASTE = ROOT / "scripts" / "paste-instructions.ps1"
INSTALL = ROOT / "install.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")

ADD = "claude plugin marketplace add living-relation/workstation"
INSTALL_CMD = "claude plugin install workstation-core@workstation-plugins"

INSTRUCTIONS_CLAUDE = ROOT / "instructions" / "instructions-for-claude.md"
INSTRUCTIONS_PROJECT = ROOT / "instructions" / "claude-project-instructions.md"
INSTRUCTIONS_MEMORY = ROOT / "instructions" / "claude-project-memory.md"
INSTRUCTIONS_CODE = ROOT / "instructions" / "claude-code-user-claude-md.md"
INSTRUCTIONS_ENV = ROOT / "instructions" / "claude-cloud-environment-setup-script.sh"
INSTRUCTIONS_CURSOR = ROOT / "instructions" / "cursor-user-rules.md"


def run_ps(script, args, env=None, stdin=None):
    return subprocess.run(
        [PWSH, "-NoProfile", "-File", str(script), *args],
        capture_output=True,
        text=True,
        timeout=30,
        input=stdin,
        env=env,
        cwd=ROOT,
    )


def write_claude_shim(folder: Path) -> Path:
    """A PATH shim that logs arguments and never talks to a real claude CLI."""
    if os.name == "nt":
        shim = folder / "claude.cmd"
        shim.write_text(
            "@echo off\r\n>>\"%CLAUDE_LOG%\" echo %*\r\nexit /b 0\r\n",
            encoding="utf-8",
        )
    else:
        shim = folder / "claude"
        shim.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$CLAUDE_LOG\"\nexit 0\n",
            encoding="utf-8",
        )
        shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    return shim


def fake_config(home: Path, name: str, rows: dict, synced: bool) -> Path:
    cfg = home / name
    (cfg / "plugins").mkdir(parents=True)
    (cfg / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": rows}), encoding="utf-8")
    if synced:
        acc = cfg / "plugins" / "synced" / "acct"
        acc.mkdir(parents=True)
        (acc / "manifest.json").write_text(json.dumps({"plugins": [{"name": "workstation-core"}]}), encoding="utf-8")
    return cfg


@unittest.skipUnless(PWSH, "needs PowerShell")
class RetireCliCopy(unittest.TestCase):
    """A1 a (D-2026-12-18-one-plugin-channel): claude.ai sync is the only plugin channel."""

    def test_install_adds_no_command_line_copy(self):
        install = INSTALL.read_text(encoding="utf-8")
        self.assertNotIn(INSTALL_CMD, install.replace("claude plugin install workstation-core@workstation-plugins`", ""))
        self.assertNotIn("install-catalog-plugin.ps1", install)
        self.assertIn("retire-cli-copy.ps1", install)
        self.assertIn("paste-instructions.ps1", install)
        self.assertFalse((ROOT / "scripts" / "install-catalog-plugin.ps1").exists())
        retire = RETIRE.read_text(encoding="utf-8")
        self.assertNotIn("'plugin', 'install'", retire)
        self.assertNotIn("'marketplace', 'add'", retire)
        self.assertIn("install.ps1", (ROOT / "install.cmd").read_text(encoding="utf-8"))

    def run_retire(self, home: Path, args=()):
        log = home / "claude.log"
        env = os.environ.copy()
        env.pop("CLAUDE_CONFIG_DIR", None)
        env["PATH"] = str(home / "bin") + os.pathsep + env.get("PATH", "")
        env["CLAUDE_LOG"] = str(log)
        (home / "bin").mkdir(exist_ok=True)
        write_claude_shim(home / "bin")
        proc = run_ps(RETIRE, ["-UserHome", str(home), *args], env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc.stdout, (log.read_text(encoding="utf-8").splitlines() if log.exists() else [])

    def test_removes_user_copy_only_where_synced_copy_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            user_row = {"workstation-core@workstation-plugins": [
                {"scope": "user", "installPath": "x"},
                {"scope": "project", "projectPath": "C:/p/repo", "installPath": "y"}]}
            fake_config(home, ".claude", user_row, synced=True)
            fake_config(home, ".claude-personal", {"workstation-core@workstation-plugins": [{"scope": "user"}]},
                        synced=False)
            out, calls = self.run_retire(home)
            self.assertIn("plugin uninstall workstation-core@workstation-plugins --scope user", calls)
            self.assertEqual(len([c for c in calls if "uninstall" in c]), 1, "only the config with a synced copy")
            self.assertNotIn("--scope project", "\n".join(calls), "project copies are only reported")
            self.assertIn("SKIP .claude keeps the project-scope copy", out)
            self.assertIn("WARN .claude-personal kept its command-line copy", out)
            self.assertNotIn("install workstation", "\n".join(c for c in calls if "uninstall" not in c))

    def test_whatif_calls_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fake_config(home, ".claude", {"workstation-core@workstation-plugins": [{"scope": "user"}]}, synced=True)
            out, calls = self.run_retire(home, ["-WhatIf"])
            self.assertEqual(calls, [])
            self.assertIn("WOULD .claude: claude plugin uninstall", out)

    def test_nothing_installed_is_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fake_config(home, ".claude", {"other@cat": [{"scope": "user"}]}, synced=True)
            out, calls = self.run_retire(home)
            self.assertEqual(calls, [])
            self.assertIn("OK .claude has no command-line copy", out)


@unittest.skipUnless(PWSH, "needs PowerShell")
class PasteHelper(unittest.TestCase):
    def test_quiet_skips(self):
        proc = run_ps(PASTE, ["-Quiet"])
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("Paste helper skipped (-Quiet).", out)
        self.assertNotIn("Press Enter", out)

    def test_whatif_names_each_place_and_does_not_wait(self):
        proc = run_ps(PASTE, ["-WhatIf", "-PackageRoot", str(ROOT)])
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("Settings > Your Claude > Instructions", out)
        self.assertIn("Project > Settings > General > Project instructions", out)
        self.assertIn("Settings > Memory > Initial goal", out)
        self.assertIn("Settings > Code > Personal instructions", out)
        self.assertIn("cloud environment > Setup script", out)
        self.assertIn("Cursor Settings > Rules > User Rules", out)
        self.assertNotIn("Cowork", out)
        self.assertNotIn("Press Enter", out)
        self.assertNotIn("Copied to the clipboard.", out)
        self.assertNotIn("Opened in", out)

    def test_sealed_run_records_copy_and_open_for_each_place(self):
        # One Enter per paste. Hook dir seals clipboard and editor.
        with tempfile.TemporaryDirectory() as tmp:
            hook = Path(tmp) / "hook"
            hook.mkdir()
            side = Path(tmp) / "side-effects.log"
            env = os.environ.copy()
            env["WORKSTATION_PASTE_HOOK_DIR"] = str(hook)
            env["WORKSTATION_PASTE_SIDE_EFFECT_LOG"] = str(side)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT)], env=env, stdin="\n" * 6)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out)
            self.assertIn("Settings > Your Claude > Instructions", out)
            self.assertIn("Cursor Settings > Rules > User Rules", out)
            self.assertIn("Copied to the clipboard.", out)
            self.assertIn("Clipboard write was sealed (no real clipboard).", out)
            self.assertIn("Opened in sealed editor:", out)
            self.assertNotIn("Opened in Sublime Text", out)
            self.assertNotIn("Opened in notepad", out)
            self.assertNotIn("Sublime Text and notepad were not found", out)
            self.assertNotIn("Cowork", out)
            self.assertFalse(side.exists(), side.read_text(encoding="utf-8") if side.exists() else "")

            editor = (hook / "editor.log").read_text(encoding="utf-8")
            self.assertEqual(len([line for line in editor.splitlines() if line.strip()]), 6)

            copied = [(hook / ("clipboard-%d.txt" % n)).read_text(encoding="utf-8") for n in range(1, 7)]
            for path in (INSTRUCTIONS_CLAUDE, INSTRUCTIONS_PROJECT, INSTRUCTIONS_MEMORY, INSTRUCTIONS_CODE, INSTRUCTIONS_ENV, INSTRUCTIONS_CURSOR):
                self.assertIn(path.read_text(encoding="utf-8"), copied)
            self.assertFalse((hook / "clipboard-7.txt").exists())

    def _sealed_env(self, tmp):
        hook = Path(tmp) / "hook"
        hook.mkdir()
        env = os.environ.copy()
        env["WORKSTATION_PASTE_HOOK_DIR"] = str(hook)
        env["WORKSTATION_PASTE_SIDE_EFFECT_LOG"] = str(Path(tmp) / "side-effects.log")
        env["LOCALAPPDATA"] = str(Path(tmp) / "real-localappdata")
        return hook, env

    def test_each_yes_records_the_text_id_and_skip_does_not(self):
        # D-2026-12-17-paste-prompt: "Pasted? Enter = yes, s = skip"; the record goes to the hook dir when sealed.
        ids = json.loads((ROOT / "PASTE-ID.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            hook, env = self._sealed_env(tmp)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT)], env=env, stdin="\ns\n\n\n\n\n")
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out)
            # Windows PowerShell does not echo a Read-Host prompt when stdin is redirected: check the script text.
            self.assertIn("Pasted? Enter = yes, s = skip", PASTE.read_text(encoding="utf-8"))
            self.assertIn("Skipped: not recorded as pasted.", out)
            ack = json.loads((hook / "paste-ack.json").read_text(encoding="utf-8"))["texts"]
            self.assertEqual(ack["instructions-for-claude.md"]["id"], ids["instructions-for-claude.md"])
            self.assertNotIn("claude-project-instructions.md", ack)
            self.assertEqual(len(ack), 5)
            self.assertFalse((Path(tmp) / "real-localappdata").exists(), "never the real LOCALAPPDATA when sealed")

    def test_no_answer_records_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            hook, env = self._sealed_env(tmp)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT), "-Only", "cursor-user-rules.md"], env=env, stdin="")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("No answer: not recorded as pasted.", proc.stdout)
            self.assertFalse((hook / "paste-ack.json").exists())

    def test_only_opens_just_the_named_texts(self):
        with tempfile.TemporaryDirectory() as tmp:
            hook, env = self._sealed_env(tmp)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT), "-Only", "cursor-user-rules.md,claude-project-memory.md"],
                          env=env, stdin="\n\n")
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out)
            editor = [line for line in (hook / "editor.log").read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(editor), 2)
            self.assertTrue(any(line.endswith("cursor-user-rules.md") for line in editor))
            self.assertTrue(any(line.endswith("claude-project-memory.md") for line in editor))
            self.assertNotIn("Paste into: Claude (claude.ai or desktop)", out)
            ack = json.loads((hook / "paste-ack.json").read_text(encoding="utf-8"))["texts"]
            self.assertEqual(sorted(ack), ["claude-project-memory.md", "cursor-user-rules.md"])

    def test_ack_records_without_opening_and_snooze_sets_24_hours(self):
        ids = json.loads((ROOT / "PASTE-ID.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            hook, env = self._sealed_env(tmp)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT), "-Ack", "cursor-user-rules.md,not-a-text.md"], env=env)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out)
            self.assertIn("WARN not a paste text: not-a-text.md", out)
            self.assertFalse((hook / "editor.log").exists())
            self.assertFalse(list(hook.glob("clipboard-*.txt")))
            ack = json.loads((hook / "paste-ack.json").read_text(encoding="utf-8"))
            self.assertEqual(ack["texts"], {"cursor-user-rules.md": {"id": ids["cursor-user-rules.md"],
                                                                     "date": ack["texts"]["cursor-user-rules.md"]["date"]}})
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT), "-Snooze"], env=env)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT), "-Ack", "claude-project-memory.md"], env=env)
            ack = json.loads((hook / "paste-ack.json").read_text(encoding="utf-8"))
            self.assertRegex(ack["snooze_until"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", "kept in ISO form")
            self.assertEqual(sorted(ack["texts"]), ["claude-project-memory.md", "cursor-user-rules.md"])
            import sys as _sys
            _sys.path.insert(0, str(ROOT / "scripts"))
            import markers
            st = markers.paste_status(hook)
            self.assertTrue(st["snoozed_until"], "markers.py reads the snooze paste-instructions.ps1 wrote")

    def test_paste_texts_are_plain_and_free_of_cowork(self):
        for path in (INSTRUCTIONS_CLAUDE, INSTRUCTIONS_PROJECT, INSTRUCTIONS_MEMORY, INSTRUCTIONS_CODE, INSTRUCTIONS_ENV, INSTRUCTIONS_CURSOR):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("```", text, path.name)
            self.assertNotIn("Cowork", text, path.name)
        self.assertFalse((ROOT / "instructions" / "cowork-global-instructions.md").exists())

    def test_whatif_prints_the_setup_checklist(self):
        proc = run_ps(PASTE, ["-WhatIf", "-PackageRoot", str(ROOT)])
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("Setup checklist (each place, once):", out)
        self.assertIn("Sync automatically for the workstation-plugins marketplace", out)
        self.assertIn("30-second test", out)
        self.assertNotIn("setup-checklist -->", out)

    def test_ci_without_hook_dir_refuses_side_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            side = Path(tmp) / "side-effects.log"
            env = os.environ.copy()
            env["CI"] = "true"
            env["WORKSTATION_PASTE_SIDE_EFFECT_LOG"] = str(side)
            env.pop("WORKSTATION_PASTE_HOOK_DIR", None)
            proc = run_ps(PASTE, ["-PackageRoot", str(ROOT)], env=env, stdin="\nn\n\n")
            out = proc.stdout + proc.stderr
            self.assertNotEqual(proc.returncode, 0, out)
            self.assertIn("Refusing to write the clipboard or open an editor", out)
            self.assertNotIn("Opened in Sublime Text", out)
            self.assertNotIn("Opened in notepad", out)
            self.assertFalse(side.exists(), side.read_text(encoding="utf-8") if side.exists() else "")

    def test_helper_source_checks_hook_dir_before_real_tools(self):
        text = PASTE.read_text(encoding="utf-8")
        hook_at = text.find("WORKSTATION_PASTE_HOOK_DIR")
        set_clip = text.find("Set-Clipboard")
        start_proc = text.find("Start-Process")
        self.assertGreater(hook_at, 0)
        self.assertGreater(set_clip, hook_at)
        self.assertGreater(start_proc, hook_at)
        self.assertIn("Write-SideEffectLog", text)
        self.assertIn("PYTEST_CURRENT_TEST", text)



class PasteTextsNamePlugin(unittest.TestCase):
    """D-2026-12-17-paste-texts-name-the-plugin: every handed-out text tells Claude to use workstation-core."""

    def test_each_text_names_the_plugin_and_session_start(self):
        for path in (INSTRUCTIONS_CLAUDE, INSTRUCTIONS_PROJECT, INSTRUCTIONS_CODE, INSTRUCTIONS_ENV, INSTRUCTIONS_CURSOR):
            text = path.read_text(encoding="utf-8")
            self.assertIn("workstation-core", text, path.name)
            self.assertIn("session-start", text, path.name)

    def test_cursor_text_says_how_to_load_a_missing_plugin(self):
        """D-2026-12-23-cursor-cloud-loads-from-github: every file and address the text names is real."""
        text = INSTRUCTIONS_CURSOR.read_text(encoding="utf-8")
        repo = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["repository"]
        repo = (repo if isinstance(repo, str) else repo["url"]).removesuffix(".git")
        self.assertIn("git clone --depth 1 %s`" % repo, text)
        self.assertIn(repo.replace("github.com", "raw.githubusercontent.com") + "/main/", text)
        self.assertIn("~/.cursor/plugins/local/workstation-core", text)
        for named in ("memory/templates/rules-page.md", "skills/concise/SKILL.md"):
            self.assertIn("`%s`" % named, text)
            self.assertTrue((ROOT / named).is_file(), named)

    def test_hookless_surfaces_carry_the_pr_watch_rule(self):
        for path in (INSTRUCTIONS_PROJECT, INSTRUCTIONS_ENV, INSTRUCTIONS_CURSOR):
            text = path.read_text(encoding="utf-8")
            self.assertTrue("set_monitor" in text or "subscribe_pr_activity" in text, path.name)

    def test_project_and_cloud_texts_carry_reporting_and_plugin_problem_rules(self):
        for path in (INSTRUCTIONS_PROJECT, INSTRUCTIONS_ENV):
            text = path.read_text(encoding="utf-8")
            self.assertIn("Plugin problem: workstation-core", text, path.name)
            self.assertIn("No function names, file names or commit hashes", text, path.name)

    def test_project_text_fits_its_box(self):
        self.assertLess(len(INSTRUCTIONS_PROJECT.read_text(encoding="utf-8")), 16000)

    def test_cloud_setup_script_fits_its_box(self):
        """The cloud Setup script box takes at most 100 lines of 200 bytes, plain text, no hidden characters."""
        lines = INSTRUCTIONS_ENV.read_text(encoding="utf-8").split("\n")
        self.assertLessEqual(len(lines), 100)
        hidden = "\ufe0f\ufe0e\u200b\u200c\u200d\u2060\ufeff"
        for n, line in enumerate(lines, 1):
            self.assertLessEqual(len(line.encode("utf-8")), 200, "line %d is too long" % n)
            for ch in line:
                self.assertFalse(ord(ch) < 32 and ch != "\t", "line %d has a control character" % n)
                self.assertNotIn(ch, hidden, "line %d has a hidden character" % n)

    def test_readme_holds_one_setup_checklist(self):
        text = (ROOT / "instructions" / "README.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("<!-- setup-checklist -->"), 1)
        self.assertEqual(text.count("<!-- /setup-checklist -->"), 1)


class PackageCopy(unittest.TestCase):
    """install.ps1 runs from a plugin copy or the package home, which are no git checkout (PC check 2026-12-18)."""

    def test_ownership_notes_call_git_only_in_a_checkout(self):
        text = (ROOT / "ownership-notes.ps1").read_text(encoding="utf-8")
        guard = text.index("Test-Path -LiteralPath (Join-Path $Repo '.git')")
        self.assertLess(guard, text.index("& git -C $Repo"))
        self.assertIn("'.in_use'", INSTALL.read_text(encoding="utf-8"), "the plugin's lease folder is not copied")

    @unittest.skipUnless(PWSH, "needs PowerShell")
    def test_clone_pc_is_not_given_a_second_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            shutil.copytree(ROOT, pkg, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
            home = Path(tmp) / "home"
            state = home / "AppData" / "Local" / "Workstation"
            state.mkdir(parents=True)
            (state / "setup-id.json").write_text(json.dumps({"setup_id": "x", "clone": str(ROOT)}), encoding="utf-8")
            proc = run_ps(pkg / "install.ps1", ["-WhatIf", "-UserHome", str(home)])
            self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)
            self.assertIn("runs the toolkit from the clone", proc.stdout)
            self.assertFalse((state / "package").exists())


class RetireCliCopyLinux(unittest.TestCase):
    """retire-cli-copy.py: the same cleanup on Linux and inside WSL (the Windows script runs it there)."""

    def run_py(self, home: Path, args=()):
        log = home / "claude.log"
        (home / "bin").mkdir(exist_ok=True)
        write_claude_shim(home / "bin")
        env = os.environ.copy()
        env.pop("CLAUDE_CONFIG_DIR", None)
        env["PATH"] = str(home / "bin") + os.pathsep + env.get("PATH", "")
        env["CLAUDE_LOG"] = str(log)
        proc = subprocess.run(["python3" if os.name != "nt" else "python", str(ROOT / "scripts" / "retire-cli-copy.py"),
                               "--home", str(home), *args], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc.stdout, (log.read_text(encoding="utf-8").splitlines() if log.exists() else [])

    @unittest.skipIf(os.name == "nt", "the shim is a POSIX script")
    def test_same_rules_as_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fake_config(home, ".claude", {"workstation-core@workstation-plugins": [
                {"scope": "user"}, {"scope": "project", "projectPath": "/p/repo"}]}, synced=True)
            fake_config(home, ".claude-personal", {"workstation-core@workstation-plugins": [{"scope": "user"}]},
                        synced=False)
            out, calls = self.run_py(home, ["--dry-run"])
            self.assertEqual(calls, [])
            self.assertIn("WOULD .claude: claude plugin uninstall", out)
            out, calls = self.run_py(home)
            self.assertIn("plugin uninstall workstation-core@workstation-plugins --scope user", calls)
            self.assertEqual(len([c for c in calls if "uninstall" in c]), 1)
            self.assertNotIn("--scope project", "\n".join(calls))
            self.assertIn("SKIP .claude keeps the project-scope copy", out)
            self.assertIn("WARN .claude-personal kept its command-line copy", out)

    def test_windows_script_runs_it_in_wsl(self):
        text = RETIRE.read_text(encoding="utf-8")
        self.assertIn("retire-cli-copy.py", text)
        self.assertIn("[switch]$NoWsl", text)
        self.assertIn("if ($NoWsl -or $TestHome) { return }", text, "tests with -UserHome never reach the real WSL")


if __name__ == "__main__":
    unittest.main()
