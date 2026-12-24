"""scripts/auto_update.py (D-2026-12-24-pc-update-switch): a repo's files and the PC's Workstation setup have a switch each, both
off by default and asked once; only the PC's own switch touches the user's Claude settings."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import auto_update  # noqa: E402
import markers  # noqa: E402

SWITCH, HOOK = ROOT / "scripts" / "auto_update.py", ROOT / "hooks" / "markers-check.py"
MINE = {"model": "opus", "autoMode": {"environment": ["$defaults", "Mine: \u00e9"]}, "permissions": {"allow": ["Bash(ls)"]}}
PROFILE = {"version": 1, "stores": ["code"], "branch_mode": "short-lived", "template_id": "000000000000"}


class Pc:
    """A throwaway PC: its own home, two Claude profiles, and a Workstation setup that is behind."""

    def __init__(self, tmp: Path):
        self.tmp, self.home, self.local = tmp, tmp / "home", tmp / "local"
        for d in (".claude", ".claude-personal/plugins"):
            (self.home / d).mkdir(parents=True)
        self.settings_file = self.home / ".claude" / "settings.json"
        self.settings_file.write_text(json.dumps(MINE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        ws = self.local / "Workstation"
        ws.mkdir(parents=True)
        (ws / "workstation.json").write_text("{}")
        (ws / "setup-id.json").write_text(json.dumps({"setup_id": markers.setup_history()[0], "pieces": ["memory"]}))
        (ws / "paste-ack.json").write_text(json.dumps({"snooze_until": "2999-01-01T00:00:00Z"}))
        drop = ("CLAUDE_CONFIG_DIR", "WORKSTATION_MARKERS", "WORKSTATION_STATE_DIR")
        self.env = {k: v for k, v in os.environ.items() if k not in drop}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), LOCALAPPDATA=str(self.local))

    def repo(self, name="work", profile=PROFILE):
        r = self.tmp / name
        r.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
        subprocess.run(["git", "-C", str(r), "remote", "add", "origin", "https://user:tok@github.com/Me/%s.git" % name], check=True)
        if profile:
            (r / "repo-profile.json").write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        return r

    def switch(self, cmd, repo="."):
        """repo: a folder, or "--pc" for the PC's own switch."""
        where = [repo] if repo == "--pc" else ["--repo", str(repo)]
        return subprocess.run([sys.executable, str(SWITCH), cmd, *where], capture_output=True, text=True,
                              encoding="utf-8", env=self.env, timeout=60)

    def start(self, cwd, session="s1"):
        """(the user's screen, what the agent reads) at session start."""
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(cwd), "session_id": session}), capture_output=True, text=True,
                           encoding="utf-8", env=self.env, timeout=60)
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        return out.get("systemMessage", ""), out.get("hookSpecificOutput", {}).get("additionalContext", "")

    def allow(self, profile=".claude"):
        p = self.home / profile / "settings.json"
        d = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        return (d.get("autoMode") or {}).get("allow")


@pytest.fixture
def pc(tmp_path):
    return Pc(tmp_path)


def saved(repo):
    return json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))


ASK_PC, ASK_REPO = "QUESTION FOR THIS PC", "QUESTION FOR THIS REPO"


def test_pc_on_off_on_again(pc):
    r, before = pc.repo(), pc.settings_file.read_bytes()
    for _ in range(2):
        p = pc.switch("on", "--pc")
        assert p.returncode == 0, p.stderr
        assert pc.allow() == pc.allow(".claude-personal") == ["$defaults", auto_update.ALLOW], "every profile, once"
        assert "update it now, without asking" in pc.start(r)[1]
        p = pc.switch("off", "--pc")
        assert p.returncode == 0, p.stderr
        assert pc.settings_file.read_bytes() == before, "the user's own settings are as they were"
        shown, text = pc.start(r)
        assert "update it now" not in text and "do NOT do it by yourself" in text and ASK_PC not in text
        assert "update the Workstation setup" in shown and "turn automatic workstation updates on for this PC" in shown
    assert pc.switch("on", "--pc").returncode == pc.switch("on", "--pc").returncode == 0
    assert pc.allow().count(auto_update.ALLOW) == 1, "on twice adds it once"
    assert saved(r) == PROFILE, "the PC switch writes nothing in a repo"


def test_a_repo_switch_covers_its_files_and_never_touches_the_pc(pc):
    a, b = pc.repo("a"), pc.repo("b")
    p = pc.switch("on", a)
    assert p.returncode == 0 and "ON" in p.stdout and "tok" not in p.stdout, p.stderr
    assert saved(a) == {**PROFILE, "auto_update": "on"} and pc.allow() is None
    text = pc.start(a)[1]
    assert "refresh them yourself, without asking" in text and "update it now" not in text and ASK_REPO not in text
    assert pc.switch("off", a).returncode == 0
    assert saved(a) == {**PROFILE, "auto_update": "off"}
    shown, text = pc.start(a)
    assert "refresh them yourself" not in text and "refresh the workstation files" in shown and "TEMPLATE-ID" not in shown
    assert "turn automatic workstation updates on for this repo" in shown
    pc.switch("on", "--pc")
    pc.switch("off", b)
    for r in (a, b, pc.repo("c")):
        assert "update it now, without asking" in pc.start(r)[1], "every repo sees the same PC"
    assert auto_update.ALLOW in pc.allow()


def test_the_pc_question_is_asked_by_one_session_only(pc):
    a, b = pc.repo("a"), pc.repo("b")
    text = pc.start(a, "s1")[1]
    for words in ("ask them once", "not per project", "a) \u2b50 Off (the default)", "b) On", "one sentence to Claude's settings",
                  "'turn automatic workstation updates on for this PC' or 'off'", "on --pc", "If Claude is not allowed", "yourself, once",
                  "try nothing else"):
        assert words in text, words
    assert '"%s" "%s" on --pc' % (sys.executable, SWITCH) in text, "the fallback line has real paths"
    assert ASK_PC not in pc.start(b, "s2")[1], "another repo does not ask it too"
    assert ASK_PC in pc.start(a, "s1")[1], "the same session after a resume"
    asked = pc.local / "Workstation" / "auto-update-asked.txt"
    os.utime(asked, (1, 1))
    assert ASK_PC in pc.start(b, "s3")[1] and ASK_PC not in pc.start(a, "s1")[1], "nobody answered for a week: once more"
    os.utime(asked, (1, 1))
    assert pc.switch("off", "--pc").returncode == 0
    assert ASK_PC not in pc.start(a, "s4")[1], "answered"


def test_the_repo_question_does_not_mention_the_pc_and_needs_nothing_behind(pc):
    r = pc.repo(profile={**PROFILE, "template_id": markers.template_id()})
    (pc.local / "Workstation" / "setup-id.json").write_text(json.dumps({"setup_id": markers.setup_id()}))
    pc.switch("off", "--pc")
    text = pc.start(r)[1]
    question = text[text.index('"Should the'):text.index("Then run")]
    for words in ("a) \u2b50 Off (the default)", "b) On", "'turn automatic workstation updates on for this repo' or 'off'"):
        assert words in question, words
    assert "PC" not in question and "setup" not in question and "settings" not in question
    assert "tell the main chat" in text and ASK_PC not in text
    assert pc.switch("off", r).returncode == 0 and pc.start(r) == ("", "")


def test_not_asked_where_the_plugin_is_not_set_up_or_in_its_own_repo(pc):
    bare = pc.repo("bare", profile=None)
    for where in (bare, ROOT, pc.tmp):
        shown, text = pc.start(where)
        assert "QUESTION FOR" not in text and "out of date" in shown
    p = pc.switch("on", bare)
    assert p.returncode == 2 and not (bare / "repo-profile.json").exists() and pc.allow() is None


def test_a_computer_without_the_setup_is_not_asked_and_gets_no_permission(pc):
    r = pc.repo()
    (pc.local / "Workstation" / "workstation.json").unlink()
    text = pc.start(r)[1]
    assert ASK_PC not in text and ASK_REPO in text, "a cloud session asks about the repo only"
    p = pc.switch("on", "--pc")
    assert p.returncode == 2 and "no Workstation setup" in p.stderr and pc.allow() is None


@pytest.mark.parametrize("old, want", [
    ({"repos": {"x": "on", "y": "off"}, "settings": {"p": "autoMode"}}, "on"),
    ({"repos": {"x": "off"}, "settings": {}}, "off"),
    ({"repos": {"x": "on"}, "settings": {}}, ""),
    ({}, "")])
def test_an_answer_from_before_the_pc_had_its_own_switch_is_kept(pc, old, want):
    record = pc.local / "Workstation" / "auto-update.json"
    record.write_text(json.dumps(old))
    r = pc.repo()
    assert (ASK_PC in pc.start(r)[1]) == (want == "")
    pc.switch("on", r)  # writes the record in its new shape: a repo's answer no longer counts for the PC
    assert json.loads(record.read_text())["pc"] == want


def test_on_but_not_allowed_in_this_profile(pc):
    r = pc.repo()
    pc.switch("on", "--pc")
    pc.settings_file.write_text("{}")
    shown, text = pc.start(r)
    assert "update it now" not in text and "not allowed in this Claude profile yet" in shown and ASK_PC not in text
    assert "not allowed in this Claude profile yet" in pc.switch("status").stdout


def test_choice_is_found_on_the_trunk_and_from_another_branch(pc):
    r = pc.repo()
    git = ["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "start"], check=True)
    pc.switch("off", r)
    subprocess.run(git + ["checkout", "-q", "--", "."], check=True)
    assert ASK_REPO not in pc.start(r)[1], "answered on this PC, pull request not merged yet"
    (pc.local / "Workstation" / "auto-update.json").unlink()
    assert ASK_REPO in pc.start(r)[1]
    (r / "repo-profile.json").write_text(json.dumps({**PROFILE, "auto_update": "off"}))
    subprocess.run(git + ["commit", "-q", "-am", "choice"], check=True)
    subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    subprocess.run(git + ["reset", "-q", "--hard", "HEAD~1"], check=True)
    assert ASK_REPO not in pc.start(r)[1], "an older branch reads the trunk"


def test_the_users_own_allow_list_stays_as_written(pc):
    pc.settings_file.write_text(json.dumps({"autoMode": {"allow": ["Deploys are fine"]}}))
    pc.switch("on", "--pc")
    assert pc.allow() == ["Deploys are fine", auto_update.ALLOW]
    pc.switch("off", "--pc")
    assert pc.allow() == ["Deploys are fine"]


def test_broken_files_are_left_alone_and_said(pc):
    r = pc.repo()
    pc.settings_file.write_text('{"model": ')
    p = pc.switch("on", "--pc")
    assert p.returncode == 3 and "PROBLEM" in p.stderr and pc.settings_file.read_text() == '{"model": '
    (r / "repo-profile.json").write_text('{"x"')
    assert pc.switch("off", r).returncode == 1 and (r / "repo-profile.json").read_text() == '{"x"'


def test_remove_and_status(pc):
    r = pc.repo()
    pc.start(r)
    pc.switch("on", r), pc.switch("on", "--pc")
    out = pc.switch("status", r).stdout
    assert "This repo: automatic workstation updates are ON" in out and "Workstation setup are ON." in out
    assert pc.switch("remove").returncode == 0
    assert pc.allow() is None and not list((pc.local / "Workstation").glob("auto-update*"))


@pytest.mark.skipif(os.name == "nt", reason="links need rights on Windows")
def test_a_linked_settings_file_stays_a_link(pc):
    real = pc.tmp / "dotfiles.json"
    pc.settings_file.replace(real)
    pc.settings_file.symlink_to(real)
    pc.switch("on", "--pc")
    assert pc.settings_file.is_symlink() and auto_update.TAG in real.read_text(encoding="utf-8")


def test_the_fallback_line_works_as_pasted_and_goes_away_once_on(pc):
    out = pc.switch("status").stdout
    line = out.strip().splitlines()[-1]
    assert line.endswith("on --pc") and "refused" in out
    assert line.startswith('& "') == (os.name == "nt"), "PowerShell needs & before a quoted program"
    shell = ["powershell", "-NoProfile", "-Command", line] if os.name == "nt" else ["bash", "-c", line]
    p = subprocess.run(shell, capture_output=True, text=True, env=pc.env, timeout=60)
    assert p.returncode == 0, p.stderr
    assert auto_update.ALLOW in pc.allow()
    assert "refused" not in pc.switch("status").stdout
