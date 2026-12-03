# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: feat/drift-checks
Last_Verified_SHA: 6e28419
Updated: 2026-12-03 -- Claude Code

## Current Goal
- Objective: Read-only weekly drift checks (plugin versions per config folder, doubled hooks, broken links, git in OneDrive, terminal vs Desktop Claude Code version) run by the Workstation-PruneCaches task; result in drift.json plus a SessionStart banner; Drift section in the Health check.
- Spec_Ref: DECISIONS.md#d-2026-12-03-drift-checks

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Owner reviews and merges the PR; then on each PC: ff-only pull workstation, update plugins, run install.ps1, restart Claude Code (BACKLOG 2026-12-03).

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-03-drift-checks
