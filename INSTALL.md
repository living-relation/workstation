# Install the workstation plugin

## Three words used everywhere

- **Plugin**: the workstation-core copy that comes from claude.ai (or the Claude Code catalog). It updates itself. Skills, hooks and rules arrive this way. It cannot create shortcuts, junctions or settings on your PC.
- **PC setup**: the setup below, once per PC, not per repo. No clone needed. When it is behind (`SETUP-ID`), a session tells you; with automatic updates on for this PC it re-runs by itself with the same parts. The `doctor` skill shows it.
- **Repo files**: what `state-init` copies into a working repo (CI scripts, rules text, AGENTS block). A notice says when they are behind (`TEMPLATE-ID`); with automatic updates on for that repo, the agent refreshes them by itself through a pull request.

## Automatic updates: on or off

The plugin itself always updates. The other two each have their own switch (D-2026-12-24-pc-update-switch). **Both are off until you choose**, and neither changes the other.

| | This PC | This repo |
|---|---|---|
| Covers | the Workstation setup, which all your projects on the PC share | the files workstation-core put in the repo |
| Asked | once per PC, and after every setup you do | once per repo workstation-core is set up in |
| Tell Claude | "turn automatic workstation updates on for this PC" (or "off") | "turn automatic workstation updates on for this repo" (or "off") |
| By hand, or when Claude is refused | the line Claude gives you, or `python <plugin or clone>/scripts/auto_update.py on --pc` (or `off --pc`) | the same without `--pc`, from the repo folder |
| Saved in | the setup's own folder on that PC | the repo's `repo-profile.json` |

- **Off:** one line tells you when something is out of date. "Refresh the workstation files" or "update the Workstation setup" does it once.
- **On for a repo:** its files are brought up to date with no question, through a pull request and its checks.
- **On for this PC:** the setup updates with no question at the start of a session. Only one automatic update runs at a time: when two sessions both find it out of date, the second one leaves it.
- **What On adds to your PC:** one sentence under `autoMode.allow` in Claude's own settings (`~/.claude/settings.json`, and any other Claude Code profile you have), so Claude's auto mode lets the setup re-run by itself. Off takes it out again. Claude may be refused that change, because it widens its own permissions; it then gives you one ready line to paste. Before you run `uninstall.ps1`, run `python scripts/auto_update.py remove`.

## PC setup (no clone needed)

PC setup needs no clone (decision D-2026-12-18-no-clone-setup). Add the plugin first (the Claude section below), then do one of these on the PC:

- Ask Claude Code on that PC: "set up this PC". It runs the `workstation-core:pc-setup` skill: a dry run, then it asks which parts you want.
- Or paste this one line into a normal PowerShell window (not admin). It downloads the setup launcher, which uses the newest workstation-core already on the PC (else a fresh download of main) and shows a menu of parts.

```powershell
$f = "$env:TEMP\ws-pc-setup.ps1"; Invoke-WebRequest https://raw.githubusercontent.com/living-relation/workstation/main/workstation/pc-setup.ps1 -OutFile $f -UseBasicParsing; powershell -NoProfile -ExecutionPolicy Bypass -File $f; Remove-Item $f
```

Every part is optional: `memory` (Projects folders and the shared memory link), `shortcuts`, `cursor` (the Cursor copy), `cleanup` (leftovers of older setups, including the extra command-line plugin copy), `paste` (the instruction texts, one at a time). The package is copied to `%LOCALAPPDATA%\Workstation\package`, so nothing points at a folder that changes. Later re-runs: double-click **Workstation setup** on the Desktop. A clone is only needed to change this repo.

## Claude

Skip this if you don't use Claude.

1. Open https://claude.ai/customize/plugins and sign in.
2. Click Add, then Add marketplace, then Add from a repository.
3. Paste https://github.com/living-relation/workstation, turn Sync automatically on, and confirm.
4. Wait for it to load; it opens the workstation-core summary page.
5. Click Add (top right) on that page to install it. Adding the repo alone does not install it.
6. Fully quit Claude desktop from the tray icon and reopen it.

Updates arrive automatically after merges to main.

## Claude Code

Skip this if you don't use Claude Code.

Nothing to install. Every Claude Code session signed in to the same claude.ai account (terminal, the desktop app's Code tab, the IDE extensions) gets the synced workstation-core copy at session start, from the Claude section above. claude.ai sync is the only plugin channel (decision D-2026-12-18-one-plugin-channel). A command-line copy would outrank the synced one, so PC setup (part `cleanup`) removes the older command-line copy (`workstation-core@workstation-plugins`) wherever the synced copy is already there.

Fallback, only for a machine that is not signed in to your claude.ai account (for example a shared build box): install from the catalog with the commands below. PC setup never runs them.

**Terminal:** Windows PowerShell 5.1. **Mode:** normal window, not admin.

1. Add the catalog, once per PC. Skip this if `claude plugin marketplace list` already shows `workstation-plugins`.

```powershell
claude plugin marketplace add living-relation/workstation
```

2. Install the plugin.

```powershell
claude plugin install workstation-core@workstation-plugins
```

3. Turn on auto-update once, so merges to main arrive by themselves: in Claude Code run `/plugin`, open Marketplaces, pick `workstation-plugins` and enable auto-update. To update by hand instead, refresh the catalog.

```powershell
claude plugin marketplace update workstation-plugins
```

4. Then update the installed plugin.

```powershell
claude plugin update workstation-core@workstation-plugins
```

5. Start a new Claude Code session. Open sessions keep the plugin they started with.

## Cursor

Skip this if you don't use Cursor.

Paste this into a Cursor agent chat opened in any folder:

```text
Install the workstation-core Cursor plugin from https://github.com/living-relation/workstation: if it is not cloned yet, clone it into my projects folder; then delete ~/.cursor/plugins/local/workstation-core if it exists and copy the repo (only the top-level names git tracks, without .git, .venv, .tools, .worktrees, .claude/worktrees and local.toml) into that path so leftover skill folders cannot linger. Tell me when done so I can fully quit and reopen Cursor.
```

Manual fallback. `<projects-folder>` is the folder where you keep clones, for example `C:\Users\<you>\projects`.

**Terminal:** Windows PowerShell 5.1. **Mode:** normal window, not admin.

1. `cd <projects-folder>`

```powershell
cd <projects-folder>
```

2. Clone if needed: `git clone https://github.com/living-relation/workstation`

```powershell
git clone https://github.com/living-relation/workstation
```

3. `cd <projects-folder>\workstation`

```powershell
cd <projects-folder>\workstation
```

4. Delete any old ~/.cursor/plugins/local/workstation-core, then copy this repo into that path (skills, commands, hooks, rules, manifests). Deleting first drops leftover skill folders after a rename. This does not open claude.ai.

```powershell
$dest = "$env:USERPROFILE\.cursor\plugins\local\workstation-core"; if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }; New-Item -ItemType Directory -Force -Path $dest | Out-Null; $top = @(git ls-files | ForEach-Object { ($_ -split '/')[0] } | Sort-Object -Unique); Get-ChildItem -Force -LiteralPath . | Where-Object { $top -contains $_.Name } | Where-Object { $_.Name -notin '.git', '.venv', '.tools', '.worktrees', 'local.toml', '.source-commit' } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $dest -Recurse -Force }; Remove-Item -LiteralPath "$dest\.claude\worktrees" -Recurse -Force -ErrorAction SilentlyContinue
```

5. Fully quit and reopen Cursor.

6. Paste `instructions/cursor-user-rules.md` into Cursor > Settings > Rules > **User Rules** (account cloud; a script cannot write it). `install-plugins.ps1` opens that file and waits once when the source hash changes. Claude chat / Claude Code keep their own install sections above; this step is Cursor-only.

**Which Cursor chats load it.** The copy above only reaches chats that run on that PC (cursor.com/docs/plugins and cursor.com/docs/customize-cursor, checked 2026-12-23):

| Cursor chat | Loads the PC copy? | How the plugin gets there |
| --- | --- | --- |
| Cursor editor or `cursor-agent` on the PC | yes, skills and hooks | the copy |
| Worker on your PC (My Machines) | skills and rules yes, hooks no; only when the worker was started on Cursor CLI 2026.11.19 or later (D-2026-12-23-cursor-worker-plugins) | the copy; the User Rules carry the rules |
| Cloud machine, started from the web, phone or desktop | no | the User Rules tell the agent to read the plugin from GitHub |
| Terminal app `grok` | no (it reads `~/.grok/plugins`) | the same, if it gets your User Rules (not checked) |

Do not also add this repo under Cursor's **Customize** page to reach cloud chats: the editor would then load the plugin twice (D-2026-12-23-cursor-cloud-loads-from-github).

The only catalog is `.claude-plugin/marketplace.json`.

| Field | Value |
| --- | --- |
| Catalog to paste | `https://github.com/living-relation/workstation` |
| Catalog name | `workstation-plugins` |
| Plugin to turn on | `workstation-core` (source `./`, this repo) |

`.cursor-plugin/marketplace.json` lists the same plugin with source `.`. Do not add another catalog file.

## 1. Installer

**Terminal:** Windows PowerShell 5.1, or double-click `install-plugins.cmd` in this repo. **Mode:** normal window, not admin. **Folder:** this repo.

The double-click runs the same script. It does not put a shortcut in Startup. A real run opens the Plugins page and copies the plugin for Cursor. A dry run does neither.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-plugins.ps1
```

Dry run (prints the clicks, opens nothing, copies nothing):

**Terminal:** Windows PowerShell 5.1. **Mode:** normal window, not admin. **Folder:** this repo.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-plugins.ps1 -WhatIf
```

A double-click of `install-plugins.cmd` was not run here (this check was on Linux). `-WhatIf` and a real run with `-UserHome` pointed at a temp folder were run. `Start-Process` opening the browser was not run. A signed-in click-through on claude.ai was not run. The page URL `https://claude.ai/customize/plugins` was taken from the Customize > Plugins docs on 2026-11-19 and was not opened in a signed-in browser.

If you use Claude, do the Claude section at the top of this file. If you use Cursor, do the Cursor section. Skip the one you do not use.

## 2. Commands

One command per block. The first is for Claude. The second is the Cursor copy. It does not open claude.ai. Skip the one you do not use.

**Terminal:** Windows PowerShell 5.1. **Mode:** normal window, not admin. **Folder:** any folder.

```powershell
Start-Process "https://claude.ai/customize/plugins"
```

If you use Claude, do the Claude section at the top of this file.

**Terminal:** Windows PowerShell 5.1. **Mode:** normal window, not admin. **Folder:** this repo.

```powershell
$dest = "$env:USERPROFILE\.cursor\plugins\local\workstation-core"; if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }; New-Item -ItemType Directory -Force -Path $dest | Out-Null; $top = @(git ls-files | ForEach-Object { ($_ -split '/')[0] } | Sort-Object -Unique); Get-ChildItem -Force -LiteralPath . | Where-Object { $top -contains $_.Name } | Where-Object { $_.Name -notin '.git', '.venv', '.tools', '.worktrees', 'local.toml', '.source-commit' } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $dest -Recurse -Force }; Remove-Item -LiteralPath "$dest\.claude\worktrees" -Recurse -Force -ErrorAction SilentlyContinue
```

If you use Cursor, do the Cursor section at the top of this file. A shortcut that points outside `~\.cursor\plugins\local` is skipped (https://cursor.com/docs/plugins). `Start-Process` was not run on this Linux check. The copy command was run with a temp `USERPROFILE`. A Cursor window reload was not run.

## 3. Agent prompt

Paste this to an agent. It should run the installer, tell you the clicks, and then stop.

```text
Set up the workstation-core plugin on this PC. Do not edit the workstation repo. Do not create a scheduled task, Startup item, or Run key. In a normal Windows PowerShell 5.1 window (not admin), from this repo, run: powershell -NoProfile -ExecutionPolicy Bypass -File .\install-plugins.ps1. If I use Claude, follow the Claude section at the top of INSTALL.md. If I use Cursor, follow the Cursor section. Skip the one I do not use. Wait until I say those steps are done.
```

An agent was not asked to paste this prompt on a PC. The installer command inside it is the one in section 1.

## 4. Manual steps

If you use Claude, do the Claude section at the top of this file. If you use Cursor, do the Cursor section. Skip the one you do not use.

## What this does not do

- Does not turn the plugin on at claude.ai. A script cannot. It opens the page and prints the clicks only when you run it.
- `install-plugins.ps1` does not run the Claude Code commands. `install.ps1` and `install.cmd` run the add and install commands in the Claude Code section. They skip both if the claude CLI is missing, and they never uninstall or disable a plugin. Refresh and update stay manual.
- Does not install other plugins or MCP servers. `install.ps1` installs only workstation-core items (D-2026-11-26-no-third-party-installs).
- Does not copy skills into `~\.claude\skills`.
- Does not upload skill zips.
- `install-plugins.ps1` does not add a scheduled task, a Startup item, or a Run key. `install.ps1` does not register one either. Cache pruning is manual (`prune-caches.ps1` asks how many days to keep, runs `uv --no-config cache prune`, cleans the default WSL distro's user caches when one is installed, then runs the read-only drift checks). If an older Workstation-PruneCaches task is still there, install removes it. Decisions D-2026-12-07-prune-caches-manual and D-2026-12-03-drift-checks.
- Does not edit Claude memory files.
