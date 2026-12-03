# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: feat/git-safety-guard
Last_Verified_SHA: 3fea101
Updated: 2026-12-02 -- Claude (claude.ai chat via Desktop Commander)

## Current Goal
- Objective: A workstation-core hook blocks git commands that skip safety steps (no --no-verify, no force-push, no commits/pushes on main) and warns on non-ff pulls; hooks honor CLAUDE_CONFIG_DIR so a second account's config folder works.
- Spec_Ref: DECISIONS.md#d-2026-12-02-git-safety-guard

## Active Blocker
- Status: NONE
- Detail: PR #144 open; Windows suite green (235 py passed, PowerShell ALL PASS); waiting on CI (Linux) and owner review.

## Next Single Step
- [NEXT] Owner reviews and merges PR #144; then restart Claude Code on each PC so the plugin update loads.

## Follow-ups (not this branch)
- PR 2: drift checks in workstation/health/workstation-status.ps1, run by the existing scheduled maintenance task: plugin versions per config folder, hooks wired twice, broken junctions, git repos inside OneDrive, terminal vs Desktop-bundled Claude Code version.
- Second-account setup (owner PCs, outside the repo) is done: a personal config folder with its own plugins, launched with CLAUDE_CONFIG_DIR; owner still has to sign in once.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-02-git-safety-guard
