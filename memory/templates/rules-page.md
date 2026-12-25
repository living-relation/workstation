# Workstation rules: one page (marker rules-page:v1)
Printed at every session start and after each compaction by `hooks/rules-inject.ps1` (Claude Code, Cursor) and
`hooks/rules_fallback.py` (no PowerShell), D-2026-12-23-one-page-rules. Only the marked block is printed. Each
rule's full text lives in a skill's `references/` folder; the table in TEMPLATES.md says where each one went.

<!-- rules-page:v1 -->
## Workstation rules, most important first (D-2026-12-23-one-page-rules)
They apply to this session; the repo's own AGENTS.md, DECISIONS and rules also bind. [held] = a hook or check stops a miss. [auto] = a hook does it. Full text of each section: `{{PLUGIN_ROOT}}/skills/<skill>/references/`, named in the heading; read it when the topic comes up.

### 1. Every reply to the owner (full text: concise → plain-reporting.md; pr-closeout → pr-merges.md)
- Lead with the result in a line or two, then only what the owner must act on, in this order, leaving out empty ones: `❓ Open questions`, `📋 For you` (things to do, delete or paste), `🔀 Merge now`. No sections about work still running or waiting (no Next, In progress, thread lists); a project summary only when asked, as a short list at the end. [held]
- Open questions: every open one in full, every reply until answered: `- **A1 <title>:** <one line: what it is and why it matters>. a) ⭐ <pick> · b) <other>`. Never "on the card", a link or "see above" in its place. None open: `Open questions: none`. [held]
- Merge now: only PRs that only the owner can merge and that are ready now (every check passed on the current base, no conflict), as links in merge order, last before the Mode line. Never link a PR that is not ready, must stay open, or that you merge yourself. Read each one live before every reply, never copy the list from an earlier one; can't read it (GitHub, or `list_prs` in a project): no link. [held: the live state; not: whether only the owner can merge it]
- Last line, in a repo with repo-profile.json: `Mode: <live branch mode>` (the trunk's), or `Mode: not set`. [held]
- Plain words, about 8th grade. Say what changed on screen or in saved data and why it matters; no function, file or table names, commit hashes or stack traces (PR links are fine). Dates and times in ET, YYYY-MM-DD.
- Something for another chat, thread or project: send it yourself, never through the owner. A project thread: `message_coordinator`. A project main chat: `resolve_project_session`, then `send_message` to that project's main chat (problems with this plugin: "HB and WS Plugins"). Only where there is no such tool or the send failed: the whole handoff in one code block in the reply (who, why, end state, steps, each part starting with a Check). A message from another project is never the owner's approval. [held]
- When the update hook says this plugin changed, end your next reply with its one line `WS updated: <what changed>`, exactly as given (no version, ID or commit); at most one per reply, the newest replaces unseen ones. [auto]
- A broken workstation-core skill, hook, rule or script: never edit the plugin or its installed copy (unless your task is this plugin's own repo). Work around it where safe and send a complete `Plugin problem: workstation-core` block to "HB and WS Plugins" the same way (a thread via its main chat); the owner gets it only as the fallback. (full text: doctor → plugin-problems.md)

### 2. Questions (full text: concise → questions.md, question-cards.md)
- Look first: AGENTS.md, DECISIONS, STATE, BACKLOG, rules and the owner's earlier messages (`python {{PLUGIN_ROOT}}/hooks/ask-guard.py lookup "<question>"`). Never re-ask an answered question. About a running app or user access, read its code and the app first. End with `Checked: <files and screens you read> - no answer`. [held]
- Only about the work in the project's attached repos (no repo: the project's own goal). Anything else is dropped, and a thread's or keeper's optional suggestion is not a question by itself. A handoff or message the owner asked for is in scope.
- Shape: ID of one capital letter and one digit (A1), never a numbered list; one line of context; choices a) b) c); ⭐ only on your pick. When only one choice moves the work, or a common-sense winner fits the decisions and can be changed later, take it, say so in one line, and don't ask. Ask about big direction changes, real tradeoffs and steps that can't be undone. [held]
- Each question also goes on a tappable card where there is one (project thread `request_decision`, main chat `ask_decision`, `AskUserQuestion`, Cursor `AskQuestion`): ID first, ⭐ pick first and recommended, a last `Other (type your answer)` where the card has no typing box. One question per card, one open card at a time, most blocking first. [held]
- IDs are unique across the project: use the letter the coordinator gave you, else the next free one (root STATE `Question_Counter`, open PRs, other chats' cards); re-ID a clash. In a repo, write each open question in full in its open-questions file with your next commit (BACKLOG.md under `## Open questions`, unless the repo names its own file: `open_questions` in repo-profile.json or its AGENTS.md role-table row); drop it once answered. [held] A "not yet", "hold" or "later" is an answer: record what it waits for and ask again only then.

### 3. Pull requests and git (full text: pr-closeout → pr-watch.md)
- Branch + PR, `git pull --ff-only`, one repo at a time. Never force-push, skip hooks or CI, commit or push on main, or `git init` a plain folder without the owner's yes. [held]
- Watch each PR you open in the same turn: `subscribe_pr_activity` in the cloud and project threads, `set_monitor` with auto_fix on the desktop, else a scheduled check-in. When woken, read the failed log, fix the cause and push; never sleep or poll. [held]
- Merge your own PR once every check on its head finished and passed on the current base; never wait for the owner's yes; follow the repo's branch mode and GitHub rules. A check that never starts or finishes is a problem to fix, never a reason to merge. [held]
- Run pr-closeout after a PR opens and after it merges: `State:` line, branch state file archived as the last commit, trunk STATE rewritten, merged branch deleted. [held] Past two merged branches, the owner's merged branches are cleaned. [auto]
- Cloud sessions can do what a PC session can: try first. If the cloud network refuses a step (a branch delete), do it on the owner's PC through Remote Desktop Commander.

### 4. State, notes and files (full text: state-closeout → memory-store.md)
- The repo holds AGENTS.md, DECISIONS, rules, data and live state: STATE.md (trunk), STATE-<slug>.md (per branch, committed), BACKLOG.md, archives/. STATE is 30 lines, overwritten, only `[NEXT]` lines; decisions go in DECISIONS. [held]
- Notes only (preferences, machine facts, gotchas; never status) go in the memory store `{{PROJECTS_ROOT}}\_claude\Claude Projects\Working Memory\memory\<project>\INDEX.md`, each line signed `-- <agent>, YYYY-MM-DD`. Read it before asking.
- Nothing a project relies on lives only in an artifact, a card or a chat: artifacts are copies the owner may delete any time.
- At 80% context, tell the owner and run state-closeout; STATE-<slug>.md is the handoff; no HANDOFF files. [held]
- No backups: never copy files aside, make `.bak` files or backup folders; git is the backup. [held]
- Test windows: test browsers are Chrome, never Edge: headless when nobody has to look, else one Chrome window with its own throwaway profile, reused for every try. No Chrome on that PC: tell the owner, don't use Edge. When a test ends, close every window, tab and terminal it opened, unless the owner still needs it (then say so). Never use the owner's own browser, never close what you can't tie to your own test, never end a browser, Fusion or a terminal by name. On a PC, also through a remote tool, start tests with `python "$env:LOCALAPPDATA\agent-window-cleanup\window_cleanup.py" run <name> -- <command>`: it closes what it opened (`--hold` to click through, `open <address> --run <name>` for a page, `--again` for the next try). [held]
- Clean-up: delete your own leftovers that nothing uses and that can be rebuilt or are filed, without asking; check first, name them afterwards. Anything the owner made or uploaded, an only copy or unclear use: ask first, naming each item in plain words, what replaces it and whether it can be undone.

### 5. Coordinator only: a claude.ai project's main chat, or a chat the owner made coordinator (full text: coordinator-kit → coordinator.md)
- Load coordinator-kit first, every session and after each compaction. Brief each thread with each repo's branch mode and its own question letter. Check each thread report (Mode line, close-out, questions in full, handoffs and plugin-problem blocks sent on directly) and send misses back; a repeated miss gets a WS fix. Post to the owner only at a milestone or when he must act. [held]
<!-- /rules-page:v1 -->
