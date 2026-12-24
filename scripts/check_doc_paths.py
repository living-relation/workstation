#!/usr/bin/env python3
"""Doc paths: find file names in a repo's agent docs that point at files that are not there.

Read-only. Stdlib only. Agents follow the file names written in the start-here guide, the always-on rules and the
contributing guide. When a file is renamed or removed and the doc is not updated, the agent goes looking for a file
that is gone (D-2026-12-22-doc-paths). This lists every such name.

Docs checked: every `AGENTS.md` (root and nested), `.claude/rules/*.md`, `CONTRIBUTING.md`, `STATE.md` and
`STATE-*.md` at the root. Not checked: `DECISIONS.md`, `BACKLOG.md`, `archives/` and `CHANGELOG.md`, which record
history and may name files that were removed on purpose.

A name counts when it is a markdown link target, or is in `backticks` and looks like a repo path: it has a `/` and
its first folder exists in the repo (so `owner/repo` names, store paths and folders a tool makes at run time are left
alone). Bare file names with no `/` are not checked: too many are files a tool makes later. Skipped: web links, placeholders (`<slug>`, `*`, `$VAR`, `${...}`, `%VAR%`,
`{...}`), home or absolute paths, `..` paths, names git ignores (such as `TASK.md`), and names listed in
`.doc-paths-ignore` at the repo root (one per line, `#` comments; for files a doc names on purpose though they do
not exist, such as a file the doc says to delete). A path passes when it exists from the repo root, from the doc's own folder, or inside this plugin
(docs often name the plugin's own files, such as its git hook pack).

    python check_doc_paths.py [<repo>] [--strict]   (repo defaults to the current folder; --strict exits 1 on a miss)
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

TICK = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
PLACEHOLDER = re.compile(r"[<>*$%{}|\\]|\s")
PLUGIN = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^\s*(```|~~~)")


def _docs(repo: Path) -> list[Path]:
    docs = [p for p in repo.rglob("AGENTS.md") if not _skipped_dir(p.relative_to(repo))]
    docs += sorted((repo / ".claude" / "rules").glob("*.md"))
    docs += [p for p in [repo / "CONTRIBUTING.md", repo / "STATE.md"] if p.is_file()]
    docs += sorted(repo.glob("STATE-*.md"))
    return sorted(set(docs))


def _skipped_dir(rel: Path) -> bool:
    parts = rel.parts[:-1]
    return any(p in {".git", "node_modules", "archives", ".venv", "venv", ".worktrees"} or p.startswith(".")
               and p not in {".claude", ".github"} for p in parts)


def _refs(text: str) -> list[tuple[int, str, bool]]:
    """[(line number, reference, is_link)] outside fenced code blocks."""
    out, fenced = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        out += [(n, m.group(1).strip(), True) for m in LINK.finditer(line)]
        out += [(n, m.group(1).strip(), False) for m in TICK.finditer(line)]
    return out


def _looks_like_path(ref: str, is_link: bool, repo: Path) -> str | None:
    """The path part of ref, or None when it is not a local path to check."""
    if re.match(r"^[a-z][a-z0-9+.-]*:", ref, re.I) or ref.startswith(("#", "@", "~", "/", "..")):
        return None
    ref = ref.split("#", 1)[0].rstrip(".,;:")
    if not ref or PLACEHOLDER.search(ref) or ref.startswith("-"):
        return None
    if re.match(r"^[A-Za-z]:", ref):
        return None
    if is_link:
        return ref
    stem = ref.rstrip("/")
    if "/" in stem and re.match(r"^[\w.-]+(/[\w.-]+)+$", stem) and (repo / stem.split("/", 1)[0]).is_dir():
        return ref
    return None


def _ignored(repo: Path, paths: list[str]) -> set[str]:
    if not paths:
        return set()
    try:
        r = subprocess.run(["git", "-C", str(repo), "check-ignore", "--no-index", "--stdin"], input="\n".join(paths),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        return {line.strip() for line in r.stdout.splitlines() if line.strip()}
    except (OSError, subprocess.SubprocessError):
        return set()


def _ignore_list(repo: Path) -> set[str]:
    f = repo / ".doc-paths-ignore"
    if not f.is_file():
        return set()
    return {ln.split("#", 1)[0].strip().rstrip("/") for ln in f.read_text(encoding="utf-8").splitlines()} - {""}



def check(repo) -> list[tuple[str, int, str]]:
    """[(doc relative to repo, line, missing reference)]"""
    repo = Path(repo).resolve()
    ignore = _ignore_list(repo)
    found: list[tuple[str, int, str, str]] = []
    for doc in _docs(repo):
        text = doc.read_text(encoding="utf-8", errors="replace")
        for line, ref, is_link in _refs(text):
            path = _looks_like_path(ref, is_link, repo)
            if not path:
                continue
            bare = path.rstrip("/")
            if bare in ignore or Path(bare).name in ignore:
                continue
            if (repo / bare).exists() or (doc.parent / bare).exists() or (PLUGIN / bare).exists():
                continue
            found.append((doc.relative_to(repo).as_posix(), line, ref, bare))
    ignored = _ignored(repo, sorted({f[3] for f in found}))
    return [(d, n, r) for d, n, r, b in found if b not in ignored]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--strict", action="store_true", help="exit 1 when a name points at a missing file")
    a = ap.parse_args(argv)
    misses = check(a.repo)
    for doc, line, ref in misses:
        print(f"MISSING  {doc}:{line}  {ref}")
    print(f"doc paths: {len(misses)} missing")
    return 1 if a.strict and misses else 0


if __name__ == "__main__":
    sys.exit(main())
