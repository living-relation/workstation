# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/project-thread-we0kps
Last_Verified_SHA: 4f90038
Updated: 2026-12-20 -- Claude (session-scan worker)

## Current Goal
- Objective: Every workstation-core skill follows the Agent Skills spec and its guides: valid frontmatter, user-word descriptions (doctor and pc-setup say where they stop), one plugin path style (${CLAUDE_PLUGIN_ROOT}/... with a fallback line), bodies under 5,000 tokens with detail in side files, verified gotchas, near-miss trigger and output evals, and scripts/check_skills.py in CI (skills-ref 0.1.1 pinned). Wrappers in commands/ copy each description. session-start's fixed checks run as one bundled read-only script (skills/session-start/scripts/session_scan.py).
- Spec_Ref: DECISIONS.md D-2026-12-20-skills-spec

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Coordinator: review the branch (commits from bb4369b, incl. the session_scan.py script), push, open the PR and run pr-closeout. PowerShell tests, a Windows run of session_scan.py and the live trigger-rate run were not run here (no pwsh, no Windows, no signed-in CLI).

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-20-skills-spec
