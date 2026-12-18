# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: main
Last_Verified_SHA: 0403d91
Updated: 2026-12-18 -- Claude (context/ folder rename, PC hook leftovers gone); also on main: Cursor copy refresh, branch sweep hook

## Current Goal
- Objective: Shared rules, skills, hooks and state templates for every repo (workstation-core plugin), plus the PC tools in workstation/. Live state stays in each repo; trunk STATE moves with every merge (state-fresh gate). Plugin, PC setup and Repo files each say when they are behind (TEMPLATE-ID, SETUP-ID, doctor). The autopilot profile ships with the plugin (rung 1). A Desktop Commander sign-in link can open in a per-PC Chrome profile, including a folder name that contains a space (optional chrome-profiles.json). The git hook pack's pre-commit scans staged changes with gitleaks (skips with a note when gitleaks is missing). On a PC, a SessionStart hook updates stale plugin copies (every config and scope) in the background, and the Cursor copy refreshes itself from main. Every session starts watching each PR it opens (pr-watch rule). The context handoff fires on 1M-context models (400K compaction window) and on huge transcripts; hooks read UTF-8 paths. Every report to the owner is in plain words, no code jargon (plain-reporting rule). Guards read commands as words and memory-link-guard never deletes a note. A plain folder with no git gets checked state files (branch mode no-git); the STATE question counter takes one or two digits; every paste text tells Claude to use workstation-core; the Cursor copy skips stray clone folders. A SessionStart hook (branch-sweep) deletes merged branches and old clean worktrees by itself and never touches kept or integration branches. The 80% context hooks live in `context/` (was `handoff/`); no PC has hand-wired hook copies left.
- Spec_Ref: DECISIONS.md D-2026-12-18-no-git-mode, D-2026-12-18-cursor-copy-refresh, D-2026-12-18-branch-sweep, D-2026-12-18-context-folder

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Re-paste the four paste texts (instructions/README.md table) on each account, project and cloud environment. On each PC run install.cmd once (writes the PC setup stamp). Autopilot Phase 0 audit of the spark CAD module (a module inside Internal App Platform), then pilot issue-run there at rung 1 (BACKLOG.md 2026-12-14); add the shipped autopilot block to each state-template repo in its next refresh PR (doctor shows MISSING); roll state-fresh into the other state-template repos (BACKLOG.md 2026-12-12); PC catch-up (BACKLOG.md 2026-12-09 line). Optional on each PC: chrome-profiles.json so a Desktop Commander sign-in opens in that account's Chrome profile (README; BACKLOG.md 2026-12-15). Retry the work sign-in after this quoting fix is on main; delete the empty Chrome folder named Profile if it is still there.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-context-folder
- Kept_Branches: none
- Last_Cleanup: 2026-12-18 @ bea4811 (PC hook leftovers, handoff/ rename)
