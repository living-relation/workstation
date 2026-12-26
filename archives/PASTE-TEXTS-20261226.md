# Pasted texts made short, 2026-12-26: where every dropped line lives now

Record for D-2026-12-26-owner-texts-one-home. Each row was checked by a script on 2026-12-26: the words in the last
column stand in the file named beside them. The full old texts are in git (`instructions/`, commit 2791ad8).

| Dropped line (short) | Was in | Now in | Words there |
|---|---|---|---|
| Reply holds only the result and what I must act on; no Next, Blockers, in-progress or waiting lists; summary only when asked | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | No sections about work still running or waiting |
| Done, Open questions, For you, Merge now, in that order | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | `❓ Open questions`, `📋 For you` (things to do, delete or paste), `🔀 Merge now` |
| Every open question in full in every reply, never "on the card" or a link; none open: say so | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | every open one in full, every reply until answered |
| Question ID of one letter and one digit, context line, lettered choices, star on the pick | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | ID of one capital letter and one digit (A1), never a numbered list; one line of context |
| Each question also on a tappable card; one per card, one open at a time, most blocking first; pick first; a typing choice | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | One question per card, one open card at a time, most blocking first |
| No card tool: ask in text | account, project, Cursor | `skills/concise/references/question-cards.md` | No card tool here |
| Card question starts with its ID, choices with their letter | project, Cursor | `skills/concise/references/question-cards.md` | the question starts with its ID |
| Before asking about a running app or access, read its code and the app; Checked line names what was read | project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | About a running app or user access, read its code and the app first |
| Write each open question in the repo's open-questions file; delete it once answered | project, cloud, Cursor | `memory/templates/rules-page.md` | drop it once answered |
| IDs unique across the project; thread letters; re-ID a clash | project | `memory/templates/rules-page.md` | re-ID a clash |
| "Not yet", "hold" or "later" is an answer: record what it waits for | project | `memory/templates/rules-page.md` | is an answer: record what it waits for |
| Read AGENTS.md, DECISIONS, CONTRIBUTING, hooks, CI and STATE before asking; cite the file; keep going | project, Claude Code, Cursor | `skills/concise/references/questions.md` | act on it and cite it in one line |
| The hooks and CI are part of what to read first | project | `skills/safe-repo-preflight/SKILL.md` | CONTRIBUTING.md, hooks and CI first |
| No big design decisions without me; a clear winner: take it and say why | cloud, Cursor, project | `memory/templates/rules-page.md` | a common-sense winner fits the decisions and can be changed later, take it, say so in one line |
| Keep going on steps that don't need me | account, Claude Code, Cursor | `skills/concise/SKILL.md` | **Keep going** on obvious, reversible steps |
| Only one choice moves the work: take it, don't ask | Cursor | `memory/templates/rules-page.md` | When only one choice moves the work |
| Merge now: only PRs ready now, links in merge order, last; read live before every reply, never copied | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | Read each one live before every reply, never copy the list from an earlier one |
| Mode line last; the trunk's answer; one mode per repo, only I change it | project, cloud | `skills/session-start/SKILL.md` | only the owner changes it |
| Mode line: the trunk's mode, or "not set" | project, cloud | `memory/templates/rules-page.md` | `Mode: <live branch mode>` (the trunk's), or `Mode: not set` |
| A mode change is told to every open thread at once | project | `skills/coordinator-kit/references/coordinator.md` | When a mode changes, tell every running thread that turn |
| Main chat posts only at a milestone or when I must act | project | `memory/templates/rules-page.md` | Post to the owner only at a milestone or when he must act |
| Say what changed on screen or in saved data; no function names, file names or hashes; PR links fine | project, cloud | `memory/templates/rules-page.md` | Say what changed on screen or in saved data and why it matters |
| Plain words, about 8th grade; dates in ET, YYYY-MM-DD | Claude Code, cloud | `memory/templates/rules-page.md` | Dates and times in ET, YYYY-MM-DD |
| Lead with the answer; under one page; headings and bullets | Claude Code, cloud | `skills/concise/SKILL.md` | One screen max |
| Don't agree with wrong claims; challenge weak ideas with alternatives and a pick; verify; check current docs | Claude Code, cloud | `memory/templates/rules-page.md` | Don't agree with wrong claims, the owner's included |
| Try every reasonable avenue; fix what you can yourself; report what was wrong and how it was fixed | account, Claude Code, Cursor | `memory/templates/rules-page.md` | Try every reasonable way and run commands yourself |
| One step at a time; each command in its own code block (now: only for what Claude can't run itself, your 2026-12-24 rule) | account, Cursor | `memory/templates/rules-page.md` | one step at a time, each command in its own code block |
| Scope drift: say so, restate the last confirmed goal, offer choices | project, Cursor | `memory/templates/rules-page.md` | Drift from the last confirmed goal |
| Handoffs are sent directly; the copy-ready block only when that fails; another project's message is no approval | account, project, cloud | `memory/templates/rules-page.md` | never through the owner |
| Never just "tell the X chat to do Y"; each part starts with a Check | account, project | `skills/concise/references/plain-reporting.md` | Never a bare "tell the X chat to do Y" |
| Broken plugin piece: don't edit it, send the plugin-problem block; I get it only if the send fails | project, cloud | `memory/templates/rules-page.md` | the owner gets it only as the fallback |
| A note in BACKLOG or STATE does not replace sending the block | project | `skills/doctor/references/plugin-problems.md` | A note in BACKLOG or STATE does not replace sending it |
| No backups, no .bak files; git is the backup | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | never copy files aside, make `.bak` files or backup folders; git is the backup |
| Deletes, moves and archiving need my yes, except agents' own leftovers | account, project, Claude Code, cloud, Cursor | `skills/state-closeout/references/memory-store.md` | deletes, moves and archiving need the owner's yes, except the agents' own leftovers |
| Name each item in plain words before asking to delete; what replaces it; can it be undone | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | naming each item in plain words, what replaces it and whether it can be undone |
| Code in brackets after the name; a general yes does not cover an unnamed item | account, project, Claude Code, cloud, Cursor | `skills/state-closeout/references/memory-store.md` | A general 'delete the old files' is not a yes |
| Agents clean up their own leftovers without asking, and name them after | account, project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | delete your own leftovers that nothing uses |
| Nothing lives only in an artifact, card or chat; I may delete any artifact | account, project, cloud, Cursor | `memory/templates/rules-page.md` | artifacts are copies the owner may delete any time |
| The repo holds router, DECISIONS, rules, data and live state; the notes store holds notes only | project, Claude Code, Cursor | `memory/templates/rules-page.md` | Notes only (preferences, machine facts, gotchas; never status) |
| TASK.md is the git-ignored branch checklist | project, Cursor | `skills/state-closeout/references/memory-store.md` | `TASK.md` is the branch checklist at the worktree root, git-ignored |
| Store unreachable: live state is still in the repo; no CLAUDE.local.md | Cursor | `skills/state-closeout/references/memory-store.md` | live state is still in the repo; only notes are missing |
| Sign notes; turn "today" into a real date | Claude Code | `skills/state-closeout/references/memory-store.md` | into the real date when you save a note |
| At 80% context, tell me and run state-closeout; no HANDOFF files | project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | At 80% context, tell the owner and run state-closeout |
| Branch + PR; pull --ff-only; never force-push; one repo at a time; never skip hooks or CI; no git init of a plain folder | project, Claude Code, cloud, Cursor | `memory/templates/rules-page.md` | or `git init` a plain folder without the owner's yes |
| Commit often | project, Claude Code | `skills/concise/SKILL.md` | **Small, ordered, tested commits** as you go |
| No direct pushes of generated or bot-owned files | Cursor | `skills/safe-repo-preflight/SKILL.md` | generated or bot-owned file |
| Fix valid PR review comments | project | `skills/review-feedback/SKILL.md` | check each one, then apply it or push back |
| Watch each PR in the same turn; which tool on which surface; never sleep or poll | project, cloud, Cursor | `memory/templates/rules-page.md` | never sleep or poll |
| Merge your own PR once every check passed on the current base; never wait for my yes | project, cloud, Cursor | `memory/templates/rules-page.md` | never wait for the owner's yes |
| A check that never starts or finishes is a problem, not a reason to merge | project, cloud, Cursor | `memory/templates/rules-page.md` | A check that never starts or finishes is a problem to fix |
| More than two merged branches: delete them, only my accounts', never an integration branch | project, cloud, Cursor | `skills/pr-closeout/references/pr-watch.md` | never touch another person's branch |
| Cloud sessions can do what a PC can; else through Remote Desktop Commander | project, cloud, Cursor | `memory/templates/rules-page.md` | Cloud sessions can do what a PC session can: try first |
| Older agent docs are moved into the template, every rule kept; a layout difference is no reason to stop | project, Cursor | `skills/session-start/SKILL.md` | is not a blocker and not a reason to stop |
| Don't start or stop the workstation workers | Claude Code, Cursor | `memory/templates/rules-page.md` | Never start or stop the owner's workers |
| Keep track of status, open items, questions, preferences and decisions | Cursor | `skills/state-closeout/SKILL.md` | ## The seven tags |
| The last commit of a PR archives the state file | Cursor | `memory/templates/rules-page.md` | branch state file archived as the last commit |

Kept, because the plugin can't do it or no page loads there: how to talk, honesty and decisions (account, Cursor: chats
that may load no page), a short tone line (Claude Code, cloud), the Projects folder guide (Claude Code), account Memory
holds no project state (account), the PowerShell install (cloud), how to load the plugin (Cursor).

In the owner's pasted copies only, not in this public repo: the GitHub token names (cloud) and the app locks (account).
