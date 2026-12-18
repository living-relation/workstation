# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-a73r50
Last_Verified_SHA: none
Updated: 2026-12-18 -- Claude (branch sweep keeps reused branches)

## Current Goal
- Objective: The branch sweep never deletes a branch that two or more merged pull requests came from (a reused, long-lived branch); it lists it for the owner. Local deletes no longer fail on branches already in the remote base.
- Spec_Ref: DECISIONS.md D-2026-12-18-sweep-reused-branches

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After merge: update both PCs; turn the sweep back on in the work PC's company app clone once its long-lived branch is in keep_branches.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-sweep-reused-branches
