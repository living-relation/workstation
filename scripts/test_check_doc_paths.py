"""scripts/check_doc_paths.py: names in agent docs that point at missing files."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_doc_paths as cdp  # noqa: E402


def _repo(tmp_path, agents, **files):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "real.py").write_text("x\n")
    (tmp_path / "AGENTS.md").write_text(agents, encoding="utf-8")
    for rel, text in files.items():
        p = tmp_path / rel.replace("__", "/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp_path


def _refs(misses):
    return sorted(r for _, _, r in misses)


def test_missing_path_is_found(tmp_path):
    repo = _repo(tmp_path, "Run `scripts/real.py` then `scripts/gone.py`. See [guide](scripts/old-guide.md).\n")
    assert _refs(cdp.check(repo)) == ["scripts/gone.py", "scripts/old-guide.md"]


def test_skips_things_that_are_not_repo_paths(tmp_path):
    repo = _repo(tmp_path, "\n".join([
        "Catalog `living-relation/workstation` and `owner/repo`.",
        "Placeholders `scripts/<name>.py`, `scripts/*.py`, `${CLAUDE_PLUGIN_ROOT}/scripts/x.py`, `$HOME/x/y`.",
        "Home and absolute `~/x/y.md`, `/etc/x.conf`, `C:/x/y.md`, `../other/x.md`.",
        "Web [site](https://example.com/a/b.md) and [anchor](#top).",
        "Bare names `TASK.md` and `55_starter.py` are not checked.",
        "```", "scripts/in-a-fence.py `scripts/in-a-fence.py`", "```",
    ]) + "\n")
    assert cdp.check(repo) == []


def test_plugin_paths_and_ignore_file(tmp_path):
    repo = _repo(tmp_path, "Pack `hooks/git/` from the plugin; old `scripts/dropped.py`; `scripts/kept-name.py`.\n",
                 **{".doc-paths-ignore": "# on purpose\nscripts/kept-name.py\n"})
    (repo / "hooks").mkdir()
    assert _refs(cdp.check(repo)) == ["scripts/dropped.py"]


def test_rules_contributing_state_checked_decisions_not(tmp_path):
    repo = _repo(tmp_path, "ok\n", **{
        ".claude__rules__10-x.md": "`scripts/gone-a.py`\n",
        "CONTRIBUTING.md": "`scripts/gone-b.py`\n",
        "STATE-feature.md": "`scripts/gone-c.py`\n",
        "DECISIONS.md": "`scripts/removed-on-purpose.py`\n",
        "archives__STATE-old.md": "`scripts/removed-too.py`\n",
        "sub__AGENTS.md": "[x](../scripts/real.py) and [y](local-gone.md)\n",
    })
    misses = cdp.check(repo)
    assert _refs(misses) == ["local-gone.md", "scripts/gone-a.py", "scripts/gone-b.py", "scripts/gone-c.py"]
    assert ("sub/AGENTS.md", 1, "local-gone.md") in misses


def test_git_ignored_paths_are_skipped(tmp_path):
    repo = _repo(tmp_path, "Scratch `scripts/scratch.py`.\n", **{".gitignore": "scripts/scratch.py\n"})
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    assert cdp.check(repo) == []


def test_strict_exit_code(tmp_path, capsys):
    repo = _repo(tmp_path, "`scripts/gone.py`\n")
    assert cdp.main([str(repo)]) == 0
    assert cdp.main([str(repo), "--strict"]) == 1
    assert "MISSING  AGENTS.md:1  scripts/gone.py" in capsys.readouterr().out


def test_this_repo_has_no_missing_doc_paths():
    assert cdp.check(ROOT) == []
