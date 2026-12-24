# State git hooks

Per-repo git hooks for live state in the repo (decision 2026-11-22). They call the workstation state tools
(`scripts/state/`); they never reimplement them.

| Hook | Does |
|---|---|
| `pre-commit` | Blocks the commit when this branch's STATE file breaks STATE schema v1 (`state_lint.py`), when `VERIFIED.lock` exists and a locked file changed (`deliverable_lock.py verify`), when gitleaks finds a secret in the staged changes (see Secret scan below), or when the commit adds a backup copy or a HANDOFF file (see Leftover files below). |
| `post-checkout` | On a branch checkout, creates `STATE-<branch-slug>.md` if it is missing (`state_manager.py new-branch`). |
| `post-merge` | After `git merge <branch>` into the trunk (`main`, `master`, `trunk`, or the default named by `origin/HEAD`), removes the branch's untracked `TASK.md`, and warns (never edits) when a top-level `STATE-*.md` is on the trunk. In a Claude Code plugin repo (`.claude-plugin/marketplace.json`) it also reminds that installed plugin copies update by themselves and `/reload-plugins` applies them now. A merge into a stacking or feature branch does nothing. |

| `applypatch-msg`, `pre-applypatch`, `post-applypatch`, `pre-merge-commit`, `prepare-commit-msg`, `commit-msg`, `post-commit`, `pre-rebase`, `post-rewrite`, `pre-push`, `pre-auto-gc` | Pass-through only (identical files): run the repo's own hook of the same name and return its exit code, so moving `core.hooksPath` to the pack never drops a hook the repo already had (for example a `commit-msg` co-author line). `reference-transaction` and other per-ref or tool-specific hooks are not passed through. |

`pre-commit` also runs `sot_guard.py check --staged` when the repo has `.claude/sot.json`: a source of truth this commit changes must pass every check its entry lists, and a generated (derived) file may change only with its source, or after it on the same branch. A commit that touches neither runs no checks. The whole pull request is checked in the repo's CI.

No hook writes the root `STATE.md`. It changes in a PR: the coordinator's, or the PR's last commit, which
archives the branch file and rewrites `STATE.md` from it (pr-closeout step 6). The `state-fresh` CI check
blocks a code PR into the trunk that leaves it unchanged (D-2026-12-12-state-fresh-gate). Its
`Branch_States` line is generated (`state_manager.py branches`).

No hook archives a state file. The PR's last commit does that (`pr-closeout` step 6,
`state_manager.py archive-branch`), and the `state-files-gate` CI check blocks a PR that skips it.

`state-hook-lib.sh` is shared by the three. Each hook skips its state steps (and never fails) when the
repo is not migrated yet (no `STATE.md` at the worktree root), or the tools or Python 3.8+ are missing. Python is
looked for as python, `py -3`, then python3, in PATH folders outside `Microsoft\WindowsApps` first; each try has a
time limit (`WORKSTATION_PY_PROBE_SECS`, default 5 seconds), so a Microsoft Store placeholder that never answers
is skipped instead of hanging every commit, switch and pull. Then it
runs the repo's own hook of the same name, so the pack adds to a repo's hooks instead of replacing them:
from `workstation.chainHooksPath` when set, else from `<git-common-dir>/hooks` (the repo's `.git/hooks`,
so an existing setup there, such as the pre-commit framework, keeps running). An executable chained
hook runs directly with its own shebang; any other runs with `sh`. After that it runs the hook of the same name from
`workstation.toolHooksPath`, when set: another tool's folder that had taken `core.hooksPath` over (Cursor's dispatcher).
When such a tool calls the pack back, the pack does not repeat its own steps for that commit.
A hook that reads its input (`pre-push`) should be in only one of the two folders: the first one reads it all.

## Secret scan (gitleaks)

`pre-commit` runs `gitleaks git --pre-commit --staged --redact` on every commit, even in a repo that is not
migrated yet, and blocks the commit when it finds a secret. gitleaks reads the repo's `.gitleaks.toml` when it
has one. The binary is the first found of: `WORKSTATION_GITLEAKS` (a path, for tests), the repo's
`.tools/gitleaks(.exe)`, the pinned copy in the workstation clone that holds this pack (`<workstation>/.tools`,
put there by setup), then `gitleaks` on PATH. A version other than the repo's `.gitleaks-version` only warns.
gitleaks missing: the scan is skipped and the hook says so; it never fails for that. The scan is skipped
too when the repo's own chained `pre-commit` already runs gitleaks (for example `.githooks/pre-commit`
calling `scripts/run-gitleaks.sh`), so nothing is scanned twice (D-2026-12-15-hook-pack-gitleaks).

## Leftover files (backup copies and HANDOFF files)

`pre-commit` blocks a commit that adds, copies or renames in a backup copy (`*.bak`, `*.bak.*`, `*.backup`,
`*.orig`, `*~`, `name - Copy.ext`) or a HANDOFF file (`HANDOFF`, `HANDOFF*.md`, `HANDOFF*.txt`, anything under
a `handoffs/` folder), in every repo, migrated or not. Git is the backup, and the branch's STATE file is the
handoff. Files already in the repo are left alone. An exception is one path per line in `.guard-allow` at the
repo root, on the owner's yes (D-2026-12-22-leftover-files-step).

## Install in one repo

In a repo that uses the state template this happens by itself at the next session start, on a PC set up with this plugin
and in cloud sessions (`hooks/cloud-git-hooks.py`, D-2026-12-23-git-checks-on-pcs). By hand, for any other repo, run in
the repo. `<workstation>` is your workstation clone.

```sh
# Where the state tools are (needed when the hooks are copied, optional when hooksPath points here).
git config workstation.stateTools "<workstation>/scripts/state"

# Repo already has its own hooks folder (for example .githooks): keep it, chain to it.
git config workstation.chainHooksPath "$(git config --get core.hooksPath)"

# Point git at the pack.
git config core.hooksPath "<workstation>/hooks/git"
```

A repo with no `core.hooksPath` skips the chain line; its `.git/hooks` are chained by default. To undo, set `core.hooksPath` back to the value
saved in `workstation.chainHooksPath` (or unset it) and unset the two `workstation.*` keys.

Copy instead of pointing: copy the four files into the repo's hooks folder only when that folder has no
hooks of the same name; otherwise use the chain setup above. Never bypass a hook with `--no-verify`.

## Settings

- `git config workstation.stateDir <relative path>` (or env `WORKSTATION_STATE_DIR`) puts the state folder in a subfolder of the repo, for a shared repo whose root belongs to someone else (D-2026-12-02-state-subfolder). Every hook and state tool then reads and writes `STATE.md`, `STATE-<slug>.md`, `BACKLOG.md` and `archives/` there. `VERIFIED.lock` and `.claude/sot.json` stay at the repo root.
- `git config workstation.trunk <branch>` (or env `WORKSTATION_TRUNK`, else `base_branch` in `repo-profile.json`) names a trunk that is not `main`, `master` or `trunk`, for example a shared repo whose working trunk is `dev`. The hooks and state tools then use `STATE.md` there and never make a `STATE-dev.md` (D-2026-12-12-state-fresh-gate).
- `git config workstation.stateLint warn` lets a commit through with a bad STATE file (problems are still printed). The default blocks.
- `WORKSTATION_STATE_TOOLS` overrides `workstation.stateTools`; `WORKSTATION_MEMORY_STORE` overrides the store (both used by the tests).

Tests: `powershell -NoProfile -File hooks/tests/test-state-git-hooks.ps1`.
