# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-txgera
Last_Verified_SHA: 93e5a83
Updated: 2026-12-03 -- Claude Code

## Current Goal
- Objective: The git hook pack passes every other client hook through to the repo's own hooks (commit-msg, prepare-commit-msg, pre-push ...), so installing it never drops them (IAP O3a).
- Spec_Ref: DECISIONS.md#d-2026-12-03-hook-pass-through

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge when CI is green; then the work PC pulls workstation and installs the pack in the IAP clone.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-03-hook-pass-through
