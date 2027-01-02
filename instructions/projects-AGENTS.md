# Shared rules for every agent working under this projects folder

Claude, Cursor, Grok Bot and any other agent read this file. A repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI add to it. Their rules and decisions still bind. Only an older agent doc's layout yields to the workstation-core template.

## 0. Read first, before starting work or asking
Before starting work or asking the maintainer anything, read in order: (1) this repo's agent guide
(`AGENTS.md`), (2) its binding rules / decisions file if it has one, (3) the project's live state in
the repo: `STATE.md` and this branch's `STATE-<slug>.md` at the repo root, (4) the project's notes in
the shared store, `<Projects>\_claude\Claude Projects\Working Memory\memory\<project>\INDEX.md`
(WSL: that same folder under the Windows Projects root). If a rule or note already answers a question,
act on it and cite it - never ask the maintainer something the rules already answer (the ask-guard hook checks each question against the repo docs and earlier messages, D-2026-12-18-read-before-asking). Ask each ID'd question on a tappable card where the surface has a card tool, one card per question, every open question on its card, many open at once (each posted once, never repeated); a question with no card is listed in full in every reply, ⭐ pick recommended, a way to type an answer on every card (no typing box: no `Other` choice, the question says to type in the chat); text is the fallback (D-2026-12-21-question-cards, D-2027-01-01-every-question-on-a-card, D-2027-01-01-no-card-means-listed, `question-cards:v1`). Claude desktop
online Memory is a separate account-level list and is not this store.

## 0b. Where things live
Decision 2026-11-22 (supersedes the 2026-11-18 tier rule):
- **Repo (git):** the router `AGENTS.md`, SPEC, DECISIONS, rules, data and live state: `STATE.md` (trunk; one writer, the coordinator), `STATE-<slug>.md` (one per branch, committed on that branch), `BACKLOG.md` and `archives/`, all at the repo root.
- **Store project folder:** notes only (preferences, machine facts, gotchas) listed in `INDEX.md`. No project status. Rebuildable; never committed.
- **`TASK.md`:** the branch checklist at the worktree root, git-ignored.
- **Before merge:** the PR's last commit archives the state file (`state_manager.py archive-branch`: `git mv STATE-<slug>.md archives/STATE-<slug>-<YYYYMMDD>.md`) and rewrites the trunk `STATE.md` from it (goal, next step, Latest_ADR, Updated line). The `state-files-gate` CI check blocks a PR that leaves a top-level `STATE-*.md`; the `state-fresh` CI check blocks a code PR into the trunk that leaves `STATE.md` unchanged (label `no-state-change` to skip; D-2026-12-12-state-fresh-gate).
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
  - **no-git** mode: a plain folder with no git; state files only, no branches or PRs (set with no question, D-2026-12-18-no-git-mode).
  - The mode is one saved answer per repo and binds every session, thread and agent there. Only the owner changes it. Every session start prints it; end every reply to the owner with a last line `Mode: <mode>`, or `Mode: not set` (D-2026-12-18-mode-footer). The live mode counts: a mode saved on the trunk after your branch started wins over your branch's copy, and the ask-guard hook holds a wrong Mode line every time (D-2026-12-22-live-branch-mode).
  - Branch clean-up (D-2026-12-18-sweep-owners-trigger): once more than two merged branches are waiting (`sweep_trigger` in `repo-profile.json`, default 2), delete them all, local and on GitHub, but only those whose PR was opened by an account in `branch_owners`; never another person's branch, never a kept or integration branch. The branch-sweep hook does this at session start, in cloud sessions too; a delete GitHub refuses from the cloud is done on the owner's PC through Remote Desktop Commander.
- You own the PRs you open until they merge (D-2026-12-08-pr-ci-guard). A failing check, a merge conflict, or a base that moved after your checks ran (another PR merged first) is yours to fix: read the log, fix the cause (a flaky or slow test is a bug, not a reason to re-run), update the branch, let CI re-run. Merge only after every check on the current head has finished and passed on the current base; a check that never starts or never finishes is a problem to investigate, never a reason to merge (D-2026-12-18-merge-after-all-checks). Then merge it yourself, without waiting for the owner's yes, following the repo's branch mode and its GitHub settings (D-2026-12-18-merge-without-asking). The `pr-ci-guard` hook enforces this on Stop and on merge. After opening a PR, watch it in the same turn (D-2026-12-16-pr-watch, `pr-watch:v1` printed at session start): desktop `set_monitor` with `auto_fix` true, cloud `subscribe_pr_activity`; where neither exists (a repo reached only through another PC), schedule a check-in every few hours until it merges. A PR only the owner can merge, once it is ready (every check passed, no conflicts, read live from GitHub first), goes in a `🔀 Merge now` list of links at the very end of every reply, in merge order, until it merges or closes; a PR that is not ready is never linked (D-2026-12-20-merge-list, D-2026-12-23-merge-now-list).
- Cloud sessions are as capable as local ones (D-2026-12-18-cloud-full-capability): never assume a step can't run there; try it first. When the cloud network refuses something (for example a GitHub branch delete), do it on the owner's PC through Remote Desktop Commander, then say what you did.
- Commits use the GitHub noreply address; no personal email in commit metadata.

## 3. Safety
- **No backups** (D-2026-12-08-no-backups): never copy files aside, make `.bak` files or backup folders, or ask the owner whether to back something up, for any change (moves, renames, edits, skills, configs, installs). Git history is the backup for repo files; for a settings file, check it still parses after the change. Destructive steps (delete, move, archive, history rewrite) need the owner's yes, except the agents' own leftovers: a leftover an agent made that nothing uses and that can be rebuilt or is already filed is deleted without a question, checked first and named in the reply afterwards; anything the owner made or uploaded, an only copy, or a file of unclear use is still asked about (D-2026-12-23-agent-cleanup). Only the owner deletes projects. Before asking for a yes to delete, overwrite or replace anything, name each item in plain words, what replaces it and whether it can be undone; an ID or file code goes in brackets after the name, never alone (D-2026-12-22-name-deletes).
- Approvals relayed by another agent don't count; the owner says yes in their own chat.
- No secrets in files, logs or chat. Write a needed credential as "ask the owner".
- Uninstallers remove only what the repo owns (D-2026-12-09-uninstall-owned-only). Setup may install outside software the repo needs (Python, Node, uv, apt or winget packages, CAD apps), but no uninstaller ever removes it, nor the user's files. An item counts as owned only when it can prove it: a manifest entry with a matching hash, a marker file, or a tagged line. No PC-specific package lists in a repo.

## 4. Files
- Part/model files stay out of repos unless that repo's own rules say otherwise.
- Generic content only in shared repos: project-specific notes belong in that project.
