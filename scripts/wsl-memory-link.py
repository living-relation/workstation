#!/usr/bin/env python3
"""Point Claude Code inside WSL at the one shared memory store (D-2026-12-22-memory-all-profiles).

install.ps1 (part memory) runs this file inside WSL (wsl.exe, default distro, python3), the same way the Windows
side is set up:
  - a link ~/.claude/projects/<key>/memory -> the store (the Windows folder, seen under /mnt/...), where <key> is
    the WSL path of the Projects root with every character that is not a letter or digit turned into '-';
  - autoMemoryDirectory = "~/.claude/projects/<key>/memory" in settings.json of ~/.claude and of each other
    profile: ~/.claude-personal (the second account the Claude Code launchers use) and any ~/.claude-* folder
    that has plugins/installed_plugins.json.
Safe to re-run. Never deletes notes and keeps no backups:
  - an EMPTY plain folder where the link goes is replaced by the link; a folder with files, or a link that points
    somewhere else, is left alone (WARN) and no setting is written while that is so;
  - a profile whose autoMemoryDirectory is already set to another value is left alone (WARN);
  - a WSL with no Claude Code (no ~/.claude and no claude command) is skipped.
--remove undoes only what this script set: the link while it still points at the store, and the setting while it
still has this script's value (the settings file goes too when this script created it and it is empty again).
Usage: python3 wsl-memory-link.py --store <path> --projects-root <path> [--dry-run] [--remove] [--home DIR]
Paths may be Windows paths (turned into WSL paths with wslpath -u) or WSL paths.
Output: one line per item, starting with DONE, WOULD, OK, SKIP or WARN. Exit 0 unless the script itself failed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

SECOND_PROFILES = (".claude-personal",)
CREATED_MARK = ".workstation-created-settings"


def to_wsl(p: str) -> str:
    if p.startswith("/"):
        return p.rstrip("/")
    try:
        out = subprocess.run(["wslpath", "-u", p], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip().rstrip("/")
    except (OSError, subprocess.SubprocessError):
        pass
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", p)
    if not m:
        raise ValueError(f"not a path this script can read: {p}")
    return "/mnt/" + m.group(1).lower() + "/" + m.group(2).replace("\\", "/").rstrip("/")


def profiles(home: Path) -> list[Path]:
    out = [home / ".claude"] + [home / n for n in SECOND_PROFILES]
    for p in sorted(home.glob(".claude-*")):
        if p.is_dir() and (p / "plugins" / "installed_plugins.json").is_file() and p not in out:
            out.append(p)
    return out


def has_claude(home: Path) -> bool:
    return (home / ".claude").is_dir() or bool(shutil.which("claude")) or (home / ".local" / "bin" / "claude").exists()


def read_settings(path: Path):
    if not path.exists():
        return {}, False
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError("settings.json is not a JSON object")
    return data, True


def write_settings(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".settings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        json.loads(Path(tmp).read_text(encoding="utf-8"))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    ap.add_argument("--projects-root", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--home", help="testing only: home folder to use")
    a = ap.parse_args()
    home = Path(a.home) if a.home else Path.home()
    store = Path(to_wsl(a.store))
    key = re.sub(r"[^A-Za-z0-9]", "-", to_wsl(a.projects_root))
    link = home / ".claude" / "projects" / key / "memory"
    value = f"~/.claude/projects/{key}/memory"
    verb = "WOULD" if a.dry_run else "DONE"

    if not has_claude(home):
        print("SKIP no Claude Code in this WSL (no ~/.claude and no claude command): memory link not set")
        return 0

    if a.remove:
        for prof in profiles(home):
            sp = prof / "settings.json"
            try:
                data, existed = read_settings(sp)
            except (OSError, ValueError) as e:
                print(f"WARN could not read {sp}: {e}; left alone")
                continue
            if not existed or data.get("autoMemoryDirectory") != value:
                continue
            created = (prof / CREATED_MARK).exists()
            del data["autoMemoryDirectory"]
            if not a.dry_run:
                if created and not data:
                    sp.unlink()
                else:
                    write_settings(sp, data)
                (prof / CREATED_MARK).unlink(missing_ok=True)
            print(f"{verb} remove autoMemoryDirectory from {sp}")
        if link.is_symlink() and Path(os.path.realpath(link)) == Path(os.path.realpath(store)):
            if not a.dry_run:
                link.unlink()
            print(f"{verb} remove link {link} (the notes stay in the store)")
        return 0

    if not store.is_dir():
        print(f"WARN the store {store} is not reachable from WSL: memory link not set")
        return 0

    ready = True
    if link.is_symlink():
        if Path(os.path.realpath(link)) == Path(os.path.realpath(store)):
            print(f"OK link already points at the store: {link}")
        else:
            ready = False
            print(f"WARN {link} is a link to {os.readlink(link)}, not the store: left alone, no setting written")
    elif link.is_dir():
        if any(link.iterdir()):
            ready = False
            print(f"WARN {link} is a real folder with files: NOT replaced (move its notes into the store first), no setting written")
        else:
            if not a.dry_run:
                link.rmdir()
                link.symlink_to(store, target_is_directory=True)
            print(f"{verb} replace EMPTY folder with link {link} -> {store}")
    elif link.exists():
        ready = False
        print(f"WARN {link} is a file: left alone, no setting written")
    else:
        if not a.dry_run:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(store, target_is_directory=True)
        print(f"{verb} link {link} -> {store}")
    if not ready:
        return 0

    for prof in profiles(home):
        sp = prof / "settings.json"
        try:
            data, existed = read_settings(sp)
        except (OSError, ValueError) as e:
            print(f"WARN could not read {sp}: {e}; left alone")
            continue
        cur = data.get("autoMemoryDirectory")
        if cur == value:
            print(f"OK {prof.name}: autoMemoryDirectory already {value}")
            continue
        if cur:
            print(f"WARN {prof.name}: autoMemoryDirectory is '{cur}', not the shared store: left alone")
            continue
        data["autoMemoryDirectory"] = value
        if not a.dry_run:
            write_settings(sp, data)
            if not existed:
                (prof / CREATED_MARK).write_text("settings.json created by workstation install (wsl-memory-link.py)\n", encoding="utf-8")
        print(f"{verb} {prof.name}: autoMemoryDirectory = {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
