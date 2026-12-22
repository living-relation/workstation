"""skills/git-checker/template_drift.py: SAME, BEHIND, EDITED and MISSING per template copy; --apply keeps EDITED."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "git-checker"))
import template_drift as td  # noqa: E402

GATE = "skills/git-checker/hooks/state-files-gate.sh"
OLD = b"#!/bin/sh\necho old shipped copy\n"


def _status(rows, name):
    return next(s for s, n, _ in rows if n.endswith(name))


def _history():
    """The real history plus one made-up older version of the gate script."""
    h = td.load_history()
    h = {k: list(v) for k, v in h.items()}
    h.setdefault(GATE, []).append(td.fingerprint(OLD))
    return h


def test_same_behind_edited_missing(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "state-check.sh").write_bytes(
        (ROOT / "skills" / "git-checker" / "hooks" / "state-check.sh").read_bytes().replace(b"\n", b"\r\n"))
    (tmp_path / ".github" / "state-files-gate.sh").write_bytes(OLD.replace(b"\n", b"\r\n"))
    (tmp_path / ".gitleaks.toml").write_text("changed in the repo on purpose\n")
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    rows = td.drift(tmp_path, _history())
    assert _status(rows, "state-check.sh") == "SAME"
    assert _status(rows, "state-files-gate.sh") == "BEHIND"
    assert _status(rows, ".gitleaks.toml") == "EDITED"
    assert _status(rows, "run-gitleaks.sh") == "MISSING"
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*")) == before


def test_apply_copies_behind_and_keeps_edited(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "state-files-gate.sh").write_bytes(OLD)
    (tmp_path / ".gitleaks.toml").write_text("changed in the repo on purpose\n")
    rows = td.apply(tmp_path, _history())
    assert _status(rows, "state-files-gate.sh") == "BEHIND"
    assert (tmp_path / ".github" / "state-files-gate.sh").read_bytes() == (ROOT / GATE).read_bytes()
    assert (tmp_path / ".gitleaks.toml").read_text() == "changed in the repo on purpose\n"
    assert not (tmp_path / "scripts").exists()  # MISSING copies are not added
    after = td.drift(tmp_path, _history())
    assert _status(after, "state-files-gate.sh") == "SAME"
    assert _status(after, ".gitleaks.toml") == "EDITED"


def test_older_scripts_path_is_found(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "registry-check.py").write_text("x\n")
    rows = td.drift(tmp_path)
    assert ("EDITED", "skills/git-checker/hooks/registry-check.py", "scripts/registry-check.py") in rows


def test_strict_exit_code(tmp_path, capsys):
    (tmp_path / ".gitleaks.toml").write_text("different\n")
    assert td.main([str(tmp_path)]) == 0
    assert td.main([str(tmp_path), "--strict"]) == 1
    assert "1 edited in the repo (kept)" in capsys.readouterr().out


def test_every_template_exists():
    assert all(t.is_file() for t, _ in td.TEMPLATES)


def test_history_has_every_current_template():
    """A template change must be recorded, or repos holding it would read as EDITED and never be refreshed.
    Fix: python skills/git-checker/template_drift.py --record"""
    history = td.load_history()
    for template, _ in td.TEMPLATES:
        name = template.relative_to(td.WS).as_posix()
        assert td.fingerprint(template.read_bytes()) in history.get(name, []), name


def test_record_never_drops_a_version():
    h = {GATE: ["0" * 64]}
    out = td.record(h)
    assert "0" * 64 in out[GATE] and td.fingerprint((ROOT / GATE).read_bytes()) in out[GATE]
