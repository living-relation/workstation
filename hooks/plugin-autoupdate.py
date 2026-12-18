#!/usr/bin/env python3
"""plugin-autoupdate: SessionStart. Brings stale Claude Code plugin copies on this PC up to date by itself
(D-2026-12-16-plugin-autoupdate-hook). Claude Code runs it through hooks/run-py.sh.

    python hooks/plugin-autoupdate.py          < SessionStart payload   (the hook: returns at once)
    python hooks/plugin-autoupdate.py run                               (the background pass; the hook starts it)
    python hooks/plugin-autoupdate.py run --dry-run                     (print what it would update, change nothing)

The hook never waits on the network. It (1) prints one note when the last background pass updated or failed to
update something and that note was not shown yet, and (2) starts the background pass, at most once every
WORKSTATION_PLUGIN_AUTOUPDATE_MINUTES (default 30) per PC, as a detached process.

The background pass looks at every Claude config folder on the PC (CLAUDE_CONFIG_DIR, ~/.claude, and each
~/.claude-* folder that has plugins/installed_plugins.json). For each catalog (marketplace) that has auto-update
on in that config (its settings.json extraKnownMarketplaces entry first, then plugins/known_marketplaces.json) and
a github or git source, it reads the catalog's newest commit with `git ls-remote <url> HEAD`. Each installed copy
from that catalog whose plugin lives in the catalog repo itself (a relative source such as "./") and whose
gitCommitSha differs is updated: first `claude plugin marketplace update <catalog>` once per config (the update
command trusts the local catalog copy), then `claude plugin update <plugin>@<catalog> --scope <scope>`, one process per
copy, CLAUDE_CONFIG_DIR set to that config and, for project and local scope, run from that project folder.
Skipped: copies pinned to a .claude/worktrees folder (old agent worktrees), project folders that no longer exist,
catalogs with auto-update off, and plugins whose source is another repo. It only updates: it never installs,
uninstalls, enables or disables a plugin.

Cursor copies (D-2026-12-18-cursor-copy-refresh): Cursor cannot read claude.ai plugins. After the Claude copies, the
pass mirrors each folder that already exists in ~/.cursor/plugins/local/<name> from the Claude copy of that plugin on
this PC (the claude.ai synced copy first, else a user-scope catalog copy), when their files differ. The new copy is
built beside the old one and swapped in, keeping the copy's own shape (whole plugin, or only the folders it had;
stamp .plugin-copy.json). It never adds a Cursor copy the user did not make. Works without `claude` on PATH.

Silent and does nothing on a machine without %LOCALAPPDATA%\\Workstation (cloud sessions, PCs where install.ps1
never ran), or with neither `claude` on PATH nor a Cursor plugins folder. Fails open: any error is exit 0 with no output.
Files (all in %LOCALAPPDATA%\\Workstation): plugin-autoupdate.json (last pass, and whether its note was shown),
plugin-autoupdate.lock (one pass at a time), plugin-autoupdate.log (last 300 lines).
Off switch for the owner only: WORKSTATION_PLUGIN_AUTOUPDATE=off.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

STATE_NAME = "plugin-autoupdate.json"
LOCK_NAME = "plugin-autoupdate.lock"
LOG_NAME = "plugin-autoupdate.log"
LOCK_STALE_S = 30 * 60
UPDATE_TIMEOUT_S = 300
LS_REMOTE_TIMEOUT_S = 30
LOG_KEEP = 300


# ---------- small helpers ----------

def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _now() -> float:
    return time.time()


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ws_folder() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    f = Path(local) / "Workstation"
    return f if f.is_dir() else None


def interval_s() -> float:
    try:
        return max(1.0, float(os.environ.get("WORKSTATION_PLUGIN_AUTOUPDATE_MINUTES", "30"))) * 60
    except ValueError:
        return 30 * 60


def claude_exe() -> str | None:
    return shutil.which("claude")


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


# ---------- what is installed, and where it should be ----------

def config_dirs(home: Path | None = None) -> list[Path]:
    home = home or Path.home()
    found: list[Path] = []
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    cands = [Path(env)] if env else []
    cands.append(home / ".claude")
    try:
        cands += sorted(p for p in home.glob(".claude-*") if p.is_dir())
    except OSError:
        pass
    for c in cands:
        try:
            key = c.resolve()
        except OSError:
            continue
        if (c / "plugins" / "installed_plugins.json").is_file() and key not in [f.resolve() for f in found]:
            found.append(c)
    return found


def catalogs(config: Path) -> dict[str, dict]:
    """Catalogs in this config with auto-update on and a git source: name -> {url, location}."""
    known = _json(config / "plugins" / "known_marketplaces.json")
    extra = _json(config / "settings.json").get("extraKnownMarketplaces") or {}
    out: dict[str, dict] = {}
    for name in set(known) | set(extra if isinstance(extra, dict) else {}):
        k = known.get(name) if isinstance(known.get(name), dict) else {}
        e = extra.get(name) if isinstance(extra, dict) and isinstance(extra.get(name), dict) else {}
        auto = e.get("autoUpdate") if "autoUpdate" in e else k.get("autoUpdate")
        if auto is not True:
            continue
        src = e.get("source") or k.get("source") or {}
        url = ""
        if src.get("source") == "github" and src.get("repo"):
            url = "https://github.com/%s" % src["repo"]
        elif src.get("source") == "git" and src.get("url"):
            url = str(src["url"])
        if url:
            out[name] = {"url": url, "location": k.get("installLocation") or ""}
    return out


def in_catalog_repo(location: str, plugin: str) -> bool:
    """True when the catalog lists the plugin with a relative source: it lives in the catalog repo, so its
    commit is the catalog's commit. With no local catalog copy to read, assume it does."""
    if not location:
        return True
    m = _json(Path(location) / ".claude-plugin" / "marketplace.json")
    for p in m.get("plugins") or []:
        if isinstance(p, dict) and p.get("name") == plugin:
            src = p.get("source")
            return isinstance(src, str) and src.startswith(".")
    return False


def is_worktree_path(p: str) -> bool:
    n = p.replace("\\", "/").lower()
    return "/.claude/worktrees/" in n or n.endswith("/.claude/worktrees")


def remote_head(url: str) -> str:
    try:
        r = subprocess.run(["git", "ls-remote", url, "HEAD"], capture_output=True, text=True,
                           timeout=LS_REMOTE_TIMEOUT_S, creationflags=_no_window())
        out = r.stdout.split()
        return out[0] if r.returncode == 0 and out else ""
    except Exception:
        return ""


def stale_rows(configs: list[Path], head_of=remote_head) -> tuple[list[dict], list[str]]:
    """Every installed copy that is behind its catalog's newest commit, plus notes on what was skipped."""
    rows: list[dict] = []
    notes: list[str] = []
    heads: dict[str, str] = {}
    for cfg in configs:
        cats = catalogs(cfg)
        if not cats:
            continue
        plugins = _json(cfg / "plugins" / "installed_plugins.json").get("plugins") or {}
        for key, entries in plugins.items():
            if "@" not in key or not isinstance(entries, list):
                continue
            plugin, cat = key.rsplit("@", 1)
            if cat not in cats or not in_catalog_repo(cats[cat]["location"], plugin):
                continue
            url = cats[cat]["url"]
            if url not in heads:
                heads[url] = head_of(url)
            want = heads[url]
            if not want:
                notes.append("%s: could not read the newest commit (offline?)" % cat)
                continue
            for e in entries:
                if not isinstance(e, dict):
                    continue
                have = str(e.get("gitCommitSha") or "")
                scope = str(e.get("scope") or "user")
                proj = str(e.get("projectPath") or "")
                if not have or have == want:
                    continue
                if proj and is_worktree_path(proj):
                    continue
                if scope in ("project", "local") and (not proj or not Path(proj).is_dir()):
                    notes.append("%s %s copy for %s skipped: folder not found" % (key, scope, proj or "?"))
                    continue
                rows.append({"config": str(cfg), "plugin": key, "scope": scope, "project": proj,
                             "from": have[:7], "to": want[:7], "want": want})
    return rows, notes


# ---------- Cursor copies (B1: D-2026-12-18-cursor-copy-refresh) ----------
# Cursor cannot read claude.ai plugins, so each PC keeps a plain-folder copy in ~/.cursor/plugins/local/<name>.
# The background pass mirrors each such folder from the Claude plugin copy of the same name on this PC: the
# claude.ai synced copy first (newest updatedAt across accounts), else a user-scope catalog copy. Only folders
# that already exist are refreshed (the user chose Cursor for that plugin); nothing is added for a plugin the user
# did not copy. The copy keeps its own shape: a stamp file (.plugin-copy.json) records whether it mirrors the
# whole plugin ("all") or a list of top-level entries; a copy with no stamp gets one inferred once.

CURSOR_STAMP = ".plugin-copy.json"
COPY_SKIP = {".git", ".venv", ".tools", "local.toml", "__pycache__", "node_modules", CURSOR_STAMP, ".DS_Store"}


def cursor_root(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".cursor" / "plugins" / "local"


def claude_dirs(home: Path | None = None) -> list[Path]:
    """Every Claude config folder that has a plugins folder (with or without command-line installs)."""
    home = home or Path.home()
    out: list[Path] = []
    cands = [Path(os.environ["CLAUDE_CONFIG_DIR"])] if os.environ.get("CLAUDE_CONFIG_DIR") else []
    cands.append(home / ".claude")
    try:
        cands += sorted(p for p in home.glob(".claude-*") if p.is_dir())
    except OSError:
        pass
    for c in cands:
        try:
            if (c / "plugins").is_dir() and c.resolve() not in [f.resolve() for f in out]:
                out.append(c)
        except OSError:
            continue
    return out


def _plugin_name(folder: Path) -> str:
    return str(_json(folder / ".claude-plugin" / "plugin.json").get("name") or "")


def plugin_source(name: str, configs: list[Path]) -> Path | None:
    """The newest Claude copy of plugin `name` on this PC: synced copies first, then user-scope catalog copies."""
    synced: list[tuple[str, Path]] = []
    for cfg in configs:
        base = cfg / "plugins" / "synced"
        try:
            accounts = [p for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
        except OSError:
            accounts = []
        for acc in accounts:
            for e in _json(acc / "manifest.json").get("plugins") or []:
                if not isinstance(e, dict) or e.get("name") != name:
                    continue
                gen = e.get("generation")
                folder = acc / (name if not gen or gen == 1 else "%s~g%s" % (name, gen))
                if not folder.is_dir():
                    alts = sorted((p for p in acc.glob(name + "~g*") if p.is_dir()),
                                  key=lambda p: p.stat().st_mtime, reverse=True)
                    folder = alts[0] if alts else acc / name
                if folder.is_dir() and _plugin_name(folder) == name:
                    synced.append((str(e.get("updatedAt") or ""), folder))
    if synced:
        return sorted(synced, key=lambda t: t[0])[-1][1]
    cached: list[tuple[str, Path]] = []
    for cfg in configs:
        plugins = _json(cfg / "plugins" / "installed_plugins.json").get("plugins") or {}
        for key, entries in plugins.items():
            if not isinstance(entries, list) or key.rsplit("@", 1)[0] != name:
                continue
            for e in entries:
                if isinstance(e, dict) and str(e.get("scope") or "user") == "user" and e.get("installPath"):
                    p = Path(str(e["installPath"]))
                    if p.is_dir() and _plugin_name(p) == name:
                        cached.append((str(e.get("lastUpdated") or ""), p))
    return sorted(cached, key=lambda t: t[0])[-1][1] if cached else None


def _top(folder: Path) -> list[str]:
    try:
        return sorted(p.name for p in folder.iterdir() if p.name not in COPY_SKIP)
    except OSError:
        return []


def copy_entries(dest: Path, src: Path) -> tuple[list[str], object]:
    """Top-level entries this Cursor copy mirrors, and the stamp mode ("all" or that list). Stamp first; else
    inferred once: a copy that holds any top-level file the source also has is a whole-plugin copy; otherwise it
    mirrors only the folders it has."""
    stamp = _json(dest / CURSOR_STAMP).get("entries")
    have, src_top = _top(dest), _top(src)
    if stamp == "all" or (stamp is None and any((src / n).is_file() for n in have if n in src_top)):
        return src_top, "all"
    names = stamp if isinstance(stamp, list) else have
    keep = sorted(n for n in names if isinstance(n, str) and n in src_top)
    return keep, keep


def _files(root: Path, entries: list[str]):
    for n in entries:
        p = root / n
        if p.is_file():
            yield n, p
        elif p.is_dir():
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = sorted(d for d in dirnames if d not in COPY_SKIP)
                for f in sorted(filenames):
                    if f in COPY_SKIP or f.endswith(".pyc"):
                        continue
                    full = Path(dirpath) / f
                    yield full.relative_to(root).as_posix(), full


def fingerprint(root: Path, entries: list[str]) -> str:
    import hashlib
    h = hashlib.sha256()
    for rel, full in sorted(_files(root, entries)):
        try:
            data = full.read_bytes()
        except OSError:
            data = b"?"
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha1(data).digest())
    return h.hexdigest()[:16]


def stale_cursor_copies(home: Path | None = None, configs: list[Path] | None = None) -> list[dict]:
    root = cursor_root(home)
    if not root.is_dir():
        return []
    configs = configs if configs is not None else claude_dirs(home)
    out: list[dict] = []
    for dest in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        src = plugin_source(dest.name, configs)
        if src is None:
            continue
        entries, mode = copy_entries(dest, src)
        if not entries:
            continue
        stale = fingerprint(dest, entries) != fingerprint(src, entries) or _top(dest) != entries
        if stale:
            out.append({"name": dest.name, "dest": str(dest), "src": str(src), "entries": entries, "mode": mode})
    return out


def refresh_cursor_copy(row: dict) -> tuple[bool, str]:
    """Build the new copy beside the old one, then swap the two folders, so a failed copy leaves the old one."""
    dest, src = Path(row["dest"]), Path(row["src"])
    new, old = dest.parent / (".%s.new" % dest.name), dest.parent / (".%s.old" % dest.name)
    try:
        for p in (new, old):
            if p.exists():
                shutil.rmtree(p)
        new.mkdir()
        ignore = shutil.ignore_patterns(*COPY_SKIP, "*.pyc")
        for n in row["entries"]:
            s = src / n
            if s.is_dir():
                shutil.copytree(s, new / n, ignore=ignore)
            elif s.is_file():
                shutil.copy2(s, new / n)
        (new / CURSOR_STAMP).write_text(json.dumps({"entries": row["mode"], "source": str(src)}, indent=2) + "\n",
                                        encoding="utf-8")
        dest.rename(old)
        try:
            new.rename(dest)
        except OSError:
            old.rename(dest)
            raise
        shutil.rmtree(old, ignore_errors=True)
        return True, ""
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(new, ignore_errors=True)
        return False, str(exc)[:300]


# ---------- doing the update ----------

def _claude(exe: str, config: str, args: list[str], cwd: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["CLAUDE_CONFIG_DIR"] = config
    try:
        r = subprocess.run([exe] + args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=UPDATE_TIMEOUT_S, stdin=subprocess.DEVNULL,
                           creationflags=_no_window())
        out = " ".join(((r.stdout or "") + " " + (r.stderr or "")).split())[:300]
        return r.returncode == 0, out
    except subprocess.TimeoutExpired:
        return False, "timed out after %d s" % UPDATE_TIMEOUT_S
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:300]


def refresh_catalog(config: str, catalog: str, exe: str) -> tuple[bool, str]:
    """`claude plugin update` trusts the config's local catalog copy and says "already at the latest version" when
    that copy is behind (seen on a PC, 2026-12-16), so the catalog is refreshed first, once per config."""
    return _claude(exe, config, ["plugin", "marketplace", "update", catalog], str(Path.home()))


def run_update(row: dict, exe: str) -> tuple[bool, str]:
    cwd = row["project"] if row["scope"] in ("project", "local") else str(Path.home())
    return _claude(exe, row["config"], ["plugin", "update", row["plugin"], "--scope", row["scope"]], cwd)


def now_sha(row: dict) -> str:
    plugins = _json(Path(row["config"]) / "plugins" / "installed_plugins.json").get("plugins") or {}
    for e in plugins.get(row["plugin"]) or []:
        if isinstance(e, dict) and str(e.get("scope") or "user") == row["scope"] \
                and str(e.get("projectPath") or "") == row["project"]:
            return str(e.get("gitCommitSha") or "")
    return ""


def _log(folder: Path, lines: list[str]) -> None:
    p = folder / LOG_NAME
    try:
        old = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
        stamp = _iso(_now())
        new = old + ["%s %s" % (stamp, ln) for ln in lines]
        p.write_text("\n".join(new[-LOG_KEEP:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def _lock(folder: Path) -> bool:
    p = folder / LOCK_NAME
    try:
        if p.exists() and _now() - p.stat().st_mtime < LOCK_STALE_S:
            return False
        if p.exists():
            p.unlink()
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except OSError:
        return False


def background_pass(folder: Path, dry_run: bool = False, exe: str | None = None, head_of=remote_head,
                    configs: list[Path] | None = None, update=run_update, refresh=refresh_catalog,
                    home: Path | None = None) -> dict:
    exe = exe or claude_exe()
    rows, notes = stale_rows(configs if configs is not None else config_dirs(home), head_of) if exe else ([], [])
    if dry_run:
        for r in rows:
            print("would update %s (%s%s) in %s: %s -> %s" % (
                r["plugin"], r["scope"], " " + r["project"] if r["project"] else "", r["config"], r["from"], r["to"]))
        cur = stale_cursor_copies(home, configs)
        for c in cur:
            print("would refresh the Cursor copy %s from %s" % (c["dest"], c["src"]))
        for n in notes:
            print("note: " + n)
        if not rows and not cur:
            print("nothing to update")
        return {"rows": rows, "notes": notes, "cursor": cur}
    results = []
    refreshed: dict[tuple[str, str], str] = {}
    for r in rows:
        key = (r["config"], r["plugin"].rsplit("@", 1)[1])
        if exe and key not in refreshed:
            ok_r, out_r = refresh(key[0], key[1], exe)
            refreshed[key] = "" if ok_r else out_r
            if not ok_r:
                notes.append("%s: catalog refresh in %s failed: %s" % (key[1], Path(key[0]).name, out_r))
        ok, out = update(r, exe) if exe else (False, "claude not on PATH")
        got = now_sha(r)
        ok = ok and got == r["want"]
        results.append(dict({k: r[k] for k in ("config", "plugin", "scope", "project", "from")},
                            to=(got or "?")[:7], ok=ok, output="" if ok else out))
    # Cursor copies last, so they mirror the copies this pass just updated.
    cursor = []
    for c in stale_cursor_copies(home, configs):
        ok, out = refresh_cursor_copy(c)
        cursor.append({"name": c["name"], "dest": c["dest"], "ok": ok, "output": out})
    state = {"last_run": _iso(_now()), "updated": results, "cursor": cursor, "notes": notes,
             "reported": not results and not cursor}
    _log(folder, ["%s %s %s%s: %s -> %s" % ("OK  " if x["ok"] else "FAIL", Path(x["config"]).name, x["plugin"],
                                            " " + x["project"] if x["project"] else "", x["from"], x["to"])
                  + ("" if x["ok"] else " (%s)" % x["output"]) for x in results]
         + ["%s cursor %s%s" % ("OK  " if x["ok"] else "FAIL", x["name"], "" if x["ok"] else " (%s)" % x["output"])
            for x in cursor]
         + ["note: " + n for n in notes]
         or ["all plugin copies current"])
    try:
        (folder / STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return state


# ---------- the hook ----------

def pending_note(folder: Path) -> str:
    p = folder / STATE_NAME
    s = _json(p)
    res = [x for x in s.get("updated") or [] if isinstance(x, dict)]
    cur = [x for x in s.get("cursor") or [] if isinstance(x, dict)]
    if (not res and not cur) or s.get("reported"):
        return ""
    good = [x for x in res if x.get("ok")]
    bad = [x for x in res if not x.get("ok")]
    lines = ["Plugin auto-update (%s):" % s.get("last_run", "?")]
    for x in good:
        lines.append("- updated %s (%s%s, %s) %s -> %s" % (x["plugin"], x["scope"],
                     " " + Path(x["project"]).name if x.get("project") else "", Path(x["config"]).name,
                     x["from"], x["to"]))
    for x in bad:
        lines.append("- FAILED %s (%s%s, %s): %s" % (x["plugin"], x["scope"],
                     " " + Path(x["project"]).name if x.get("project") else "", Path(x["config"]).name,
                     x.get("output") or "unknown error"))
    for x in cur:
        lines.append(("- refreshed the Cursor copy of %s" % x.get("name")) if x.get("ok") else
                     "- FAILED to refresh the Cursor copy of %s: %s" % (x.get("name"), x.get("output") or "unknown error"))
    if good:
        lines.append("Run /reload-plugins to load the new copies in this session.")
    if any(x.get("ok") for x in cur):
        lines.append("Fully quit and reopen Cursor to load its new copy.")
    if bad:
        lines.append("Log: %s. Fix by hand: claude plugin update <plugin> --scope <scope> (CLAUDE_CONFIG_DIR "
                     "set for that config; from the project folder for project scope)." % (folder / LOG_NAME))
    s["reported"] = True
    try:
        p.write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return "\n".join(lines)


def due(folder: Path) -> bool:
    p = folder / STATE_NAME
    lock = folder / LOCK_NAME
    try:
        if lock.exists() and _now() - lock.stat().st_mtime < LOCK_STALE_S:
            return False
        if p.is_file() and _now() - p.stat().st_mtime < interval_s():
            return False
    except OSError:
        return False
    return True


def spawn_background() -> None:
    cmd = [sys.executable, str(Path(__file__).resolve()), "run"]
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                "close_fds": True, "cwd": str(Path.home())}
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kw)  # + CREATE_BREAKAWAY_FROM_JOB
            return
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kw)
            return
    subprocess.Popen(cmd, start_new_session=True, **kw)


def hook() -> int:
    try:
        sys.stdin.read() if not sys.stdin.isatty() else ""
    except Exception:
        pass
    folder = ws_folder()
    if folder is None or (not claude_exe() and not cursor_root().is_dir()):
        return 0
    note = pending_note(folder)
    if due(folder):
        try:
            spawn_background()
        except Exception:
            pass
    if note:
        sys.stdout.write(json.dumps({"systemMessage": note, "hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": "plugin-autoupdate (already shown to the user):\n" + note}}) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if os.environ.get("WORKSTATION_PLUGIN_AUTOUPDATE", "").lower() == "off":
        return 0
    try:
        if argv[:1] == ["run"]:
            folder = ws_folder()
            if folder is None:
                return 0
            if "--dry-run" in argv:
                background_pass(folder, dry_run=True)
                return 0
            if not _lock(folder):
                return 0
            try:
                background_pass(folder)
            finally:
                try:
                    (folder / LOCK_NAME).unlink()
                except OSError:
                    pass
            return 0
        return hook()
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
