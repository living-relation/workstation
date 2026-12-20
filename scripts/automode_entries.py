#!/usr/bin/env python3
"""Auto mode entries for this PC (D-2026-12-19-automode-entries): show, check or add the owner's autoMode entries.

Claude Code auto mode reads `autoMode` only from ~/.claude/settings.json, managed settings or --settings, never
from a repo's .claude/settings*.json, so these entries cannot ship inside repos. The pc-setup skill offers them as
an optional step and runs `apply --yes` only after the owner's yes. Never run `apply` on your own.

    python scripts/automode_entries.py show                 print the entries and which are already present
    python scripts/automode_entries.py check                exit 0 when all are present, 1 when some are missing
    python scripts/automode_entries.py apply --yes          merge them in (owner's yes only)
    ... [--settings <path>]                                 another settings file (default: CLAUDE_CONFIG_DIR or ~/.claude)

apply keeps every existing key and entry, adds "$defaults" to each list it touches when missing (so the built-in
rules stay on), adds only entries that are not there yet, and never removes anything. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = ROOT / "templates" / "automode-entries.json"
LISTS = ("environment", "allow")


def settings_path(given: str | None) -> Path:
    if given:
        return Path(given)
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(env) if env else Path.home() / ".claude") / "settings.json"


def wanted() -> dict[str, list[str]]:
    data = json.loads(ENTRIES.read_text(encoding="utf-8"))
    return {k: list(data.get(k) or []) for k in LISTS}


def read_settings(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
    if not isinstance(data, dict):
        raise SystemExit("%s is not a JSON object; fix it by hand first" % path)
    return data


def missing(settings: dict) -> dict[str, list[str]]:
    block = settings.get("autoMode") if isinstance(settings.get("autoMode"), dict) else {}
    out = {}
    for key, entries in wanted().items():
        have = block.get(key) if isinstance(block.get(key), list) else []
        gone = [e for e in entries if e not in have]
        if gone:
            out[key] = gone
    return out


def merge(settings: dict) -> dict:
    block = settings.get("autoMode")
    if not isinstance(block, dict):
        block = {}
    for key, entries in wanted().items():
        have = block.get(key)
        have = list(have) if isinstance(have, list) else []
        if "$defaults" not in have:
            have.insert(0, "$defaults")
        have.extend(e for e in entries if e not in have)
        block[key] = have
    settings["autoMode"] = block
    return settings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["show", "check", "apply"])
    ap.add_argument("--settings")
    ap.add_argument("--yes", action="store_true", help="apply: the owner said yes")
    a = ap.parse_args(argv)
    path = settings_path(a.settings)
    settings = read_settings(path)
    gone = missing(settings)
    if a.cmd == "show":
        print("Auto mode entries for %s:" % path)
        for key, entries in wanted().items():
            for e in entries:
                print("  [%s] %s: %s" % ("missing" if e in gone.get(key, []) else "present", key, e))
        return 0
    if a.cmd == "check":
        n = sum(len(v) for v in gone.values())
        print("auto mode entries: %s" % ("all present" if not n else "%d missing" % n))
        return 1 if n else 0
    if not a.yes:
        print("apply needs --yes, and only after the owner said yes to these entries", file=sys.stderr)
        return 2
    if not gone:
        print("auto mode entries: all present, nothing to change")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(merge(settings), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    print("auto mode entries: added %d to %s" % (sum(len(v) for v in gone.values()), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
