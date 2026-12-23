[![Starting work with workstation-core](docs/starting-work.png)](https://living-relation.github.io/workstation/)

# workstation (public)

Sets up a Windows + WSL workstation for agent-assisted work: installer and preflight, helper
scripts (workers, status), memory/handoff tooling, agent instruction templates, the shared
non-CAD agent skills, and a single pin file (`workstation.lock.yaml`) that says which repos and
upstream tools to fetch, at which versions. It holds **no CAD code and no models** - those come
from the repos listed in the pin file.

## Setup

PC setup needs no clone (decision D-2026-12-18-no-clone-setup). Add the plugin first (the Claude section below), then do one of these on the PC:

- Ask Claude Code on that PC: "set up this PC". It runs the `workstation-core:pc-setup` skill: a dry run, then it asks which parts you want.
- Or paste this one line into a normal PowerShell window (not admin). It downloads the setup launcher, which uses the newest workstation-core already on the PC (else a fresh download of main) and shows a menu of parts.

```powershell
$f = "$env:TEMP\ws-pc-setup.ps1"; Invoke-WebRequest https://raw.githubusercontent.com/living-relation/workstation/main/workstation/pc-setup.ps1 -OutFile $f -UseBasicParsing; powershell -NoProfile -ExecutionPolicy Bypass -File $f; Remove-Item $f
```

Every part is optional: `memory` (Projects folders and the shared memory link), `shortcuts`, `cursor` (the Cursor copy), `cleanup` (leftovers of older setups, including the extra command-line plugin copy), `paste` (the instruction texts, one at a time). The package is copied to `%LOCALAPPDATA%\Workstation\package`, so nothing points at a folder that changes. Later re-runs: double-click **Workstation setup** on the Desktop. A clone is only needed to change this repo.

Working on this repo itself (contributors only):
```powershell
git clone <repo-url> <Projects>\active\workstation
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1      # hooks, gitleaks, models folder, local.toml
```

## Plugins

**Claude**

Skip this if you don't use Claude.

1. Open https://claude.ai/customize/plugins and sign in.
2. Click Add, then Add marketplace, then Add from a repository.
3. Paste https://github.com/living-relation/workstation, turn Sync automatically on, and confirm.
4. Wait for it to load; it opens the workstation-core summary page.
5. Click Add (top right) on that page to install it. Adding the repo alone does not install it.
6. Fully quit Claude desktop from the tray icon and reopen it.

Updates arrive automatically after merges to main.

**Claude Code**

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

**Install in one repo (Claude Code)**

Run both from inside the target repo, then commit its `.claude/settings.json` through a PR. The first command writes the catalog source to that file and the second turns the plugin on there. The install command alone only writes the plugin line, and it fails on a PC that does not have the catalog yet.

```powershell
claude plugin marketplace add living-relation/workstation --scope project
```

```powershell
claude plugin install workstation-core@workstation-plugins --scope project
```

Committing the file does not install the plugin on other clones. In each other clone, run the install command above once. On a PC that does not have the catalog yet, run `claude plugin marketplace add living-relation/workstation` first.

**Cursor**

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

6. Paste `instructions/cursor-user-rules.md` into Cursor > Settings > Rules > **User Rules** (account cloud). `install-plugins.ps1` opens that file once when the source changes. Claude install is unchanged (see INSTALL.md Claude / Claude Code).

The Workstation toolkit (`workstation\`: Health check, the manual Cursor worker, and the manual Desktop Commander shortcuts) runs
straight from this clone; install.ps1 copies nothing under the Projects root. Keep the clone on `main`.
Runtime files live in `%LOCALAPPDATA%\Workstation\`, never in the clone.
**Desktop Commander and the Cursor worker do not start on their own.** No Startup item, no Run key, and no scheduled task starts them.

**Nothing runs cache cleanup on its own (decision D-2026-12-07-prune-caches-manual).** No batch git pull, push or merge scripts, and no auto-start of workers or remotes. Cache pruning is manual: the **Prune caches** shortcut (or `workstation\maintenance\prune-caches.ps1`) asks how many days of data to keep, shows the counts and size, and waits for y/N unless you pass `-Yes`. `uv cache prune` and `npm cache verify` have no age option; the script says so and still runs them. It uses the first `uv` on PATH, as `uv --no-config cache prune` from an empty temp directory, so this repo's `pyproject.toml` pin cannot make an older uv exit 2. It prints that uv's path and version and does not update uv. It deletes rotated Claude Desktop logs (`%LOCALAPPDATA%\Claude\Logs`) and `~\.claude\compaction-backups` files older than the days you chose. When `wsl -l -q` lists a distro, the same preview and the same y/N also cover the default distro as the default user (`wsl.exe -e bash -lc`): `uv` and `npm` there when they exist, and files older than the same number of days in `~/.claude/compaction-backups`, `~/.claude-personal/compaction-backups`, and `~/.cache/pip`. That clean does not raise privileges, does not follow a symlink, does not cross a mount, and does not enter `/mnt`. No distro: that part is skipped. It never deletes anything else, never follows a junction, and never touches `~\.claude\plugins\.trash`. Each real run adds one line to `%LOCALAPPDATA%\Workstation\logs\prune-caches.log`. The same run then does the read-only **drift checks** (decision D-2026-12-03-drift-checks; `workstation\health\drift-check.ps1`): plugin versions per Claude config folder, hooks wired twice, broken junctions and symlinks, git repos inside OneDrive, terminal vs Claude Desktop Claude Code version, and a plain skill (or a `skillOverrides` key) that names a workstation-core plugin skill. They only report: the result goes to `%LOCALAPPDATA%\Workstation\drift.json` and one line to `%LOCALAPPDATA%\Workstation\logs\drift.log`, and the plugin's SessionStart hook `hooks\drift-banner.ps1` shows a short banner in a new Claude Code session while `drift.json` has findings and is under 8 days old (Cursor does not show it yet). A failed prune step exits non-zero. A drift failure does not change that exit code. `install.ps1` does not register a scheduled task. If an older **Workstation-PruneCaches** task is still there, install removes it (`-WhatIf` only reports the remove). Some PCs refuse to delete a scheduled task from a normal window ("Access is denied"); then install or uninstall asks once for admin rights (one UAC prompt) through `workstation\maintenance\register-prune-task.ps1`. `install.ps1` and `uninstall.ps1` keep no backups (no `.bak` files, no `_archive` backup folder). A hand-made Desktop shortcut that a generated Claude Code link replaces is replaced with no copy kept (`-WhatIf` only reports it).

**Desktop Commander (manual, one phone remote per account; Personal and Work can run at the same time).** Each copy serves every chat and project of its account. The MCP plugin that
Claude starts is separate and is not changed here. `install.ps1` creates these manual links in `shortcuts\` (gitignored). Nothing starts at sign-in:

- **Claude Code (Personal)**, **Claude Code (Work)**, **Claude Code WSL (Personal)** and **Claude Code WSL (Work)** run `workstation\claude-launch\start-claude-code.ps1`. Personal sets `CLAUDE_CONFIG_DIR` to `$HOME\.claude-personal`; Work clears it. The window opens in this PC's projects root (`%LOCALAPPDATA%\Workstation\workstation.json`). WSL links are created only when `wsl -l -q` lists a distro. These four are also written on this PC's Desktop. Nothing starts at sign-in.
- **Health check** runs `workstation\health\workstation-status.ps1`. Its Caches section shows the uv cache, npm cache and Claude Desktop log sizes. A missing Workstation-PruneCaches task is fine (`[ OK ]`). The task is a `[WARN]` when it is still present, because cache pruning is manual. Its Drift section runs the six drift checks live (`[ OK ]` no drift, `[WARN]` drift found, `[ -- ]` not found or nothing to compare). Marks: `[ OK ]` checked and fine, `[ RUN ]` running, `[STOP]` off (normal for a manual tool), `[ -- ]` not checked or info only, `[WARN]` / `[FAIL]` needs a fix. The Plugins section compares the Claude Code workstation-core copy with this clone's `origin/main` (as of the last pull) and the Cursor copy with every file `install-plugins.ps1` copies (same skip list: `.git`, `.venv`, `.tools`, `local.toml`), by relative path and content hash. A mismatch reports missing, extra, and changed counts.
- **Prune caches** runs `workstation\maintenance\prune-caches.ps1` from `shortcuts\` only (not the Desktop). It asks how many days to keep, shows what it will clean (including the default WSL distro when one is installed), and waits for y/N.
- **Start Desktop Commander - Personal** and **Start Desktop Commander - Work** run `workstation\desktop-commander-remote\start-dc-remote.ps1 -Show -Account personal` (or `work`). Each account runs as its own copy with its own home, `%LOCALAPPDATA%\Workstation\desktop-commander-remote\accounts\<account>\home`: there `.desktop-commander-device` is a junction to that account's sign-in `~\.desktop-commander-device-<account>`, and the Desktop Commander settings folders are junctions to your own, so both accounts keep the same tool settings. Only the remote process sees that home (`dc-home-preload.cjs`); the tools and shells it opens keep your real home. Start never stops or starts the other account. It takes a per-account lock, stops only this account's stale or duplicate copies, says "already online" (or "starting" while a copy is still coming up), or starts exactly one copy with `npx.cmd @wonderwhy-er/desktop-commander@latest remote`. A copy started by hand (outside the shortcuts) uses `~\.desktop-commander-device` (a junction to the personal sign-in); Start does not start a second copy for that sign-in and tells you to use Stop, then Start. The first start for an account shows a sign-in link (logs: `accounts\<account>\remote.out.log`). Before it starts one, it drops PowerShell 7 module folders from `PSModulePath` and takes `UV_CACHE_DIR` / `npm_config_cache` from your saved user settings, so it works the same from any window. It does not launch or remove the Desktop Commander desktop app. The MCP plugin is separate and starts with Claude.
- **Stop Desktop Commander** stops every account's phone remote, each with its whole process tree (`stop-dc-remote.ps1 -Account <name>` stops one account).
- **DC remote status** lists each account (running or stopped, pid, device id, signed-in email) and each copy: PID, account, start time, whether its parent and console are alive, and an online / stale / duplicate verdict.
- **Kill orphaned remote processes** lists leftovers and asks once per item.

**Chrome profile for a Desktop Commander sign-in link (optional, per PC).** The first sign-in opens the device-verify link in the default browser, which is whichever Chrome profile was used last. To open that link in a chosen Chrome profile, do this once on the PC:

1. In the Chrome profile you want for that account, open `chrome://version` and copy only the last folder of **Profile Path** (`Default`, `Profile 1`, and so on). That folder name is the profile directory. Do not paste the whole path.
2. Save this file (create the folder if it is missing). It stays on the PC. It is not part of this repo:

`%LOCALAPPDATA%\Workstation\desktop-commander-remote\chrome-profiles.json`

```json
{
  "personal": "Default",
  "work": "Profile 1"
}
```

Use the account names the shortcuts already use (`personal`, `work`, or the `-Account` value). The names above are examples of Chrome's own folder names.

3. Start that account again. The next first sign-in opens the link with `chrome.exe --profile-directory=<that folder>`.

No file, no line for that account, a value that is not a plain folder name (a path, quotes, or `..`), or no `chrome.exe` in the usual Chrome install folders: the link opens in the default browser, same as today. Delete the file, or that account's line, to go back.

On Windows one phone remote is a chain: cmd, then npx's node, then cmd, then the node remote. That chain is one copy. A healthy copy has a live parent and a live console. Leave that copy alone. Kill orphaned remote processes offers a copy whose terminal is gone, and extra copies when an account has more than one remote running (it keeps that account's newest and asks first). `-WhatIf` only lists. `-Force` stops the listed copies but never stops the newest remote unless you also pass `-IncludeActiveRemote`. Stopping uses taskkill /T on that copy's own chain, so a yes does not take down the healthy remote. One healthy copy per account is never listed. Claude's Desktop Commander plugin is not listed. Health check says `[STOP]` when no remote is running (normal: it is manual), `[ RUN ]` for each account with one healthy copy, and warns when a copy is stale or an account has extra copies or other leftovers are present. It also checks that the remote does not start at sign-in.

**Cursor worker (manual, one per folder you pick).** `install.ps1` adds **Start Cursor worker** and **Stop Cursor worker** in `shortcuts\`. No Windows startup entry (sign-in or reboot) starts it; the Cursor app can restart its own worker when Cursor opens, and Health check warns about that. Start lists the folders in `<Projects>\active` on this PC (the root is detected, not hard-coded) and starts one worker for the folder you pick. Run Start again to add another folder. Stop lists the workers this tool started and stops one or all. The command is `agent worker --name <pc>-<folder> --worker-dir <folder> --data-dir <local instance dir> --management-addr 127.0.0.1:<port> --idle-release-timeout 0 --label workstation=manual start`. Details and the doc links are in `workstation\cursor-worker\README.md`. Start waits a few seconds and reports a failure (with the error and `agent login` advice) when the worker exits right away. Health check shows `[STOP]` when no worker is running (normal), `[ RUN ]` for each running worker, including one the Cursor app started by itself, and `[FAIL]` for a worker that Start recorded but that exited with an error since the last boot. It warns if a sign-in item, Run key, or scheduled task would start the worker, or if the Cursor app restarts its own worker at app launch. A folder with no git origin can still be started; Cursor may not match it to a repo.

`install.ps1` removes `shortcuts\rc` only when that folder is empty. A folder that still has files, or that is a link, is left alone.

Logs: `%LOCALAPPDATA%\Workstation\desktop-commander-remote\`. No token is stored in this repo.

On a PC that still has the old local setup, run `cleanup-legacy.ps1 -WhatIf`, then without `-WhatIf`. It backs up with SHA256 hashes first. A log the old server still has open is skipped instead of aborting the run. It says it would stop the old web server only when that process is actually running. It does not stop the phone remote and does not archive that state folder. Then run `install.ps1` so the manual links, including Health check, exist again.
WSL side (only if you want the Python helpers, e.g. the INVENTORY generator): `bash setup.sh`.

- `workstation.lock.yaml` - pins and pointers only. `INVENTORY.md` is generated from it (`.venv/bin/python scripts/gen-inventory.py`).
- No CAD code or models in this repo. `workstation.lock.yaml` does not pin any.
- `skills/` - this repo's skills; skills live only in their repo. They get in from the `workstation-core` plugin, turned on from the `workstation-plugins` catalog on claude.ai; that one synced copy reaches chat, Cowork and Claude Code (see [INSTALL.md](INSTALL.md)). No zip upload. `install.ps1` does not copy them into `~\.claude\skills`.
  `skills/EXCLUDE.txt` lists Claude-app-owned skills (the harness.design app's skills); those, and any SKILL.md with
  `source: harness-design-app`, are left alone, and `link-skills.ps1` never moves or removes their folders.

  **This repo is the source of truth for its skills** (all 28). `wizard` is this repo's copy of
  [claude-wizard](https://github.com/vlad-ko/claude-wizard) `skill/` at base `43756e1` (`skills/wizard/UPSTREAM.md`).
  The autopilot skills (`grill`, `domain-glossary`, `to-spec`, `to-tickets`, `triage-lite`, `issue-run`) are adapted from Matt Pocock's MIT skills; see [THIRD-PARTY.md](THIRD-PARTY.md).
  New repos: the `new-repo` skill (`scripts/new_repo.py`) asks private or public every time, creates the GitHub repo and seeds `main` with the full template and a front-page README (`templates/new-repo/`) in one starter commit; git-safety-guard allows only that first commit and push (D-2026-12-19-new-repo-path).
  Their settings ship with the plugin (`templates/autopilot-profile.json`, trust rung 3: the agent merges its own PR once every check passes); state-init adds them to each repo's `repo-profile.json`, and `doctor` says when a repo lacks them.
  `workstation\check-upstream.ps1` is manual. For a skill with `metadata.upstream` it fetches upstream, shows
  `base..HEAD`, three-way merges into this repo's copy, bumps `upstream-base`, and opens a PR. No schedule and no
  sign-in item. The same check can be started by hand from Actions: workflow **check-upstream**
  (`workflow_dispatch` only, no cron).
- Ownership notes: `install.ps1` runs `ownership-notes.ps1`, which adds a README.md/AGENTS.md ("owned by the workstation repo")
  to each folder it creates (`%LOCALAPPDATA%\Workstation` and its subfolders, `<Projects>\_claude`). It adds
  nothing to the shared `~\.claude\skills` folder. Existing files are never changed.
- Third-party installs: none (decision D-2026-11-26-no-third-party-installs). `install.ps1` installs only workstation-core
  items. It adds no MCP servers to `~/.claude.json`, installs no other Claude plugins and does not set
  `pluginConfigs`; which plugins and MCP servers a PC has is the user's choice. The manual Desktop Commander
  shortcuts above are our own scripts; they run `npx` only when you click Start. memory-link-guard, context-guard and pr-closeout-nudge ship in the
  workstation-core plugin (`hooks/hooks.json`, `hooks/cursor-hooks.json`); install.ps1 copies no hook files and writes
  no hook entries or statusLine (decision D-2026-11-26-hooks-in-plugin).
  **Memory split:** Claude Code's shared store is `<Projects>\_claude\Claude Projects\Working Memory\memory\`
  (the `autoMemoryDirectory` junction plus `memory-link-guard.ps1`). Tiers (decision 2026-11-22): the repo (git) holds the router
  `AGENTS.md`, SPEC, DECISIONS, rules, data and live state (`STATE.md`, `STATE-<slug>.md`, `BACKLOG.md`,
  `archives/`); the store's project folder holds notes only (preferences, machine facts, gotchas in `INDEX.md`);
  `TASK.md` is git-ignored per worktree. At 80% context agents run `state-closeout`; a session that cannot
  reach the store still has live state in the repo and only misses notes. Claude desktop online Memory is account-level facts about the user and is not synced.
  As of Store app 4.4212.0.0 ("Unified Claude", personal account, 2026-11-03; work account unverified),
  Claude chat do not write local memory files. Install does not create or check `~\.claude\working-memory`;
  a leftover junction is harmless. Stranded local chat notes can be copied into the store or brought in
  with the app's Import memory button. See `MIGRATION.md`.
  Install does not change `autoMode` and does not write a remote-control startup flag. `cleanup-legacy.ps1` removes that flag and the one living-relation pull-request merge allow rule from a PC that already has them.
- `instructions/projects-AGENTS.md` - the shared agent rules file for a projects root.
- `install.ps1`, `preflight.ps1`, `uninstall.ps1`, `toolkit.psd1` - imported as they were; they are rewritten to read the pin file in a later PR.
