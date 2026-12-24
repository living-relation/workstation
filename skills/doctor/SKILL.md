---
name: doctor
description: >-
  Use when the user asks whether this plugin, a repo's template files (state files, autopilot block) or this
  PC's setup is up to date or missing something ("am I current?", "is anything behind?", "are my pasted
  settings texts the latest?"), after a "behind" notice, or to turn automatic workstation updates on or off for a
  repo. Covers this plugin's rules, hooks and repo files,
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
3. If not, offer each fix in plain words and ask once. Never apply without the user's yes, except the repo-files refresh and the PC setup re-run where the `Updates` row says automatic updates are on (D-2026-12-24-auto-update-switch):
   - **Repo files behind:** updates on: no question; off: on the user's word. Then: branch, run the state-init refresh (its plan goes in the PR, then `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py . --apply` copies only the BEHIND files and keeps EDITED ones, which were changed in the repo; D-2026-12-22-refresh-keeps-hand-edits), `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo .`, open a PR (safe-repo-preflight).
   - **Autopilot missing:** on a branch, `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo . --default`, check the commands it found, open a PR. Can ride in the same PR as a repo-files refresh.
   - **PC setup behind:** updates on and allowed on this PC: no question; else on the user's word. Then step 0 of the workstation-core:pc-setup skill (the same parts as last time, no dry run). Windows PC only; in a cloud session say "run this on your PC".
   - **Paste texts behind:** offer a) ⭐ open them now (`${CLAUDE_PLUGIN_ROOT}/scripts/paste-instructions.ps1 -Only <names>` in a window the user answers; only their Enter records a paste), b) already pasted on another PC or account (`-Ack <names>`), c) later (`-Snooze`, 24 hours). Every Claude Code project and every cloud environment needs the same text.
   - **Plugin behind:** it updates by itself (claude.ai sync at the next session start; the Cursor copy refreshes itself through its own Cursor hook, D-2026-12-18-cursor-copy-refresh); `/reload-plugins` loads it now.
4. Re-run the doctor after a fix and show the new table.

## The automatic update switch
"Turn automatic workstation updates on" / "off", or the question a session asks in a repo with no choice yet (D-2026-12-24-auto-update-switch):
1. Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/auto_update.py" on --repo .` (or `off`), only on the user's own words. `status` shows both the repo and this PC.
2. Commit `repo-profile.json` in the repo's next pull request. Exit 2: the repo has no profile yet (run state-init). Exit 3: a settings file could not be changed; say which one and why.
3. Tell the user what it does. **On:** the files workstation-core put in this repo (through a pull request) and the PC's Workstation setup update with no question, and this PC's Claude settings get one sentence that allows the setup re-run (Claude's documented `autoMode.allow` list, in every Claude Code profile here). **Off:** that sentence goes again once no repo switched on here is left; they get one line when something is behind.
4. The PC setup is shared by all repos: it updates itself when a session opens in any repo that is on. A second PC needs "turn automatic workstation updates on" once too, because a repo file can't allow anything on a PC.
5. Auto mode or a permission check refuses the switch: give the user the command to paste. Never add the sentence another way.

## Gotchas
- Updating a command-line plugin copy by hand: `claude plugin update` trusts the local catalog copy and can say "already at the latest version" when it is not. Run `claude plugin marketplace update <catalog>` first, then the update (this plugin's plugin-autoupdate hook does the same).

## Hard rules
- Read-only until the user says yes, except the two refreshes in step 3 where automatic updates are on. No backups, no force-push, no `--no-verify`.
- Do not mention any other plugin. This table covers workstation-core only.
