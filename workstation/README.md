# Workstation helpers

- `health/` - Health check (`workstation-status.ps1`). Read-only: memory, hooks, plugins (Claude Code, Cursor, claude.ai), app locks, the Desktop Commander phone remote, and the Cursor worker. Marks: `[ OK ]` fine, `[ RUN ]` running, `[STOP]` off (normal for a manual tool), `[ -- ]` not checked or info only, `[WARN]` / `[FAIL]` needs a fix. `-Locks` checks only the locks. install also makes a manual Health check shortcut. No sign-in item.
- `health/drift-check.ps1`, `health/drift-lib.ps1` - read-only drift checks (plugin versions per Claude config folder, hooks wired twice, broken junctions and symlinks, git repos inside OneDrive, terminal vs Claude Desktop Claude Code version, plain skills and `skillOverrides` keys that name a workstation-core plugin skill). They never fix or delete anything. Also run at the end of a manual `prune-caches.ps1`; the result is `%LOCALAPPDATA%\Workstation\drift.json` plus one line in `%LOCALAPPDATA%\Workstation\logs\drift.log`. The Health check Drift section runs them live.
- `desktop-commander-remote/` - manual Start (one shortcut per account: `-Account personal` or `work`), Stop, and status. One phone remote per PC; starting the other account switches the sign-in folder junction and restarts it. No sign-in item. Start does not launch the desktop app.
- `cursor-worker/` - manual Start and Stop for a Cursor self-hosted worker. Start lists folders in the detected `<Projects>\active` and starts the one you pick. Run it again for another folder. Stop lists workers this tool started. No sign-in item, no scheduled task, no hourly check.
- `kill-orphans.ps1` - lists leftover processes and asks before stopping each one.
- `maintenance/` - `prune-caches.ps1`, manual only (the Prune caches shortcut in `shortcuts\`, not on the Desktop). It asks how many days to keep (`-KeepDays` skips the question). It shows counts and size, then waits for y/N unless `-Yes`. `uv cache prune` and `npm cache verify` have no age option; the output says so. It deletes rotated Claude Desktop logs and `~\.claude\compaction-backups` files older than that many days. `-WhatIf` lists only. One summary line per real run in `%LOCALAPPDATA%\Workstation\logs\prune-caches.log`. Then it runs `health\drift-check.ps1` (`-SkipDrift` or `WORKSTATION_SKIP_DRIFT=1` skips it). A failed prune step exits non-zero. A drift failure does not change that exit code.
- `check-upstream.ps1` - manual. Merges upstream into a skill that has `metadata.upstream` and opens a PR. No schedule.
- `app-lock/` - one lock per PC per app: harness.design (`-Name harness-design`) and Fusion Desktop (`-Name fusion-desktop`), each with its own lock file. `-Repo` is recorded and shown. It does not change who is blocked.
- `repo-status.ps1`, `repo-branch.ps1` - read-only status of project repos.
- `paths.ps1` - shared paths. The Projects root comes from `%LOCALAPPDATA%\Workstation\workstation.json`, which install.ps1 writes.
- `claude-launch/start-claude-code.ps1` - opens Claude Code for `-Account personal` or `work`, in that projects root. `-Wsl` uses the default (or first) distro. No sign-in item.

These scripts run straight from the workstation repo clone. Keep the clone on `main`.

Pull and push one repo at a time (`git pull --ff-only`), by hand.
