"""Tests for scripts/check_skills.py. Skipped when skills-ref is not installed (CI installs skills-ref==0.1.1)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("skills_ref")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_skills  # noqa: E402

GOOD = "---\nname: demo\ndescription: >-\n  Use when testing: a demo skill.\n---\n# Demo\n\nBody.\n"


def make(tmp_path, text=GOOD, name="demo", files=None):
    skill = tmp_path / "skills" / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(text, encoding="utf-8")
    for rel, body in (files or {}).items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    return skill


def errors(tmp_path, name="demo"):
    return check_skills.check_skill(tmp_path / "skills" / name, tmp_path)


def test_every_skill_in_this_repo_passes():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_skills.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_good_skill_passes(tmp_path):
    make(tmp_path)
    assert errors(tmp_path) == []


def test_unquoted_colon_in_description_fails(tmp_path):
    make(tmp_path, "---\nname: demo\ndescription: Use when x: y.\n---\nBody\n")
    assert any("frontmatter" in e for e in errors(tmp_path))


def test_comma_allowed_tools_fails_and_spaces_pass(tmp_path):
    make(tmp_path, GOOD.replace("---\n# Demo", "allowed-tools: Read, Grep\n---\n# Demo"))
    assert any("space-separated" in e for e in errors(tmp_path))
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        GOOD.replace("---\n# Demo", "allowed-tools: Read Grep\n---\n# Demo"), encoding="utf-8")
    assert errors(tmp_path) == []


def test_claude_code_field_allowed_unknown_field_fails(tmp_path):
    make(tmp_path, GOOD.replace("---\n# Demo", "disable-model-invocation: true\n---\n# Demo"))
    assert errors(tmp_path) == []
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        GOOD.replace("---\n# Demo", "colour: blue\n---\n# Demo"), encoding="utf-8")
    assert any("unknown frontmatter field(s): colour" in e for e in errors(tmp_path))


def test_description_must_start_with_use(tmp_path):
    make(tmp_path, GOOD.replace("Use when testing", "Handles testing"))
    assert any('start with "Use"' in e for e in errors(tmp_path))


def test_size_limits(tmp_path):
    make(tmp_path, GOOD + ("x" * 100 + "\n") * 250)
    assert any("tokens" in e for e in errors(tmp_path))
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(GOOD + "x\n" * 600, encoding="utf-8")
    assert any("lines" in e for e in errors(tmp_path))


def test_missing_link_fails_existing_link_passes(tmp_path):
    make(tmp_path, GOOD + "Read [ref](references/ref.md) when needed. See [web](https://example.com).\n")
    assert any("missing file references/ref.md" in e for e in errors(tmp_path))
    (tmp_path / "skills" / "demo" / "references").mkdir()
    (tmp_path / "skills" / "demo" / "references" / "ref.md").write_text("ok\n", encoding="utf-8")
    assert errors(tmp_path) == []


def test_bare_plugin_path_and_old_placeholder_fail(tmp_path):
    make(tmp_path, GOOD + "Run `python scripts/tool.py`.\n", files={"scripts/tool.py": "# tool\n"})
    assert any("bare plugin path scripts/tool.py" in e for e in errors(tmp_path))
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(GOOD + "Run `<plugin>/scripts/tool.py`.\n", encoding="utf-8")
    assert any("old plugin placeholder" in e for e in errors(tmp_path))


def test_plugin_root_needs_fallback_line_and_repo_words_pass(tmp_path):
    body = GOOD + "Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/tool.py`, then edit the repo's `scripts/tool.py`.\n"
    make(tmp_path, body, files={"scripts/tool.py": "# tool\n"})
    assert any("fallback" in e for e in errors(tmp_path))
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        body + "\n" + check_skills.PLUGIN_ROOT_NOTE + "\n", encoding="utf-8")
    assert errors(tmp_path) == []


def test_eval_files_shape(tmp_path):
    skill = make(tmp_path)
    (skill / "evals").mkdir()
    good_q = [{"query": "a", "should_trigger": True}, {"query": "b", "should_trigger": False}]
    (skill / "evals" / "trigger_queries.json").write_text(json.dumps(good_q), encoding="utf-8")
    good_e = {"skill_name": "demo", "evals": [{"id": 1, "prompt": "p", "expected_output": "o", "assertions": ["a"]}]}
    (skill / "evals" / "evals.json").write_text(json.dumps(good_e), encoding="utf-8")
    assert errors(tmp_path) == []
    (skill / "evals" / "trigger_queries.json").write_text(json.dumps([{"query": "a", "should_trigger": "yes"}]),
                                                         encoding="utf-8")
    (skill / "evals" / "evals.json").write_text(json.dumps({"skill_name": "other", "evals": []}), encoding="utf-8")
    found = errors(tmp_path)
    assert any("should_trigger must be true or false" in e for e in found)
    assert any("skill_name 'demo'" in e for e in found)


def test_wrapper_description_must_match(tmp_path):
    make(tmp_path, files={"commands/demo.md": "---\nname: demo\ndescription: >-\n  Use when other.\n---\n\nRead and follow skills/demo/SKILL.md\n"})
    assert any("commands/demo.md: description differs" in e for e in errors(tmp_path))


def test_help_names_the_token_estimate():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_skills.py"), "--help"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "characters / 4" in r.stdout
