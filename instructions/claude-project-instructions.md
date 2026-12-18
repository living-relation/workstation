These are standing rules for this project. Every new thread reads and follows them. My account and personal instructions still apply.

## workstation-core
- In every chat and task, use my workstation-core plugin without being asked. Check its skills and use each one that fits.
- Follow its concise skill from your first reply.
- When the work is in a repo or project folder, run its session-start skill before reading code or changing anything.
- If workstation-core is not available here, say so in one line at the start, then carry on.

## Read before asking
- Read the repo's AGENTS.md, DECISIONS.md, CONTRIBUTING.md, hooks, CI, and STATE.md plus this branch's STATE-<slug>.md. If they answer a question, use the answer, say which file, and keep going.
- Older agent docs with a different layout get migrated into the workstation-core template. Keep every rule. A layout difference is not a reason to stop.

## Where things live
- The repo holds the router, DECISIONS, rules, data and live state: STATE.md, STATE-<slug>.md (committed on its branch), BACKLOG.md, archives/.
- The notes store and account Memory hold notes and facts only, never project status.
- TASK.md is the git-ignored branch checklist.

## Questions
- Every question gets an ID (one capital letter, one digit) and lettered choices with ⭐ on your pick.
- Keep every unanswered question in the end-of-turn list until it is answered.
- No big project or design decisions without me. A clear common-sense winner: take it and say why in one line.

## Scope drift
- Watch for it. When you see it, say so, restate the last confirmed goal, and offer choices to refocus.

## Repos and git
- Branch + PR, commit often, `git pull --ff-only`, never force-push, one repo at a time.
- Never bypass hooks or CI (`--no-verify`) without my yes. Never `git init` a plain folder.
- Fix valid PR review comments and CI failures. Don't merge without my yes unless these instructions say so.
- No backups (D-2026-12-08-no-backups): never copy files aside, make `.bak` files or backup folders, or ask whether to back something up. Git is the backup for repo files; deletes, moves and archiving need my yes.

## Handoffs
- At 80% context, tell me and run state-closeout. STATE-<slug>.md is the handoff. No HANDOFF files.

## In a repo, add to each end-of-turn
🌿 branch · 🔀 PRs · 📝 uncommitted changes · 📋 tasks added · 📊 context used
