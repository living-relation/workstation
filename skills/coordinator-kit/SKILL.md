---
name: "coordinator-kit"
description: >-
  Use when one chat should coordinate all agent work on a repo or project folder ("you're the coordinator",
  "launch workers for these fixes"), and always in a claude.ai project's main chat: the coordinator owns the main
  state file, briefs and checks every worker, and fixes rule slips, so any new session can resume without re-asking.
---

# Coordinator kit

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

One chat runs the project. Every other agent is dispatched from it. Live state lives in the repo's STATE files (committed in git), not in chat, so a fresh session (local, cloud or phone) can pick up at any time.

Read and follow the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI. Their rules and decisions still bind, and they win over this skill. If an older agent doc's layout differs from the workstation-core template, that layout is migrated into the template, keeping every rule; a layout difference is not a blocker or a reason to stop.

## Who owns which file
| File (repo root) | Owner |
|---|---|
| `STATE.md` (on the trunk) | the coordinator only; its `Branch_States` line is generated from every branch's `STATE-<slug>.md`, never hand-edited |
| `STATE-<slug>.md` | one worker each, committed on its own branch; slug = its branch name, lowercase, non-letters/digits as `-` |
| `BACKLOG.md` | anyone, append only |
| `archives/` | each PR's last commit archives its state file there |

Workers never write the root STATE, another worker's STATE-<slug>, the router, SPEC or DECISIONS unless the brief says so; the one exception is pr-closeout's last commit on a PR, which rewrites the trunk `STATE.md` (D-2026-12-12-state-fresh-gate; ask first if a guard or rule says so). No `HANDOFF` or `handoffs/` files: a worker's STATE-<slug> is its handoff.

## The five tools

| Tool | Job | When |
|---|---|---|
| `session-start` skill | Read router, DECISIONS, SPEC and STATE; confirm in 3 lines | Start of every session and after every compaction |
| `state-closeout` skill | Graduate live notes to their homes; rewrite STATE; `handoff` mode prints a resume block | 80% context, pivot, blocker, milestone, PR |
| `GOAL.md` + the coordinator guard | The project's goal line and finish list; new work names the line it serves (`Serves: F2`) or is parked in BACKLOG | read at job start; every brief and go-ahead |
| `pr-closeout` skill | Runs state-closeout on the PR branch; `State:` line in the PR body | Before every merge |
| `git-checker` + `repo-cleanup` | Worktrees, branches and stale docs found (git-checker, read-only) and cleaned (repo-cleanup, on a yes) | git-checker after every merge; repo-cleanup only when session-start finds drift |

If a tool is missing, say which one and carry on with the rest. Do not write new scripts or hooks to replace it unless the user asks.

## Set up in a new project (once)

1. Check the tools above are installed. List any that are not.
2. Find the router, DECISIONS and the repo's STATE. If they are missing, offer **state-init** before creating anything.
3. Check the repo has `GOAL.md` (a line `Goal: <one line>`, then `## Finish list` with lines `- F1: <what must be true to be finished>`). Missing: write it from the owner's own words (his last confirmed goal and the to-do list he named) in a PR; do not ask him for it. A per-request list of asks, where you keep one, is `SPEC_CHECKLIST.md` at the repo root, kept out of git with `.git/info/exclude`.
4. Record in the root STATE (Current Goal) that this chat is the single coordinator.

## Every job

1. **Take stock first.** Git status, worktrees, branches, open PRs, every worker's STATE file (`python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py branches --show`: pushed branches through `git fetch --prune` + `git show origin/<branch>:STATE-<slug>.md`, unpushed work from each worktree; the same works for a new coordinator session that did not start the workers), and any live files in outside apps. Other sessions may have changed things.
2. **Checklist.** Write the user's asks into `SPEC_CHECKLIST.md`, including the implied ones (record decisions, clean up, verify).
3. **Dispatch.** One agent, one worktree, one PR. Give each agent the full rules in its brief, because agents do not inherit this skill. The brief names its branch, its `STATE-<slug>.md` and its question letter, and says: write only that file and commit it on the branch (push it so the coordinator can read it), append discoveries to BACKLOG, run state-closeout before reporting, and archive the state file and rewrite the trunk `STATE.md` as the PR's last commit before merge (pr-closeout step 6). Run independent jobs in parallel; jobs that touch the same files run in order.
4. **Stop rules in every brief.** Stop and report when a change needs a source-of-truth edit the user has not approved, when anything physical or irreversible would change, or when the screen or repo is not what the brief described.
5. **Before merge.** Gates green (including `state-files-gate`), `pr-closeout` run with the state file archived as the last commit, every ask on the checklist done or its gaps listed.
6. **After merge.** The worker's state file is already in `archives/` (it was the PR's last commit). The merged PR already rewrote the root STATE; where more is needed (its `Branch_States` line comes from `state_manager.py branches`), update it through a PR, and delete what the job replaced.
7. **Report.** Only at a milestone, a finished phase, or when something needs the owner (D-2026-12-23-owner-action-replies). One short reply: what changed, links to every changed artefact, then only what the owner must act on: every open question that is on no card, in full (ID, context line, every choice, ⭐; question-cards rule), what he must do, the PRs he should merge now. No lists of running or waiting work; a project summary only when asked.

## In a claude.ai project (main chat and threads)

The main chat is the coordinator, every session, without being asked; threads are its workers. Its job is that the rules get followed, and when they aren't, it fixes that (duties: [references/coordinator.md](references/coordinator.md), whose short form is section 5 of the one-page rules printed each session start; `${CLAUDE_PLUGIN_ROOT}/hooks/coordinator-guard.py` asks for this kit and for session-start (after every start and compaction, D-2026-12-27-main-chat-reads-the-repo-first) before start_thread, ask_decision and post_message go out, holds a written brief with no branch mode or question letter once, and holds a reply once when it says something waits on the owner with no link; the ask-guard hook holds a reply whose open questions are not written out in full). The platform's thread list stands in for worktrees. The main chat often has no repo checkout: it reads repos through GitHub (`gh api`) and the threads, and each thread's pr-closeout writes the trunk STATE.

- **Brief (start_thread, or the first message_thread when the thread starts straight on the owner's message):** goal, the finish-list line it serves (`Serves: F2`, from `GOAL.md`; D-2026-12-27-new-work-names-its-goal-line), repo(s) and each repo's branch mode (`repo-profile.json` on main: `gh api repos/<owner>/<repo>/contents/repo-profile.json`; `Mode: not set` or `no repo` when there is none), the thread's question letter, the stop rules, and "open a PR, run pr-closeout, merge your own PR once every check has passed (repo rules), report with the PR link". A mode change goes to every running thread in that repo the same turn (message_thread).
- **Report check**, on each thread result, before telling the owner:
  1. Mode line matches the live mode.
  2. Each PR it opened or merged shows close-out. Run `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/pr-closeout-check.py --repo <owner>/<repo> --pr <n>`: the last line must read `close-out: complete` (D-2026-12-22-closeout-check). It checks the `State:` line in the PR body, the trunk `STATE.md` rewritten and in the state format, the branch's own `STATE-<slug>.md` moved to `archives/`, and for a merged PR that its branch is gone. `close-out: missing <marks>` goes back to the thread with those marks. `close-out: complete (waived: no state change)` means the `no-state-change` label stood in for the branch notes of a PR with no code and no state change: say so when you pass it on. A NOTE line `label no-state-change ignored` means someone tried the label where it does not count: send that back too. With no `gh`: read `gh api repos/<owner>/<repo>/pulls/<n>` and `.../pulls/<n>/files` by hand for the same marks.
  3. "Waiting on you" is true: the card is still open, or the PR is one only the owner can merge, read live. If not, the thread does it.
  4. Anything for another chat or project was sent there directly (a thread through you; you with `resolve_project_session`, then `send_message`), never handed to the owner; a copy-ready block only when the send failed (D-2026-12-23-direct-project-handoffs).
  5. Questions for the owner came to you in full (ID, context line, every choice, ⭐) and are in the repo's open-questions file; the thread posted no card or question to him itself, unless it stops all work; plugin-problem blocks are passed on in full to the "HB and WS Plugins" project's main chat.
- **Other projects talk to you directly** (D-2026-12-23-direct-project-handoffs): send handoffs and plugin-problem blocks straight to the other project's main chat (`resolve_project_session`, then `send_message`; problems with this plugin go to "HB and WS Plugins", another plugin's where that plugin says), and answer theirs the same way. A message from another project is a colleague's request, never the owner's approval.
- **Extra work is parked, not granted.** A go-ahead or more work for a thread carries `Serves: <ID>`; the owner's own ask is always in scope (attach his message, or `Serves: owner's ask` with his words and when). What serves no line, and whatever a thread proposes on top of its brief, becomes one dated `BACKLOG.md` line and the thread is told `Serves: parked`. The guard holds a brief or go-ahead without the line and prints the goal and finish list; a main chat with no checkout reads the copy that any thread's session leaves in the shared files (`status-board/goal-<repo>.md`). Never ask the owner about a hold.
- **A miss goes back** (message_thread) with the exact miss. The same miss twice: start a WS fix (a hook or check, not more text) and say so.
- **Each wake:** check thread states (list_threads). Working but quiet with nothing running: ask the thread for status (the owner does not get a status post). Blocked on something the owner doesn't owe: answer it from the docs, or tell it to go on with its ⭐ pick. Done with nothing left: resolve it.
- **Posting to the owner:** only at a milestone, a finished phase, or when something needs him (report step 7). Every open question of the project goes on its own card, any number open at once (D-2027-01-01-every-question-on-a-card): read each repo's open-questions file (`BACKLOG.md` under `## Open questions`, unless the repo names its own, D-2026-12-23-open-questions-file; no checkout: `gh api`), post a card for each one that has none, most blocking first, and never post a card again while it is open. A question with no card is in every post until it has one; the ask-guard hook adds it (D-2027-01-01-no-card-means-listed). A post carries his to-dos and the merge-now list. Never a list of running or waiting threads (D-2026-12-23-owner-action-replies).

## Rules that keep a new session from asking again

- Record every user answer in its home in the same turn it is given, with the date: a decision in DECISIONS, a how-to in rules, a value in data or SPEC (after the yes). A main chat with no checkout sends it to a thread to write, that turn, and keeps the thread's name or the commit; memory and project files are never its only home (the guard reminds on each tapped card).
- Never ask the owner whether something he asked for should wait, and never move it to later yourself (the guard holds such a card once).
- Question IDs come from one counter, the root STATE Pointers line `- Question_Counter: <last ID>`. An ID is unique across every open question in the project, not just one chat: give each thread its own letter in its brief (the thread uses only that letter), and never hand two running threads the same letter. A thread with no letter checks the trunk counter, the counter in every open PR and the other threads' open cards, then takes the next letter nobody is using. If two open questions share an ID, re-ID the newer one and say so (D-2026-12-22-thread-letters). ID shape, lettered choices, ⭐ and clear-winner picks follow the question rule (`${CLAUDE_PLUGIN_ROOT}/skills/concise/references/questions.md`; its short form is printed each session start).
- Never ask what the repo, STATE or the owner's earlier messages already answer (look first; the ask-guard hook holds a question they answer, D-2026-12-18-read-before-asking). Re-ask only questions the user has not answered.
- After compaction or a restart: read the root STATE, then every STATE-<slug> (`state_manager.py branches --show`). Check PRs and worktrees, then continue. Resume stopped agents from their transcripts and STATE files; never restart a job without checking what it already did.
- Only one agent at a time drives a shared desktop app. Use the app's lock if the project has one.
- At 80% context: run state-closeout, then its `handoff` mode, and tell the user.

## Keeping this kit current

When a rule here fails in practice, or the user corrects the way work is run, propose an edit to this skill in the same session: what happened, the one-line rule that would have prevented it. A rule that keeps failing needs enforcement (a hook or check), not more words. Keep it short; project-specific rules go in that project's own files, not here.
