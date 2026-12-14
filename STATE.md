# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: main
Last_Verified_SHA: 27f2167
Updated: 2026-12-14 -- Claude (two markers, doctor)

## Current Goal
- Objective: Shared rules, skills, hooks and state templates for every repo (workstation-core plugin), plus the PC tools in workstation/. Live state stays in each repo; trunk STATE moves with every merge (state-fresh gate). Plugin, PC setup and Repo files each say when they are behind (TEMPLATE-ID, SETUP-ID, doctor).
- Spec_Ref: DECISIONS.md

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] On each PC run install.cmd once (writes the PC setup stamp, then the session-start notice goes quiet); build the same markers and doctor in handbuilt-cad. Then roll state-fresh into the other state-template repos (BACKLOG.md 2026-12-12), then the PC catch-up line (BACKLOG.md 2026-12-09).

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-14-two-markers
- Kept_Branches: none
- Last_Cleanup: 2026-12-09 @ pending (deep clean PR)
