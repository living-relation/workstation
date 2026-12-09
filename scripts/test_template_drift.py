"""skills/git-checker/template_drift.py: SAME, DIFFERS and MISSING per template copy, read-only."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "git-checker"))
import template_drift as td  # noqa: E402


def _status(rows, name):
    return next(s for s, n, _ in rows if n.endswith(name))


def test_same_differs_missing(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "state-check.sh").write_bytes(
        (ROOT / "skills" / "git-checker" / "hooks" / "state-check.sh").read_bytes().replace(b"\n", b"\r\n"))
    (tmp_path / ".github" / "state-files-gate.sh").write_text("#!/bin/sh\necho old copy\n")
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    rows = td.drift(tmp_path)
    assert _status(rows, "state-check.sh") == "SAME"
    assert _status(rows, "state-files-gate.sh") == "DIFFERS"
    assert _status(rows, "run-gitleaks.sh") == "MISSING"
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*")) == before


def test_older_scripts_path_is_found(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "registry-check.py").write_text("x\n")
    rows = td.drift(tmp_path)
    assert ("DIFFERS", "skills/git-checker/hooks/registry-check.py", "scripts/registry-check.py") in rows


def test_strict_exit_code(tmp_path, capsys):
    (tmp_path / ".gitleaks.toml").write_text("different\n")
    assert td.main([str(tmp_path)]) == 0
    assert td.main([str(tmp_path), "--strict"]) == 1
    assert "template drift: 1 differ" in capsys.readouterr().out


def test_every_template_exists():
    assert all(t.is_file() for t, _ in td.TEMPLATES)
