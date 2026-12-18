# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-98hjna
Last_Verified_SHA: 5fcb95f
Updated: 2026-12-18 -- Claude (no-clone PC setup, one plugin channel, Cursor refresh)

## Current Goal
- Objective: PC setup needs no clone and every part is optional; claude.ai sync is the only plugin channel (old command-line copy removed where safe); the plugin auto-update also keeps Cursor copies current.
- Spec_Ref: DECISIONS.md D-2026-12-18-one-plugin-channel, D-2026-12-18-cursor-copy-refresh, D-2026-12-18-no-clone-setup

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After merge: on each PC, git pull --ff-only in the toolkit clone (clone PCs keep their clone); run the cleanup part once to remove the extra command-line plugin copies; remove the old GitHub-added Cursor marketplace copies when the owner says yes.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-no-clone-setup
- Kept_Branches: none
- Last_Cleanup: 2026-12-09 @ pending (deep clean PR)
