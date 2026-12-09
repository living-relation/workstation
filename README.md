# Starting work with workstation-core

Which workstation-core skill to run when you start new work, pick up existing work, or bring an older repo in line with the new agent docs.

## Pick up existing work

1. **Open a chat in the repo's folder.** Claude (desktop and chat), Cowork, Claude Code, and Cursor all work. The plugin is on each of them. Grok runs the same skills when you ask by name.
2. **Say: run session-start.** It reads AGENTS.md, DECISIONS, SPEC if the repo has one, and the repo's STATE file. It confirms in 3 lines: the goal, the last good commit, and the next step. It notices if the last session was cut off.
3. **Answer its questions.** Follow-ups such as a cleanup, a fix, or a state-closeout run only when you say yes. A no holds for the rest of the session.

## Start new work

1. **Create the repo or pick the folder.**
2. **Say: run state-init.** It suggests a profile, shows a plan, and waits for your yes. Then it opens a PR. A file already in its proper place stays. It shows the plan before it changes anything.
3. **From then on, start each session with session-start.** The same as for existing work.

| Profile | Use for | Repo gets |
|---|---|---|
| Full | Projects with milestones | The full agent-doc set, including state in the repo |
| Toolkit | Shared tools, no milestone | The agent guide, decisions, rules, and state in the repo |
| Light | Small repos | The agent guide only. State is added when work starts |

The memory store keeps notes only. Live state stays in the repo.

## Bring an existing repo in line with the new agent docs

1. **Run session-start.** If it finds an older Claude instruction file (`CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md`), it folds that into AGENTS.md and deletes it in a PR. That is already approved. A file that only points at AGENTS.md, kept by a repo decision, is left alone. It also reports what is out of date.
2. **Run state-init.** It is safe on a repo that already has files. A file already in its proper place stays, and the agent guide points at it. An older doc that conflicts is brought into the template. It adds only what is missing. State it adds stays in the repo.
3. **Run repo-cleanup only if needed.** Use it when old agent docs have piled up. It asks before it changes anything. Superseded docs are deleted in that PR. Git history is the backup.

One line to paste into a chat opened in that repo:

```text
run session-start, then state-init
```

## During and after a session

| Skill | When |
|---|---|
| state-closeout | At 80% context, on a change of plan, at a blocker, at a milestone, and at each PR. It records where things stand. |
| agent-handoff-pack | When a job moves to a new chat. It prints a paste block. The record is the branch's STATE file in the repo. No separate handoff file is written. |
| coordinator-kit | When one chat coordinates agent work on a repo, so a new chat can pick up without re-asking. |
| safe-repo-preflight | Before a change: branch, checks, PR, no hook skipping, no force-push. |
| pr-closeout | After a PR opens: records where things stand and writes the PR body's State line. |

## Good to know

> [!NOTE]
> Ask for a skill by name in plain words. Whether Claude also lists these under the slash menu with a workstation-core prefix is unverified.

Progress goes only in the repo's STATE file, never in the memory store. AGENTS.md is the only agent instruction file in a repo, aside from a pointer a repo decision keeps.

---

# workstation (public)

Sets up a Windows + WSL workstation for agent-assisted work: installer and preflight, helper
scripts (workers, status), memory/handoff tooling, agent instruction templates, the shared
non-CAD agent skills, and a single pin file (`workstation.lock.yaml`) that says which repos and
upstream tools to fetch, at which versions. It holds **no CAD code and no models** - those come
from the repos listed in the pin file.

## Starting work

**Pick up existing work:** open a chat (Grok, Claude Code or Cursor) in the repo's folder and say `run session-start`. It reads AGENTS.md, DECISIONS, SPEC if the repo has one, and STATE, confirms in 3 lines, spots a cut-off last session, and asks before each follow-up.

**Start new work:** create the repo or pick the folder, say `run state-init`, and pick a profile. Full (milestones) gets AGENTS.md, SPEC, DECISIONS, rules, data, and the git hook pack only if you say yes. Full and Toolkit also get STATE, BACKLOG and archives in the repo, plus the `state-files-gate` CI check. Toolkit (shared tools, no milestone) gets AGENTS.md, DECISIONS and rules. Light (small repos) gets AGENTS.md only, and STATE in the repo when work starts. A SoT registry entry is added for each data file the repo treats as a source of truth. It shows a plan before any overwrite, waits for yes, and opens a PR. A file already at its template home stays. An older agent doc that conflicts with the template is migrated into that layout. That conflict is not a blocker and not a reason to stop. Then use session-start each session.

**Bring an existing repo in line with the new agent docs:** 1) `run session-start` (folds any CLAUDE.md into AGENTS.md and deletes it in that PR on the task branch; reports drift), 2) `run state-init` (migrates an older agent doc that conflicts with the template into that layout, and adds only what's missing; a file already at its template home stays; the conflict is not a reason to stop), 3) `repo-cleanup` only if agent, decision, plan, handoff or state files have sprawled or duplicated (asks before deleting superseded docs; git history is the backup). One line: `run session-start, then state-init`.

**During and after a session:**

| Skill | When |
|---|---|
| state-closeout | At 80% context, a pivot, a blocker, a milestone, or a PR |
| agent-handoff-pack | The job moves to a new chat. It forwards to state-closeout handoff, which prints a paste block. The record is the branch's `STATE-<slug>.md` in the repo |
| coordinator-kit | One chat coordinates a repo's agent work |
| safe-repo-preflight | Before a change, commit or push |
| pr-closeout | After a PR opens |
| debug-root-cause | A bug or a failing test, before a fix |
| review-feedback | Pull-request review comments, including GitHub Copilot's |

Note: ask for skills by name in plain words. Whether Claude lists them under / with a workstation-core: prefix is unverified. Progress goes only in the repo's STATE file (`STATE.md` on main, `STATE-<slug>.md` committed on a branch and archived as the PR's last commit), never in memory (decision D-2026-11-22-state-in-repo in `DECISIONS.md`).

## Setup
```powershell
git clone <repo-url> <Projects>\active\workstation
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1      # hooks, gitleaks, models folder, local.toml
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -ProjectsRoot <Projects> -WhatIf   # then without -WhatIf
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

Claude Code installs workstation-core straight from this repo's catalog. That copy (`workstation-core@workstation-plugins`) takes precedence over the copy synced from claude.ai; `claude plugin list` then shows the synced one as not loaded. Claude desktop and Cowork still get the plugin from claude.ai (the Claude section above).

`install.ps1` runs the add command and the install command below. `install.cmd` runs `install.ps1`. If the `claude` CLI is missing, those two are skipped and the install continues. Nothing is uninstalled or disabled. Refresh and update stay manual.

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
Install the workstation-core Cursor plugin from https://github.com/living-relation/workstation: if it is not cloned yet, clone it into my projects folder; then copy the repo (without .git and .venv) to ~/.cursor/plugins/local/workstation-core, replacing any old copy. Tell me when done so I can fully quit and reopen Cursor.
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

4. Copy into ~/.cursor/plugins/local/workstation-core. This does not open claude.ai.

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.cursor\plugins\local\workstation-core" | Out-Null; Get-ChildItem -Force -LiteralPath . | Where-Object { $_.Name -ne '.git' -and $_.Name -ne '.venv' } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination "$env:USERPROFILE\.cursor\plugins\local\workstation-core" -Recurse -Force }
```

5. Fully quit and reopen Cursor.

The Workstation toolkit (`workstation\`: Health check, app locks, the manual Cursor worker, and the manual Desktop Commander shortcuts) runs
straight from this clone; install.ps1 copies nothing under the Projects root. Keep the clone on `main`.
Runtime files live in `%LOCALAPPDATA%\Workstation\`, never in the clone.
**Desktop Commander and the Cursor worker do not start on their own.** No Startup item, no Run key, and no scheduled task starts them.

**Nothing runs cache cleanup on its own (decision D-2026-12-07-prune-caches-manual).** No batch git pull, push or merge scripts, and no auto-start of workers or remotes. Cache pruning is manual: the **Prune caches** shortcut (or `workstation\maintenance\prune-caches.ps1`) asks how many days of data to keep, shows the counts and size, and waits for y/N unless you pass `-Yes`. `uv cache prune` and `npm cache verify` have no age option; the script says so and still runs them. It uses the first `uv` on PATH, as `uv --no-config cache prune` from an empty temp directory, so this repo's `pyproject.toml` pin cannot make an older uv exit 2. It prints that uv's path and version and does not update uv. It deletes rotated Claude Desktop logs (`%LOCALAPPDATA%\Claude\Logs`) and `~\.claude\compaction-backups` files older than the days you chose. When `wsl -l -q` lists a distro, the same preview and the same y/N also cover the default distro as the default user (`wsl.exe -e bash -lc`): `uv` and `npm` there when they exist, and files older than the same number of days in `~/.claude/compaction-backups`, `~/.claude-personal/compaction-backups`, and `~/.cache/pip`. That clean does not raise privileges, does not follow a symlink, does not cross a mount, and does not enter `/mnt`. No distro: that part is skipped. It never deletes anything else, never follows a junction, and never touches `~\.claude\plugins\.trash`. Each real run adds one line to `%LOCALAPPDATA%\Workstation\logs\prune-caches.log`. The same run then does the read-only **drift checks** (decision D-2026-12-03-drift-checks; `workstation\health\drift-check.ps1`): plugin versions per Claude config folder, hooks wired twice, broken junctions and symlinks, git repos inside OneDrive, terminal vs Claude Desktop Claude Code version, and a plain skill (or a `skillOverrides` key) that names a workstation-core plugin skill. They only report: the result goes to `%LOCALAPPDATA%\Workstation\drift.json` and one line to `%LOCALAPPDATA%\Workstation\logs\drift.log`, and the plugin's SessionStart hook `hooks\drift-banner.ps1` shows a short banner in a new Claude Code session while `drift.json` has findings and is under 8 days old (Cursor does not show it yet). A failed prune step exits non-zero. A drift failure does not change that exit code. `install.ps1` does not register a scheduled task. If an older **Workstation-PruneCaches** task is still there, install removes it (`-WhatIf` only reports the remove). Some PCs refuse to delete a scheduled task from a normal window ("Access is denied"); then install or uninstall asks once for admin rights (one UAC prompt) through `workstation\maintenance\register-prune-task.ps1`. `install.ps1` and `uninstall.ps1` keep no backups (no `.bak` files, no `_archive` backup folder), except a hand-made Desktop shortcut that a generated Claude Code link replaces: that file is copied into `%LOCALAPPDATA%\Workstation\backups\desktop-shortcuts-<time>` with a SHA256 line in `HASHES.txt` first. `-WhatIf` does not copy it.

**Desktop Commander (manual, one phone remote per account; Personal and Work can run at the same time).** Each copy serves every chat and project of its account. The MCP plugin that
Claude starts is separate and is not changed here. `install.ps1` creates these manual links in `shortcuts\` (gitignored). Nothing starts at sign-in:

- **Claude Code (Personal)**, **Claude Code (Work)**, **Claude Code WSL (Personal)** and **Claude Code WSL (Work)** run `workstation\claude-launch\start-claude-code.ps1`. Personal sets `CLAUDE_CONFIG_DIR` to `$HOME\.claude-personal`; Work clears it. The window opens in this PC's projects root (`%LOCALAPPDATA%\Workstation\workstation.json`). WSL links are created only when `wsl -l -q` lists a distro. These four are also written on this PC's Desktop. Nothing starts at sign-in.
- **Health check** runs `workstation\health\workstation-status.ps1`. Its Caches section shows the uv cache, npm cache and Claude Desktop log sizes. A missing Workstation-PruneCaches task is fine (`[ OK ]`). The task is a `[WARN]` when it is still present, because cache pruning is manual. Its Drift section runs the six drift checks live (`[ OK ]` no drift, `[WARN]` drift found, `[ -- ]` not found or nothing to compare). Marks: `[ OK ]` checked and fine, `[ RUN ]` running, `[STOP]` off (normal for a manual tool), `[ -- ]` not checked or info only, `[WARN]` / `[FAIL]` needs a fix. The Plugins section compares the Claude Code workstation-core copy with this clone's `origin/main` (as of the last pull) and the Cursor copy with this clone's files.
- **Prune caches** runs `workstation\maintenance\prune-caches.ps1` from `shortcuts\` only (not the Desktop). It asks how many days to keep, shows what it will clean (including the default WSL distro when one is installed), and waits for y/N.
- **Start Desktop Commander - Personal** and **Start Desktop Commander - Work** run `workstation\desktop-commander-remote\start-dc-remote.ps1 -Show -Account personal` (or `work`). Each account runs as its own copy with its own home, `%LOCALAPPDATA%\Workstation\desktop-commander-remote\accounts\<account>\home`: there `.desktop-commander-device` is a junction to that account's sign-in `~\.desktop-commander-device-<account>`, and the Desktop Commander settings folders are junctions to your own, so both accounts keep the same tool settings. Only the remote process sees that home (`dc-home-preload.cjs`); the tools and shells it opens keep your real home. Start never stops or starts the other account. It takes a per-account lock, stops only this account's stale or duplicate copies, says "already online" (or "starting" while a copy is still coming up), or starts exactly one copy with `npx.cmd @wonderwhy-er/desktop-commander@latest remote`. A copy started by hand (outside the shortcuts) uses `~\.desktop-commander-device` (a junction to the personal sign-in); Start does not start a second copy for that sign-in and tells you to use Stop, then Start. The first start for an account shows a sign-in link (logs: `accounts\<account>\remote.out.log`). Before it starts one, it drops PowerShell 7 module folders from `PSModulePath` and takes `UV_CACHE_DIR` / `npm_config_cache` from your saved user settings, so it works the same from any window. It does not launch or remove the Desktop Commander desktop app. The MCP plugin is separate and starts with Claude.
- **Stop Desktop Commander** stops every account's phone remote, each with its whole process tree (`stop-dc-remote.ps1 -Account <name>` stops one account).
- **DC remote status** lists each account (running or stopped, pid, device id, signed-in email) and each copy: PID, account, start time, whether its parent and console are alive, and an online / stale / duplicate verdict.
- **Kill orphaned remote processes** lists leftovers and asks once per item.

On Windows one phone remote is a chain: cmd, then npx's node, then cmd, then the node remote. That chain is one copy. A healthy copy has a live parent and a live console. Leave that copy alone. Kill orphaned remote processes offers a copy whose terminal is gone, and extra copies when an account has more than one remote running (it keeps that account's newest and asks first). `-WhatIf` only lists. `-Force` stops the listed copies but never stops the newest remote unless you also pass `-IncludeActiveRemote`. Stopping uses taskkill /T on that copy's own chain, so a yes does not take down the healthy remote. One healthy copy per account is never listed. Claude's Desktop Commander plugin is not listed. Health check says `[STOP]` when no remote is running (normal: it is manual), `[ RUN ]` for each account with one healthy copy, and warns when a copy is stale or an account has extra copies or other leftovers are present. It also checks that the remote does not start at sign-in.

**Cursor worker (manual, one per folder you pick).** `install.ps1` adds **Start Cursor worker** and **Stop Cursor worker** in `shortcuts\`. No Windows startup entry (sign-in or reboot) starts it; the Cursor app can restart its own worker when Cursor opens, and Health check warns about that. Start lists the folders in `<Projects>\active` on this PC (the root is detected, not hard-coded) and starts one worker for the folder you pick. Run Start again to add another folder. Stop lists the workers this tool started and stops one or all. The command is `agent worker --name <pc>-<folder> --worker-dir <folder> --data-dir <local instance dir> --management-addr 127.0.0.1:<port> --idle-release-timeout 0 --label workstation=manual start`. Details and the doc links are in `workstation\cursor-worker\README.md`. Start waits a few seconds and reports a failure (with the error and `agent login` advice) when the worker exits right away. Health check shows `[STOP]` when no worker is running (normal), `[ RUN ]` for each running worker, including one the Cursor app started by itself, and `[FAIL]` for a worker that Start recorded but that exited with an error since the last boot. It warns if a sign-in item, Run key, or scheduled task would start the worker, or if the Cursor app restarts its own worker at app launch. A folder with no git origin can still be started; Cursor may not match it to a repo.

`install.ps1` removes `shortcuts\rc` only when that folder is empty. A folder that still has files, or that is a link, is left alone.

Logs: `%LOCALAPPDATA%\Workstation\desktop-commander-remote\`. No token is stored in this repo.

On a PC that still has the old local setup, run `cleanup-legacy.ps1 -WhatIf`, then without `-WhatIf`. It backs up with SHA256 hashes first. A log the old server still has open is skipped instead of aborting the run. It says it would stop the old web server only when that process is actually running. It does not stop the phone remote and does not archive that state folder. Then run `install.ps1` so the manual links, including Health check, exist again.
WSL side (only if you want the Python helpers, e.g. the INVENTORY generator): `bash setup.sh`.

- `workstation.lock.yaml` - pins and pointers only. `INVENTORY.md` is generated from it (`.venv/bin/python scripts/gen-inventory.py`).
- No CAD code or models in this repo. `workstation.lock.yaml` does not pin any.
- `skills/` - this repo's skills; skills live only in their repo. They get in from the `workstation-core` plugin: turned on from the `workstation-plugins` catalog on claude.ai for Claude desktop and Cowork, and installed from the same catalog with the `claude plugin` commands for Claude Code (see [INSTALL.md](INSTALL.md)). No zip upload. `install.ps1` does not copy them into `~\.claude\skills`.
  `skills/EXCLUDE.txt` lists Claude-app-owned skills (the harness.design app's skills); those, and any SKILL.md with
  `source: harness-design-app`, are left alone, and `link-skills.ps1` never moves or removes their folders.

  **This repo is the source of truth for its skills** (all 18). `wizard` is this repo's copy of
  [claude-wizard](https://github.com/vlad-ko/claude-wizard) `skill/` at base `43756e1` (`skills/wizard/UPSTREAM.md`).
  `workstation\check-upstream.ps1` is manual. For a skill with `metadata.upstream` it fetches upstream, shows
  `base..HEAD`, three-way merges into this repo's copy, bumps `upstream-base`, and opens a PR. No schedule and no
  sign-in item. The same check can be started by hand from Actions: workflow **check-upstream**
  (`workflow_dispatch` only, no cron).
- Ownership notes: `install.ps1` runs `ownership-notes.ps1`, which adds a README.md/AGENTS.md ("owned by the workstation repo")
  to each folder it creates (`%LOCALAPPDATA%\Workstation` and its subfolders, `<Projects>\_claude`). In the shared
  skill folders it adds only `README-workstation.md`, which lists the links this repo owns. Existing files are never changed.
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
  Cowork / Chat do not write local memory files. Install does not create or check `~\.claude\working-memory`;
  a leftover junction is harmless. Stranded local Cowork notes can be copied into the store or brought in
  with the app's Import memory button. See `MIGRATION.md`.
  Install does not change `autoMode` and does not write a remote-control startup flag. `cleanup-legacy.ps1` removes that flag and the one living-relation pull-request merge allow rule from a PC that already has them.
- `instructions/projects-AGENTS.md` - the shared agent rules file for a projects root.
- `install.ps1`, `preflight.ps1`, `uninstall.ps1`, `toolkit.psd1` - imported as they were; they are rewritten to read the pin file in a later PR.
