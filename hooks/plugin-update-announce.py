#!/usr/bin/env python3
"""plugin-update-announce: SessionStart (startup, resume) and UserPromptSubmit. Says in the chat when this plugin
changed under a running session (D-2026-12-19-announce-plugin-updates). Claude Code runs it through hooks/run-py.sh;
Cursor runs it on sessionStart.

    python hooks/plugin-update-announce.py          < hook payload (JSON with session_id)

Plugin copies update by themselves while a chat is open (claude.ai sync swaps the synced folder, the Cursor copy
refreshes, the command-line copy updates in the background). Nothing told the owner. This hook reads the version
of the copy it runs from and compares it with the last version this session saw:
  - first run in a session: only records the version, says nothing;
  - unchanged version: says nothing;
  - changed version: tells the agent to end its next reply with one plain line, once per change:
        "WS updated from <old> to <new>: <one-line summary>"
    and records the new version.
Version label, first found: the claude.ai synced copy's counter (manifest.json beside the copy, e.g. 0106), the
Cursor copy's .source-commit, the command-line copy's install commit (installed_plugins.json), a clone's git HEAD,
else the TEMPLATE-ID. A change is any change of that label or of plugin.json, TEMPLATE-ID, SETUP-ID, DECISIONS.md
or CHANGELOG.md. The summary names the decision or changelog entries that are new since the old version.

Storage: one small file per session under the Claude config folder (CLAUDE_CONFIG_DIR, else ~/.claude):
plugin-update-seen/<session id>.workstation-core.json. Never in a repo. Files older than 14 days are removed.
Cursor's prompt hook cannot add context, so in Cursor the hook runs at session start and compares with the last
Cursor session on this PC (key "cursor").
Fails open: any error is exit 0 with no output.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

SHORT = "WS"
NAME = "workstation-core"
ID_FILES = ("TEMPLATE-ID", "SETUP-ID")
NOTE_FILES = ("DECISIONS.md", "CHANGELOG.md")
KEEP_DAYS = 14
MAX_TITLE = 90

D_HEAD = re.compile(r"^##\s+(D-\d{4}-\d{2}-\d{2}-[\w-]+)\s*:\s*(.+?)\s*$")
DATED = re.compile(r"^-\s+(\d{4}-\d{2}-\d{2})\s*:\s*(.+?)\s*$")
LOG_HEAD = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*:\s*(.+?)\s*$")


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _short_sha(s: str) -> str:
    s = (s or "").strip()
    return s[:7] if re.fullmatch(r"[0-9a-fA-F]{7,64}", s) else ""


def base_name(root: Path) -> str:
    """Synced copies can carry a suffix (workstation-core~g2); the plugin name is before the ~."""
    return root.name.split("~", 1)[0]


def synced_version(root: Path) -> str:
    try:
        data = json.loads(_read(root.parent / "manifest.json") or "{}")
    except ValueError:
        return ""
    for p in data.get("plugins") or []:
        if isinstance(p, dict) and p.get("name") == base_name(root) and p.get("version"):
            return str(p["version"])
    return ""


def config_dirs() -> list[Path]:
    out = []
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        out.append(Path(env))
    home = Path.home()
    out.append(home / ".claude")
    try:
        out.extend(sorted(p for p in home.glob(".claude-*") if p.is_dir()))
    except OSError:
        pass
    return out


def _same(a: str, b: Path) -> bool:
    try:
        return Path(a).resolve() == b.resolve()
    except (OSError, ValueError):
        return False


def installed_commit(root: Path) -> str:
    for cfg in config_dirs():
        try:
            data = json.loads(_read(cfg / "plugins" / "installed_plugins.json") or "{}")
        except ValueError:
            continue
        for rows in (data.get("plugins") or {}).values():
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict) and _same(str(row.get("installPath") or ""), root):
                    sha = _short_sha(str(row.get("gitCommitSha") or ""))
                    if sha:
                        return sha
    return ""


def git_head(root: Path) -> str:
    git = root / ".git"
    if git.is_file():  # worktree: "gitdir: <path>"
        m = re.match(r"gitdir:\s*(.+)", _read(git).strip())
        if not m:
            return ""
        git = (root / m.group(1).strip()).resolve()
    head = _read(git / "HEAD").strip()
    if head.startswith("ref:"):
        ref = head[4:].strip()
        sha = _read(git / ref).strip()
        if not sha:
            common = _read(git / "commondir").strip()
            base = (git / common).resolve() if common else git
            sha = _read(base / ref).strip()
            if not sha:
                for line in _read(base / "packed-refs").splitlines():
                    parts = line.split()
                    if len(parts) == 2 and parts[1] == ref:
                        sha = parts[0]
        return _short_sha(sha)
    return _short_sha(head)


def version_label(root: Path) -> str:
    for get in (synced_version, lambda r: _short_sha(_read(r / ".source-commit")), installed_commit, git_head):
        v = get(root)
        if v:
            return v
    for name in ID_FILES:
        v = _read(root / name).strip()
        if v:
            return f"{name} {v}"
    return "unknown"


def fingerprint(root: Path, label: str) -> str:
    h = hashlib.sha256(label.encode("utf-8"))
    for name in ("plugin.json", *ID_FILES, *NOTE_FILES):
        p = root / ".claude-plugin" / name if name == "plugin.json" else root / name
        h.update(name.encode("utf-8") + b"\0")
        try:
            h.update(p.read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:16]


def _clip(text: str) -> str:
    text = re.sub(r"[`*_]", "", text).strip().rstrip(".")
    return text if len(text) <= MAX_TITLE else text[: MAX_TITLE - 3].rstrip() + "..."


def entries(root: Path) -> list[tuple[str, str]]:
    """(key, plain title) for each decision and changelog entry, newest first where the file says so."""
    out: list[tuple[str, str]] = []
    for line in _read(root / "CHANGELOG.md").splitlines():  # newest at the top
        m = LOG_HEAD.match(line)
        if m:
            out.append((f"log:{m.group(1)}:{m.group(2)[:60]}", _clip(m.group(2))))
    dec: list[tuple[str, str]] = []
    for line in _read(root / "DECISIONS.md").splitlines():  # newest at the bottom
        m = D_HEAD.match(line)
        if m:
            dec.append((m.group(1), _clip(m.group(2))))
            continue
        m = DATED.match(line)
        if m:
            title = re.split(r"\s\(|\.\s", m.group(2), maxsplit=1)[0]
            dec.append((f"dec:{m.group(1)}:{m.group(2)[:60]}", _clip(title)))
    out.extend(reversed(dec))
    return out


def _norm(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", title.lower())).strip()


def summary(old_keys: list[str], now: list[tuple[str, str]]) -> str:
    """One plain item plus "(+N more)" (D-2026-12-22-plain-update-line): the changelog titles when there are any,
    else the decision titles; a title that repeats another (same words, or one starts the other) is dropped."""
    seen = set(old_keys)
    new = [(k, t) for k, t in now if k not in seen]
    if not new:
        return "no new decision or changelog entry (small fixes; see the plugin repo's history)"
    logs = [t for k, t in new if k.startswith("log:")]
    titles: list[str] = []
    for title in logs or [t for _, t in new]:
        n = _norm(title)
        if not n or any(n.startswith(_norm(k)) or _norm(k).startswith(n) for k in titles):
            continue
        titles.append(title)
    text = titles[0]
    if len(titles) > 1:
        text += f" (+{len(titles) - 1} more)"
    return text


def announced(transcript: str, line_start: str) -> bool:
    """True when an assistant message in the transcript tail already carries line_start, or when there is no
    transcript to read (then nothing is merged)."""
    if not transcript:
        return True
    try:
        with open(transcript, "rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - 4 * 1024 * 1024))
            raw = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return True
    for row in raw.splitlines():
        try:
            entry = json.loads(row)
        except ValueError:
            continue
        if isinstance(entry, dict) and (entry.get("type") == "assistant" or entry.get("role") == "assistant"):
            if line_start in json.dumps(entry.get("message") or entry.get("content") or "", ensure_ascii=False):
                return True
    return False


def store_dir() -> Path:
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(env) if env else Path.home() / ".claude") / "plugin-update-seen"


def _safe(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", key)[:120] or "unknown"


def prune(folder: Path) -> None:
    cutoff = time.time() - KEEP_DAYS * 86400
    try:
        for p in folder.glob(f"*.{NAME}.json"):
            if p.stat().st_mtime < cutoff:
                p.unlink()
    except OSError:
        pass


def is_cursor(payload: dict) -> bool:
    return bool(os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload)


def check(payload: dict, root: Path) -> str | None:
    """The line to inject, or None. Records the version either way."""
    cursor = is_cursor(payload)
    session = "cursor" if cursor else str(payload.get("session_id") or "")
    if not session:
        return None
    folder = store_dir()
    path = folder / f"{_safe(session)}.{NAME}.json"
    label = version_label(root)
    fp = fingerprint(root, label)
    now = entries(root)
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    record = {"label": label, "fingerprint": fp, "entries": [k for k, _ in now], "updated": int(time.time())}
    if old and old.get("fingerprint") == fp:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    if not old:
        path.write_text(json.dumps(record), encoding="utf-8")
        prune(folder)
        return None
    before, after = str(old.get("label") or "unknown"), label
    if before == after:
        before, after = f"{before} ({str(old.get('fingerprint') or '')[:7]})", f"{after} ({fp[:7]})"
    base_entries = old.get("entries") or []
    pending = old.get("pending") if isinstance(old.get("pending"), dict) else None
    merged = False
    # An earlier line not yet sent to the owner: one line per plugin, from the oldest unsent version to the newest
    # (D-2026-12-22-plain-update-line).
    if pending and not announced(str(payload.get("transcript_path") or ""), str(pending.get("line_start") or "")):
        before = str(pending.get("from") or before)
        base_entries = pending.get("entries") or base_entries
        merged = True
    line_start = f"{SHORT} updated from {before} to {after}:"
    record["pending"] = {"from": before, "entries": base_entries, "line_start": line_start}
    path.write_text(json.dumps(record), encoding="utf-8")
    prune(folder)
    line = f"{line_start} {summary(base_entries, now)}"
    note = (" It replaces the earlier WS updated line you have not sent yet: send only this one." if merged else "")
    return (f"Plugin update ({NAME}, D-2026-12-19-announce-plugin-updates): this plugin changed since this "
            f"{'Cursor chat last started' if cursor else 'session last checked'}. End your next reply to the owner "
            f"with this one plain line, once:\n{line}{note}")


def main() -> int:
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        root = Path(os.environ.get("PLUGIN_UPDATE_ROOT") or Path(__file__).resolve().parents[1])
        text = check(payload, root)
        if not text:
            return 0
        if is_cursor(payload):
            out = {"additional_context": text}
        else:
            event = str(payload.get("hook_event_name") or "UserPromptSubmit")
            out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
        sys.stdout.write(json.dumps(out) + "\n")
    except Exception:  # fail open: a notice must never block a session
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
