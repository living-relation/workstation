# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: living-relation/project-thread-8d0nsl
Last_Verified_SHA: 9cbdb1d
Updated: 2026-12-23 -- Claude (the pull request guard stops a session only for pull requests it opened or pushed to)

## Current Goal
- Objective: Fix a report from another project: at the end of a turn the guard told a session in the projects root that it owned pull requests of repos it never touched. The stop now counts only pull requests the session opened or pushed to, and a draft is not stopped for a moved base.
- Spec_Ref: DECISIONS.md D-2026-12-23-guard-own-prs-only

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge this pull request when every check has passed on the current base, delete the branch, run the close-out check, and report the link and what was tested to the project main chat.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-23-guard-own-prs-only
