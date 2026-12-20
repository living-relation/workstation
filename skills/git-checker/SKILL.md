---
name: git-checker
description: >-
  Use to check whether local clones of the user's repos match origin/main ("are my repos in sync?", "anything
  unpushed?"): branch, ahead/behind, uncommitted files, stashes, worktrees. Read-only; suggests fixes only.
---
# Git checker

**In one line:** fetch, look, report. Never change a repo.

## When to use
Any project folder, on any OS. Also reports untracked files, unmerged branches, missing upstreams, and stale generated outputs. Read-only: only `git fetch`. Suggests fixes, never applies them. Also holds the warn-only PR graduation-check hook templates (`hooks/`).

Works in Grok, Claude Code and Cursor. session-start runs it as its health check. Run alone, it only reports and may suggest `repo-cleanup` or `safe-repo-preflight`.

## Gotchas
- On Windows, read `git` and `gh` output as UTF-8: the default code page cannot read pull request titles with emoji (this plugin's branch-sweep hook does the same).
- On Windows, git prints `C:/...` paths with forward slashes. Compare worktrees as paths, not as strings.
- `git status` rewrites a worktree's index file, so the index's change time is not "last used". Use the worktree's `HEAD` and `logs/HEAD` instead.
- Windows PowerShell 5.1 with `$ErrorActionPreference = 'Stop'` turns git's stderr (from `2>&1`) into a stopping error. Set it to `Continue` around native git calls.

## Hard rules
- **Read-only.** The only network/write command allowed is `git fetch --prune`
  (it only updates remote-tracking refs). Never `pull`, `reset`, `checkout`,
  `switch`, `merge`, `rebase`, `stash pop/drop`, `clean`, `branch -d`,
  `worktree remove/prune`, or `push`.
- **Follow `safe-repo-preflight`.** Any fix you suggest goes through that
  skill: the repo's AGENTS.md, decisions, CONTRIBUTING.md, hooks, and CI first, a branch, a PR, no force-push, no
  `--no-verify`.
- **Suggest, never fix.** Each problem gets a suggested command in the report.
  The user (or a later, approved session) runs it.
- **Never read or print secrets.** Show file *names* only, never contents.
- **Line endings don't count.** CRLF-only differences are not "dirty"
  (`core.autocrlf` is ignored per-command via `git -c`, and diffs use
  `--ignore-cr-at-eol`).

---

## Inputs
| Input | Meaning | Default |
|---|---|---|
| `Roots` | list of folders that hold repo clones | ask the user / read from their notes or memory |
| `Depth` | how deep to look for `.git` under each root | 2 |
| `MainBranch` | branch to compare against | `origin/HEAD`, else `main` |
| `NoFetch` | skip `git fetch` (offline) | off |

Machine-specific roots live in the user's memory or notes, not in this skill.

---

## Steps
1. **Pick the script.** PowerShell: `git-checker.ps1`. bash (Linux/macOS/WSL):
   `git-checker.sh`. If one machine has two environments (e.g. Windows + WSL),
   run each on its own roots; don't scan the other side's mounted drive.
2. **Run it** with the roots:
   ```powershell
   pwsh -File git-checker.ps1 -Roots 'D:\code','E:\work'
   ```
   ```bash
   bash git-checker.sh ~/code ~/work
   ```
3. **Read the table.** One row per repo (columns below).
4. **Give the verdict list** exactly as printed, then for each non-OK repo one
   suggested fix (see table). Do not run them.
5. If `fetch` fails (no network, no auth), say so for that repo, mark the
   ahead/behind as `?` and continue. Don't start a sign-in.

---

## Columns
| Column | Command (read-only) |
|---|---|
| Branch | `git branch --show-current` (`(detached)` if empty) |
| Ahead/Behind | `git rev-list --left-right --count HEAD...origin/main` |
| Dirty | `git -c core.autocrlf=true status --porcelain` tracked lines, rechecked with `git diff --ignore-cr-at-eol --quiet` |
| Untracked | `git status --porcelain` `??` count |
| Stash | `git stash list` count |
| Unmerged | `git branch --no-merged origin/main` count, excluding main itself |
| Worktrees | `git worktree list` count minus 1 |
| Fetch | `ok` / `FAIL` / `skip` (`-NoFetch`) |
| Upstream | `git for-each-ref --format=%(upstream:short) refs/heads/<branch>`; `NONE` if missing |

## Verdicts (first match wins)
| Verdict | When | Suggested fix (not run) |
|---|---|---|
| **DIRTY** | uncommitted changes, untracked files or stashes | review; commit on a branch + PR, or stash/discard by hand |
| **NO-REMOTE** | no `origin`, or no `origin/<main>` ref | check `git remote -v` and the default branch name |
| **WORKTREE** | the folder is a git worktree (`.git` is a *file* whose git-dir differs from the common dir). Shown as `repo@worktree`, never as its own project | finish its branch via PR; after merge `git worktree remove` by hand |
| **OFF-MAIN** | not on main (or detached), or no upstream | finish the branch via PR; `git switch main` when clean; `git branch -u origin/<branch>` |
| **UNKNOWN** | fetch failed, so ahead/behind can't be trusted | check network/auth, re-run |
| **DIVERGED** | on main, ahead > 0 **and** behind > 0 | move local commits to a branch + PR, then reset main by hand |
| **AHEAD** | on main, unpushed commits only | move them to a branch + PR; don't push to main |
| **BEHIND** | on main, behind only | `git pull --ff-only` |
| **OK** | on main, 0/0, clean, upstream set | nothing |

A failed fetch shows as `FAIL` in the **Fetch** column (`ok` / `FAIL` / `skip`)
and the verdict becomes **UNKNOWN** (never OK/AHEAD/BEHIND/DIVERGED), since
ahead/behind is against a possibly stale `origin/main`.

**Worktrees.** A worktree's `.git` is a file
(`gitdir: <repo>/.git/worktrees/<name>`). Treat the folder before `.git/worktrees/`
as the project: label the row `repo@worktree`, don't count nested worktrees
(e.g. `.claude/worktrees/x/`, `.worktrees/x/`) as untracked files in the parent,
and flag *prunable* worktrees (registered, folder gone) on the parent row.
Submodules also have a `.git` file but are plain repos (git-dir equals common dir).

Every non-main branch (merged and unmerged), extra and prunable worktrees, and stashes are listed as notes even when
the verdict is OK/BEHIND, so nothing is hidden.

---

## Optional checks: deployed copies, automation registry, generated outputs
Read [references/optional-checks.md](references/optional-checks.md) when the user's notes list deployed files or generator/output pairs, or the repo has `automation.yml` (or session-start asks for these checks). It has the `LINK`/`MATCH`/`DRIFT`/`MISSING` lines, the `automation.yml` format (template `hooks/automation.example.yml`) and `hooks/registry-check.py` with its flags (STALE-OUTPUT, ORPHAN-SCRIPT, UNDECLARED-OUTPUT, DUPLICATE-OUTPUT), and the by-commit-date `FRESH`/`STALE-OUTPUT` check. All read-only: never copy, relink or regenerate.

---

## Output format
```
Repo        Branch   A/B   Dirty Untr Stash Unmrg WT Fetch Upstream
proj-a      main     0/3   0     0    0     2     1  ok    origin/main
app-x       feat/y   2/0   4     1    1     0     0  FAIL  NONE

proj-a  BEHIND   — 3 behind origin/main. Suggest: git pull --ff-only (after safe-repo-preflight)
app-x   DIRTY    — 4 changed, 1 untracked, 1 stash. Suggest: review, commit on a branch + PR
```
Keep it to the table plus one line per repo. No extra prose.

---

## PR hook (templates in `hooks/`, installed only on the user's yes via session-start)
Read [references/pr-hook.md](references/pr-hook.md) when session-start asks the hook question, or when installing, switching or removing the hook. It has the templates (`state-check.sh`, `state-files-gate`, `state-fresh`, template drift) and the **Install question**, shown every time, word for word. On no: add `Hook: declined <date>` to the session-start note. Never re-ask in the same session.
