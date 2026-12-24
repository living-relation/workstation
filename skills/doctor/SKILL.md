---
name: doctor
description: >-
  Use when the user asks whether this plugin, a repo's template files (state files, autopilot block) or this
  PC's setup is up to date or missing something ("am I current?", "is anything behind?", "are my pasted
  settings texts the latest?"), or after a "behind" notice. Covers this plugin's rules, hooks and repo files,
  not app or CAD setup. One read-only table, then offers the fix.
---
# Doctor

**In one line:** answer "is everything current?" with one table, then offer the fix. It changes nothing by itself.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

The layers (D-2026-12-14-two-markers):
- **Plugin**: the workstation-core copy from claude.ai. It updates itself.
- **Repo files**: what state-init copied into this repo (CI scripts, rules, AGENTS block). Compared by `TEMPLATE-ID`.
- **Autopilot** (part of the repo files): the `autopilot` block in `repo-profile.json` that the plugin ships (rung 3; D-2026-12-18-merge-without-asking). MISSING when the repo has none.
- **PC setup**: what the workstation-core:pc-setup skill (or the Workstation setup shortcut) set up on this computer (once per PC, not per repo). Compared by `SETUP-ID`. No clone needed.
- **Paste texts**: the instruction texts the owner pastes by hand (account Instructions, Project instructions, Code personal instructions, cloud Setup script, Cursor User Rules). Compared by `PASTE-ID.json` against what the owner confirmed pasting on this PC (D-2026-12-17-paste-prompt). OK or BEHIND, with the file list.

A broken plugin piece found while using it elsewhere is reported, not fixed: the block format and rules are in [references/plugin-problems.md](references/plugin-problems.md) (short form in the one-page rules printed each session start).

## Steps
1. Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py --repo .`. Show the table as it is.
2. If it says "Up to date", stop.
3. If not, offer each fix in plain words and ask once. Never apply without the user's yes, except the repo-files refresh and the PC setup re-run:
   - **Repo files behind:** no question (D-2026-12-22-auto-template-refresh): branch, run the state-init refresh (its plan goes in the PR, then `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py . --apply` copies only the BEHIND files and keeps EDITED ones, which were changed in the repo; D-2026-12-22-refresh-keeps-hand-edits), `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo .`, open a PR (safe-repo-preflight).
   - **Autopilot missing:** on a branch, `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo . --default`, check the commands it found, open a PR. Can ride in the same PR as a repo-files refresh.
   - **PC setup behind:** no question (D-2026-12-23-auto-pc-setup): step 0 of the workstation-core:pc-setup skill (the same parts as last time, no dry run). Windows PC only; in a cloud session say "run this on your PC".
   - **Paste texts behind:** offer a) ⭐ open them now (`${CLAUDE_PLUGIN_ROOT}/scripts/paste-instructions.ps1 -Only <names>` in a window the user answers; only their Enter records a paste), b) already pasted on another PC or account (`-Ack <names>`), c) later (`-Snooze`, 24 hours). Every Claude Code project and every cloud environment needs the same text.
   - **Plugin behind:** it updates by itself (claude.ai sync at the next session start; the Cursor copy refreshes itself through its own Cursor hook, D-2026-12-18-cursor-copy-refresh); `/reload-plugins` loads it now.
4. Re-run the doctor after a fix and show the new table.

## Gotchas
- Updating a command-line plugin copy by hand: `claude plugin update` trusts the local catalog copy and can say "already at the latest version" when it is not. Run `claude plugin marketplace update <catalog>` first, then the update (this plugin's plugin-autoupdate hook does the same).

## Hard rules
- Read-only until the user says yes, except the two automatic refreshes in step 3. No backups, no force-push, no `--no-verify`.
- Do not mention any other plugin. This table covers workstation-core only.
