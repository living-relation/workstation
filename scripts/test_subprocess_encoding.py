"""Every script that reads another program's output as text says how to read it (D-2026-12-23-utf8-output).

git and gh write UTF-8. With text=True alone, Python on Windows reads it as cp1252: one byte cp1252 has no letter for
kills the reader thread, the output is lost and the exit code still says 0. This check finds such a call on any OS.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", ".claude", ".venv", "archives", "node_modules", "__pycache__", "tests"}
LEFT_ALONE = {
    ("scripts/find_git_bash.py", "where"),  # Windows' own where.exe does not write UTF-8
    ("scripts/retire-cli-copy.py", "exe"),  # a PC setup file: changing it re-runs setup on every PC (BACKLOG 2026-12-23)
}


def text_calls_without_encoding(source: str) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            named = {k.arg: k.value for k in node.keywords}
            as_text = any(getattr(named.get(k), "value", None) is True for k in ("text", "universal_newlines"))
            if as_text and "encoding" not in named:
                found.append((node.lineno, ast.unparse(node)))
    return found


def test_finds_the_call_that_lost_output():
    bad = 'subprocess.run(["gh", "api", p], capture_output=True, text=True)'
    good = 'subprocess.run(["gh", "api", p], capture_output=True, text=True, encoding="utf-8", errors="replace")'
    assert text_calls_without_encoding(bad) and not text_calls_without_encoding(good)


def test_every_script_names_the_encoding():
    bad = []
    for path in sorted(ROOT.rglob("*.py")):
        rel = path.relative_to(ROOT)
        if SKIP & set(rel.parts) or path.name.startswith("test_"):
            continue
        for line, call in text_calls_without_encoding(path.read_text(encoding="utf-8-sig")):
            if not any(rel.as_posix() == f and f"[{word}," in call for f, word in LEFT_ALONE):
                bad.append(f"{rel.as_posix()}:{line}")
    assert not bad, 'add encoding="utf-8", errors="replace" to: ' + ", ".join(bad)
