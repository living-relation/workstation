# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: main
Last_Verified_SHA: 0403d91
Updated: 2026-12-18 -- Claude (merge only after every check passes; sweep only the owner's branches past a trigger; mode footer)

## Current Goal
- Objective: Shared rules, skills, hooks and state templates for every repo (workstation-core plugin), plus the PC tools in workstation/. Live state stays in each repo; trunk STATE moves with every merge (state-fresh gate). Plugin, PC setup and Repo files each say when they are behind (TEMPLATE-ID, SETUP-ID, doctor). The autopilot profile ships with the plugin (rung 1). A Desktop Commander sign-in link can open in a per-PC Chrome profile, including a folder name that contains a space (optional chrome-profiles.json). The git hook pack's pre-commit scans staged changes with gitleaks (skips with a note when gitleaks is missing). On a PC, a SessionStart hook updates stale plugin copies (every config and scope) in the background, and the Cursor copy refreshes itself from main. Every session starts watching each PR it opens (pr-watch rule). The context handoff fires on 1M-context models (400K compaction window) and on huge transcripts; hooks read UTF-8 paths. Every report to the owner is in plain words, no code jargon (plain-reporting rule). Guards read commands as words and memory-link-guard never deletes a note. A plain folder with no git gets checked state files (branch mode no-git); the STATE question counter takes one or two digits; every paste text tells Claude to use workstation-core (hookless texts also carry PR-watch, plain reporting and plugin problems; the paste helper prints the setup checklist); the Cursor copy skips stray clone folders. A SessionStart hook (branch-sweep) deletes merged branches and old clean worktrees by itself and never touches kept or integration branches (PCs only; silent in cloud sessions). Throwaway test repos under the temp folder with no remote may commit and push on main; a memory store named straight by autoMemoryDirectory is accepted; every plugin-problem handoff stands alone with a Check per part. PC setup needs no clone: install.ps1 runs from the plugin copy (pc-setup skill, Workstation setup shortcut, INSTALL.md one-liner) into %LOCALAPPDATA%\Workstation\package, every part optional; a clone PC keeps its clone; claude.ai sync is the only plugin channel (cleanup part removes the extra command-line copy). Merge only after every check finished and passed (the guard blocks a PR whose CI never started); the branch sweep deletes only branches of the owner's accounts (branch_owners), once more than two merged ones wait (sweep_trigger); every session start prints the repo's branch mode and replies end with "Mode: ...".
- Spec_Ref: DECISIONS.md D-2026-12-18-merge-after-all-checks, D-2026-12-18-sweep-owners-trigger, D-2026-12-18-mode-footer, D-2026-12-18-branch-sweep, D-2026-12-18-one-plugin-channel, D-2026-12-18-no-clone-setup

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] On each PC set `git config --global workstation.branchOwners` to the owner's accounts and add the clean-up options to each repo (`repo_profile.py cleanup --default` in its next PR). Build the paste prompt (third marker, D-2026-12-17-paste-prompt; owner's 2026-12-18 handoff part 2) now that PR 198 is in. Re-paste the paste texts on each account, project, cloud environment and PC (install prints the checklist; instructions/README.md). On each PC: git pull --ff-only in the toolkit clone, then the pc-setup skill with part cleanup once (removes the extra command-line plugin copies); remove the old GitHub-added Cursor marketplace copies when the owner says yes. Autopilot Phase 0 audit of the spark CAD module (a module inside Internal App Platform), then pilot issue-run there at rung 1 (BACKLOG.md 2026-12-14); add the shipped autopilot block to each state-template repo in its next refresh PR (doctor shows MISSING); roll state-fresh into the other state-template repos (BACKLOG.md 2026-12-12); PC catch-up (BACKLOG.md 2026-12-09 line). Optional on each PC: chrome-profiles.json so a Desktop Commander sign-in opens in that account's Chrome profile (README; BACKLOG.md 2026-12-15). Retry the work sign-in after this quoting fix is on main; delete the empty Chrome folder named Profile if it is still there.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-mode-footer
- Kept_Branches: none
- Last_Cleanup: 2026-12-09 @ pending (deep clean PR)
