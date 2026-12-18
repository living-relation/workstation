"""plugin-autoupdate (D-2026-12-16-plugin-autoupdate-hook): finds stale plugin copies and updates only those."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "plugin-autoupdate.py"
spec = importlib.util.spec_from_file_location("plugin_autoupdate", HOOK)
pa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pa)

NEW = "a" * 40
OLD = "b" * 40


def write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cat = self.tmp / "catalog"
        write(self.cat / ".claude-plugin" / "marketplace.json",
              {"name": "cat", "plugins": [{"name": "core", "source": "./"},
                                           {"name": "outside", "source": {"source": "github", "repo": "o/x"}}]})
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        # Never look at the real ~/.cursor from these tests.
        self._cursor_root = pa.cursor_root
        pa.cursor_root = lambda home=None: (home or self.tmp) / "no-cursor"

    def tearDown(self):
        pa.cursor_root = self._cursor_root

    def config(self, name: str, rows: dict, auto=True, extra=None) -> Path:
        cfg = self.tmp / name
        write(cfg / "plugins" / "known_marketplaces.json",
              {"cat": {"source": {"source": "github", "repo": "o/cat"}, "installLocation": str(self.cat),
                       "autoUpdate": auto}})
        write(cfg / "settings.json", {"extraKnownMarketplaces": extra or {}})
        write(cfg / "plugins" / "installed_plugins.json", {"version": 2, "plugins": rows})
        return cfg


class StaleRows(Base):
    def test_finds_user_and_project_rows_skips_current_worktree_and_missing(self):
        wt = str(self.tmp / "proj" / ".claude" / "worktrees" / "old")
        cfg = self.config(".claude", {
            "core@cat": [
                {"scope": "user", "gitCommitSha": OLD},
                {"scope": "project", "projectPath": str(self.proj), "gitCommitSha": OLD},
                {"scope": "project", "projectPath": wt, "gitCommitSha": OLD},
                {"scope": "project", "projectPath": str(self.tmp / "gone"), "gitCommitSha": OLD},
                {"scope": "local", "projectPath": str(self.proj), "gitCommitSha": NEW},
            ],
            "outside@cat": [{"scope": "user", "gitCommitSha": OLD}],
        })
        rows, notes = pa.stale_rows([cfg], head_of=lambda url: NEW)
        got = sorted((r["plugin"], r["scope"], r["project"]) for r in rows)
        self.assertEqual(got, [("core@cat", "project", str(self.proj)), ("core@cat", "user", "")])
        self.assertTrue(any("folder not found" in n for n in notes))

    def test_auto_update_off_is_left_alone(self):
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]}, auto=False)
        self.assertEqual(pa.stale_rows([cfg], head_of=lambda url: NEW)[0], [])

    def test_settings_entry_wins_over_known_marketplaces(self):
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]}, auto=False,
                          extra={"cat": {"source": {"source": "github", "repo": "o/cat"}, "autoUpdate": True}})
        self.assertEqual(len(pa.stale_rows([cfg], head_of=lambda url: NEW)[0]), 1)

    def test_offline_updates_nothing(self):
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        rows, notes = pa.stale_rows([cfg], head_of=lambda url: "")
        self.assertEqual(rows, [])
        self.assertTrue(notes)

    def test_remote_read_once_per_catalog(self):
        a = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        b = self.config(".claude-personal", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        calls = []
        rows, _ = pa.stale_rows([a, b], head_of=lambda url: calls.append(url) or NEW)
        self.assertEqual(len(rows), 2)
        self.assertEqual(calls, ["https://github.com/o/cat"])


class Pass(Base):
    def test_updates_each_stale_copy_and_hook_reports_once(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD},
                                                    {"scope": "project", "projectPath": str(self.proj),
                                                     "gitCommitSha": OLD}]})
        seen = []

        def fake_update(row, exe):
            seen.append((row["scope"], row["project"]))
            data = json.loads((cfg / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))
            for e in data["plugins"]["core@cat"]:
                if e["scope"] == row["scope"]:
                    e["gitCommitSha"] = NEW
            write(cfg / "plugins" / "installed_plugins.json", data)
            return True, "ok"

        refreshes = []
        state = pa.background_pass(folder, exe="claude", head_of=lambda url: NEW, configs=[cfg], update=fake_update,
                                   refresh=lambda c, cat, exe: refreshes.append((c, cat)) or (True, ""))
        self.assertEqual(len(seen), 2)
        self.assertEqual(refreshes, [(str(cfg), "cat")], "catalog refreshed once per config, before updating")
        self.assertTrue(all(x["ok"] for x in state["updated"]))
        note = pa.pending_note(folder)
        self.assertIn("updated core@cat", note)
        self.assertIn("/reload-plugins", note)
        self.assertEqual(pa.pending_note(folder), "", "the note is shown once")
        self.assertIn("OK", (folder / "plugin-autoupdate.log").read_text(encoding="utf-8"))

    def test_failed_update_is_reported(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        pa.background_pass(folder, exe="claude", head_of=lambda url: NEW, configs=[cfg],
                           update=lambda row, exe: (False, "boom"), refresh=lambda c, cat, exe: (True, ""))
        note = pa.pending_note(folder)
        self.assertIn("FAILED core@cat", note)
        self.assertIn("boom", note)

    def test_dry_run_changes_nothing(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        pa.background_pass(folder, dry_run=True, exe="claude", head_of=lambda url: NEW, configs=[cfg],
                           update=lambda row, exe: self.fail("dry run must not update"))
        self.assertFalse((folder / "plugin-autoupdate.json").exists())

    def test_due_respects_interval_and_lock(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        self.assertTrue(pa.due(folder))
        (folder / "plugin-autoupdate.json").write_text("{}", encoding="utf-8")
        self.assertFalse(pa.due(folder))
        old = time.time() - 2 * 3600
        os.utime(folder / "plugin-autoupdate.json", (old, old))
        self.assertTrue(pa.due(folder))
        (folder / "plugin-autoupdate.lock").write_text("1", encoding="utf-8")
        self.assertFalse(pa.due(folder))


def plugin_tree(root: Path, name: str, files: dict) -> Path:
    write(root / ".claude-plugin" / "plugin.json", {"name": name})
    for rel, text in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return root


class Cursor(Base):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        pa.cursor_root = lambda home=None: (home or self.home) / ".cursor" / "plugins" / "local"
        self.cfg = self.home / ".claude"
        acc = self.cfg / "plugins" / "synced" / "acct"
        write(acc / "manifest.json", {"plugins": [
            {"name": "core", "updatedAt": "2026-12-18T00:00:00Z"},
            {"name": "cad", "updatedAt": "2026-12-18T00:00:00Z", "generation": 2}]})
        plugin_tree(acc / "core", "core", {"README.md": "new", "skills/a/SKILL.md": "A2", "hooks/h.py": "h"})
        plugin_tree(acc / "cad~g2", "cad", {"README.md": "cad", "skills/s/SKILL.md": "S2", "tools/big.py": "x"})
        # An older catalog copy of core: the synced copy must win.
        old = plugin_tree(self.tmp / "cache" / "core", "core", {"README.md": "old"})
        write(self.cfg / "plugins" / "installed_plugins.json", {"plugins": {"core@cat": [
            {"scope": "user", "installPath": str(old), "lastUpdated": "2026-12-01"}]}})
        self.local = self.home / ".cursor" / "plugins" / "local"

    def test_synced_copy_wins_and_generation_folder_found(self):
        self.assertEqual(pa.plugin_source("core", [self.cfg]).name, "core")
        self.assertTrue(str(pa.plugin_source("core", [self.cfg])).endswith("acct/core") or
                        str(pa.plugin_source("core", [self.cfg])).endswith("acct\\core"))
        self.assertEqual(pa.plugin_source("cad", [self.cfg]).name, "cad~g2")
        self.assertIsNone(pa.plugin_source("other", [self.cfg]))

    def test_whole_copy_is_mirrored(self):
        dest = plugin_tree(self.local / "core", "core", {"README.md": "old", "skills/a/SKILL.md": "A1",
                                                          "skills/gone/SKILL.md": "x", "stray.txt": "x"})
        rows = pa.stale_cursor_copies(self.home, [self.cfg])
        self.assertEqual([r["name"] for r in rows], ["core"])
        ok, out = pa.refresh_cursor_copy(rows[0])
        self.assertTrue(ok, out)
        self.assertEqual((dest / "skills" / "a" / "SKILL.md").read_text(encoding="utf-8"), "A2")
        self.assertTrue((dest / "hooks" / "h.py").is_file(), "new top-level folders arrive in a whole copy")
        self.assertFalse((dest / "skills" / "gone").exists())
        self.assertFalse((dest / "stray.txt").exists())
        self.assertEqual(json.loads((dest / ".plugin-copy.json").read_text(encoding="utf-8"))["entries"], "all")
        self.assertEqual(pa.stale_cursor_copies(self.home, [self.cfg]), [], "current after one refresh")
        self.assertEqual(sorted(p.name for p in self.local.iterdir()), ["core"], "no temp folders left")

    def test_partial_copy_keeps_its_shape(self):
        dest = plugin_tree(self.local / "cad", "cad", {"skills/s/SKILL.md": "S1"})
        (dest / ".claude-plugin" / "plugin.json").unlink()
        (dest / ".claude-plugin").rmdir()
        (dest / ".cursor-plugin").mkdir()
        rows = pa.stale_cursor_copies(self.home, [self.cfg])
        self.assertEqual(rows[0]["entries"], ["skills"])
        self.assertTrue(pa.refresh_cursor_copy(rows[0])[0])
        self.assertEqual((dest / "skills" / "s" / "SKILL.md").read_text(encoding="utf-8"), "S2")
        self.assertFalse((dest / "tools").exists(), "a partial copy never grows the whole plugin")
        self.assertEqual(json.loads((dest / ".plugin-copy.json").read_text(encoding="utf-8"))["entries"], ["skills"])

    def test_unknown_and_missing_copies_left_alone(self):
        plugin_tree(self.local / "someone-else", "someone-else", {"README.md": "x"})
        self.assertEqual(pa.stale_cursor_copies(self.home, [self.cfg]), [])
        self.assertFalse((self.local / "cad").exists(), "never adds a copy the user did not make")

    def test_pass_refreshes_and_notes_without_claude(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        plugin_tree(self.local / "core", "core", {"README.md": "old"})
        pa.claude_exe_saved = pa.claude_exe
        try:
            pa.claude_exe = lambda: None
            state = pa.background_pass(folder, head_of=lambda url: self.fail("no claude: no catalog reads"),
                                       configs=[self.cfg], home=self.home)
        finally:
            pa.claude_exe = pa.claude_exe_saved
        self.assertTrue(state["cursor"][0]["ok"])
        note = pa.pending_note(folder)
        self.assertIn("Cursor copy of core", note)
        self.assertIn("reopen Cursor", note)

    def test_dry_run_lists_cursor_copy(self):
        folder = self.tmp / "Workstation"
        folder.mkdir()
        plugin_tree(self.local / "core", "core", {"README.md": "old"})
        state = pa.background_pass(folder, dry_run=True, exe="claude", head_of=lambda url: NEW,
                                   configs=[self.cfg], home=self.home)
        self.assertEqual([c["name"] for c in state["cursor"]], ["core"])
        self.assertEqual((self.local / "core" / "README.md").read_text(encoding="utf-8"), "old")


class Hook(unittest.TestCase):
    def run_hook(self, env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "WORKSTATION_PLUGIN_AUTOUPDATE")}
        env.update(env_extra)
        r = subprocess.run([sys.executable, str(HOOK)], input="{}", capture_output=True, text=True, env=env,
                           timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_silent_without_workstation_folder(self):
        self.assertEqual(self.run_hook({}), "")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_hook({"LOCALAPPDATA": d}), "")

    def test_off_switch(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Workstation").mkdir()
            self.assertEqual(self.run_hook({"LOCALAPPDATA": d, "WORKSTATION_PLUGIN_AUTOUPDATE": "off"}), "")
            self.assertFalse((Path(d) / "Workstation" / "plugin-autoupdate.json").exists())

    def test_wired_in_session_start(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        cmds = [h["command"] for g in hooks["SessionStart"] for h in g["hooks"] if "plugin-autoupdate.py" in h["command"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn("run-py.sh", cmds[0])
        self.assertNotIn("plugin-autoupdate", (ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
