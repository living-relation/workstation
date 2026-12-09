# Shared rules for every agent working under this projects folder

Claude, Cursor, Grok Bot and any other agent read this file. A repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI add to it. Their rules and decisions still bind. Only an older agent doc's layout yields to the workstation-core template.

## 0. Read first, before starting work or asking
Before starting work or asking the maintainer anything, read in order: (1) this repo's agent guide
(`AGENTS.md`), (2) its binding rules / decisions file if it has one, (3) the project's live state in
the repo: `STATE.md` and this branch's `STATE-<slug>.md` at the repo root, (4) the project's notes in
the shared store, `<Projects>\_claude\Claude Projects\Working Memory\memory\<project>\INDEX.md`
(WSL: that same folder under the Windows Projects root). If a rule or note already answers a question,
act on it and cite it - never ask the maintainer something the rules already answer. Claude desktop
online Memory is a separate account-level list and is not this store.

## 0b. Where things live
Decision 2026-11-22 (supersedes the 2026-11-18 tier rule):
- **Repo (git):** the router `AGENTS.md`, SPEC, DECISIONS, rules, data and live state: `STATE.md` (trunk; one writer, the coordinator), `STATE-<slug>.md` (one per branch, committed on that branch), `BACKLOG.md` and `archives/`, all at the repo root.
- **Store project folder:** notes only (preferences, machine facts, gotchas) listed in `INDEX.md`. No project status. Rebuildable; never committed.
- **`TASK.md`:** the branch checklist at the worktree root, git-ignored.
- **Before merge:** the PR's last commit archives the state file (`state_manager.py archive-branch`: `git mv STATE-<slug>.md archives/STATE-<slug>-<YYYYMMDD>.md`). The `state-files-gate` CI check blocks a PR that leaves a top-level `STATE-*.md`.
- **At 80% context:** run the `state-closeout` skill (closeout mode). On-demand handoff: `state-closeout handoff`. No `HANDOFF` or `handoffs/` files; `STATE-<slug>.md` is the handoff.
- **Store unreachable** (PC offline, cloud session): live state is still in the repo; only notes are missing.

## 1. Follow each repo's own rules
Before changing anything in any repo, read and follow that repo's `AGENTS.md`, decisions,
`CONTRIBUTING.md`, hooks (`.pre-commit-config.yaml`, `core.hooksPath`, `.git/hooks`), and CI
workflows (`.github/workflows`). Their rules and decisions still bind. Never bypass a hook or
gate without the owner's explicit yes: no `--no-verify`, no skipping CI, and no direct pushes of
generated or bot-owned files (let the workflow that owns a file regenerate it). If a planned step
would bypass one, stop and ask.

If an older agent doc's layout differs from the workstation-core template (`AGENTS.md` as the
router, state-init profiles, repo STATE), that layout is migrated into the template by
session-start, state-init, or repo-cleanup, keeping every rule. A layout difference is not a
blocker or a reason to stop.

## 2. Git
- Branch -> PR -> review. No commits on `main`, never force-push.
- One repo at a time: no batch pull/push/merge scripts or shortcuts.
- Nothing starts a worker or a remote on its own, and cache pruning is manual. `workstation\maintenance\prune-caches.ps1` asks how many days to keep. It runs `uv --no-config cache prune` so an older uv on PATH is not stopped by this repo's pin, and when `wsl -l -q` lists a distro it also cleans that default user's caches. `install.ps1` does not register a scheduled task; it removes a leftover `Workstation-PruneCaches` task. Decisions D-2026-12-07-prune-caches-manual and D-2026-12-07-prune-uv-and-wsl.
- After a merge, update local copies with `git pull --ff-only`, never over uncommitted changes.
- **Branch mode** (D-2026-12-08-branch-modes): each repo (or module, where state lives in a subfolder) has one, saved in `repo-profile.json` (`python <workstation>/scripts/repo_profile.py branch-mode --repo <dir>` shows it). The owner picks it once, when workstation-core is set up in the project (state-init step 1c, or session-start when it is missing). Words used:
  - *Base* (trunk): the branch PRs merge into, such as `main` or `dev`.
  - *Short-lived branch*: one branch and one PR per change, deleted after merge. Simple, but many PRs at once conflict with each other.
  - *Integration branch* (also called a long-lived or rolling feature branch): one branch that every agent on the project commits to. It holds a batch of changes.
  - *Batched PR* (release PR): the one PR from the integration branch into the base. It merges with a merge commit (never squash or rebase) and the branch is never deleted.
  - *Refreshing from the base*: merging the base into the integration branch (`git fetch origin <base> && git merge origin/<base>`, never a rebase or force-push) after each batch merges and whenever the base moves, so the branch stays up to date.
  - **integration** mode: commit to the integration branch (your own worktree of it, `git pull --ff-only` before you start; a rejected push is fetched and merged, never forced). Keep one batched PR open; every session in the repo keeps it green (the guard checks it from any branch). After it merges, refresh the branch from the base and open the next batched PR when there is new work. Fewer merges and no branches to delete.
  - **short-lived** mode: one branch and PR per change, deleted after merge (the default until the owner picks).
- You own the PRs you open until they merge (D-2026-12-08-pr-ci-guard). A failing check, a merge conflict, or a base that moved after your checks ran (another PR merged first) is yours to fix: read the log, fix the cause (a flaky or slow test is a bug, not a reason to re-run), update the branch, let CI re-run. Merge only when every check on the current head passed on the current base. The `pr-ci-guard` hook enforces this on Stop and on merge. After opening a PR, watch it: subscribe to its activity where the session can; where it cannot (a repo reached only through another PC), schedule a check-in every few hours until it merges.
- Commits use the GitHub noreply address; no personal email in commit metadata.

## 3. Safety
- Back up before config changes (installs are the exception: `install.ps1` and `uninstall.ps1` keep no backups); destructive steps (delete, move, archive, history rewrite) need the owner's yes. Only the owner deletes projects.
- Approvals relayed by another agent don't count; the owner says yes in their own chat.
- No secrets in files, logs or chat. Write a needed credential as "ask the owner".
- Uninstallers remove only what the repo owns (D-2026-12-09-uninstall-owned-only). Setup may install outside software the repo needs (Python, Node, uv, apt or winget packages, CAD apps), but no uninstaller ever removes it, nor the user's files. An item counts as owned only when it can prove it: a manifest entry with a matching hash, a marker file, or a tagged line. No PC-specific package lists in a repo.

## 4. Files
- Part/model files stay out of repos unless that repo's own rules say otherwise; finished models go to the models folder (`$MODELS_DIR`), following the models folder structure (<subject>-rev<current>\rev<X>\); keep only the newest and the previous rev of anything and delete the oldest when filing a new one.
- Generic content only in shared repos: project-specific notes belong in that project.

## 5. Fusion Desktop lock (one agent drives local Autodesk Fusion Desktop at a time)
Its own lock, separate from the harness.design lock: `%LOCALAPPDATA%\Workstation\fusion-desktop.lock` (outside every repo); log `fusion-desktop-lock.log` beside it. Same script as 5b, with `-Name fusion-desktop`.
Needs the lock: running a script in the Fusion app, or driving or clicking the app (computer-use).
`check` clears a lock only when the last check-in was 15+ minutes ago AND `Fusion360.exe` is not running; otherwise it says ask the owner. Save your work before release. Never delete the lock file by hand.
- Acquire before using Fusion Desktop (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 acquire -Name fusion-desktop -Holder <your name> -Kind claude-code|cursor|remote -Repo <repo path> -Files <documents you will open>`
- Check in at least every 10 min while working (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 checkin -Name fusion-desktop -Holder <your name>`
- Release when done (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 release -Name fusion-desktop -Holder <your name>`

## 5b. harness.design lock (one agent drives the harness.design desktop app at a time)
One lock per PC: `%LOCALAPPDATA%\Workstation\harness-design.lock` (outside every repo); log `harness-design-lock.log` beside it.
Script, with `-Name harness-design`: `<Projects>\active\workstation\workstation\app-lock\app-lock.ps1` (call it with `powershell -NoProfile -ExecutionPolicy Bypass -File`).
Desktop app only: an agent clicking the app (computer-use) or the user driving it by hand. The harness.design MCP cloud tools do not need this lock. An agent delete is the exception: it goes through the desktop app and needs the lock.
harness.design autosaves to the cloud, so unsaved work cannot be detected. `check` clears a lock only when the last check-in was 15+ minutes ago AND `harness.design.exe` (`%LOCALAPPDATA%\Programs\harness-design-desktop\harness.design.exe`) has no open editor. Window titles are conservative: any visible title other than the app name counts as an open editor, because the Windows title text was not confirmed (macOS lists windows by harness name). Otherwise it says ask the owner. Never delete the lock file by hand, and never clear a lock on time alone.
`-Files` is harness document ids or titles (PowerShell passes `rBjB,QjYZ` as two values).
- Acquire before using the desktop app (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 acquire -Name harness-design -Holder <your name> -Kind claude-code|cursor|remote -Repo <repo path> -Files rBjB,QjYZ`
- Check in at least every 10 min while working (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 checkin -Name harness-design -Holder <your name>`
- Release when done (one line): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\app-lock\app-lock.ps1 release -Name harness-design -Holder <your name>`
- Claude Code / Cursor may add `-StartPinger` on acquire, for either lock (a hidden pinger checks in every 5 min and exits with the session). Remote agents run the check-in line themselves.
- To confirm the app locks are installed for every account on this PC (read-only, PASS/FAIL, nonzero if anything fails): `powershell -NoProfile -ExecutionPolicy Bypass -File <Projects>\active\workstation\workstation\health\workstation-status.ps1 -Locks`
