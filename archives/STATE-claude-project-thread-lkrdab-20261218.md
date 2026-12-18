# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-lkrdab
Last_Verified_SHA: none
Updated: 2026-12-18 -- Claude (outstanding workstation fixes, parts 3-8)

## Current Goal
- Objective: Finish the outstanding workstation-core fixes from the owner's 2026-12-18 handoff: handoff blocks stand alone (part 3), throwaway temp repos may commit and push on main (part 4, owner pick a), the Cursor PR-opened reminder runs only after shell and create-PR calls (part 5), repo_profile prints full plugin paths (part 6), a custom memory store named straight by autoMemoryDirectory is accepted (part 7), the Python rules fallback reads hook input as UTF-8 (part 8). Part 9 checks all passed. Part 1 is PR 195; part 2 (paste prompt) follows on main after PRs 195 and 198 merge.
- Spec_Ref: DECISIONS.md D-2026-12-18-handoff-blocks-stand-alone, D-2026-12-18-custom-memory-store, D-2026-12-18-throwaway-repos

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge when CI is green, then build part 2 (paste prompt, D-2026-12-17-paste-prompt) on a fresh branch from main after PRs 195 and 198 merge.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-throwaway-repos
