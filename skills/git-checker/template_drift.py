#!/usr/bin/env python3
"""Template drift: compare a repo's copies of the workstation template files with this clone's versions.

Read-only. Stdlib only. state-init copies these templates into each repo, because CI and cloud sessions cannot
reach the workstation clone on a PC (D-2026-12-08-template-drift). Copies then drift. This lists, per template:
  SAME     the repo's copy matches (line endings ignored)
  DIFFERS  the repo's copy differs; refresh it from the template, or keep a deliberate local change
  MISSING  no copy at any usual path (fine when the repo does not use that check)

    python template_drift.py [<repo>] [--strict]     (repo defaults to the current folder; --strict exits 1 on DIFFERS)
"""
import argparse
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
HOOKS = WS / "skills" / "git-checker" / "hooks"

TEMPLATES = [
    (HOOKS / "state-check.sh", [".github/state-check.sh", "scripts/state-check.sh"]),
    (HOOKS / "state-check.yml", [".github/workflows/state-check.yml"]),
    (HOOKS / "state-files-gate.sh", [".github/state-files-gate.sh"]),
    (HOOKS / "state-files-gate.yml", [".github/workflows/state-files-gate.yml"]),
    (HOOKS / "state-fresh.sh", [".github/state-fresh.sh"]),
    (HOOKS / "state-fresh.yml", [".github/workflows/state-fresh.yml"]),
    (HOOKS / "secret-scan.yml", [".github/workflows/secret-scan.yml"]),
    (HOOKS / "registry-check.py", [".github/registry-check.py", "scripts/registry-check.py"]),
    (WS / "scripts" / "check_no_claude_md.py", ["scripts/check_no_claude_md.py"]),
    (WS / ".github" / "workflows" / "no-claude-md.yml", [".github/workflows/no-claude-md.yml"]),
    (WS / "scripts" / "fetch-gitleaks.sh", ["scripts/fetch-gitleaks.sh"]),
    (WS / "scripts" / "run-gitleaks.sh", ["scripts/run-gitleaks.sh"]),
    (WS / ".gitleaks.toml", [".gitleaks.toml"]),
    (WS / ".gitleaks-version", [".gitleaks-version"]),
    (WS / "scripts" / "test_check_no_claude_md.py", ["scripts/test_check_no_claude_md.py"]),
    (WS / ".claude" / "rules" / "00-state-protocol.md", [".claude/rules/00-state-protocol.md"]),
]


def _text(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def drift(repo):
    """[(status, template relative to the workstation clone, repo path or '')]"""
    repo = Path(repo)
    rows = []
    for template, candidates in TEMPLATES:
        name = template.relative_to(WS).as_posix()
        found = next((c for c in candidates if (repo / c).is_file()), "")
        if not found:
            rows.append(("MISSING", name, ""))
        elif repo.resolve() == WS.resolve() and (repo / found).resolve() == template.resolve():
            rows.append(("SAME", name, found))
        else:
            rows.append(("SAME" if _text(repo / found) == _text(template) else "DIFFERS", name, found))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    rows = drift(a.repo)
    for status, name, found in rows:
        print(f"{status:8} {name}" + (f" -> {found}" if found else ""))
    differs = sum(1 for r in rows if r[0] == "DIFFERS")
    print(f"template drift: {differs} differ, {sum(1 for r in rows if r[0] == 'SAME')} same, "
          f"{sum(1 for r in rows if r[0] == 'MISSING')} missing")
    return 1 if a.strict and differs else 0


if __name__ == "__main__":
    sys.exit(main())
