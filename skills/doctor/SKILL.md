---
name: doctor
description: >-
  Use when the user asks whether this plugin, a repo's template files (state files, autopilot block) or this
  PC's setup is up to date or missing something ("am I current?", "is anything behind?", "are my pasted
  settings texts the latest?"), after a "behind" notice, or to turn automatic workstation updates on or off for this PC or a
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
3. If not, offer each fix in plain words and ask once. Never apply without the user's yes, except the repo-files refresh and the PC setup re-run where its own `Updates` row says automatic updates are on (D-2026-12-24-pc-update-switch):
   - **Repo files behind:** updates on for this repo: no question; off: on the user's word. Then: branch, run the state-init refresh (its plan goes in the PR, then `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py . --apply` copies only the BEHIND files and keeps EDITED ones, which were changed in the repo; D-2026-12-22-refresh-keeps-hand-edits), `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo .`, open a PR (safe-repo-preflight).
   - **Autopilot missing:** on a branch, `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo . --default`, check the commands it found, open a PR. Can ride in the same PR as a repo-files refresh.
   - **PC setup behind:** updates on for this PC: no question; else on the user's word. Then step 0 of the workstation-core:pc-setup skill (the same parts as last time, no dry run). Windows PC only; in a cloud session say "run this on your PC".
   - **Paste texts behind:** offer a) ⭐ open them now (`${CLAUDE_PLUGIN_ROOT}/scripts/paste-instructions.ps1 -Only <names>` in a window the user answers; only their Enter records a paste), b) already pasted on another PC or account (`-Ack <names>`), c) later (`-Snooze`, 24 hours). Every Claude Code project and every cloud environment needs the same text.
   - **Plugin behind:** it updates by itself (claude.ai sync at the next session start; the Cursor copy refreshes itself through its own Cursor hook, D-2026-12-18-cursor-copy-refresh); `/reload-plugins` loads it now.
4. Re-run the doctor after a fix and show the new table.

## The two automatic update switches
Each is off until the user chooses, and neither changes the other (D-2026-12-24-pc-update-switch). `python "${CLAUDE_PLUGIN_ROOT}/scripts/auto_update.py" status` shows both.

| The user says | Covers | Run, only on the user's own words |
|---|---|---|
| "turn automatic workstation updates on for this repo" / "off" | the files workstation-core put in this repo | `python "${CLAUDE_PLUGIN_ROOT}/scripts/auto_update.py" on --repo .` (or `off`), then commit `repo-profile.json` in the repo's next pull request. Exit 2: the repo has no profile yet (run state-init) |
| "turn automatic workstation updates on for this PC" / "off" | the Workstation setup every repo on this PC shares | `python "${CLAUDE_PLUGIN_ROOT}/scripts/auto_update.py" on --pc` (or `off --pc`). Exit 2: this computer has no Workstation setup |

1. The words name neither: an answer to a question or a line you just gave means that one. Else take this repo, say so in one line, and say how to switch the PC.
2. **This PC, On:** the setup updates with no question, one run at a time. It adds one sentence to Claude's settings here (Claude's documented `autoMode.allow` list, in every Claude Code profile). **Off:** takes that sentence out; one line says when the setup is behind. Exit 3: a settings file could not be changed; say which one and why. A second PC has its own switch.
3. **Refused** (D-2026-12-24-refused-switch-line): run the switch yourself when the user asks for it, once. Turning a PC on changes Claude's own permission settings, so auto mode, a permission check or you yourself may refuse it even on the user's yes. That is the answer: no second try, no other way to add the sentence. In the same reply say what refused it and why, and give the user the line to paste into PowerShell, in a code block: `status` prints it with this PC's real paths. When they say it ran, run `status` again and say whether it reads ON.

## Gotchas
- Updating a command-line plugin copy by hand: `claude plugin update` trusts the local catalog copy and can say "already at the latest version" when it is not. Run `claude plugin marketplace update <catalog>` first, then the update (this plugin's plugin-autoupdate hook does the same).

## Hard rules
- Read-only until the user says yes, except the two refreshes in step 3 where automatic updates are on. No backups, no force-push, no `--no-verify`.
- Do not mention any other plugin. This table covers workstation-core only.
