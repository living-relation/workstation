"""cursor-copy-refresh (D-2026-12-18-cursor-copy-refresh): the Cursor copy refreshes itself from main."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "cursor-copy-refresh.py"
spec = importlib.util.spec_from_file_location("cursor_copy_refresh", HOOK)
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

NEW = "a" * 40
OLD = "b" * 40


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.folder = self.tmp / "Workstation"
        self.folder.mkdir()
        self.dest = self.tmp / "home" / ".cursor" / "plugins" / "local" / "workstation-core"
        write(self.dest / ".claude-plugin" / "plugin.json", json.dumps({"repository": "https://example.invalid/ws"}))
        write(self.dest / "skills" / "gone" / "SKILL.md", "old skill")
        write(self.dest / "old-file.txt", "old")
        write(self.dest / "local.toml", "mine")
        write(self.dest / ".source-commit", OLD + "\n")

    def fake_clone(self, url, into):
        write(into / ".claude-plugin" / "plugin.json", json.dumps({"repository": url}))
        write(into / "skills" / "new" / "SKILL.md", "new skill")
        write(into / ".git" / "HEAD", "ref")
        write(into / ".tools" / "x", "tool")
        return NEW


class Pass(Base):
    def test_is_cursor_copy(self):
        self.assertTrue(cr.is_cursor_copy(self.dest))
        self.assertFalse(cr.is_cursor_copy(self.tmp / "workstation"))
        self.assertFalse(cr.is_cursor_copy(ROOT))

    def test_refresh_replaces_top_level_keeps_local_and_stamps(self):
        state = cr.background_pass(self.folder, self.dest, head_of=lambda u: NEW, clone_to=self.fake_clone)
        self.assertEqual(state["status"], "refreshed")
        self.assertTrue((self.dest / "skills" / "new" / "SKILL.md").is_file())
        self.assertFalse((self.dest / "skills" / "gone").exists(), "leftover skills are dropped")
        self.assertFalse((self.dest / "old-file.txt").exists())
        self.assertEqual((self.dest / "local.toml").read_text(encoding="utf-8"), "mine")
        self.assertFalse((self.dest / ".git").exists())
        self.assertFalse((self.dest / ".tools").exists())
        self.assertEqual(cr.copy_commit(self.dest), NEW)
        self.assertFalse((self.folder / cr.TMP_NAME).exists(), "temp clone deleted")
        note = cr.pending_note(self.folder)
        self.assertIn("Reload Window", note)
        self.assertEqual(cr.pending_note(self.folder), "", "note passed on once")

    def test_current_copy_is_left_alone(self):
        write(self.dest / ".source-commit", NEW + "\n")
        state = cr.background_pass(self.folder, self.dest, head_of=lambda u: NEW,
                                   clone_to=lambda u, i: self.fail("must not clone"))
        self.assertEqual(state["status"], "current")
        self.assertTrue((self.dest / "old-file.txt").exists())
        self.assertEqual(cr.pending_note(self.folder), "")

    def test_offline_changes_nothing(self):
        state = cr.background_pass(self.folder, self.dest, head_of=lambda u: "",
                                   clone_to=lambda u, i: self.fail("must not clone"))
        self.assertEqual(state["status"], "skipped")
        self.assertTrue((self.dest / "old-file.txt").exists())

    def test_failed_clone_keeps_copy_and_reports(self):
        def boom(url, into):
            raise RuntimeError("git clone failed: nope")
        state = cr.background_pass(self.folder, self.dest, head_of=lambda u: NEW, clone_to=boom)
        self.assertEqual(state["status"], "failed")
        self.assertTrue((self.dest / "old-file.txt").exists(), "a failed clone never touches the copy")
        self.assertIn("failed", cr.pending_note(self.folder))

    def test_dry_run_changes_nothing(self):
        cr.background_pass(self.folder, self.dest, dry_run=True, head_of=lambda u: NEW,
                           clone_to=lambda u, i: self.fail("must not clone"))
        self.assertTrue((self.dest / "old-file.txt").exists())
        self.assertFalse((self.folder / cr.STATE_NAME).exists())


class HookOrder(Base):
    def test_note_and_background_pass_in_the_same_start(self):
        cr.background_pass(self.folder, self.dest, head_of=lambda u: NEW, clone_to=self.fake_clone)
        old = __import__("time").time() - 7200
        os.utime(self.folder / cr.STATE_NAME, (old, old))
        spawned = []
        saved = (cr.ws_folder, cr.is_cursor_copy, cr.spawn_background)
        cr.ws_folder, cr.is_cursor_copy = (lambda: self.folder), (lambda root: True)
        cr.spawn_background = lambda folder, dest: spawned.append(dest)
        try:
            import io
            out, stdin = io.StringIO(), io.StringIO("{}")
            old_out, old_in = sys.stdout, sys.stdin
            sys.stdout, sys.stdin = out, stdin
            try:
                cr.hook()
            finally:
                sys.stdout, sys.stdin = old_out, old_in
        finally:
            cr.ws_folder, cr.is_cursor_copy, cr.spawn_background = saved
        self.assertIn("Reload Window", out.getvalue())
        self.assertEqual(len(spawned), 1, "showing the note must not reset the 30-minute timer")


class FromClaudeCode(Base):
    """D-2026-12-23: outside Cursor the hook refreshes this PC's Cursor copy, silently, and never makes one."""

    def run_it(self, age_s=7200):
        spawned = []
        home = self.tmp / "home"
        folder_fn = "ws_folder"
        (self.folder / cr.STATE_NAME).write_text("{}", encoding="utf-8")
        then = time.time() - age_s
        os.utime(self.folder / cr.STATE_NAME, (then, then))
        out = io.StringIO()
        with mock.patch.object(cr, folder_fn, lambda: self.folder), \
                mock.patch.object(cr.Path, "home", classmethod(lambda cls: home)), \
                mock.patch.object(cr, "spawn_background", lambda folder, dest: spawned.append(dest)), \
                mock.patch.object(cr.shutil, "which", lambda name: name), \
                mock.patch.object(sys, "stdin", io.StringIO("{}")), mock.patch.object(sys, "stdout", out):
            cr.hook()
        self.assertEqual(out.getvalue(), "")
        return spawned

    def test_refreshes_the_copy_when_due(self):
        write(self.dest / ".cursor-plugin" / "plugin.json", "{}")
        self.assertEqual(self.run_it(), [self.dest])
        self.assertEqual(self.run_it(age_s=60), [], "at most every 30 minutes")

    def test_no_copy_on_this_pc_means_nothing_is_made(self):
        self.assertEqual(self.run_it(), [])


class Hook(unittest.TestCase):
    def run_hook(self, env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "WORKSTATION_CURSOR_REFRESH")}
        env.update(env_extra)
        r = subprocess.run([sys.executable, str(HOOK)], input="{}", capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_silent_from_a_git_clone(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Workstation").mkdir()
            self.assertEqual(self.run_hook({"LOCALAPPDATA": d, "HOME": d, "USERPROFILE": d}), "")
            self.assertFalse((Path(d) / "Workstation" / cr.STATE_NAME).exists())

    def test_wired_in_cursor_and_claude_session_start(self):
        cursor = json.loads((ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))["hooks"]
        cmds = [h["command"] for h in cursor["sessionStart"] if "cursor-copy-refresh.py" in h["command"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn("${CURSOR_PLUGIN_ROOT}", cmds[0])
        # Claude Code runs it too: a chat on a Cursor worker loads the copy but runs no plugin hooks.
        claude = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        cmds = [h["command"] for g in claude["SessionStart"] for h in g["hooks"] if "cursor-copy-refresh.py" in h["command"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn("run-py.sh", cmds[0])

    def test_skip_list_matches_copier(self):
        lib = (ROOT / "workstation" / "cursor-copy-lib.ps1").read_text(encoding="utf-8-sig")
        for name in cr.SKIP:
            self.assertIn("'%s'" % name, lib)


if __name__ == "__main__":
    unittest.main()
