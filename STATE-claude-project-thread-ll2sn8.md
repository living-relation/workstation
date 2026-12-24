# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-ll2sn8
Last_Verified_SHA: 49c7483
Updated: 2026-12-23 -- Claude (the close-out check reads GitHub's answer right on Windows)

## Current Goal
- Objective: On Windows the close-out check never calls a finished PR unfinished because an answer could not be read; the other hooks and scripts read git and gh the same safe way.
- Spec_Ref: D-2026-12-23-utf8-output

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge this branch's PR after PR 271 and PR 272, in that order: merge main in, archive this file, rewrite the trunk STATE.md, wait for green checks, merge, close out, then update both PCs.

## Pointers
- Branch_States: handbuilt-cad has the same branch name with its own copy of the fix
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-23-utf8-output
