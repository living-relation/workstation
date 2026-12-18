# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-a73r50
Last_Verified_SHA: none
Updated: 2026-12-18 -- Claude (merge-after-all-checks, sweep owners and trigger, mode footer)

## Current Goal
- Objective: Merge only after every check finished and passed (guard blocks CI that never started, names stuck checks); branch sweep deletes only the owner's accounts' branches, once more than two merged ones wait; per-mode clean-up options in repo-profile.json; every session start prints the repo's branch mode and every reply ends with "Mode: ...".
- Spec_Ref: DECISIONS.md D-2026-12-18-merge-after-all-checks, D-2026-12-18-sweep-owners-trigger, D-2026-12-18-mode-footer

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After merge: on each PC set git config --global workstation.branchOwners to the owner's accounts, update plugin copies, and run the branch sweep.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-mode-footer
