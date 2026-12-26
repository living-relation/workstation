"""The owner's pasted texts stay short and hold no working rule of their own (D-2026-12-26-owner-texts-one-home).

A rule that stands in a pasted text and on the one-page rules drifts: the owner changes one and the old copies stay.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "instructions"
PAGE = ROOT / "memory" / "templates" / "rules-page.md"
COPY = ROOT / "skills" / "concise" / "references" / "rules-page.md"
# characters each text may hold; before 2026-12-26 they held 4,000 to 11,500
CAPS = {
    "instructions-for-claude.md": 2100,
    "claude-project-instructions.md": 1400,
    "claude-code-user-claude-md.md": 1400,
    "claude-cloud-environment-setup-script.sh": 2100,
    "cursor-user-rules.md": 3300,
}
# words of rules that live on the page; a text that uses one is repeating it
ON_THE_PAGE = ["Merge now", "on the card", "backup", "force-push", "ff-only", "--no-verify", "subscribe_pr_activity",
               "set_monitor", "request_decision", "AskUserQuestion", "resolve_project_session", "message_coordinator",
               "Remote Desktop Commander", "open-questions file", "Mode:", "HANDOFF files", "80%", "Plugin problem:"]


@pytest.mark.parametrize("name", sorted(CAPS))
def test_text_is_short_and_repeats_no_rule_of_the_page(name):
    text = (TEXTS / name).read_text(encoding="utf-8")
    assert len(text) <= CAPS[name], f"{name}: put the new rule on the one-page rules or in a skill, not in this text"
    assert [w for w in ON_THE_PAGE if w.lower() in text.lower()] == []


def test_every_word_on_the_list_is_really_a_rule_of_the_plugin():
    refs = "\n".join(p.read_text(encoding="utf-8") for p in ROOT.glob("skills/*/references/*.md"))
    whole = (PAGE.read_text(encoding="utf-8") + refs + (ROOT / "skills/safe-repo-preflight/SKILL.md").read_text(encoding="utf-8")).lower()
    assert [w for w in ON_THE_PAGE if w.lower() not in whole] == []


@pytest.mark.parametrize("name", sorted(CAPS))
def test_text_leads_to_the_page_where_no_hook_prints_it(name):
    text = (TEXTS / name).read_text(encoding="utf-8")
    title = re.search(r"^## (Workstation rules, most important first)", PAGE.read_text(encoding="utf-8"), re.M).group(1)
    assert title in text and title in COPY.read_text(encoding="utf-8")
    assert "can't see" in text
    if name == "cursor-user-rules.md":
        return  # its own steps: test_install_catalog.py test_cursor_text_says_how_to_load_a_missing_plugin
    assert "references/rules-page.md" in text and "concise skill" in text
    link = re.search(r"https://raw\.githubusercontent\.com/living-relation/workstation/main/(\S+)", text)
    assert (ROOT / link.group(1)).resolve() == COPY.resolve()


def test_concise_skill_sends_a_chat_without_the_page_to_the_copy():
    assert "(references/rules-page.md)" in (ROOT / "skills" / "concise" / "SKILL.md").read_text(encoding="utf-8")


def test_the_copy_is_up_to_date_and_whole():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen-rules-copy.py"), "--check"], capture_output=True,
                         text=True, encoding="utf-8")
    assert run.returncode == 0, run.stdout
    rules = [line for line in PAGE.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    assert len(rules) == sum(line.startswith("- ") for line in COPY.read_text(encoding="utf-8").splitlines())
    assert "{{" not in COPY.read_text(encoding="utf-8")


def test_cloud_setup_script_falls_back_when_the_latest_powershell_cannot_be_looked_up():
    text = (TEXTS / "claude-cloud-environment-setup-script.sh").read_text(encoding="utf-8")
    assert "sed -n 's|.*/tag/v||p'" in text and 'v="${v:-7.5.4}"' in text
