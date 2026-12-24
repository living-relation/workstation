---
name: pc-setup
description: >-
  Use when the user asks to set up this PC or a new PC for workstation-core, or to install or repair its
  shortcuts, memory folders, Cursor copy or auto mode entries (which let agents merge their own PRs), or to
  remove leftover old plugin copies, or a "PC setup is behind" notice says to re-run it. Covers this plugin's
  rules and hooks, not app or CAD setup. Dry run, ask which parts, then install (a behind notice re-runs the
  same parts, with no questions where automatic updates are on for this PC). No clone needed.
---
# PC setup

**In one line:** set up this Windows PC for workstation-core straight from the plugin copy Claude already has, with only the parts the user wants (D-2026-12-18-no-clone-setup).

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

No clone is needed. `install.ps1` copies the package into its own fixed folder, `%LOCALAPPDATA%\Workstation\package` (the package home), and runs from there. Every run also makes the **Workstation setup** shortcut (in the toolkit's shortcuts folder and on the Desktop) for later re-runs, whichever parts are chosen: never ask about it (D-2026-12-22-setup-shortcut-always). Re-runs replace what is there (same folder, same shortcut names, same Cursor folder); nothing is copied twice. A PC that already runs from a git clone of the toolkit keeps it: install stops (exit 5) and names the clone; pull it and run its `install.ps1`, or add `-UsePackageHome` to move.

## The parts (every one is optional)
| Part | What it sets up |
|---|---|
| `memory` | Projects folders, the shared memory folder and its link, the Claude Code memory setting for every profile (Work, Personal) and for Claude Code in WSL, the Projects AGENTS.md block |
| `shortcuts` | Health check, Desktop Commander and Claude Code shortcuts (Workstation setup is made every run) |
| `cursor` | The Cursor copy of the plugin (it refreshes itself from main afterwards) |
| `cleanup` | Removes what older setups left: old backup folders, the old cache task, the extra command-line plugin copy |
| `paste` | Opens each instruction text to paste into Claude and Cursor settings, one at a time |

Preflight (read-only), the small config file, the PC setup stamp, the Workstation setup shortcut and the Health check always run.

## Steps
0. **Behind notice** (D-2026-12-24-pc-update-switch). Automatic updates on for this PC: re-run at once, no questions; no repo's choice counts here. Otherwise tell the user in one line and re-run only when they say so (the switch: workstation-core:doctor skill). To re-run, tell the user in one line that Workstation setup is re-running with the same parts as last time, then run `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -Unattended` in the background (a few minutes) and go to step 7. No dry run. It takes the parts saved on this PC (all parts when none are saved), updates the clone first on a clone PC, opens no window, waits for nothing, and does nothing when the PC is current, was set up by a newer version, or another session is already running it. Exit 2 = a CONFLICT and nothing changed: ask the user about each one. Exit 5 = the clone is not a clean main: leave it and say why. Refused by auto mode, a permission check or the user (D-2026-12-23-refused-setup-said): that is the answer for this session. Do not retry it, reword it or get it done another way, and do not touch a permission or auto mode setting; say plainly that this PC's setup is out of date, what refused the update and why, that nothing changed, and that pasting the same command into PowerShell does it by hand; give it in a code block (on a PC that runs from a clone the Desktop shortcut only says to update the clone). Steps 1-6 are for a first setup, a repair the user asks for, or a change of parts.
1. **Where:** a Windows PC only. In a cloud session, say "run this on your PC" and stop. Never on a PC the user said must not get it.
2. **Find the script:** `${CLAUDE_PLUGIN_ROOT}/install.ps1`.
3. **Dry run first:** `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -WhatIf`. Show the result as a short list: what would change, every WARN and CONFLICT in plain words.
4. **Ask once** which parts to set up: list the parts above as choices with the last choice (from the notice, or all) marked as the pick. If preflight showed a CONFLICT, ask about each one too (only add `-AcceptConflicts` on a yes).
5. **Run** with exactly the chosen parts: `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -Pieces <a,b,c>`. Add `-Quiet` when `paste` is not chosen, or when the user wants to paste later. The `paste` part waits for the user at each text: tell them it is waiting.
6. **Auto mode entries (optional, owner's yes only; D-2026-12-19-automode-entries).** Claude Code auto mode reads its `autoMode` rules only from `~/.claude/settings.json` (or managed settings), never from a repo, so they cannot ship inside repos. Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/automode_entries.py" show` and show the owner the three entries in plain words: GitHub accounts living-relation and research655 count as the owner's own; an agent may merge its own pull request there once every check passed (autopilot trust rung 3); an agent may delete a merged feature branch it made (never an integration branch or someone else's). Ask once: `- **A1 Auto mode entries:** a) ⭐ add them · b) skip`. Only on a): `python "${CLAUDE_PLUGIN_ROOT}/scripts/automode_entries.py" apply --yes`. It keeps `"$defaults"` in each list and every entry already there (for example a rule that blocks pushes to main). Never run `apply` without that yes, and never edit the settings file any other way.
6b. **Ask about automatic updates of this PC, every time setup is done with the user** (D-2026-12-24-pc-update-switch; first time or again, also when a choice is there; not after an automatic re-run): "Should the Workstation setup on this PC update itself? It is the shortcuts, shared memory folders and Cursor copy that all your projects on this PC share, so I ask once for the whole PC, not per project. a) ⭐ Off (the default): I tell you in one line when it is out of date. b) On: it updates without asking, one update at a time. On also adds one sentence to Claude's settings on this PC, which lets Claude run that update. You can switch it any time: just say 'turn automatic workstation updates on for this PC' or 'off'. If Claude is not allowed to make that change here, I give you one line to paste instead." Then run the switch as in the workstation-core:doctor skill, "The two automatic update switches". A repo's own files have their own question, asked in that repo.
7. **Report:** the summary counts, every WARN and ERROR in plain words, and the Health check counts. Exit code 1 or 2 means it stopped: show why.

## Gotchas
- Part `cursor` runs `install-plugins.ps1`, which opens the claude.ai Plugins page when the plugin is missing there and waits at a "Press Enter" prompt when the Cursor User Rules text changed. With no one at the PC, add `-Unattended`: it makes the Cursor copy and skips every page, editor and prompt (the session-start paste notice names a changed text).
- Windows PowerShell 5.1 with `$ErrorActionPreference = 'Stop'` turns a native command's stderr (from `2>&1`) into a stopping error. A stop right after a git or claude call is usually that, not a real failure: read the message.

## Hard rules
- Nothing without the user's yes after the dry run, except the re-run of the same parts after a behind notice where automatic updates are on for this PC (step 0). No backups, no `--no-verify`, no admin window.
- Never install, uninstall or change anything the user did not choose.
- A person at the PC can do the same with no agent: double-click **Workstation setup** (or `workstation\pc-setup.ps1`). It finds the newest copy on the PC, else downloads it, and shows a menu of the parts.
