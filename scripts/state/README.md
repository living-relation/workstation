# State tools

Shared tools for live state in each repo (decision 2026-11-22: `STATE.md`, `STATE-<slug>.md`, `BACKLOG.md` and `archives/` at the worktree root; the memory store keeps notes only). Python 3, standard library only. Run each with `--help` for its options.

- `state_paths.py`: resolves the store root and the project's notes folder (`notes_dir`; a worktree uses its main repo's name), the state folder (`state_dir`: the worktree root, or the subfolder named by env `WORKSTATION_STATE_DIR` or `git config workstation.stateDir`, a relative path inside the repo; `state_subdir` is that relative path; D-2026-12-02-state-subfolder), whether the repo is migrated (`state_ready`: the state folder has `STATE.md`) and the branch's STATE file. It also gives the live branch mode (D-2026-12-22-live-branch-mode): `live_profile` takes this checkout's `repo-profile.json` unless the remote trunk saved a different mode that this branch has not changed since it split off (then the trunk wins); `--fetch` refreshes the trunk refs first, at most every 10 minutes per clone. `state_paths.py --modes [--fetch] [--json]` prints the mode of the repo at `--repo`, or of the set-up clones one level below it (a cloud or project session's start folder), and the `Mode:` line every reply ends with (`folder_modes`, `mode_footer`).
- `state_lint.py`: checks STATE files against schema v1 (30 lines, headers, only `[NEXT]`, the `(carried N)` rule); `FILE` or `--repo DIR` (root `STATE.md` and `STATE-*.md`; `archives/` skipped); exit 2 on a violation, 0 with a note when the repo is not migrated yet.
- `state_manager.py`: `init`, `verify`, `branches`, `new-branch` and `archive-branch` for STATE.md, STATE-<slug>.md, BACKLOG.md and archives/ at the repo root. `branches` finds every branch's state: `git fetch --prune`, then `git show origin/<branch>:STATE-<slug>.md`, plus each `git worktree list` path for unpushed work (`--no-fetch` skips the fetch, `--show` prints each file). `archive-branch` runs `git mv STATE-<slug>.md archives/STATE-<slug>-<YYYYMMDD>.md` and stages it (commit it as the PR's last commit). `verify` flags a top-level `STATE-*.md` on the trunk. Only `init` writes the root STATE.md (and never overwrites it; its `Branch:` is the repo's default branch from `origin/HEAD`, else the current branch); `branches` prints its generated `Branch_States` line.
- `deliverable_lock.py`: `lock`, `verify` and `unlock <path> --owner-phrase "<owner's words>"` for `VERIFIED.lock` (path to sha256, plus a dated `_history`) at the repo root. No token is printed or stored; the PreToolUse guard asks the owner before any unlock. `lock` refuses a path already locked with a different hash: unlock first.
- `rules_sync.py`: writes `.cursor/rules/<name>.mdc` from `.claude/rules/<name>.md`; `--check` fails on drift. A hand-made `.mdc` (no generated header) is never overwritten: it is a conflict (exit 2). No `.claude/rules` and no generated `.mdc`: exit 0 with a note.
- `sot_guard.py`: the source-of-truth registry `.claude/sot.json` (below). `match <path>` (JSON, for the hooks), `after-edit <path>` (fast checks, changed CSV cells vs HEAD; exit 2 on a failure or a hand-edited derived file), `check [--base REF]` (the full check, for CI: every check of each SoT changed since the merge-base, plus staged, unstaged and untracked files; exit 2), `check --staged` (the same for the files of one commit; the git pre-commit gate), `lint-registry` (warnings; exit 2 only on an invalid registry). No registry: exit 0.
- `move_integrity.py`: reports lines lost in a document move (exit 2), accepting proposal tags and `[DONE]` lines found in git history (searched without their leading tag).

## STATE schema v1: Pointers

Required: `- Branch_States:`, `- Backlog:`, `- Latest_ADR:`. Optional, root STATE only: `- Last_Cleanup: <date> @ <commit>` (repo-cleanup), `- Kept_Branches: <name> (<date>)` (repo-cleanup), `- Question_Counter: <last ID>` (coordinator-kit). Any other `- Key:` line in Pointers is a violation.

## Source-of-truth registry: `.claude/sot.json`

Agents write and keep sources of truth (SoT), only with the owner's explicit yes; checks prove each edit. Plain JSON (stdlib, and PowerShell reads it natively), committed in the repo:

```json
{
  "entries": [
    {
      "name": "wirelist",
      "paths": ["data/master.csv"],
      "checks": [{"run": "python tools/check_wiring.py", "fast": true}, "python tools/check_all.py"],
      "regenerate": ["python tools/build_lists.py"],
      "derived": ["data/generated/**"],
      "report": "cells"
    }
  ]
}
```

- `paths` (required): repo-relative globs of the SoT files (`*` and `?` stay in one folder, `**` crosses folders, a trailing `/` means the folder; case-insensitive).
- `checks`: commands that must pass, run from the repo root. A string, or `{"run", "fast"}`; `fast: true` checks also run right after each edit.
- `regenerate`: commands that rebuild the derived files.
- `derived`: globs of generated files. They are never edited by hand: a warning after the edit, a failure in `check` unless the entry's SoT changed too.
- `timeout`: seconds each check of this entry may take (default 600). A PC or session with an older copy of the plugin calls the registry invalid until it is updated.
- `report`: `cells` (CSV: each changed cell, by row and header), `lines`, or `none` (default).
- `name`: optional label (default: the first path).

Where it runs: `protected-files-guard` asks (Claude) or warns (Cursor) before a SoT edit and names the checks; `sot-after-edit` runs `after-edit` and hands the result to the agent; the git pre-commit pack runs `check --staged` (a commit that leaves a source alone is never held up by it, also when the source changed earlier on the branch or on the integration branch; D-2026-12-23-sot-check-per-commit); the repo's CI runs the same checks over the whole pull request, as its own test step or with `check --base origin/<base>`; `lint-registry` runs in iterative-cleaning; state-init adds entries.

Tests: `python -m unittest discover scripts/state/tests`
