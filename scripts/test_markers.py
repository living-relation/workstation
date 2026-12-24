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
import auto_update  # noqa: E402
import markers  # noqa: E402

HOOK = ROOT / "hooks" / "markers-check.py"
DOCTOR = ROOT / "scripts" / "doctor.py"


def git_repo(path: Path, profile: dict | None):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if profile is not None:
        (path / "repo-profile.json").write_text(json.dumps(profile), encoding="utf-8")


def hook(cwd: Path, local: Path | None = None, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ("LOCALAPPDATA", "WORKSTATION_MARKERS")}
    if local is not None:
        env["LOCALAPPDATA"] = str(local)
    env.update(extra)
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

    def test_this_repo_is_not_behind_its_own_templates(self):
        """2026-12-23: this repo read "behind" for days, because nothing moved its own stamp with the templates."""
        self.assertEqual(markers.repo_status(ROOT)[0], "SAME", "run python scripts/markers.py write")
        r = subprocess.run([sys.executable, str(ROOT / "skills" / "git-checker" / "template_drift.py"), str(ROOT),
                            "--strict"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "this repo's own copies differ from the templates:\n" + r.stdout)

    def test_setup_history_ends_with_the_current_id(self):
        history = markers.setup_history()
        self.assertEqual(history[-1], markers.setup_id(), "run python scripts/markers.py write")
        self.assertEqual(len(history), len(set(history)), "each id once")
        self.assertEqual(markers.setup_status(history[-1]), "SAME")
        self.assertEqual(markers.setup_status(history[0]), "BEHIND")
        self.assertEqual(markers.setup_status(""), "BEHIND")
        self.assertEqual(markers.setup_status("feedfeedfeed"), "NEWER")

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
            git_repo(repo, {"version": 1, "stores": ["code"], "auto_update": "on"})
            out = hook(repo)
            self.assertIn("not stamped yet", out["systemMessage"])
            self.assertIn("hookSpecificOutput", out)
            markers.stamp_repo(repo)
            self.assertIsNone(hook(repo))
            (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "template_id": "000000000000", "auto_update": "on"}))
            self.assertIn("behind", hook(repo)["systemMessage"])

    def test_behind_with_updates_on_is_refreshed_without_asking_and_a_deferral_is_remembered(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1, "template_id": "000000000000", "auto_update": "on"})
            msg = hook(repo)["systemMessage"]
            self.assertIn("refresh them yourself, without asking", msg)
            self.assertIn("tell the main chat", msg)
            self.assertNotIn("Ask the", msg)
            markers.defer_repo(repo)
            data = json.loads((repo / "repo-profile.json").read_text())
            self.assertEqual(data["template_refresh_deferred"], markers.template_id())
            self.assertIsNone(hook(repo))  # quiet for this TEMPLATE-ID
            data["template_refresh_deferred"] = "111111111111"  # an older version's answer
            (repo / "repo-profile.json").write_text(json.dumps(data))
            self.assertIn("behind", hook(repo)["systemMessage"])
            markers.stamp_repo(repo)
            self.assertNotIn("template_refresh_deferred", json.loads((repo / "repo-profile.json").read_text()))

    def test_a_repo_that_keeps_no_shared_files_is_never_told_or_asked(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t)
            git_repo(repo, {"version": 1, "branch_mode": "short-lived", "shared_files": "off"})
            before = (repo / "repo-profile.json").read_bytes()
            self.assertIsNone(hook(repo))
            self.assertEqual(markers.repo_status(repo)[0], "NONE-KEPT")
            for cmd in ("stamp-repo", "defer-repo"):
                self.assertEqual(markers.main([cmd, "--repo", str(repo)]), 0)
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "auto_update.py"), "on", "--repo", str(repo)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertEqual((repo / "repo-profile.json").read_bytes(), before)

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


def ack_all(folder: Path, ids: dict | None = None, snooze: str | None = None):
    """paste-ack.json as paste-instructions.ps1 writes it: every text confirmed at the given (default: current) id."""
    ids = markers.committed_paste_ids(ROOT) if ids is None else ids
    data = {"texts": {n: {"id": i, "date": "2026-12-18"} for n, i in ids.items()}, "snooze_until": snooze}
    (folder / "paste-ack.json").write_text(json.dumps(data), encoding="utf-8")


def set_up_pc(local: Path) -> Path:
    folder = local / "Workstation"
    folder.mkdir()
    (folder / "workstation.json").write_text(json.dumps({"projectsRoot": "C:\\p"}))
    (folder / "setup-id.json").write_text(json.dumps({"setup_id": markers.committed(ROOT, "SETUP-ID")}))
    return folder


class PasteIds(unittest.TestCase):
    """D-2026-12-17-paste-prompt: one fingerprint per paste text, committed in PASTE-ID.json."""

    def test_committed_file_matches_the_texts(self):
        self.assertEqual(markers.committed_paste_ids(ROOT), markers.paste_ids(),
                         "a paste text changed: run python scripts/markers.py write")

    def test_six_texts_with_their_places(self):
        places = dict(markers.paste_places(ROOT))
        self.assertEqual(len(places), 6)
        self.assertIn("Cursor Settings > Rules > User Rules", places["cursor-user-rules.md"])
        self.assertEqual(set(places), set(markers.committed_paste_ids(ROOT)))

    def test_one_changed_text_changes_only_its_id(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "scripts").mkdir()
            (d / "scripts" / "paste-instructions.ps1").write_text(
                (ROOT / "scripts" / "paste-instructions.ps1").read_text(encoding="utf-8"), encoding="utf-8")
            (d / "instructions").mkdir()
            for name, _ in markers.paste_places(ROOT):
                (d / "instructions" / name).write_bytes(b"text\r\n" + name.encode())
            before = markers.paste_ids(d)
            (d / "instructions" / "cursor-user-rules.md").write_bytes(b"text\ncursor-user-rules.md")
            self.assertEqual(before, markers.paste_ids(d), "line endings are ignored")
            (d / "instructions" / "cursor-user-rules.md").write_text("new rules\n")
            after = markers.paste_ids(d)
            self.assertNotEqual(before["cursor-user-rules.md"], after["cursor-user-rules.md"])
            self.assertEqual({k: v for k, v in before.items() if k != "cursor-user-rules.md"},
                             {k: v for k, v in after.items() if k != "cursor-user-rules.md"})


class PasteCheck(unittest.TestCase):
    """markers-check's paste finding with a fake LOCALAPPDATA: missing, changed, matching, snoozed."""

    def setUp(self):
        self._t, self._r = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        self.local, self.repo = Path(self._t.name), Path(self._r.name)
        git_repo(self.repo, None)

    def tearDown(self):
        self._t.cleanup()
        self._r.cleanup()

    def test_silent_without_workstation_json(self):
        (self.local / "Workstation").mkdir()
        self.assertIsNone(hook(self.repo, self.local))

    def test_missing_texts_are_named_with_their_place_and_choices(self):
        set_up_pc(self.local)
        msg = hook(self.repo, self.local)["systemMessage"]
        self.assertIn("Paste texts need pasting", msg)
        self.assertIn("cursor-user-rules.md (never confirmed; paste into Cursor Settings > Rules > User Rules)", msg)
        self.assertIn("Every Claude Code project and every cloud environment needs the same text", msg)
        self.assertIn(str(ROOT / "scripts" / "paste-instructions.ps1"), msg)
        for bit in ("a) \u2b50 open them now", "-Only", "b) already done on another PC or account", "-Ack",
                    "c) later", "-Snooze", "Do not run any of them without a yes"):
            self.assertIn(bit, msg)
        self.assertNotIn("PC setup is behind", msg)

    def test_changed_text_is_named_and_others_are_quiet(self):
        folder = set_up_pc(self.local)
        ids = dict(markers.committed_paste_ids(ROOT))
        ids["cursor-user-rules.md"] = "000000000000"
        ack_all(folder, ids)
        msg = hook(self.repo, self.local)["systemMessage"]
        self.assertIn("cursor-user-rules.md (changed since you pasted it", msg)
        self.assertIn("-Only','cursor-user-rules.md'", msg)
        self.assertNotIn("instructions-for-claude.md", msg)

    def test_matching_is_silent(self):
        ack_all(set_up_pc(self.local))
        self.assertIsNone(hook(self.repo, self.local))

    def test_active_snooze_is_silent_and_an_old_one_is_not(self):
        folder = set_up_pc(self.local)
        ack_all(folder, {}, snooze="2999-01-01T00:00:00Z")
        self.assertIsNone(hook(self.repo, self.local))
        ack_all(folder, {}, snooze="2000-01-01T00:00:00Z")
        self.assertIn("Paste texts need pasting", hook(self.repo, self.local)["systemMessage"])

    def test_doctor_row(self):
        folder = set_up_pc(self.local)
        env = dict(os.environ, LOCALAPPDATA=str(self.local))
        r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(self.repo)], capture_output=True, text=True,
                           encoding="utf-8", env=env, timeout=120)
        self.assertRegex(r.stdout, r"\[BEHIND\s*\] Paste texts .*cursor-user-rules.md \(missing\)")
        self.assertIn("-Only", r.stdout)
        ack_all(folder)
        r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(self.repo)], capture_output=True, text=True,
                           encoding="utf-8", env=env, timeout=120)
        self.assertRegex(r.stdout, r"\[OK\s*\] Paste texts all 6 confirmed")


class PcCheck(unittest.TestCase):
    def test_pc_stamp(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as r:
            local, repo = Path(t), Path(r)
            git_repo(repo, {"version": 1, "auto_update": "off", "template_id": markers.committed(ROOT, "TEMPLATE-ID")})
            config = local / "claude"
            config.mkdir()
            (config / "settings.json").write_text(json.dumps({"autoMode": {"allow": ["$defaults", auto_update.ALLOW]}}))
            hook = lambda r, l: globals()["hook"](r, l, CLAUDE_CONFIG_DIR=str(config))  # updates on, and allowed on this PC
            folder = local / "Workstation"
            folder.mkdir()
            (folder / "auto-update.json").write_text('{"pc": "on"}')
            self.assertIsNone(hook(repo, local), "no workstation.json: not a set-up PC, silent")
            (folder / "workstation.json").write_text(json.dumps({"projectsRoot": "C:\\p"}))
            out = hook(repo, local)
            self.assertIn("PC setup is behind", out["systemMessage"])
            self.assertIn("workstation-core:pc-setup", out["systemMessage"])
            self.assertIn(str(ROOT / "install.ps1"), out["systemMessage"], "runs from this plugin copy, no clone")
            self.assertNotIn("pull --ff-only", out["systemMessage"])
            self.assertIn("once per PC", out["systemMessage"])
            self.assertIn("without asking", out["systemMessage"])
            self.assertIn("-Unattended", out["systemMessage"])
            self.assertIn("all parts", out["systemMessage"], "no saved parts")
            self.assertNotIn("-WhatIf", out["systemMessage"])
            for words in ("If auto mode, a permission check or the user refuses", "Do not retry it, reword it",
                          "do not change a permission or auto mode setting", "nothing changed"):
                self.assertIn(words, out["systemMessage"], "a refusal is said out loud, never worked around")
            (folder / "setup-id.json").write_text(json.dumps({"setup_id": markers.committed(ROOT, "SETUP-ID"), "clone": "C:\\c"}))
            ack_all(folder)
            self.assertIsNone(hook(repo, local))
            (folder / "setup-id.json").write_text(json.dumps({"setup_id": markers.setup_history()[0],
                                                              "clone": "C:\\c", "pieces": ["memory", "paste"]}))
            self.assertIn("last time (memory, paste)", hook(repo, local)["systemMessage"])
            (folder / "setup-id.json").write_text(json.dumps({"setup_id": "feedfeedfeed", "pieces": ["memory"]}))
            self.assertIsNone(hook(repo, local), "a newer version set this PC up: an older copy never rolls it back")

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
            self.assertIn("[OK    ] Autopilot  trust rung 3", r.stdout)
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

    def test_state_folder_named_only_by_the_environment(self):
        """A repo whose template files live in a sub-folder named by WORKSTATION_STATE_DIR (no git config): the
        Repo files and Autopilot rows, the stamp and the session-start notice all read that folder's profile."""
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t, "r")
            git_repo(repo, None)
            sub = repo / "docs" / "module"
            sub.mkdir(parents=True)
            (sub / "repo-profile.json").write_text(json.dumps({"template_id": "old"}), encoding="utf-8")
            env = dict(os.environ, WORKSTATION_STATE_DIR="docs/module")
            env.pop("LOCALAPPDATA", None)
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo)], capture_output=True, text=True,
                               encoding="utf-8", env=env, timeout=90)
            self.assertRegex(r.stdout, r"\[BEHIND\s*\] Repo files\s+behind \(plugin \w+, repo old\)")
            self.assertRegex(r.stdout, r"\[MISSING\s*\] Autopilot")
            self.assertIn("autopilot --repo docs/module --default", r.stdout)
            self.assertNotIn("no repo-profile.json here", r.stdout)
            h = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(repo)}),
                               capture_output=True, text=True, env=env, timeout=30)
            self.assertIn("Repo files are behind", h.stdout)
            subprocess.run([sys.executable, str(ROOT / "scripts" / "repo_profile.py"), "autopilot", "--repo", str(sub),
                            "--default"], check=True, capture_output=True, timeout=30)
            subprocess.run([sys.executable, str(ROOT / "scripts" / "markers.py"), "stamp-repo", "--repo", str(repo)],
                           check=True, capture_output=True, env=env, timeout=30)
            self.assertFalse((repo / "repo-profile.json").exists(), "the stamp belongs in the state folder")
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo)], capture_output=True, text=True,
                               encoding="utf-8", env=env, timeout=90)
            self.assertRegex(r.stdout, r"\[OK\s*\] Repo files")
            self.assertRegex(r.stdout, r"\[OK\s*\] Autopilot")
            r = subprocess.run([sys.executable, str(DOCTOR), "--repo", str(repo)], capture_output=True, text=True,
                               encoding="utf-8", env={k: v for k, v in env.items() if k != "WORKSTATION_STATE_DIR"},
                               timeout=90)
            self.assertIn("no repo-profile.json here", r.stdout)



if __name__ == "__main__":
    unittest.main()
