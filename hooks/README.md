# Plugin hooks

Claude hooks are in `hooks.json`, Cursor hooks in `cursor-hooks.json` (the Cursor manifest `hooks` path).
Every script and its test is listed in `automation.yml`.

## Rules at session start (`rules-inject.ps1`)

Owner decision 2026-11-22 and D-2026-12-23-one-page-rules: the workstation-core rules are one short page, most
important first (`memory/templates/rules-page.md`, marker `rules-page:v1`: replies to the owner, questions, pull
requests and git, state and notes, coordinator). Each rule's full text lives in a skill's `references/` folder,
read when the topic comes up: concise (questions, question cards, plain reporting), pr-closeout (PR watching, the
merge-now list), doctor (plugin problems), state-closeout (memory store), coordinator-kit (coordinator duties);
the page names each one, with `{{PLUGIN_ROOT}}` filled with this plugin's folder. The page stays under Claude Code's
10,000-character hook cap (tests: under 9,500), so `hooks.json` runs this hook once; `-Part 2` and `-Part 3` from
an older three-part `hooks.json` print nothing. The page loads from this hook in Claude Code (SessionStart, including
after each compaction) and the Cursor desktop app (sessionStart, `additional_context`). Cloud sessions run them (checked 2026-12-18); the cloud setup script
(`instructions/claude-cloud-environment-setup-script.sh`) installs PowerShell so every `.ps1` hook runs in full there
(D-2026-12-18-cloud-full-capability). A sandbox still without PowerShell cannot run the `.ps1` hooks, so `run-ps.sh`
loads the rules through `rules_fallback.py` when Python is there, else reports WORKSTATION RULES NOT LOADED once
per session (see Launcher). A Cursor My Machines worker session loads the local plugin's skills and rules but
not its hooks, and a Cursor cloud machine loads no local plugin at all (Cursor docs, checked 2026-12-23): there the pasted User Rules tell the agent to read the plugin
from GitHub (D-2026-12-23-cursor-cloud-loads-from-github). Chat on claude.ai ignores plugin hooks and Cowork loads them (claude.com/docs/plugins/platform-support, checked 2026-12-18). The new unified experience, where chat and Cowork are one app, may load them: unified experience only, unverified.
`install.ps1` no longer creates or appends them in `~\.claude\CLAUDE.md` or `~\.cursor\rules`. If an older install
already appended a marked block there, it stays; the hook skips the page only when that file has the `rules-page`
block. Placeholders come from
`WORKSTATION_PROJECTS_ROOT` or `%LOCALAPPDATA%\Workstation\workstation.json`. No projects root: silent exit 0.
An unexpected error is a loud fail (still exit 0, so the session is not blocked). Claude Code gets `systemMessage`
(the visible warning) and `additionalContext` inside `hookSpecificOutput` (`hookEventName` `SessionStart`).
Cursor `sessionStart` cannot show a user message (`https://cursor.com/docs/hooks`), so the same instruction goes
in `additional_context` only. The instruction tells the agent to open its reply with
`WORKSTATION RULES NOT LOADED: <reason>`. `state-inject.ps1` uses the same loud fail.
Chat on claude.ai runs no plugin hooks (unified experience: unverified, see above) and reads no local files; `<Projects>\AGENTS.md` still carries both blocks for agents
without hooks. The paste texts carry no header check (D-2026-12-03-no-paste-header-check): sessions with no hook
(cloud, claude.ai chat) have no header to look for. Each paste text has a workstation-core block that tells Claude to use the plugin and, where the one-page rules are not
shown, to read the copy in the concise skill (`skills/concise/references/rules-page.md`, made by `scripts/gen-rules-copy.py`), so a
session with no hook still gets every rule (D-2026-12-18-paste-texts-name-plugin, D-2026-12-26-owner-texts-one-home).

## Subagent rules (`subagent-rules.ps1`)

Claude Code `SessionStart` context does not reach a Task-tool subagent. `hooks/hooks.json` runs this script on
`SubagentStart` (no matcher, so every agent type gets it). The event name and output schema are in
`https://code.claude.com/docs/en/hooks` (SubagentStart): `hookSpecificOutput.hookEventName` is `SubagentStart`
and `additionalContext` is a short form of the memory-store rules, starting
with the `rules-inject:` header. For the built-in `web-fetch` subagent, Claude Code runs `SubagentStart` hooks
from managed settings only, so this plugin hook does not fire there.

Cursor is out of scope. Its `subagentStart` hook can only return `permission` `allow` or `deny` (and
`user_message` when denied). It has no `additional_context` (`https://cursor.com/docs/hooks`). `"ask"` is
treated as deny. `hooks/cursor-hooks.json` does not wire this script.

## Launcher

Every Claude command is `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run-ps.sh" "${CLAUDE_PLUGIN_ROOT}/<path>/<script>.ps1" [args]`
(most scripts are in `hooks/`; memory-link-guard, context-guard and pr-closeout-nudge run from `memory/hooks/` and
`context/claude/` with `-FromPlugin`, see `context/README.md`).
`context-guard` is the exception: `run-ps.sh` runs its Python version (`hook_fallback.py`) first when there is a
usable Python, and PowerShell only without one, because PowerShell's cold start can outlast the hook's 15 s
(D-2026-12-23-context-guard-python-first).
`run-ps.sh` runs every other script with `powershell`, else `pwsh`; stdin, stdout and the exit code pass
through (exit 2 still blocks). With neither on PATH (Linux cloud sessions such as Claude Code web and
mobile, containers, WSL) it always exits 0:
- `Stop` for `state-lint-stop` and `context-guard`, `PreCompact` for `context-guard`, and `PostToolUse`
  for `pr-closeout-nudge` run `hook_fallback.py` with `python3` (else `python`): the same STATE lint
  (exit 2 blocks once), 80% context handoff and pr-closeout reminder (D-2026-12-12-state-fresh-gate). It
  prints only when it acts and honours `stop_hook_active`, so it never loops. No Python: nothing.
- Any other event or script than those and `SessionStart` or `SubagentStart` (other `Stop`, `PreToolUse`
  and `PostToolUse` hooks, and so on) prints nothing. Output on `Stop` is fed back to the agent after every
  reply, which looped the session.
- On `SessionStart` or `SubagentStart`, `rules-inject`, `state-inject` and `subagent-rules` run
  `rules_fallback.py` with `python3` (else `python`). It prints the same text as the PowerShell hook from
  the same templates, state tools and `subagent-rules.ps1` lines. With no projects root (a cloud session),
  paths show as `<Projects>`. Other scripts (`agents-md-only-warn`) print nothing.
- If Python is missing or the fallback fails, it prints the loud fail (`systemMessage` plus
  `additionalContext`) at most once per session and event. The marker is an empty file
  `${TMPDIR:-/tmp}/workstation-rules-warned-<session_id>-<event>`; with no `session_id` it prints every time.
  `hookEventName` is copied from the payload's `hook_event_name`, or `SessionStart` when absent.

Claude Code runs hook
commands with `sh -c` on Linux and macOS and with Git Bash on Windows
(`https://code.claude.com/docs/en/hooks`); without Git Bash it falls back to PowerShell, where `sh`
is missing. Cursor commands call `powershell` directly: `sh` is not on the plain Windows PATH.

## Protected files (`protected-files-guard.ps1`)

Owner rule: sources of truth, files locked in `VERIFIED.lock`, `VERIFIED.lock` itself, SPEC files,
paths in `.claude/protected-paths.txt`, and the root `STATE.md` from a branch session are written by
agents, never silently: only with the owner's explicit yes, and checks prove each edit.

| Host | Protected edit | Unlock command | Another branch's `STATE-<slug>.md` |
|---|---|---|---|
| Claude (PreToolUse) | ask | ask | deny |
| Cursor preToolUse | allow + warning | allow + warning | deny |
| Cursor beforeShellExecution | n/a | ask | n/a |

Cursor does not enforce "ask" in `preToolUse`; it does in `beforeShellExecution`
(`https://cursor.com/docs/hooks`). The warning tells the agent it needs the owner's explicit yes in
chat, must report every changed value afterwards, and names the checks that will run. The always-on
Cursor rule `rules/sot-permission.mdc` says the same before any edit.

## Sources of truth (`.claude/sot.json`)

The guard also reads the repo's SoT registry (schema: `scripts/state/README.md`): a listed SoT, or the
registry itself, asks (Claude) or warns (Cursor) like any protected file, and the message names the
entry's fast checks and its commit-time checks. `sot-after-edit.ps1` (Claude PostToolUse, Cursor
postToolUse; Cursor's afterFileEdit has no output fields) runs `sot_guard.py after-edit` and hands the
result to the agent; a failed check or a hand-edited derived file is loud but never blocks. The git
pre-commit pack runs `sot_guard.py check --staged`: there a failure blocks a commit that changes the source.

Tests: `powershell -NoProfile -File hooks/tests/test-state-protected-files-guard.ps1`,
`powershell -NoProfile -File hooks/tests/test-state-sot-hooks.ps1`,
`python -m pytest -q scripts/test_run_ps_launcher.py`.

## Read before asking (`ask-guard.py`, `run-py.sh`)

Decision D-2026-12-18-read-before-asking: agents kept asking the owner questions the repo docs or his earlier
messages already answered. The rule is on the one-page rules (full text `skills/concise/references/questions.md`); this hook enforces it. Python, so it
runs on Windows, WSL and Linux cloud sessions alike (`run-py.sh`).
- **What counts as a question:** an AskUserQuestion call; a Duet `mcp__hearthbot__reply` or `post_message` text with
  an ID'd question (`A1 ...: a) ...`) or a line ending in `?`; a Duet `this_task` call with `needs_you` and a question;
  and (Stop) the turn's last reply. A card (`AskUserQuestion`, `request_decision`) is searched the same way. Quoted lines and code blocks are skipped. Other tools named `reply` (mail) are not
  questions to the owner and are never checked.
- **Where it looks:** the repo at the cwd and repos the session's tool calls touched (cloud clones outside the cwd
  included): `AGENTS.md`, `DECISIONS.md`, `STATE.md`, `STATE-*.md`, `BACKLOG.md`, `GLOSSARY.md`, `SPEC*.md`, `TASK.md`,
  `CONTRIBUTING.md`, `README.md`, `.claude/rules/`, `decisions/`, `docs/`, `adr/`, `archives/`, the store notes for that
  repo on a PC, and the owner's earlier messages in the transcript. A section that holds most of the question's rarer
  words is a possible answer.
  A question only listed as open is not (D-2026-12-24-open-question-not-an-answer): "Open questions" sections, and the ID'd
  entries of the repo's open-questions file, are left out unless the entry carries its answer.
- **What it searches for (D-2026-12-24-one-hold-per-question):** the question, its title and its choices; not the `Checked:` line, the
  Other choice or the text under a choice. The words must stand close together in the doc.
- **PreToolUse (`pre`):** denies the call, with the lines, while there are possible answers this session was not shown
  yet; and denies an ID'd text question with no `Checked:` line (at most twice in a row). The owner sees nothing.
- **Stop (`stop`):** the reply already reached the owner, so it blocks once and has the agent correct itself in one line
  when a hit answers the question. Silent when `stop_hook_active` is set (Cursor: `loop_limit` 1).
- **Open elsewhere (D-2026-12-23-questions-open-elsewhere):** a question another chat of the project already asked goes
  through with no card and no `Checked:` line. The guard notes each card it lets through in the project's shared files
  (`status-board/ws-open-cards.json`, dropped at `close_decision`, at that chat's next card or after 14 days) and reads
  that file, a board's `open_items.json` there, and the open-questions files on other fetched branches. The ID and two
  key words must match. What it cannot see is held once, and the same text sent again goes through.
- **`lookup`:** `python hooks/ask-guard.py lookup "<question>" [--repo DIR]` prints the same hits; running it in a
  turn counts as having seen them.
- One hold per question: after it, a `Checked:` line that names what was read lets it through, unless a line not shown
  yet covers most of the question.
- Each hit blocks once per session, wherever the line moves to (`<temp>/workstation-ask-guard/<session>.json`); questions with fewer than three key
  words are not searched; fails open (no output) on any error. Owner-only off switch: `WORKSTATION_ASK_GUARD=off`.
- **Question cards (D-2026-12-21-question-cards):** the guard notes the IDs of every card the session posts
  (from the card call and the transcript). A text message (pre) or finished reply (Stop) with an ID'd question that
  offers lettered choices but never had a card is held once, with the card steps; sending the same text again means
  the surface has no card tool, and the guard stops asking for cards that session. A card is held once per session
  if it misses the shape (ID first, lettered labels, ⭐ pick, and the line `Or type your own answer in the
  chat.` on `request_decision` and `ask_decision`, which have no typing box; an `Other` choice there is held every time). Questions already on a card, or already sent once in a text, need no
  new `Checked:` line when listed again.
- **No card means listed (D-2027-01-01-no-card-means-listed):** an open question that is on no open card is in every
  reply, and the hook puts it there. **pre** (`post_message|reply`): returns the message with the missing ones in its
  Open questions section (`updatedInput`, with `allow`; a hold from any hook still wins). **prompt** (Claude Code): adds
  the list to each message's context, or the command that prints it when it is long. **stop** (Claude Code, Cursor): a
  finished reply that lacks one is held once with the list to send. Read from: the open-questions files of the session's
  set-up repos, the trunk's last fetched copy plus this branch's changes; a project session counts every clone side by
  side. Kept in `status-board/ws-open-questions.json` in the project's shared files (this guard only), else in the
  session's own record; a repo with no clone here is read on GitHub when the kept copy is over 10 minutes old. Off the
  list: a question on a card noted in the last 14 days, a tapped card, a `close_decision` with a choice, the owner's own
  "A1 a", a reply line "A1 answered", or the entry gone from the file. By hand: `ask-guard.py open-questions`.
- **Cards once, text lists repeat (D-2026-12-26-cards-once-text-repeats):** a reply (pre, and Stop outside project
  sessions) that lists an open question asked as text only with a link or "see above" in its place, with no lettered
  choices, or with fewer than 9 words of title and context before its choices is held (pre: at most twice in a row;
  Stop: once). A question on a card of the chat may be left out or named in a short line (`Still open: A1 <title>`).
  Held before sending: a card that is
  open and posted again (`close_decision` clears that card); a reply writing a carded question out a second time (once
  per text); and, once per question, a card from a project thread, which sends its questions to the main chat. Any
  number of different cards may be open at once (D-2027-01-01-every-question-on-a-card). A `Checked:` line
  must name what was read; a question on how a running app works or on access needs code files and the app named.
- **Owner-only replies (D-2026-12-23-owner-action-replies, D-2026-12-23-merge-now-list):** in a set-up repo, a reply
  with a section about work still running or waiting (Next, In progress, Still working, Waiting on ...) and a long
  reply with no `Open questions` or `Still open` line are each held once per session. A reply saying a PR waits on the owner's merge
  needs a `Merge now` section, and a merge section that calls a PR not ready (checks failing or running, conflicts,
  draft, keep open) is held.
- **Merge list read live (D-2026-12-25-merge-list-read-live):** each PR linked under `Merge now`, or in a line asking the owner to
  merge it, is read on GitHub (`gh api`, through `pr-ci-guard.py`) before the reply goes out. Merged, closed or not ready:
  held every time until the link is out. Not readable: it passes only when this turn's `list_prs` answer, noted by the
  PostToolUse hook from the tool's own output, shows it open with passed checks, or with a stamped live read passed on by
  a session that can see the repo (D-2026-12-25-passed-on-pr-read): `python hooks/ask-guard.py read-pr <PR link>` there
  prints one `PR-READ` line; the prompt hook takes it from an incoming message, `read-pr "<line>"` takes it by hand, for
  ten minutes. `list_threads` shows no checks, so it can only rule a PR out (merged, closed). All reads together get 9 seconds.
- **Direct handoffs (D-2026-12-23-direct-project-handoffs):** in a claude.ai project session, a message that asks the
  owner to pass something to another chat, thread or project, or hands him a `Plugin problem:` block, is held once
  per message text: the session sends it itself (a thread with `message_coordinator`, a main chat with
  `resolve_project_session`, then `send_message`). The same text sent again (the send failed or the tool is missing)
  goes on to the copy-ready check, which wants the whole handoff in a code block.
- **Open questions in the repo (D-2026-12-23-repo-not-artifacts):** a card whose ID is in none of the open-questions
  files of the set-up repos at the session's folder (the repo holding it, or clones one level below) is held once
  per ID, so the question is written into the repo before it goes out. A repo's open-questions file is `BACKLOG.md`
  (under `## Open questions`) unless the repo names its own (D-2026-12-23-open-questions-file): the `open_questions`
  key in `repo-profile.json` (a path or a list of paths), else the paths on its `AGENTS.md` role-table row whose role
  mentions open questions. An ID found in `BACKLOG.md` always counts too.


## Coordinator guard (`coordinator-guard.py`, `run-py.sh`)

D-2026-12-22-coordinator-duties. A claude.ai project's main chat is the coordinator; the duties load with the rules
(section 5 of the one-page rules; full text in `skills/coordinator-kit/references/coordinator.md`), and this hook holds the main chat to the parts a hook can see. The main chat and its
threads have the same environment, so the session is marked as the coordinator by its first
`mcp__hearthbot__start_thread` or `ask_decision` call (only the main chat has them) or by a Skill call for
coordinator-kit (or its slash command). A hold must never leave the owner with silence, so every hold is short:
- **pre** (PreToolUse `Skill` and `mcp__hearthbot__start_thread|ask_decision|post_message|message_thread`), in a
  marked session:
  - **kit:** `start_thread`, `ask_decision` and `post_message` are held until the coordinator-kit skill has been
    called, at most `WORKSTATION_COORDINATOR_GUARD_MAX_BLOCKS` (default 2) times between compactions; then they go
    through. A Skill call counts even if it fails; nothing is held when the skill file is missing.
  - **session-start** (D-2026-12-27-main-chat-reads-the-repo-first): the kit hold, with the same limit, also asks
    for the session-start skill after every start and compaction. Each Skill call (or slash command) for
    session-start, in any session, adds a line to `status-board/ws-session-starts.json` in the shared project files
    (none: the temp folder): when, main chat or not, which repos; 40 kept. The session scan prints the last ones.
  - **wait:** an `ask_decision` that asks the owner whether something should wait is held once; sent again
    unchanged it goes through.
  - **brief:** a `start_thread` with a written brief that names no branch mode (`short-lived`, `integration`,
    `no-git`, `Mode: not set`, `no repo`) or no question letter is held once; sent again it goes through. A thread
    started with no brief text is never held. Either way the coordinator is reminded, on that call and on the
    next three wakes, until a `message_thread` carries both.
  - **reply:** a `post_message` with a "waiting on you" line that has no link (card or PR) is held once; sent again
    unchanged it goes through. "Not waiting on you" lines pass. Open questions are not checked here: ask-guard holds
    a reply whose text-only open questions are not written out in full (D-2026-12-26-cards-once-text-repeats), so this guard no
    longer asks for a card link in their place.
  - **drift** (D-2026-12-27-new-work-names-its-goal-line): a `start_thread` with a written brief, or a
    `message_thread` that gives a go-ahead or adds work ("go ahead", "yes, do", "also fix"), is held until it has a
    line `Serves: <finish-list ID>`, `Serves: parked` or `Serves: owner's ask <his words, when>`; twice in a row at
    most, then it goes through. The hold prints the goal and the open finish-list lines. Never held: a call with one
    of the owner's messages attached, a thread started with no brief text, a message with no go-ahead words, a
    project with no finish list yet. Goal file: `GOAL.md` on the trunk of each repo at the session's folder (or one
    level below), or the copy in the shared project files (`status-board/goal-<repo>.md`; `status-board/goal.md`
    for a project with no repo), whichever is newer.
- **prompt** (UserPromptSubmit), every session with a clone and shared project files: copies each repo's trunk
  `GOAL.md` to `status-board/goal-<repo>.md` when it is newer (every 30 minutes at most), so a main chat with no
  checkout can read it. In a marked session, on the first wake and every tenth: the goal and finish list, and
  "which running threads serve no line?" (no goal file: a reminder to write one from the owner's words).
  A wake that carries a tapped card adds: save the owner's answer in the repo this turn.
- **prompt**, each wake of a marked session gets one reminder line: check thread reports
  against the kit's report check (questions queued, one card at a time), send misses back, nudge quiet threads, post to the owner
  only at a milestone or when something needs him.
- **compact** (SessionStart `compact|clear`): the kit must be loaded again.
State: `workstation-coordinator/<session>.json` in the temp folder (14 days). Fails open. Off switch for the owner:
`WORKSTATION_COORDINATOR_GUARD=off`. Not in Cursor (no project main chat there; the duties still load with the rules).

## PR CI guard (`pr-ci-guard.py`, `run-py.sh`)

Decision D-2026-12-08-pr-ci-guard: the agent that opened a PR owns it until it merges. Python, not PowerShell, so it
runs in Linux cloud sessions too; `run-py.sh` picks python, else `py -3`, else python3 (folders outside Microsoft\WindowsApps first, each try time-limited,
so a Store placeholder that hangs is skipped; `find_python` in `git/state-hook-lib.sh`), and exits 0 quietly when none
works. GitHub is read with `gh api` (REST only; GraphQL is blocked in cloud sessions). Read-only.
- **Stop** (Claude `Stop`, Cursor `stop` with `loop_limit` 1, one follow-up per stop): for the repo at the session's cwd (or every repo one
  folder below it, no cap) and each of its worktrees (`git worktree list`), the open PR of a checked-out branch **that this session pushed to**, and every PR
  the session opened, blocks the turn from ending while a check or status on its
  head failed, it has a merge conflict, or its base moved since it was tested (`behind_by` > 0: green checks on an
  older base can hide a failure that another PR's merge caused). Pending checks never block. Each problem blocks at
  most `WORKSTATION_PR_GUARD_MAX_BLOCKS` (default 3) times per session; then one `systemMessage` tells the user and
  the stop goes through, so a problem only the owner can solve never loops the session. A PR this session opened
  that has merged but still has its branch on GitHub with nothing new since the merge blocks the same way (delete it,
  through Remote Desktop Commander when a cloud session gets 403; kept and integration branches never count;
  D-2026-12-22-closeout-check). A failing `closeout` check (the `pr-closeout` workflow) blocks like any failing check.
  Two softer holds, each asked once and only for a PR this session opened (D-2026-12-22-merge-when-green): the PR is
  green on the current base, GitHub shows the merge as clean and the repo's saved trust rung is 3, yet it is still open
  (merge it; a draft, the shared integration PR and a repo with no clone under the cwd never count); or the PR is open
  and the transcript shows no call that watches it (`subscribe_pr_activity` or a scheduled check-in naming the PR, or
  `set_monitor`). Either one lets the agent say why instead, and is not asked again.
  Whose PR it is (D-2026-12-23-guard-own-prs-only): a checked-out branch alone proves nothing, because a projects root
  holds every other session's clones and worktrees too. The transcript must show this session's push to the branch:
  a `git push` whose output or command names the branch (below a folder of many repos also the repo: the output's
  `To <url>` line, or the folder the command ran in or names), a push that names no branch while the session sits in
  that one repo on that branch, or a GitHub push tool call. A cloud container (`CLAUDE_CODE_REMOTE=true`, a claude.ai
  project session) owns its fresh clones, so every checked-out branch counts there. Where nothing can be read (no
  transcript, Cursor), only the branch the session itself sits on counts, and nothing below a folder of many repos.
  The shared PR of an integration-mode repo counts for a session that pushed to that repo. A repo the session never
  pushed to costs no GitHub lookup.
  A draft, or a PR marked do not merge (title or label: do not merge, DNM, WIP), is not blocked for a moved base: it
  cannot merge as it stands. Its failed checks and conflicts still block, and a merge call is still judged in full.
  A workflow run on the PR head that has not finished counts as a pending check in both modes, even before its jobs
  appear as checks (a queued workflow shows none, so the PR can read as all green while its tests have not started).
  A claude.ai project session (`CLAUDE_CODE_PROJECTS_SESSION=1`) keeps no transcript on disk, so there the guard
  cannot read which PRs the session opened. Its clones are its own, so the PR of each checked-out branch counts as
  the session's own: the two softer holds apply to it, and a merged PR of that branch whose branch is still on
  GitHub blocks like a leftover. Watch calls are read from the guard's own per-session record, which the merge
  hook fills as each call is made (D-2026-12-22-guard-own-record).
- **Merge** (Claude `PreToolUse` on `Bash`, `PowerShell` and any server's `merge_pull_request` tool): exit 2 blocks
  `gh api -X PUT .../pulls/<n>/merge`, `gh pr merge` and the MCP merge tool while that PR has failing or pending
  checks, a conflict, or a moved base. The message names the fix (`pulls/<n>/update-branch`, then let CI re-run).
  It also blocks when no check has started on the PR head while the base's newest commit has checks (CI never ran),
  and names checks unfinished after `WORKSTATION_PR_GUARD_STUCK_MINUTES` (default 60) as stuck: a check that never
  runs or finishes is a problem to investigate, never a reason to merge (D-2026-12-18-merge-after-all-checks).
  The same hook also runs before a watch call (`subscribe_pr_activity`, `set_monitor`, `send_later`,
  `create_trigger`, `ScheduleWakeup`, `CronCreate`). It never blocks one; it notes the call (the PR numbers its
  input names, or `*` for `set_monitor`) in the session's record for the stop scan.
- Fails open: no gh, no network, a repo the token cannot see, or any error is exit 0 with no output. A repo the session
  cannot reach (for example a company repo worked through another PC) is not guarded by the hook there; see the
  check-in rule in `instructions/projects-AGENTS.md` section 2.
- Branch mode (D-2026-12-08-branch-modes, `repo-profile.json` at the repo root or in the `workstation.stateDir` folder):
  in integration mode Stop also checks the batched PR of the integration branch from any branch, and merge blocks a
  squash or rebase merge of it.
- Time budget: Stop starts no new GitHub lookup after `WORKSTATION_PR_GUARD_BUDGET` seconds (default 40, under the
  60 s hook timeout), so a projects root with many repos never hangs a session (D-2026-12-16-pr-watch).
- Off switch, for the owner only: `WORKSTATION_PR_GUARD=off`.
- Wake-up after a base move: a hook runs only when a session acts. The optional workflow
  `skills/git-checker/hooks/pr-base-watch.yml` (this repo runs its own copy) comments once per PR head and problem when
  the trunk moves and leaves an open PR conflicted or tested on an older base; the comment is a PR event that wakes
  the subscribed session.

## Two markers (`markers-check.py`, `run-py.sh`)

Decision D-2026-12-14-two-markers: SessionStart compares two pairs of short ids and speaks only when one pair differs.
`TEMPLATE-ID` (plugin) against `template_id` in the working repo's `repo-profile.json` means "the repo's copied files are
behind". `SETUP-ID` (plugin) against `%LOCALAPPDATA%\Workstation\setup-id.json` (written by `install.ps1`) means "the PC
setup is behind", once per PC, whatever repo is open. The hook reads at most four small files, runs no installer, and
prints a message, to one session per version (`scripts/update_ask.py`); the others stay quiet, and there is no switch. A repo's
files: that session refreshes them through a PR without asking and keeps files changed in the repo
(D-2026-12-27-repo-files-update-themselves). The PC setup: it asks one yes/no question (D-2026-12-24-one-update-question);
yes = re-run it (`install.ps1 -Unattended`), no = quiet until the next version. For the PC setup only, a card that says so counts no answer in 10 minutes as yes, where the session can
wake itself up. A refusal by auto mode or a permission check is reported plainly and not worked around
(D-2026-12-23-refused-setup-said). Silent when the PC's id is not in `SETUP-ID-HISTORY`: a newer version set it up. Silent in cloud sessions (no PC),
in this plugin's own repo (repo files), in a repo without `repo-profile.json`, and on a PC with no Workstation folder.
Off switch for the owner only: `WORKSTATION_MARKERS=off`. The ids are committed files kept honest by
`scripts/test_markers.py`: change a template or setup file, run `python scripts/markers.py write`, commit both.
Claude Code only; Cursor does not run it yet.

## Plugin auto-update (`plugin-autoupdate.py`, `run-py.sh`)

Decision D-2026-12-16-plugin-autoupdate-hook: Claude Code's own catalog auto-update runs only in the config a session
starts in and missed project-scope copies, so stale copies piled up. At SessionStart this hook starts a detached
background pass (at most once every 30 minutes per PC; `WORKSTATION_PLUGIN_AUTOUPDATE_MINUTES`) and returns at once.
The pass checks every Claude config folder on the PC (`CLAUDE_CONFIG_DIR`, `~/.claude`, `~/.claude-*`) and every copy
(user, project and local scope) of each plugin from a catalog that has auto-update on, against `git ls-remote <catalog> HEAD`,
refreshes the catalog once per config (`claude plugin marketplace update <catalog>`; the update command trusts a stale
local catalog copy), then runs `claude plugin update <plugin>@<catalog> --scope <scope>` for each stale copy, one process each. It skips
`.claude/worktrees` copies, missing project folders, catalogs with auto-update off and plugins that live in another repo.
It only updates: never installs, uninstalls or deletes. The next session start shows one note (updated copies, or
failures with the log path) and asks for `/reload-plugins`. Files in `%LOCALAPPDATA%\Workstation`:
`plugin-autoupdate.json`, `.lock`, `.log`. Silent in cloud sessions, on a PC with no Workstation folder, and without
`claude` on PATH. See what it would do: `python hooks/plugin-autoupdate.py run --dry-run`.
Off switch for the owner only: `WORKSTATION_PLUGIN_AUTOUPDATE=off`. Claude Code only; Cursor copies are not covered.

## Cursor copy refresh (`cursor-copy-refresh.py`)

Decision D-2026-12-18-cursor-copy-refresh: the Cursor copy (`~/.cursor/plugins/local/workstation-core`) is a plain
folder, so nothing updated it after a merge. Cursor's sessionStart runs this hook from that copy. It returns at once
and, at most once every 30 minutes per PC (`WORKSTATION_CURSOR_REFRESH_MINUTES`), starts a detached background pass
(from a copy of the script in `%LOCALAPPDATA%\Workstation`, because the pass replaces the folder it came from). The pass
compares `.source-commit` in the copy with `git ls-remote <repository> HEAD`; when they differ it shallow-clones main to
a temp folder, replaces the copy's top-level items (skip list from `workstation/cursor-copy-lib.ps1`; `local.toml` is
kept), drops items main no longer has, writes `.source-commit` and deletes the temp clone. The next Cursor chat gets one
note telling the agent to ask for **Developer: Reload Window** (or, after a failure, where the log is). Chats on a
Cursor worker load the copy but run no plugin hooks, so Claude Code's SessionStart runs this hook too: it starts the same
pass for this PC's Cursor copy, when there is one, and says nothing (D-2026-12-23-cursor-worker-plugins). In Cursor it
acts only from a Cursor local copy, never from a git clone; silent without `%LOCALAPPDATA%\Workstation` or git. Touches no other plugin.
Dry run: `python hooks/cursor-copy-refresh.py run --dest <copy> --dry-run`. Off switch for the owner only:
`WORKSTATION_CURSOR_REFRESH=off`.

## Branch sweep (`branch-sweep.py`, `run-py.sh`)

Decision D-2026-12-18-branch-sweep: GitHub's "Automatically delete head branches" stays off (it would also delete an
integration branch), so merged branches and old worktrees piled up. At SessionStart this hook starts a detached
background pass for the session's repo (at a projects root: every repo below it), at most once every 12 hours per
repo (`WORKSTATION_BRANCH_SWEEP_HOURS`), and returns at once. The pass fetches with prune, reads the pull requests with
`gh api`, and deletes, without asking: a branch whose tip is the head of a merged pull request with no open one
(local and on GitHub; covers squash merges), a local branch already inside the base with no activity for 7 days
(`WORKSTATION_BRANCH_SWEEP_IDLE_DAYS`), and a worktree of such a branch that is clean (untracked files count),
holds no non-empty `TASK.md`, holds no local file that git ignores (D-2026-12-25-sweep-keeps-ignored-files: a `.env`, local
settings, notes; not counted: files a tool makes again such as `node_modules`, caches and build output, empty files, and an
identical copy of the main folder's file) and was untouched for 24 hours (`WORKSTATION_BRANCH_SWEEP_IDLE_HOURS`); folders that are
gone are pruned. It never touches the main worktree, a locked worktree, the session's own worktree, or a kept branch:
the default branch, `base_branch`, `integration_branch`, `keep_branches` (names or globs) in `repo-profile.json`, and
main, master, dev, develop, development, trunk, staging, production, release/*, hotfix/*. A branch with commits pushed
after its merge, or an old merged worktree with uncommitted work, a `TASK.md` or such local files, is only listed: the next session start
shows what was cleaned and tells the agent to ask the owner about those. Without gh only the local inside-the-base
test runs. Cloud sessions run it too (D-2026-12-18-cloud-full-capability): a GitHub delete is tried with `gh api`, then
with `git push origin --delete`; when the cloud network refuses both, the note names the branches and tells the agent
to delete them on the owner's PC through Remote Desktop Commander.
Whose and when (D-2026-12-18-sweep-owners-trigger): a branch whose pull request was opened by anyone outside
`branch_owners` (`repo-profile.json`; also `WORKSTATION_BRANCH_OWNERS` and `git config workstation.branchOwners`; with
none set, the signed-in gh account) is never touched. Branches are deleted only once more than `sweep_trigger`
(default 2) done branches are waiting; then all of them go. `repo_profile.py cleanup --default` writes both per repo.
A branch that two or more merged pull requests came from (D-2026-12-25-sweep-reused-by-mode): in a repo whose trunk
saves branch mode `short-lived` it is deleted like any other merged branch, when its last commit is a merged pull
request's head and inside the base. In any other repo it counts as long-lived: never deleted, only listed for the owner.
Right before a GitHub delete the branch is read again; a push in between leaves it alone. Files in `<git-common-dir>/workstation/`: `branch-sweep.json`, `.lock`, `.log`. See what it would do:
`python hooks/branch-sweep.py run <repo> --dry-run`. Off switches for the owner only: `WORKSTATION_BRANCH_SWEEP=off`,
`git config workstation.branchSweep off`, or `"branch_sweep": false` in `repo-profile.json`. Claude Code only.

## Git checks on in every clone (`cloud-git-hooks.py`, `run-py.sh`)

Decisions D-2026-12-22-cloud-git-hooks and D-2026-12-23-git-checks-on-pcs: a fresh clone has no `core.hooksPath`, so the
git hook pack (`hooks/git/`: state lint, source-of-truth check, secret scan) never ran there. At every session start
(Claude Code, and the Cursor desktop app) this hook points each clone's local `core.hooksPath` at the pack:

- **Cloud session** (`CLAUDE_CODE_REMOTE=true`): the session's repo, or every repo one folder below the session folder.
  The pack is this plugin copy's.
- **PC set up with this plugin** (`%LOCALAPPDATA%\Workstation` is there): those repos plus every clone in the Projects
  root and its `active\` folder, only where the repo uses the state template. The pack is the one setup runs from
  (`clone` in `setup-id.json`), so a plugin update never moves it. A clone that is already right costs one file read.

It sets the path when it is empty or points at another or gone copy of this plugin's pack. In a repo that uses the state
template it also replaces the repo's own `.githooks` or `.git/hooks`, a `hooks/git` folder that is not there, and
Cursor's hook dispatcher. Any other value (husky, another tool) is left alone. What ran before still runs, through the
pack: `workstation.chainHooksPath` gets the repo's `.githooks` (D-2026-12-08-keep-hooks-path) or the folder Cursor had
replaced, `workstation.toolHooksPath` gets Cursor's dispatcher.

**Cursor's take-over:** a Cursor worker session ("My Machines") points `core.hooksPath` at `~/.cursor/agent-hooks/<id>`
and leaves it there afterwards. Older versions put only `commit-msg` and `prepare-commit-msg` in it, so until the next
session start on that PC no other check runs (the repo's CI checks still do). Newer ones (seen 2026-12-23) have every hook
and call the folder they replaced, so the pack still runs, once. Cursor staff said there is no way to turn it off
(forum.cursor.com topic 178986, 2026-11-23); the README in Cursor's folder since names `git config cursor.agentHooks
false` (not tried here). It would also drop Cursor's co-author hook, which the owner keeps, so the take-over is repaired,
not prevented. Commits from
Cursor's Source Control panel skipped every git hook from 3.15.6 until the fix announced for 3.22 (topic 167914): use the terminal
on an older version.

In the cloud only: when no gitleaks is found it downloads the version in `.gitleaks-version` to `~/.local/bin/gitleaks`,
checked against the sha256 pinned in `scripts/fetch-gitleaks.sh`; a failed download only prints a note. The hook says one
line when it changed something. Try it on one folder: `python hooks/cloud-git-hooks.py run <dir>`. Off switches for the
owner only, cloud and PC: `WORKSTATION_CLOUD_HOOKS=off`, or `git config workstation.cloudHooks off` in a repo.

## Keeper guard (`keeper-guard.py`, `run-py.sh`)

D-2026-12-23-keeper-guard, D-2026-12-23-keeper-changed-only. Holds an artifact keeper (the manual-only `artifact-keeper` skill) to two habits a hook
can see. A session is marked as a keeper by a Skill call for artifact-keeper or its slash command; every other
session exits at once.
- **pre** (PreToolUse `Skill` and `mcp__hearthbot__post_message|reply`): a reply that ends with a full artifact list
  (a line naming artifacts with more than 3 linked lines under it) is held once; sent again unchanged it goes
  through. A keeper's reply names only the artifacts that changed (D-2026-12-23-keeper-changed-only).
- **prompt** (UserPromptSubmit): one line on each wake: log a lesson from this message into the skill in the same
  pass, and load the skill again if a compaction dropped it.

Per-session mark in the temp folder (`workstation-keeper/`). Fails open. Off switch: `WORKSTATION_KEEPER_GUARD=off`.
Tests: `scripts/test_keeper_guard.py`.

## Concise guard (`concise-guard.py`, `run-py.sh`)

D-2026-12-27-concise-mode-holds. Concise mode wore off in long sessions because it was only text. This hook acts,
and only where the mode is on:
- **On or off**, first answer wins: the session (a `Skill` call for the concise skill, or the owner's words "concise
  mode", "concise on", "/concise"; "concise off", "normal mode" turn it off and a later skill call does not undo
  that), then the standing answer (`status-board/ws-concise.json` in a claude.ai project's shared files, so every
  thread of that project starts with it on; else `workstation-core/ws-concise.json` in the Claude config folder),
  then the owner's own `CLAUDE.md` line "its concise skill from your first reply". None: off, nothing happens.
  The owner's words with "always", "persist", "keep it on" or "from now on" save the standing answer;
  `concise-guard.py on|off --standing` does it by hand, `status` says what holds and why.
- **prompt** (UserPromptSubmit): one reminder line with every message while on. Only the owner's own words turn the
  mode on or off or count as asking for detail (in a project wake: the `from="human"` message and `cited
  author="user"` parts; a machine's wake, a report from another session or a system notice changes nothing).
- **pre** (PreToolUse `mcp__hearthbot__post_message|reply`): a post is held when it runs over 120 words (200 when
  the owner's last message asked for detail, an explanation, a summary or a table), has more than 15 bullets, names
  three or more files, functions or commits, or is a second `progress` post since his last message. Not counted:
  the open questions section (it goes out in full), code blocks, link addresses, and the Mode, Checked and updated lines.
  Held twice in a row at most, then the next try goes through; the count starts again with the next post, so it
  never ends for the session. Cards are not matched and never held.
- **stop** (Stop): plain text in Claude Code is on screen before a hook sees it, and a second reply would add to it.
  A long one is noted and the next reminder names its word count. Skipped in project sessions.
- **start** (SessionStart, every source; Cursor `sessionStart`): the reminder again, so it survives a compaction.
- **Where it cannot act:** Cursor runs only the chat-start reminder (no hook there adds text to a message or sees a
  reply before it shows). A plain claude.ai chat runs no hooks: only the skill text holds there.
- `concise-guard.py check <file>... [--detail]` measures saved replies and changes nothing.
State: `workstation-concise/<session>.json` in the temp folder (14 days). Fails open. Limits:
`WORKSTATION_CONCISE_WORDS`, `WORKSTATION_CONCISE_DETAIL_WORDS`. Off switch for the owner: `WORKSTATION_CONCISE_GUARD=off`.

## Test window clean-up (`window-cleanup.py`, `run-py.sh`)

D-2026-12-23-window-cleanup, D-2026-12-24-window-owner-certain. A session closes the windows, tabs and terminals its own tests opened, and nothing else.
The file's own header says what counts as proof, what is never touched and what is not covered.
- **start / end** (SessionStart, SessionEnd): notes the windows already open; copies itself to
  `%LOCALAPPDATA%\agent-window-cleanup\window_cleanup.py` (one fixed path a remote session can call); closes what a
  session that died left behind.
- **pre** (PreToolUse, commands and remote `start_process`): refuses a command that would open a page in the owner's
  own browser, or run tests on a PC through a remote tool, unless it goes through `run`. Ways past, written in the
  command: `# for the owner` (they asked to see it), `# no window`, or a headless run. A command that starts Edge is
  refused always, headless too (D-2026-12-23-test-browser-chrome); only `# owner asked for edge` passes.
- **post** (PostToolUse and PostToolUseFailure): notes new windows, browser tabs and apps.
- **stop**: holds the turn once with the list and the exact close / keep commands. Unanswered, proven windows are
  closed at the next stop; anything not proven, and any window with unsaved work, is asked twice at most and never
  closed by itself.

By hand: `list`, `close`, `keep`, `done <session>`, and `run <name> [--hold] [--hidden] [--again] [--for SECONDS] -- <command>` /
`open <address> --run <name>` / `end-run <name>` (one Chrome window per run, kept for the next try). Only Windows desktops are watched; in a cloud session the remote-tool check and the tab list still
work. Another installed copy of this hook shares the folder and the first one takes each event. Raise `VERSION` in the
file with every change. Fails open. Off switch for the owner only: `AGENT_WINDOW_CLEANUP=off`.
Tests: `scripts/test_window_cleanup.py` (a pretend desktop everywhere, a real one with Chrome and Edge on Windows CI).

## Status board (`status-board.py`, `run-py.sh`)

D-2026-12-23-status-board-everywhere. Every project that uses this plugin has one status board, made from the page
template in the artifact-keeper skill and remade when the template changes.
- **start** (SessionStart): only where the project has shared files (a claude.ai project), in a folder with a `repo-profile.json` or with repos right under it; reads the
  project's board record. No board on record, or one made from an older template: tells the session the exact
  steps (render the page, publish it over an older status page's link, as the plain version when that page is a plain page (`render --plain --live <folder>`: the page reads the project's files when opened; or `--plain --data <folder>`: data built in), record the link). Where
  the project has a shared files folder, the first session asked claims the job for two hours, so parallel chats
  do not each make a board.
  "Behind" means the recorded template version is a listed older one (`skills/artifact-keeper/assets/board-page-history.txt`); a version this copy does not know was made by a newer copy and is left alone.
- **stop** (Stop): holds the end of the turn once while the board this session was asked for is still owed.
- **render / record / check**: run by the session. The template's version is the hash of the page file, so any
  change to the template marks every recorded board as behind. `--title` sets the page's title and heading
  (default "<project> status board"); `record --title` keeps it for the next remake. A page with its data built in
  holds no code that reads project files, so it needs no files capability.

The record in a project's shared files is `status-board/ws-board-record.json`, marked as the hook's own; it writes no
other file there. The board lives only in the project's artifacts library (the owner, 2026-12-23): nothing about it
is written into a repo, no link, mark or record. A session with no project shared files (a session on a PC) cannot
see the project's artifacts, so there the hook says nothing and writes nothing. What earlier versions wrote into a
repo's `repo-profile.json` (`status_board`, `status_boards`) is taken out by a session that can see the project's
record, after the link is safe in that record; an entry that could lose or mix up a board is left alone.
Where a project has no shared files, the hook only points the entry out: a session that can list the project's
artifacts and sees the board there runs `forget` in that repo and commits it; any other session does nothing.
`record --hold "<why>"` keeps it quiet for 7 days.

A hook cannot publish a page. A session with no tool for that records why (`record --cannot`), and the next
session that can publish picks it up. The hook never deletes or replaces anything itself. Fails open. Off
switch: `WORKSTATION_STATUS_BOARD=off`. Tests: `scripts/test_status_board.py`. Claude Code only.
