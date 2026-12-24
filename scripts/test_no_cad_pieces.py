"""No piece of a CAD plugin gets into this repo (D-2026-12-24-no-plugin-overlap). It reads only this repo.

Two plugins that hold the same piece run or update it twice, and the copies drift apart. General habits live here;
CAD rules, tools, skills and locks live in the CAD plugin, and neither names the other in what it ships.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# History and open items may name any repo; this file holds the search words.
RECORDS = ("DECISIONS.md", "SHORT-DECISION-LIST.md", "BACKLOG.md", "STATE", "archives/", "scripts/test_no_cad_pieces.py")
# Tests that prove a CAD piece is NOT printed name it.
PROVES_ABSENCE = ("hooks/tests/test-rules-inject.ps1", "hooks/tests/test-subagent-rules.ps1")
NAMES = re.compile(r"handbuilt|hbcad|CAD_HOME", re.I)
PIECES = re.compile(r"app-lock\.ps1|fusion-desktop|harness-design\.lock|CAD-RULES|DRAWING-RULES|build123d|MODELS_DIR", re.I)
FILES = re.compile(r"(^|/)(app-lock|drawing|fusion|sim|pipelines|CAD-RULES|cad[-_][^/]*|[^/]*_cad)(/|\.|$)", re.I)


def tracked():
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode("utf-8")
    return [f for f in out.split("\0") if f and (ROOT / f).is_file() and not f.startswith(RECORDS)]


def hits(files, pattern):
    found = []
    for f in files:
        data = (ROOT / f).read_bytes()
        if b"\0" in data[:4096]:
            continue
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            if pattern.search(line):
                found.append("%s:%d: %s" % (f, n, line.strip()[:120]))
    return found


def test_nothing_here_names_the_cad_plugin():
    assert hits(tracked(), NAMES) == []


def test_no_cad_rule_tool_or_lock_is_here():
    assert hits([f for f in tracked() if f not in PROVES_ABSENCE], PIECES) == []
    assert [f for f in tracked() if FILES.search(f)] == []


def test_the_words_would_be_caught():
    for line in ("see handbuilt-cad", "export HBCAD_X=1", "$CAD_HOME/tools"):
        assert NAMES.search(line)
    for line in ("tools\\app-lock\\app-lock.ps1", "read CAD-RULES.md", "-Name fusion-desktop"):
        assert PIECES.search(line)
    for name in ("tools/app-lock/x.ps1", "drawing/part.py", "skills/cad-setup/SKILL.md", "CAD-RULES.md"):
        assert FILES.search(name)
