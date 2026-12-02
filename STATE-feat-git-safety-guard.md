# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: feat/git-safety-guard
Last_Verified_SHA: none
Updated: 2026-12-02 -- Claude (claude.ai chat via Desktop Commander)

## Current Goal
- Objective: A workstation-core hook blocks git commands that skip safety steps (no --no-verify, no force-push, no commits/pushes on main) and warns on non-ff pulls; hooks honor CLAUDE_CONFIG_DIR so a second account's config folder works.
- Spec_Ref: DECISIONS.md#d-2026-12-02-git-safety-guard

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Full suite green on Windows (local) and Linux (CI), then owner reviews the PR. After merge: plugin auto-updates on claude.ai; restart Claude Code on each PC.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-02-git-safety-guard
