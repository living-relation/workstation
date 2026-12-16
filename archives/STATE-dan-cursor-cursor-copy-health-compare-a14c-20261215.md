# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: dan_cursor/cursor-copy-health-compare-a14c
Last_Verified_SHA: 02d3bb8
Updated: 2026-12-15 -- Grok (Cursor copy check hashes every file the copier copies)

## Current Goal
- Objective: Shared rules, skills, hooks and state templates for every repo (workstation-core plugin), plus the PC tools in workstation/. Live state stays in each repo; trunk STATE moves with every merge (state-fresh gate). Plugin, PC setup and Repo files each say when they are behind (TEMPLATE-ID, SETUP-ID, doctor). The autopilot profile ships with the plugin (rung 1). A Desktop Commander sign-in link can open in a per-PC Chrome profile, including a folder name that contains a space (optional chrome-profiles.json).
- Spec_Ref: DECISIONS.md D-2026-12-15-dc-chrome-profile-spaces

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] On each PC run install.cmd once (writes the PC setup stamp). Autopilot Phase 0 audit of the spark CAD module (a module inside Internal App Platform), then pilot issue-run there at rung 1 (BACKLOG.md 2026-12-14); add the shipped autopilot block to each state-template repo in its next refresh PR (doctor shows MISSING); roll state-fresh into the other state-template repos (BACKLOG.md 2026-12-12); PC catch-up (BACKLOG.md 2026-12-09 line). Optional on each PC: chrome-profiles.json so a Desktop Commander sign-in opens in that account's Chrome profile (README; BACKLOG.md 2026-12-15). Retry the work sign-in after this quoting fix is on main; delete the empty Chrome folder named Profile if it is still there.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-15-cursor-copy-full-compare
- Kept_Branches: none
- Last_Cleanup: 2026-12-09 @ pending (deep clean PR)
