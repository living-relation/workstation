# State init: no-git folder

Part of the state-init skill. SKILL.md says when to read this file; its hard rules still bind.

Paths: `${CLAUDE_PLUGIN_ROOT}` is the plugin's folder (if unfilled: two levels above the state-init skill folder).

## No-git folder (branch mode `no-git`, D-2026-12-18-no-git-mode)
A plain folder with no git (no `.git` here or above) still gets live state. Do not run `git init` unless the owner asks.
- Step 1c: `repo_profile.py branch-mode --repo <dir> --mode no-git`, no question. Step 1b still applies.
- Skip step 1d (autopilot needs issues and PRs), the `.gitignore` line, the git hook pack, every CI gate, PR base watch, step 4b and step 4c.
- Step 4 router, DECISIONS, rules and SPEC are written in place after the owner's yes on the plan (no branch).
- Step 5: `state_manager.py init --repo <dir>` works here: `STATE.md` (Branch `none (no git)`), `BACKLOG.md`, `archives/` at the folder root. The other `state_manager.py` commands need git and are skipped.
- Step 6: `state_lint.py --repo <dir>` lints the folder's STATE files and the BACKLOG title; it must exit 0. Nothing runs it on its own (no hook, no CI), so state-closeout runs it each time.
- Step 7: no commit or PR; report each role, its path and `created`, `exists` or `migrated`. If the folder later becomes a git repo, rerun state-init with `--replace` on the branch mode.
