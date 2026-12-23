"""Decision titles are plain words for the owner (D-2026-12-22-plain-update-line): the plugin update line shows them."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEAD = re.compile(r"^##\s+(D-(\d{4}-\d{2}-\d{2})-[\w-]+)\s*:\s*(.+?)\s*$")
FIRST_CHECKED = "2026-12-22"
# Titles written before the rule (DECISIONS is append-only; they are not rewritten).
GRANDFATHERED = {"D-2026-12-22-cloud-git-hooks"}
JARGON = re.compile(
    r"`|\b\w+\.(?:py|ps1|sh|json|md|mdc|yml|yaml|toml|cmd)\b|\b(?:hook|hooks|script|scripts|SessionStart|PreToolUse|"
    r"UserPromptSubmit|matcher|regex|stdout|stderr|subprocess|json|yaml|cli|repo-profile|state_lint|ask-guard|"
    r"markers|manifest)\b", re.I)


def titles():
    files = [ROOT / "DECISIONS.md", *sorted((ROOT / "archives").glob("DECISIONS-*.md"))]
    for line in "\n".join(f.read_text(encoding="utf-8") for f in files).splitlines():
        m = HEAD.match(line)
        if m and m.group(2) >= FIRST_CHECKED and m.group(1) not in GRANDFATHERED:
            yield m.group(1), m.group(3)


def test_new_decision_titles_have_no_code_words():
    bad = [(key, title) for key, title in titles() if JARGON.search(title)]
    assert not bad, "plain titles only (CONTRIBUTING, D-2026-12-22-plain-update-line): %s" % bad


def test_checker_catches_jargon():
    assert JARGON.search("a SessionStart hook switches the git hook pack on")
    assert JARGON.search("run `state_lint.py`")
    assert not JARGON.search("each thread asks with its own question letter")
