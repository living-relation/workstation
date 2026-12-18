# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-yap53j
Last_Verified_SHA: 0403d91
Updated: 2026-12-18 -- Claude (branch sweep hook)

## Current Goal
- Objective: Owner's ask: automatic cleanup of merged branches and old worktrees, built into WS, without GitHub auto-delete (it would delete integration branches). SessionStart hook branch-sweep deletes merged branches (local + GitHub) and old clean worktrees; never kept or integration branches; lists the rest for the agent to ask about.
- Spec_Ref: DECISIONS.md D-2026-12-18-branch-sweep

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After merge: plugin copies update by themselves; dry-run the sweep on the PC repos (python hooks/branch-sweep.py run <repo> --dry-run) and confirm the old worktrees in the project repo are listed.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-branch-sweep
