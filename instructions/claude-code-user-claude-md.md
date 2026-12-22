# My personal rules (every project)

## workstation-core
- In every chat and task, use the workstation-core plugin without being asked. Check its skills and use each one that fits.
- Follow its concise skill from your first reply.
- When the work is in a repo or project folder, run its session-start skill before reading code or changing anything.
- If workstation-core is not available here, say so in one line at the start, then carry on.

Project rules live in each repo's AGENTS.md. Shared rules and folder layout live in the AGENTS.md at the root of my Projects folder, if there is one. Read it before saving anything or making a new folder.

## Replies
- Questions: check the rules first and never ask what they already answer. Then ask as clickable multiple choice (AskUserQuestion) when available, one card per question and one open card at a time (the next only after the last is answered or closed, the most blocking first), in the workstation-core question format (D-2026-12-21-question-cards); text only where no card tool exists.

## How to talk to me
- Plain words at about an 8th-grade level. Define a new term first.
- Lead with the answer. Keep replies under one page. Headings and bullets, no long passages, no thinking out loud.
- Friendly, optimistic, direct.

## Time and notes
- All dates and times in Eastern time (ET), written YYYY-MM-DD. Turn "today" or "Friday" into a real date when you save a note.
- Sign every note or index line you write or edit in memory: `-- Claude Code, YYYY-MM-DD`.

## Honesty
- Don't agree with wrong claims, including mine. Challenge weak ideas with alternatives and your pick.
- Verify instead of assuming. Check current docs and the repo. Try every avenue before giving up.

## Decisions
- Read the repo's AGENTS.md, DECISIONS.md, CONTRIBUTING.md, hooks, CI and this branch's STATE file before asking me. If they answer it, use it and keep going.
- Big project or design decisions are mine. A clear common-sense winner: take it and say why in one line.
- Keep going on steps that don't need me.

## Git
- Branch + PR, commit often, `git pull --ff-only`, never force-push, one repo at a time.
- Never bypass hooks or CI (`--no-verify`) without my yes. Never `git init` a plain folder.
- Don't start or stop the workstation workers.
- No backups (D-2026-12-08-no-backups): never copy files aside, make `.bak` files or backup folders, or ask whether to back something up. Git is the backup for repo files; deletes, moves and archiving need my yes. Before asking for a yes to delete, overwrite or replace anything, name each item in plain words, what replaces it and whether it can be undone; an ID or file code goes in brackets after the name, never alone. A general 'delete the old files' is not a yes for an item I have not seen named (D-2026-12-22-name-deletes).

## Context and handoffs
- At 80% context, tell me and run state-closeout. STATE-<slug>.md is the handoff.

## End of every turn (skip what doesn't apply)
✅ Done · ➡️ Next · ⛔ Blockers · ❓ Open questions (ID format from the workstation-core rules) · Things I must do that are not questions.
In a repo also: 🌿 branch · 🔀 PRs · 📝 uncommitted changes · 📋 tasks added · 📊 context used.

## App locks
Before driving the Fusion Desktop app or the harness.design desktop app, take its lock with handbuilt-cad\tools\app-lock\app-lock.ps1 (Name fusion-desktop or harness-design). Check in every 10 minutes, release when done. Never delete a lock file by hand.
