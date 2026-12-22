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


class HookOrder(Base):
    def test_note_and_background_pass_in_the_same_start(self):
        import io
        folder = self.tmp / "Workstation"
        folder.mkdir()
        cfg = self.config(".claude", {"core@cat": [{"scope": "user", "gitCommitSha": OLD}]})
        pa.background_pass(folder, exe="claude", head_of=lambda url: NEW, configs=[cfg],
                           update=lambda row, exe: (False, "boom"), refresh=lambda c, cat, exe: (True, ""))
        old = time.time() - 7200
        os.utime(folder / pa.STATE_NAME, (old, old))
        spawned = []
        saved = (pa.ws_folder, pa.claude_exe, pa.spawn_background)
        pa.ws_folder, pa.claude_exe, pa.spawn_background = (lambda: folder), (lambda: "claude"), (lambda: spawned.append(1))
        out = io.StringIO()
        old_out, old_in = sys.stdout, sys.stdin
        sys.stdout, sys.stdin = out, io.StringIO("{}")
        try:
            pa.hook()
        finally:
            sys.stdout, sys.stdin = old_out, old_in
            pa.ws_folder, pa.claude_exe, pa.spawn_background = saved
        self.assertIn("FAILED", out.getvalue())
        self.assertEqual(spawned, [1], "showing the note must not reset the 30-minute timer")


class Hook(unittest.TestCase):
    def run_hook(self, env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "WORKSTATION_PLUGIN_AUTOUPDATE", "WSL_DISTRO_NAME")}
        env.update(env_extra)
        r = subprocess.run([sys.executable, str(HOOK)], input="{}", capture_output=True, text=True, env=env,
                           timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_silent_without_workstation_folder(self):
        self.assertEqual(self.run_hook({}), "")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_hook({"LOCALAPPDATA": d}), "")

    def test_wsl_uses_its_own_state_folder(self):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "XDG_STATE_HOME", "WSL_DISTRO_NAME")}
            saved = dict(os.environ)
            try:
                os.environ.clear(); os.environ.update(env)
                self.assertIsNone(pa.ws_folder(), "no LOCALAPPDATA and not WSL (cloud): silent")
                os.environ["WSL_DISTRO_NAME"] = "Ubuntu"
                os.environ["XDG_STATE_HOME"] = d
                self.assertEqual(pa.ws_folder(), Path(d) / "workstation")
                self.assertTrue((Path(d) / "workstation").is_dir())
            finally:
                os.environ.clear(); os.environ.update(saved)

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
