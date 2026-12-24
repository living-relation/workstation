"""plugin-update-announce (D-2026-12-19-announce-plugin-updates): one chat line per plugin change in a session."""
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
HOOK = ROOT / "hooks" / "plugin-update-announce.py"
spec = importlib.util.spec_from_file_location("plugin_update_announce", HOOK)
pa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pa)


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = self.tmp / "config"
        self.synced = self.tmp / "synced"
        self.root = self.synced / "workstation-core"
        self.make_copy(self.root, "0105", ["D-2026-12-18-a: first thing"])
        self.env = {k: v for k, v in os.environ.items() if k not in ("CURSOR_VERSION",)}
        self.env.update({"CLAUDE_CONFIG_DIR": str(self.cfg), "HOME": str(self.tmp / "home"),
                         "USERPROFILE": str(self.tmp / "home")})
        self._old = dict(os.environ)
        os.environ.clear()
        os.environ.update(self.env)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old)

    def make_copy(self, root: Path, version: str, decisions: list[str], template_id: str = "aaa111") -> None:
        write(root / ".claude-plugin" / "plugin.json", json.dumps({"name": "workstation-core"}))
        write(root / "TEMPLATE-ID", template_id + "\n")
        write(root / "DECISIONS.md", "# Decisions\n\n" + "".join(f"## {d}\n- **Why:** x\n\n" for d in decisions))
        write(root.parent / "manifest.json", json.dumps({"plugins": [{"name": "workstation-core", "version": version}]}))

    def run_hook(self, payload: dict, root: Path | None = None) -> str:
        env = dict(self.env, PLUGIN_UPDATE_ROOT=str(root or self.root))
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True,
                           text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()


class Announce(Base):
    def test_first_run_records_only(self):
        self.assertEqual(self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup"}), "")
        files = list((self.cfg / "plugin-update-seen").glob("*.json"))
        self.assertEqual([f.name for f in files], ["s1.workstation-core.json"])

    def test_unchanged_is_silent(self):
        self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart"})
        self.assertEqual(self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}), "")

    def test_change_announced_once_with_summary(self):
        self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart"})
        self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"})
        # claude.ai sync swaps the folder for a ~g2 copy with a new counter and a new decision
        new_root = self.synced / "workstation-core~g2"
        self.make_copy(new_root, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: new repos start complete"])
        out = self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}, new_root)
        data = json.loads(out)
        ctx = data["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("\nWS updated: new repos start complete", ctx)
        self.assertNotIn("first thing", ctx)
        self.assertEqual(self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}, new_root), "")

    def test_sessions_are_separate(self):
        self.run_hook({"session_id": "s1"})
        self.make_copy(self.root, "0106", ["D-2026-12-18-a: first thing"])
        self.assertEqual(self.run_hook({"session_id": "s2"}), "")  # new session: records only
        self.assertIn("WS updated: small fixes", self.run_hook({"session_id": "s1"}))

    def test_resume_announces_change_while_away(self):
        self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup"})
        self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"})
        self.make_copy(self.root, "0107", ["D-2026-12-18-a: first thing"], template_id="bbb222")
        out = json.loads(self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart", "source": "resume"}))
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("WS updated: small fixes", out["hookSpecificOutput"]["additionalContext"])

    def test_line_never_shows_an_id(self):
        """The Claude desktop app keeps its copy in a folder named by the plugin's id, so no counter is found and the
        label falls back to the TEMPLATE-ID (the owner's screenshot, 2026-12-23)."""
        root = self.tmp / "rpm" / "plugin_01ABC"
        self.make_copy(root, "0105", ["D-2026-12-18-a: first thing"])
        self.assertEqual(pa.version_label(root), "TEMPLATE-ID aaa111")
        self.run_hook({"session_id": "s1"}, root)
        write(root / "DECISIONS.md", "## D-2026-12-20-c: something new\n")
        ctx = json.loads(self.run_hook({"session_id": "s1"}, root))["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(ctx.splitlines()[-1], "WS updated: something new")
        self.assertNotIn("aaa111", ctx)

    def test_new_session_says_nothing_when_the_copy_changes_before_its_first_prompt(self):
        self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup"})
        self.make_copy(self.root, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second"])
        self.assertEqual(self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}), "")
        # in use from here on: the next change is told, and only that one
        self.make_copy(self.root, "0107", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second",
                                           "D-2026-12-20-c: third"])
        ctx = json.loads(self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}))[
            "hookSpecificOutput"]["additionalContext"]
        self.assertEqual(ctx.splitlines()[-1], "WS updated: third")

    def test_record_from_before_the_short_line_still_announces(self):
        self.run_hook({"session_id": "s1", "hook_event_name": "SessionStart"})
        path = self.cfg / "plugin-update-seen" / f"s1.{pa.NAME}.json"
        old = json.loads(path.read_text(encoding="utf-8"))
        del old["prompted"]
        path.write_text(json.dumps(old), encoding="utf-8")
        self.make_copy(self.root, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second"])
        self.assertIn("WS updated: second", self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit"}))

    def test_long_title_is_cut_short(self):
        cut = pa.summary([], [("a", "a copy of the board's link lives in each repo, so a session on a PC finds the board"),
                              ("b", "B")])
        self.assertEqual(cut, "a copy of the board's link lives in each repo (+1 more)")
        cut = pa.summary([], [("a", "sessions in this repo start from a short decision list and open the full entry")])
        self.assertEqual(cut, "sessions in this repo start from a short decision list and open the...")
        self.assertLessEqual(len(cut), pa.MAX_TITLE)

    def test_updates_in_a_project_thread_make_one_line(self):
        """No transcript on disk: updates pile up while the thread works, then a message shows the line."""
        prompt = {"session_id": "s1", "hook_event_name": "UserPromptSubmit", "transcript_path": str(self.tmp / "none.jsonl")}
        kept = ["D-2026-12-18-a: first thing"]
        self.run_hook(prompt)
        for number, title in ((1, "second"), (2, "third"), (3, "fourth")):
            kept.append(f"D-2026-12-19-{number}: {title}")
            self.make_copy(self.root, f"01{number}0", kept)
            ctx = json.loads(self.run_hook(prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("\nWS updated: fourth (+2 more)\n", ctx)
        self.assertIn("replaces every earlier WS updated line", ctx)
        sent = {"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "mcp__hearthbot__post_message"}
        # a message without the line leaves it pending; one that carries it clears it
        self.assertEqual(self.run_hook(dict(sent, tool_input={"text": "Working on it."})), "")
        kept.append("D-2026-12-20-e: fifth")
        self.make_copy(self.root, "0140", kept)
        self.assertIn("WS updated: fifth (+3 more)", self.run_hook(prompt))
        self.assertEqual(self.run_hook(dict(sent, tool_input={"text": "Done.\n\nWS updated: fifth (+3 more)"})), "")
        kept.append("D-2026-12-20-f: sixth")
        self.make_copy(self.root, "0150", kept)
        ctx = json.loads(self.run_hook(prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(ctx.splitlines()[-1], "WS updated: sixth")

    def test_cursor_chats_never_inherit_an_unseen_line(self):
        start = {"conversation_id": "c1", "hook_event_name": "sessionStart"}
        self.run_hook(start)
        self.make_copy(self.root, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second"])
        self.run_hook(start)
        self.make_copy(self.root, "0107", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second",
                                           "D-2026-12-20-c: third"])
        self.assertEqual(json.loads(self.run_hook(start))["additional_context"].splitlines()[-1], "WS updated: third")

    def test_cursor_uses_additional_context(self):
        p = {"conversation_id": "c1", "hook_event_name": "sessionStart"}
        self.assertEqual(self.run_hook(p), "")
        self.make_copy(self.root, "0106", ["D-2026-12-18-a: first thing"])
        out = json.loads(self.run_hook({"conversation_id": "c2", "hook_event_name": "sessionStart"}))
        self.assertIn("WS updated: small fixes", out["additional_context"])

    def test_no_session_id_or_bad_input_is_silent(self):
        self.assertEqual(self.run_hook({}), "")
        env = dict(self.env, PLUGIN_UPDATE_ROOT=str(self.root))
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertFalse((self.cfg / "plugin-update-seen").exists())

    def test_old_files_pruned(self):
        old = self.cfg / "plugin-update-seen" / "gone.workstation-core.json"
        write(old, "{}")
        past = time.time() - 30 * 86400
        os.utime(old, (past, past))
        other = self.cfg / "plugin-update-seen" / "keep.other-plugin.json"
        write(other, "{}")
        os.utime(other, (past, past))
        self.run_hook({"session_id": "s1"})
        self.assertFalse(old.exists())
        self.assertTrue(other.exists())


class Labels(Base):
    def test_cursor_source_commit(self):
        (self.synced / "manifest.json").unlink()
        write(self.root / ".source-commit", "abcdef1234567890\n")
        self.assertEqual(pa.version_label(self.root), "abcdef1")

    def test_installed_commit(self):
        (self.synced / "manifest.json").unlink()
        write(self.cfg / "plugins" / "installed_plugins.json", json.dumps({"plugins": {"workstation-core@x": [
            {"scope": "user", "installPath": str(self.root), "gitCommitSha": "1234567abcdef"}]}}))
        self.assertEqual(pa.version_label(self.root), "1234567")

    def test_git_head(self):
        (self.synced / "manifest.json").unlink()
        write(self.root / ".git" / "HEAD", "ref: refs/heads/main\n")
        write(self.root / ".git" / "refs" / "heads" / "main", "fedcba9876543210\n")
        self.assertEqual(pa.version_label(self.root), "fedcba9")

    def test_changelog_and_dated_entries(self):
        write(self.root / "CHANGELOG.md", "# Changelog\n\n## 2026-12-20: Shiny new thing\n\n- x\n")
        write(self.root / "DECISIONS.md", "- 2026-12-19: Plain dated decision (the user said so). More.\n")
        titles = [t for _, t in pa.entries(self.root)]
        self.assertEqual(titles, ["Shiny new thing", "Plain dated decision"])

    def test_summary_shows_one_item(self):
        now = [("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")]
        self.assertEqual(pa.summary(["d"], now), "A (+2 more)")
        self.assertEqual(pa.summary(["b", "c", "d"], now), "A")

    def test_summary_prefers_changelog_and_drops_repeats(self):
        now = [("log:2026-12-21:One tolerance block per part type, in one table",
                "One tolerance block per part type, in one table"),
               ("D-2026-12-21-tol", "One tolerance block per part type")]
        self.assertEqual(pa.summary([], now), "One tolerance block per part type, in one table")
        decisions = [("D-2", "One tolerance block per part type"),
                     ("D-1", "One tolerance block per part type, in one table"), ("D-0", "Other thing")]
        self.assertEqual(pa.summary([], decisions), "One tolerance block per part type (+1 more)")

    def _transcript(self, texts):
        path = self.tmp / "t.jsonl"
        rows = [{"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": x}]}}
                for x in texts]
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        return str(path)

    def test_unsent_updates_merge_into_one_line(self):
        tpath = self._transcript(["working on it"])
        self.run_hook({"session_id": "s9", "hook_event_name": "SessionStart", "transcript_path": tpath})
        self.run_hook({"session_id": "s9", "hook_event_name": "UserPromptSubmit", "transcript_path": tpath})
        r2 = self.synced / "workstation-core~g2"
        self.make_copy(r2, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second thing"])
        out = json.loads(self.run_hook({"session_id": "s9", "transcript_path": tpath}, r2))
        self.assertIn("WS updated: second thing", out["hookSpecificOutput"]["additionalContext"])
        r3 = self.synced / "workstation-core~g3"
        self.make_copy(r3, "0107", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second thing",
                                    "D-2026-12-20-c: third thing"])
        ctx = json.loads(self.run_hook({"session_id": "s9", "transcript_path": tpath}, r3))[
            "hookSpecificOutput"]["additionalContext"]
        self.assertIn("WS updated: third thing (+1 more)", ctx)
        self.assertIn("replaces every earlier WS updated line", ctx)

    def test_sent_update_starts_a_new_line(self):
        tpath = self._transcript(["working"])
        self.run_hook({"session_id": "s8", "hook_event_name": "SessionStart", "transcript_path": tpath})
        self.run_hook({"session_id": "s8", "hook_event_name": "UserPromptSubmit", "transcript_path": tpath})
        r2 = self.synced / "workstation-core~g2"
        self.make_copy(r2, "0106", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second thing"])
        self.run_hook({"session_id": "s8", "transcript_path": tpath}, r2)
        tpath = self._transcript(["done\nWS updated: second thing"])
        r3 = self.synced / "workstation-core~g3"
        self.make_copy(r3, "0107", ["D-2026-12-18-a: first thing", "D-2026-12-19-b: second thing",
                                    "D-2026-12-20-c: third thing"])
        ctx = json.loads(self.run_hook({"session_id": "s8", "transcript_path": tpath}, r3))[
            "hookSpecificOutput"]["additionalContext"]
        self.assertIn("WS updated: third thing", ctx)
        self.assertNotIn("more)", ctx)
        self.assertNotIn("replaces every earlier", ctx)


class Wiring(unittest.TestCase):
    def test_hooks_json(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        for event, matcher in (("SessionStart", "startup|resume"), ("UserPromptSubmit", None)):
            groups = [g for g in hooks[event] if any("plugin-update-announce.py" in h["command"] for h in g["hooks"])]
            self.assertEqual(len(groups), 1, event)
            self.assertEqual(groups[0].get("matcher"), matcher)
            self.assertIn("run-py.sh", groups[0]["hooks"][0]["command"])

    def test_a_message_to_the_owner_clears_the_line(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        groups = [g for g in hooks["PostToolUse"] if any("plugin-update-announce.py" in h["command"] for h in g["hooks"])]
        self.assertEqual([g["matcher"] for g in groups], ["^mcp__hearthbot__(post_message|reply)$"])

    def test_cursor_hooks_json(self):
        hooks = json.loads((ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertTrue(any("plugin-update-announce.py" in h["command"] for h in hooks["sessionStart"]))

    def test_rules_inject_text_has_line_format(self):
        text = (ROOT / "skills" / "concise" / "references" / "plain-reporting.md").read_text(encoding="utf-8")
        self.assertIn("WS updated: <what changed>", text)
        page = (ROOT / "memory" / "templates" / "rules-page.md").read_text(encoding="utf-8")
        self.assertIn("WS updated: <what changed>", page)


if __name__ == "__main__":
    unittest.main()
