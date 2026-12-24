"""scripts/auto_update.py (D-2026-12-24-auto-update-switch): off by default, asked once per repo, on adds one sentence to
the user's Claude settings on a PC with the Workstation setup, off takes exactly that away again."""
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
        return subprocess.run([sys.executable, str(SWITCH), cmd, "--repo", str(repo)], capture_output=True, text=True,
                              encoding="utf-8", env=self.env, timeout=60)

    def start(self, cwd):
        """(the user's screen, what the agent reads) at session start."""
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": str(cwd)}), capture_output=True, text=True,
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


def test_on_off_on_again(pc):
    r, before = pc.repo(), pc.settings_file.read_bytes()
    for _ in range(2):
        p = pc.switch("on", r)
        assert p.returncode == 0, p.stderr
        assert saved(r) == {**PROFILE, "auto_update": "on"}
        assert pc.allow() == pc.allow(".claude-personal") == ["$defaults", auto_update.ALLOW], "every profile, once"
        text = pc.start(r)[1]
        assert "refresh them yourself, without asking" in text and "update it now, without asking" in text
        assert "do NOT" not in text and "AUTOMATIC UPDATES" not in text
        p = pc.switch("off", r)
        assert p.returncode == 0, p.stderr
        assert saved(r) == {**PROFILE, "auto_update": "off"}
        assert pc.settings_file.read_bytes() == before, "the user's own settings are as they were"
        shown, text = pc.start(r)
        assert text.count("do NOT do it by yourself") == 2 and "without asking" not in text
        assert "refresh the workstation files" in shown and "update the Workstation setup" in shown
        assert "turn automatic workstation updates on" in shown and "TEMPLATE-ID" not in shown, "one plain line each"
    assert pc.switch("on", r).returncode == pc.switch("on", r).returncode == 0
    assert pc.allow().count(auto_update.ALLOW) == 1, "on twice adds it once"


def test_never_chosen_counts_as_off_and_is_asked_even_when_nothing_is_behind(pc):
    r = pc.repo(profile={**PROFILE, "template_id": markers.template_id()})
    (pc.local / "Workstation" / "setup-id.json").write_text(json.dumps({"setup_id": markers.setup_id()}))
    text = pc.start(r)[1]
    for words in ("ask them once", "tell the main chat", "a) \u2b50 Off (the default)", "b) On",
                  "'turn automatic workstation updates on' or 'off'", "adds one sentence to Claude's settings"):
        assert words in text, words
    assert pc.allow() is None
    assert pc.switch("off", r).returncode == 0 and pc.start(r) == ("", "")


def test_not_asked_where_the_plugin_is_not_set_up_or_in_its_own_repo(pc):
    bare = pc.repo("bare", profile=None)
    for where in (bare, ROOT, pc.tmp):
        shown, text = pc.start(where)
        assert "AUTOMATIC UPDATES" not in text and "out of date" in shown
    p = pc.switch("on", bare)
    assert p.returncode == 2 and not (bare / "repo-profile.json").exists() and pc.allow() is None


def test_one_repo_on_is_enough_and_the_last_off_takes_the_permission_away(pc):
    a, b, c = pc.repo("a"), pc.repo("b"), pc.repo("c")
    pc.switch("on", a), pc.switch("on", b), pc.switch("off", c)
    assert "update it now" not in pc.start(c)[1], "a repo that is off never starts it"
    p = pc.switch("off", a)
    assert "github.com/me/b" in p.stdout and "tok" not in p.stdout and auto_update.ALLOW in pc.allow()
    pc.switch("off", b)
    assert pc.allow() is None


def test_a_choice_that_came_with_a_pull_allows_nothing_on_this_pc(pc):
    r = pc.repo(profile={**PROFILE, "auto_update": "on"})
    shown, text = pc.start(r)
    assert "refresh them yourself, without asking" in text, "repo files need nothing from the PC"
    assert "update it now" not in text and "not allowed on this PC yet" in shown and "ask them once" not in text
    assert pc.allow() is None


def test_a_computer_without_the_setup_gets_no_permission(pc):
    r = pc.repo()
    (pc.local / "Workstation" / "workstation.json").unlink()
    p = pc.switch("on", r)
    assert p.returncode == 0 and "no Workstation setup" in p.stdout and pc.allow() is None


def test_choice_is_found_on_the_trunk_and_from_another_branch(pc):
    r = pc.repo()
    git = ["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "start"], check=True)
    pc.switch("off", r)
    subprocess.run(git + ["checkout", "-q", "--", "."], check=True)
    assert "AUTOMATIC UPDATES" not in pc.start(r)[1], "answered on this PC, pull request not merged yet"
    (pc.local / "Workstation" / "auto-update.json").unlink()
    assert "AUTOMATIC UPDATES" in pc.start(r)[1]
    (r / "repo-profile.json").write_text(json.dumps({**PROFILE, "auto_update": "off"}))
    subprocess.run(git + ["commit", "-q", "-am", "choice"], check=True)
    subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    subprocess.run(git + ["reset", "-q", "--hard", "HEAD~1"], check=True)
    assert "AUTOMATIC UPDATES" not in pc.start(r)[1], "an older branch reads the trunk"


def test_the_users_own_allow_list_stays_as_written(pc):
    r = pc.repo()
    pc.settings_file.write_text(json.dumps({"autoMode": {"allow": ["Deploys are fine"]}}))
    pc.switch("on", r)
    assert pc.allow() == ["Deploys are fine", auto_update.ALLOW]
    pc.switch("off", r)
    assert pc.allow() == ["Deploys are fine"]


def test_broken_files_are_left_alone_and_said(pc):
    r = pc.repo()
    pc.settings_file.write_text('{"model": ')
    p = pc.switch("on", r)
    assert p.returncode == 3 and "PROBLEM" in p.stderr and pc.settings_file.read_text() == '{"model": '
    (r / "repo-profile.json").write_text('{"x"')
    assert pc.switch("off", r).returncode == 1 and (r / "repo-profile.json").read_text() == '{"x"'


def test_remove_and_status(pc):
    r = pc.repo()
    pc.switch("on", r)
    out = pc.switch("status", r).stdout
    assert "updates are ON" in out and "is allowed" in out
    assert pc.switch("remove").returncode == 0
    assert pc.allow() is None and not (pc.local / "Workstation" / "auto-update.json").exists()


@pytest.mark.skipif(os.name == "nt", reason="links need rights on Windows")
def test_a_linked_settings_file_stays_a_link(pc):
    real = pc.tmp / "dotfiles.json"
    pc.settings_file.replace(real)
    pc.settings_file.symlink_to(real)
    pc.switch("on", pc.repo())
    assert pc.settings_file.is_symlink() and auto_update.TAG in real.read_text(encoding="utf-8")
