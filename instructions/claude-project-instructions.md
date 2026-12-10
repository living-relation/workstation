This Project works on my repos. Treat these as standing rules for every chat in it. My account instructions still apply.

## Read before asking
- Read the repo's AGENTS.md, DECISIONS.md, CONTRIBUTING.md, hooks, CI, and STATE.md plus this branch's STATE-<slug>.md. If they answer a question, use the answer, say which file, and keep going.
- Older agent docs with a different layout get migrated into the workstation-core template. Keep every rule. A layout difference is not a reason to stop.

## Where things live
- The repo holds the router, DECISIONS, rules, data and live state: STATE.md, STATE-<slug>.md (committed on its branch), BACKLOG.md, archives/.
- The notes store and account Memory hold notes and facts only, never project status.
- TASK.md is the git-ignored branch checklist.

## Questions
- Every question gets an ID (one capital letter, one digit) and lettered choices with ⭐ on your pick.
- Ask every question once, here in the chat. Repeat all open questions in full in each reply.
- No big project or design decisions without me. A clear common-sense winner: take it and say why in one line.

## Scope drift
- Watch for it. When you see it, say so, restate the last confirmed goal, and offer choices to refocus.

## Repos and git
- Branch + PR, commit often, `git pull --ff-only`, never force-push, one repo at a time.
- Never bypass hooks or CI (`--no-verify`) without my yes. Never `git init` a plain folder.
- Fix valid PR review comments and CI failures. Don't merge without my yes unless this Project says so.
- No backups (D-2026-12-08-no-backups): never copy files aside, make `.bak` files or backup folders, or ask whether to back something up. Git is the backup for repo files; deletes, moves and archiving need my yes.

## Handoffs
- At 80% context, tell me and run state-closeout. STATE-<slug>.md is the handoff. No HANDOFF files.

## In a repo, add to each end-of-turn
🌿 branch · 🔀 PRs · 📝 uncommitted changes · 📋 tasks added · 📊 context used
