# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: chore/no-install-backups-auto-prune
Last_Verified_SHA: none
Updated: 2026-11-28 -- Claude Code (cloud session)

## Current Goal
- Objective: Install and uninstall keep no backups; a weekly Workstation-PruneCaches task prunes uv, npm and log caches by age; Health check shows cache sizes; rules allow scheduled maintenance.
- Spec_Ref: DECISIONS.md#d-2026-11-28-maintenance-auto-prune

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Owner review of the PR; after merge on each PC: git pull --ff-only, then install.ps1 to register the task.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-11-28-maintenance-auto-prune
