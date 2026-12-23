# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: living-relation/project-thread-8d0nsl
Last_Verified_SHA: 60e02cc
Updated: 2026-12-22 -- Claude (rule audit: hard stops for text-only rules)

## Current Goal
- Objective: Give the cheap text-only rules a hard stop: git init in a plain folder asks, the commit checks cannot be switched off, backup copies and HANDOFF files are refused at commit, and WS gets the file guard and secret scan on GitHub.
- Spec_Ref: DECISIONS.md (D-2026-12-22-guard-init-hooks-path, D-2026-12-22-leftover-files-step)

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge after WS PRs 233, 230, 232 and 234 (main chat's order), pull main in then, wait for every check, roll both PCs.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-22-leftover-files-step, D-2026-12-22-guard-init-hooks-path
