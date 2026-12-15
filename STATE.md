# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: main
Last_Verified_SHA: 6fa4ea1
Updated: 2026-12-15 -- Claude (report plugin problems, don't fix; repo stamped + autopilot block from main)

## Current Goal
- Objective: Shared rules, skills, hooks and state templates for every repo (workstation-core plugin), plus the PC tools in workstation/. Live state stays in each repo; trunk STATE moves with every merge (state-fresh gate). Plugin, PC setup and Repo files each say when they are behind (TEMPLATE-ID, SETUP-ID, doctor). The autopilot profile ships with the plugin (rung 1).
- Spec_Ref: DECISIONS.md

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] On each PC run install.cmd once (writes the PC setup stamp). Autopilot Phase 0 audit of the spark CAD module (a module inside Internal App Platform), then pilot issue-run there at rung 1 (BACKLOG.md 2026-12-14); add the shipped autopilot block to each state-template repo in its next refresh PR (doctor shows MISSING); roll state-fresh into the other state-template repos (BACKLOG.md 2026-12-12); PC catch-up (BACKLOG.md 2026-12-09 line).

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-15-plugin-problems-report
- Kept_Branches: none
- Last_Cleanup: 2026-12-09 @ pending (deep clean PR)
