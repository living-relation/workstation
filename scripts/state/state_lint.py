#!/usr/bin/env python3
"""Lint STATE files against STATE schema v1. Stdlib only.

Usage: state_lint.py FILE | --repo DIR
  FILE       lint one file
  --repo     lint STATE.md and STATE-*.md in the state folder of the repo (or worktree) DIR: its root, or its
             workstation.stateDir / WORKSTATION_STATE_DIR subfolder (archives/ is skipped)
             A plain folder with no git (branch mode no-git, D-2026-12-18-no-git-mode) is linted the same way:
             its own STATE.md (and any STATE-*.md) at the folder root.
             --repo also checks that BACKLOG.md, when present, starts with a '# BACKLOG' title line.
  --strict   treat the shortness warnings below as violations (also WORKSTATION_STATE_LINT_STRICT=1)
Exit: 0 = OK (also when DIR has no STATE.md yet, or does not exist: note on stderr), 2 = violation.

Shortness warnings (D-2026-12-22-state-lint-short; warn mode first, so existing repos can be cleaned up): a line
over 300 characters; more than 2 entries under Next Single Step; any bracketed tag there except [NEXT] (such as
[OPEN] or [WAIT]: open or waiting items go to BACKLOG.md or the owner's question list); more than 3 items in
Latest_ADR; and, with --repo, a Last_Verified_SHA more than 10 trunk commits old. Printed as "WARN" lines; they
fail only with --strict.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import state_paths  # noqa: E402

MAX_LINES = 30
TITLE = "# STATE (max 30 lines, overwrite only)"
HEADER_KEYS = ("Repo:", "Branch:", "Last_Verified_SHA:", "Updated:")
SECTIONS = ("## Current Goal", "## Active Blocker", "## Next Single Step", "## Pointers")
SECTION_KEYS = {
    "## Current Goal": ("- Objective:", "- Spec_Ref:"),
    "## Active Blocker": ("- Status:", "- Detail:"),
    "## Pointers": ("- Branch_States:", "- Backlog:", "- Latest_ADR:"),
}
OPTIONAL_POINTER_KEYS = ("- Last_Cleanup:", "- Kept_Branches:", "- Question_Counter:")
POINTER_LINE = re.compile(r"^- [A-Za-z][A-Za-z0-9_]*:")
ALLOWED_TAG = "[NEXT]"
TAGS = ("[DONE]", "[NEXT]", "[TASK]", "[ADR]", "[RULE]", "[SOT]", "[BKLG]")
CARRIED = re.compile(r"\(carried\s+(\d+)\)", re.I)
STATUS = re.compile(r"^- Status:\s*(NONE|BLOCKED)\s*$")
UPDATED = re.compile(r"^Updated:\s*\d{4}-\d{2}-\d{2}\s+--\s+\S")
# The counter is one capital letter and one or two digits (A1 ... U16), no leading zero
# (D-2026-12-18-item-id-two-digits relaxes D-2026-11-25-question-ids for this STATE line only).
QUESTION_COUNTER = re.compile(r"^- Question_Counter:\s*[A-Z][1-9][0-9]?\s*$")
BACKLOG_TITLE = "# BACKLOG"
MAX_LINE_CHARS = 300
MAX_NEXT_ENTRIES = 2
MAX_LATEST_ADR = 3
MAX_SHA_AGE = 10
BRACKET_TAG = re.compile(r"^-\s*(\[[A-Z][A-Za-z_-]*\])")


def _sections(lines):
    found, current = {}, None
    for number, line in enumerate(lines, 1):
        if line.startswith("## "):
            current = line.strip()
            found.setdefault(current, [])
        elif current is not None:
            found[current].append((number, line))
    return found


def lint_text(text):
    problems = []
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        problems.append("has %d lines; the maximum is %d" % (len(lines), MAX_LINES))
    if not lines or lines[0].strip() != TITLE:
        problems.append("line 1 must be the title '%s'" % TITLE)
    head = [line.strip() for line in lines[1:]]
    for key in HEADER_KEYS:
        if not any(line.startswith(key) for line in head):
            problems.append("missing header '%s'" % key)
    if any(line.startswith("Updated:") for line in head) and not any(UPDATED.match(line) for line in head):
        problems.append("'Updated:' must read '<YYYY-MM-DD> -- <agent>'")
    sections = _sections(lines)
    for section in SECTIONS:
        if section not in sections:
            problems.append("missing section '%s'" % section)
    for section, keys in SECTION_KEYS.items():
        body = [line.strip() for _, line in sections.get(section, [])]
        for key in keys:
            if section in sections and not any(line.startswith(key) for line in body):
                problems.append("section '%s' is missing '%s'" % (section, key))
    allowed_pointers = SECTION_KEYS["## Pointers"] + OPTIONAL_POINTER_KEYS
    for number, line in sections.get("## Pointers", []):
        stripped = line.strip()
        if POINTER_LINE.match(stripped) and not stripped.startswith(allowed_pointers):
            problems.append("line %d: unknown Pointers line '%s' (allowed: %s)"
                            % (number, stripped.split(":")[0] + ":", ", ".join(k[2:] for k in allowed_pointers)))
        if stripped.startswith("- Question_Counter:") and not QUESTION_COUNTER.match(stripped):
            problems.append("line %d: '- Question_Counter:' must be one capital letter and one or two digits "
                            "(A1 ... A9, U16), no leading zero" % number)
    blocker = [line.strip() for _, line in sections.get("## Active Blocker", [])]
    status_lines = [line for line in blocker if line.startswith("- Status:")]
    if status_lines and not STATUS.match(status_lines[0]):
        problems.append("'- Status:' must be NONE or BLOCKED")
    if "## Next Single Step" in sections:
        steps = [line.strip() for _, line in sections["## Next Single Step"] if line.strip()]
        if not any(line.startswith("- " + ALLOWED_TAG) for line in steps):
            problems.append("'## Next Single Step' needs one '- [NEXT] ...' line")
    for number, line in enumerate(lines, 1):
        for tag in TAGS:
            if tag != ALLOWED_TAG and tag in line:
                problems.append("line %d: leftover tag %s (only %s is allowed in STATE)" % (number, tag, ALLOWED_TAG))
        for match in CARRIED.finditer(line):
            if int(match.group(1)) >= 2:
                problems.append("line %d: '(carried %s)': kept 2 runs, it must graduate or go to BACKLOG"
                                % (number, match.group(1)))
    return problems


def warn_text(text):
    """Shortness warnings (D-2026-12-22-state-lint-short): problems that fail only with --strict."""
    warnings = []
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        if len(line) > MAX_LINE_CHARS:
            warnings.append("line %d has %d characters; keep each line to %d (move detail to BACKLOG, DECISIONS "
                            "or the PR)" % (number, len(line), MAX_LINE_CHARS))
    sections = _sections(lines)
    entries = [(n, line.strip()) for n, line in sections.get("## Next Single Step", []) if line.strip().startswith("-")]
    if len(entries) > MAX_NEXT_ENTRIES:
        warnings.append("'## Next Single Step' has %d entries; keep at most %d (the one [NEXT] step)"
                        % (len(entries), MAX_NEXT_ENTRIES))
    for number, line in entries:
        m = BRACKET_TAG.match(line)
        if m and m.group(1) != ALLOWED_TAG:
            warnings.append("line %d: %s under Next Single Step; open or waiting items go to BACKLOG.md or the "
                            "owner's question list, never under Next Single Step" % (number, m.group(1)))
    for number, line in sections.get("## Pointers", []):
        stripped = line.strip()
        if stripped.startswith("- Latest_ADR:"):
            items = [i for i in re.split(r"[,;]", stripped.split(":", 1)[1]) if i.strip()]
            if len(items) > MAX_LATEST_ADR:
                warnings.append("line %d: Latest_ADR lists %d decisions; keep at most %d (the newest)"
                                % (number, len(items), MAX_LATEST_ADR))
    return warnings


def sha_age(folder, text):
    """Commits on the checked-out trunk line since Last_Verified_SHA, or None when git cannot tell."""
    m = re.search(r"^Last_Verified_SHA:\s*([0-9a-fA-F]{7,40})\s*$", text, re.M)
    if not m:
        return None
    try:
        out = subprocess.run(["git", "-C", str(folder), "rev-list", "--count", "--first-parent",
                              "%s..HEAD" % m.group(1)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip().isdigit():
        return None
    return int(out.stdout.strip())


def lint_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError as error:
        return ["cannot read: %s" % error]
    return lint_text(text)


def lint_backlog(path):
    """BACKLOG.md shape: its first line is a '# BACKLOG' title. Missing file: no problem (a note)."""
    try:
        first = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
    except OSError:
        return []
    if not first or not first[0].strip().startswith(BACKLOG_TITLE):
        return ["line 1 must be a '%s ...' title" % BACKLOG_TITLE]
    return []


def plain_folder(repo):
    """The folder itself when DIR is a plain folder with no git (no-git mode), else None."""
    folder = Path(repo)
    return folder.resolve() if folder.is_dir() else None


def project_files(folder):
    folder = Path(folder)
    return sorted(p for p in folder.glob("STATE*.md")
                  if p.is_file() and (p.name == state_paths.ROOT_STATE or p.name.startswith("STATE-")))


def _note(message):
    print("state_lint: NOTE: %s" % message, file=sys.stderr)


def main(argv=None):
    state_paths.configure_output()
    parser = argparse.ArgumentParser(description="Lint STATE files (schema v1).")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("file", nargs="?")
    target.add_argument("--repo")
    parser.add_argument("--strict", action="store_true",
                        help="treat the shortness warnings as violations (also WORKSTATION_STATE_LINT_STRICT=1)")
    args = parser.parse_args(argv)
    strict = args.strict or os.environ.get("WORKSTATION_STATE_LINT_STRICT", "") == "1"

    if args.file:
        files = [Path(args.file)]
    else:
        folder = state_paths.state_dir(args.repo)
        if folder is None:
            folder = plain_folder(args.repo)
            if folder is None:
                _note("no such folder: %s; nothing linted" % args.repo)
                return 0
            _note("not a git repo: %s; linting it as a plain folder (no-git mode)" % args.repo)
        if not state_paths.repo_migrated(folder):
            _note("no %s in %s (repo not migrated); nothing linted" % (state_paths.ROOT_STATE, folder))
            return 0
        files = project_files(folder)

    failed = 0
    if args.repo:
        backlog = folder / state_paths.BACKLOG
        if not backlog.is_file():
            _note("no %s in %s" % (state_paths.BACKLOG, folder))
        else:
            problems = lint_backlog(backlog)
            if problems:
                failed += 1
                for problem in problems:
                    print("%s: %s" % (backlog, problem))
    for path in files:
        problems = lint_file(path)
        try:
            text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            text = ""
        warnings = warn_text(text)
        if args.repo and path.name == state_paths.ROOT_STATE:
            age = sha_age(path.parent, text)
            if age is not None and age > MAX_SHA_AGE:
                warnings.append("Last_Verified_SHA is %d trunk commits old; re-verify and update it (more than %d)"
                                % (age, MAX_SHA_AGE))
        if strict:
            problems = problems + warnings
            warnings = []
        if problems:
            failed += 1
            for problem in problems:
                print("%s: %s" % (path, problem))
        for warning in warnings:
            print("%s: WARN %s" % (path, warning))
    if failed:
        print("state_lint: %d file(s) violate STATE schema v1" % failed)
        return 2
    print("state_lint: OK (%d file(s))" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
