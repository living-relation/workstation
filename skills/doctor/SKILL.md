---
name: doctor
description: Use when the user asks if the plugin, a repo or this PC is up to date, or after a "behind" notice: one read-only table, then offers the fix.
---
# Doctor

**In one line:** answer "is everything current?" with one table, then offer the fix. It changes nothing by itself.

Three layers, three words (D-2026-12-14-two-markers):
- **Plugin**: the workstation-core copy from claude.ai. It updates itself.
- **Repo files**: what state-init copied into this repo (CI scripts, rules, AGENTS block). Compared by `TEMPLATE-ID`.
- **Autopilot** (part of the repo files): the `autopilot` block in `repo-profile.json` that the plugin ships (rung 1; D-2026-12-14-autopilot-default). MISSING when the repo has none.
- **PC setup**: what the workstation-core:pc-setup skill (or the Workstation setup shortcut) set up on this computer (once per PC, not per repo). Compared by `SETUP-ID`. No clone needed.

## Steps
1. Run `python <plugin>/scripts/doctor.py --repo .` (`<plugin>` = this plugin's folder; `${CLAUDE_PLUGIN_ROOT}` in hooks). Show the table as it is.
2. If it says "Up to date", stop.
3. If not, offer each fix in plain words and ask once. Never apply without the user's yes:
   - **Repo files behind:** branch, run the state-init refresh (plan first, then copy the DIFFERS files), `python <plugin>/scripts/markers.py stamp-repo --repo .`, open a PR (safe-repo-preflight).
   - **Autopilot missing:** on a branch, `python <plugin>/scripts/repo_profile.py autopilot --repo . --default`, check the commands it found, open a PR. Can ride in the same PR as a repo-files refresh.
   - **PC setup behind:** follow the workstation-core:pc-setup skill (dry run from this plugin copy, ask which parts, then the real run). Windows PC only; in a cloud session say "run this on your PC".
   - **Plugin behind:** it updates by itself (claude.ai sync at the next session start; on a PC the plugin-autoupdate hook also refreshes the Cursor copy, D-2026-12-18-cursor-copy-refresh); `/reload-plugins` loads it now.
4. Re-run the doctor after a fix and show the new table.

## Hard rules
- Read-only until the user says yes. No backups, no force-push, no `--no-verify`.
- Do not mention any other plugin. This table covers workstation-core only.
