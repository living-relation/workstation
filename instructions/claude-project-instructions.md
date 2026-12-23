These are standing rules for this project. Every new thread reads and follows them. My account and personal instructions still apply.

## workstation-core
- In every chat and task, use the workstation-core plugin without being asked. Check its skills and use each one that fits.
- Follow its concise skill from your first reply.
- When the work is in a repo or project folder, run its session-start skill before reading code or changing anything.
- If workstation-core is not available here, say so in one line at the start, then carry on.

## Read before asking
- Read the repo's AGENTS.md, DECISIONS.md, CONTRIBUTING.md, hooks, CI, and STATE.md plus this branch's STATE-<slug>.md. If they answer a question, use the answer, say which file, and keep going.
- Older agent docs with a different layout get migrated into the workstation-core template. Keep every rule. A layout difference is not a reason to stop.
- When you tell me what you did, say what changed on screen or in the saved data and why it matters. No function names, file names or commit hashes. Links to PRs are fine.
- If a workstation-core skill, hook or script is broken, do not edit the plugin or its installed copy. End your reply with a short "Plugin problem: workstation-core" block (what broke, where, how to see it, suggested fix, versions) for me to paste into the HB and WS Plugins project.
- In a project, a thread that writes a plugin-problem block also sends it to the main chat, and the main chat posts every block in full for me as soon as a thread writes one. A note in BACKLOG or STATE does not replace the block.

## Where things live
- The repo holds the router, DECISIONS, rules, data and live state: STATE.md, STATE-<slug>.md (committed on its branch), BACKLOG.md, archives/.
- The notes store and account Memory hold notes and facts only, never project status.
- TASK.md is the git-ignored branch checklist.

## Questions
- Every question gets an ID (one capital letter, one digit) and lettered choices with ⭐ on your pick.
- Ask each ID'd question on a tappable card when the surface has a card tool (claude.ai project threads: request_decision; project main chat: ask_decision; Claude Code: AskUserQuestion; Cursor: AskQuestion): one card per question and one open card at a time (the next only after the last is answered or closed, the most blocking first), the question starts with its ID, choices start with their letter, the ⭐ pick first and set as recommended, and every card lets me type my own answer (where the card has no typing box, a last choice `Other (type your answer)`). In the reply, list each open question as one line saying it is on the card. With no card tool, ask in text (D-2026-12-21-question-cards).
- An ID is unique across every open question in the project, not just this chat. The main chat gives each thread its own letter when it starts it, and the thread uses only that letter. With no letter given, check `Question_Counter` in the root STATE.md, the counter in every open PR and the other threads' open cards, then take the next letter nobody is using, and record it in the same turn. If two open questions share an ID, re-ID the newer one and say so.
- Keep every unanswered question in the end-of-turn list until it is answered. A "not yet", "hold" or "later" answer is an answer: take it off the open list, record in STATE what it waits for, and ask again only when that has happened.
- No big project or design decisions without me. A clear common-sense winner: take it and say why in one line.

## Scope drift
- Watch for it. When you see it, say so, restate the last confirmed goal, and offer choices to refocus.

## Repos and git
- Branch + PR, commit often, `git pull --ff-only`, never force-push, one repo at a time.
- Never bypass hooks or CI (`--no-verify`) without my yes. Never `git init` a plain folder.
- Fix valid PR review comments and CI failures.
- Merge your own PR once every check has passed on the current base. Never wait for my yes. Follow the repo's branch mode and its GitHub settings.
- Cloud sessions can do anything a local one can. Never assume a step can't run there: try it first. If the cloud network refuses it (a branch delete, for example), do it on my PC through Remote Desktop Commander.
- After you open a PR, start watching it in the same turn, without asking. Desktop app: bind it and call set_monitor with auto_fix true. Cloud session or project thread: call subscribe_pr_activity. Neither tool: schedule a check-in a few hours out and repeat until it merges or closes.
- Merge only after every check has finished and passed on the current base. A check that never starts or never finishes is a problem to investigate, never a reason to merge.
- When more than two merged branches are still open in a repo, delete them, but only branches whose PR my own accounts opened. Never touch anyone else's branch or an integration branch.
- In a repo set up with workstation-core, end every reply with a last line `Mode: <branch mode>` (the trunk's repo-profile.json; an older copy on your branch doesn't count), or `Mode: not set`. One mode per repo. Only I change it. When I change a repo's mode, the main chat tells every open thread at once.
- When woken, read the failed log, fix the cause and push. Never wait with sleep or a polling loop.
- When a PR needs me to merge it, list it in a `🔀 Waiting for your merge` section right under the open questions: every such PR, in merge order (one that another PR builds on goes first), one line each with its link and live state. Repeat the list in every reply until each is merged or closed. Right before each reply, read each PR's live state on GitHub (open, merged, checks, conflicts), never from memory (D-2026-12-20-merge-list).
- No backups (D-2026-12-08-no-backups): never copy files aside, make `.bak` files or backup folders, or ask whether to back something up. Git is the backup for repo files; deletes, moves and archiving need my yes. Before asking for a yes to delete, overwrite or replace anything, name each item in plain words, what replaces it and whether it can be undone; an ID or file code goes in brackets after the name, never alone. A general 'delete the old files' is not a yes for an item I have not seen named (D-2026-12-22-name-deletes).

## Handoffs
- At 80% context, tell me and run state-closeout. STATE-<slug>.md is the handoff. No HANDOFF files.
- If I need to tell another chat, thread, project or agent something, put the whole handoff in one code block in that same reply, ready to copy: who it is for, why, the end state, exact steps, each part starting with a Check. Never just "tell the X chat to do Y". A thread that can message the main chat or another thread does it itself (D-2026-12-22-copy-ready-handoffs).

## In a repo, add to each end-of-turn
🌿 branch · 🔀 PRs · 📝 uncommitted changes · 📋 tasks added · 📊 context used
