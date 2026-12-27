---
name: session-start
description: >-
  Use when starting any chat, task or session in a repo or project folder, or coming back to one ("where were
  we?", "what's next here?", "get oriented", "did the last session stop early?"), before reading code or
  changing anything: reads the repo's agent guide, decisions, spec and state, confirms in 3 lines, asks before
  follow-ups.
---
# Session start

**In one line:** figure out where the project really stands, change nothing, then say so in one short note.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder. `${CLAUDE_SKILL_DIR}` is this skill's folder; if it shows unfilled, use the folder that holds this SKILL.md.

## When to use
At the start of every chat, task or session in any project folder.

Works the same in Grok, Claude Code and Cursor. It runs when the user calls it ("run session-start"), and a coordinator also runs it at the start of every session and after every compaction (coordinator-kit). The SessionStart hook only prints the state; it does not replace this skill.

**Why it exists:** a session can stop cold at a usage limit. A stopped session can't save anything, so nothing may rely on "the end of a session". The *next* session finds the leftovers and rebuilds the picture.

---

## Hard rules
- **Steps 1-7 are read-only**, except the CLAUDE fold-and-delete below. No other edits, commits, pulls, pushes, deletes or lock releases. Anything else happens only in step 8, after the user says yes: repo changes through **safe-repo-preflight** (branch + PR, never force-push, never skip hooks, every deletion waits for the user's yes); STATE changes through **state-closeout**.
- **`AGENTS.md` is the only agent instruction file.** If any `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` is found in the repo, fold its content into `AGENTS.md` (keep every rule, drop exact duplicates), then delete the CLAUDE file, in the same PR (except a `CLAUDE.md` or `.claude/CLAUDE.md` whose only content is `@AGENTS.md`, kept by a repo decision: leave it alone). That fold-and-delete is pre-approved by the user. Do not read or write those CLAUDE files for any other reason. Do it on the task branch, with hooks. Do not do it on `main`.
- **Read-only helper session** (not the coordinator, no branch or job of its own): run steps 1-7 only, write no STATE file, put findings for `BACKLOG.md` in the report (with the date and source) for the coordinator to append, and report to the user. Any change goes to the coordinator.
- **Follow-ups are not automatic.** The read-only checks run on their own. Every action step in step 8 is one clear question to the user, quoting the finding that triggered it; run it only on his yes. A no or a dismissed question is final for this session.
- **Only this skill offers the chain.** Every other skill run alone does only its own job and may just suggest the next one.
- **Never read or print secrets** (`.env*` values, tokens, keys).
- **Files beat chat memory.** If Claude/Cursor memory disagrees with the repo or the STATE file, trust the files and flag the stale memory.
- **A resumed chat is a new session.** Reopening an old chat (any age) means running this skill fresh. Treat everything from the earlier chat — its summary, its notes, what it "already knows" — as stale until re-read from the files this session.
- **No memory-only claims.** Every fact in the note and report names the file it came from, opened this session. If you can't open it, write "not verified: <claim>" instead of stating it.
- **Report factual contradictions, do not guess them.** Contradictions between facts go in the note as open questions for the user. A conflict between an older agent doc and the workstation-core template (`AGENTS.md` router, state-init profiles, repo STATE) is not a blocker and not a reason to stop: step 8 offers state-init or repo-cleanup to migrate it.

- **A project's main chat with no repo checkout** (D-2026-12-27-main-chat-reads-the-repo-first): still run this skill after every start and compaction. Read each repo through GitHub when you can (`gh api repos/<owner>/<repo>/contents/STATE.md`, `GOAL.md`, `BACKLOG.md`). When you can't, ask one thread that has the repo to run the scan (step 0) and send back, per repo: goal and finish list, last good commit, next step, open questions, and what is stale; read the goal copy in the shared files (`status-board/goal-<repo>.md`) meanwhile. Then steps 1b, 5 and 7 as usual. Step 5 matters most here: a goal, finish list, question queue, merge order or owner's answer that sits only in project memory, project files or the chat is "outside the repo"; have a thread write each into the repo this session. Never work from memory of what the repo said.

---

## Steps

### 0. Scan
Run `python ${CLAUDE_SKILL_DIR}/scripts/session_scan.py --repo <dir> --fetch` first (read-only; `--json` for structure). Its last lines say when session-start was last noted for this repo and in the main chat (the coordinator guard notes each call of this skill). It answers steps 1.4, 1.6 and 1.7, the split-log part of 1.2, step 2 and the git part of step 3. Check by hand only a part it marks "not checked: <why>" (`--help` lists the commands it runs).

### 1. Read in this order (stop when you have the answer)
1. **Router:** root `AGENTS.md`, then the nearest nested `AGENTS.md` above the folder you'll work in (closest wins). If a `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` is in the repo, follow the fold-and-delete rule above before other work.
2. **DECISIONS**, where the router's role table says, in full. Never skipped. **Split log** (the scan prints `Decisions (split log)`, D-2026-12-24-split-decision-log): read in full only the file it names for that. From its lines pick the entries your work touches and open each one in the by-entry file before you change what it covers; they bind like the rest. Also read every entry the scan lists as having no line.
3. **SPEC**, if the repo has one (Full profile).
4. **STATE** in the repo (decision 2026-11-22): the file the scan names (main: `STATE.md`; a branch or worktree: `STATE-<slug>.md`, else `STATE.md`). Then the store's notes, `<project>/INDEX.md` (notes only); store unreachable (PC offline, cloud session): say so; live state is still in the repo.
5. Every other doc the router names as source of truth, read in full (a by-entry decisions file is not: list it as `by entry`, it is no gap); `README.md`; `.cursor/rules/*.mdc` with `alwaysApply: true`. List each in the note with its last-changed date. Any named doc you couldn't read, or read only partly, goes in the note as a gap.
6. **Every branch's `STATE-<slug>.md`**: the scan lists them (read one in full with `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py branches --show`). Flag any line with `(carried 2)` or more (it must graduate), and any top-level `STATE-*.md` on the trunk (`verify` flags it): archive the state file in a PR, on a yes.

Skip: `node_modules`, build output, caches, archive/`old` folders, other worktrees' copies, other modules' agent files.

**Orientation cost.** Count auto-loaded files (`AGENTS.md`, rules with no `paths:`, the first 200 lines of the memory index) and every "read X" step in read-first lists. Flag any that load lookup-only content.

7. **Branch mode** (the scan's `branch-mode` line): work in that mode (D-2026-12-08-branch-modes); it binds every session here and only the owner changes it. End every reply with a last line `Mode: <mode>`, or `Mode: not set` (D-2026-12-18-mode-footer; the state-inject hook prints the same rule). The live mode counts: when the scan says the trunk saved a mode after this branch started, that one binds (D-2026-12-22-live-branch-mode). Not chosen yet (exit 2): ask the owner once, the state-init step 1c question, and save the answer in a PR. `cleanup` exit 2: add the branch clean-up options (`${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py cleanup --default --repo <state folder>`, no question, D-2026-12-18-sweep-owners-trigger) in the next PR on this branch. `autopilot` exit 2: add the shipped default (`repo_profile.py autopilot --default`, state-init step 1d, no question) in the next PR on this branch. A saved trust rung 1 came from the old default: raise it to 3 in that PR (`--rung 3`, D-2026-12-18-merge-without-asking) unless the repo's own rules say the owner merges.

### 1b. Confirm in 3 lines
Before anything else, print:
```
Goal: <Current Goal objective>
Last good commit: <Last_Verified_SHA>
Next: <Next Single Step>
```

### 2. Did the last session stop early?
Any one sign the scan lists = **"last session stopped early"** (a held lock: say which repo/holder holds it; plans that do not name this repo are ignored). A usage-limit stop is sure only with `"model":"<synthetic>"` **and** limit text. Check a "not checked" sign by hand; read only the last few lines of a transcript.

### 3. Health check: run git-checker, then GitHub
Run the **git-checker** skill on this project (read-only; `git fetch --prune` only), with its optional Generated-outputs and Deployed-copies checks if the repo lists them. Keep its verdict and any `STALE-OUTPUT` lines for step 8. The scan's Git part gives worktrees, branches not merged into the default branch (local and remote) and my open PRs. Note where live work actually is (it may be on a branch, not `main`). If `gh` isn't signed in, say so and skip; don't start a sign-in.

### 4. Look for promised reports that don't exist
If a task card, plan or STATE says "will write a report/note at the end", check the file exists. If not, flag it: **"promised, never written: …"**.

### 5. List facts that live outside their homes
Decisions or plans that exist only in a chat, memory, email or another machine. List each as **"outside the repo: …"** with where it lives. Don't copy it in here; cleanup does that.
Check files outside the repo that agents load (a parent-folder `AGENTS.md`, the memory index) against this repo's sources of truth. Flag mismatches and any unsigned memory-index lines (missing `-- <agent>, YYYY-MM-DD`).

### 6. If the last session stopped early
Ask the user: "Last session stopped early (<sign>). Run **state-closeout** to rebuild the STATE file?" On yes, run it in closeout mode on that branch's STATE file. Include this repo's leftover plans (as scoped in step 2) and any held locks, outputs newer than STATE, open PRs and branches. Never release a lock or finish someone's step without the user's yes.

### 7. Show one short note in chat
Never write this note to the repo, to memory or to `AGENTS.md`; STATE changes only through state-closeout. Keep it under ~20 lines:

```markdown
**Goal now:** <Current Goal>
**Last session:** finished | stopped early (<which sign>)
**Where work is:** branch <x>, PR #N (open), worktrees: <list>
**State files:** STATE.md, STATE-<slug>.md … (flags: carried 2 | branch gone | lint fail)
**Read:** <path (last changed YYYY-MM-DD), each read in full>
**Gaps:** <named docs not read or only partly read, with why; or none>
**Open:** <Active Blocker, or none> · TASK.md <n> left · BACKLOG <n> items
**Flags:** promised-not-written: … | outside the repo: … | stale memory: … | unsigned memory: … | orientation-cost: …
**Health:** git-checker <verdict> · outputs: FRESH|STALE-OUTPUT <list> · hook: installed|missing
**Last cleanup:** <date> @ <commit>      <- from STATE Pointers (Last_Cleanup), written by repo-cleanup
Cleanup needed, see CLEANUP-PLAN.md      <- only if a threshold in step 8 is crossed
```

### 8. The chain (checks run; every action is asked first)
Read [references/drift-chain.md](references/drift-chain.md) now, every session. If the STATE Pointers line `Last_Cleanup: <date> @ <commit>` names `HEAD` and git-checker found nothing new, only its step 8e (the hook question) applies. It has the drift thresholds (T1-T9) and the follow-up questions in order: repo-cleanup, iterative-cleaning, fixes, the automation registry, graduating carried lines, the hook install, progress kept in the wrong place, and the handoff if this session runs out of room. Report the findings first, then ask one question per step, each quoting its trigger. No `Last_Cleanup` pointer at all counts as drift.

### 9. Tell the user, then start the real work
Show the note. Then follow the user's instructions for the actual task.

The docs read in step 1 are where the answers are. Before any question to the owner later in the session, look there again (and in the owner's earlier messages) for that question; `python ${CLAUDE_PLUGIN_ROOT}/hooks/ask-guard.py lookup "<question>"` helps, and the ask-guard hook holds a question they already answer (D-2026-12-18-read-before-asking).

---

## Rules for the working session (after session start)
Tell the agent these, and follow them:
1. **Keep your own STATE file current** after every finished step: overwrite it (30 lines max), never wait for the end, and commit it on your branch. Finished steps are `[DONE]` and leave it. Never log progress in memory or in any repo file other than your STATE file.
2. **Give the path** of any saved output (plan, report, file) in the `[NEXT]` line or the report.
3. **After opening a PR**, run pr-closeout.
4. **Every task card gets a status line** (`Status: open` / `Status: done <date>`).
5. **Decisions go in DECISIONS** as `[ADR]` entries; how-to constraints go in `.claude/rules/` as `[RULE]`s. An answer the owner gives in chat goes there too (through state-closeout), so the next session finds it instead of asking again.
5b. **Read before asking:** look up every question in the repo docs and the owner's earlier messages first; ask only what is still open, with a `Checked:` line (question rule, D-2026-12-18-read-before-asking).
6. **Handoffs:** run `state-closeout handoff`. No `HANDOFF` or `handoffs/` files; `STATE-<slug>.md` is the handoff.
7. **Finished to-dos:** delete them from `TASK.md`.
8. Before ending a turn at a milestone, or opening a PR, run state-closeout; if nothing changed, end with "State: no change."

---

## If the basics are missing
Offer **state-init** (don't run it without a yes) when the role files are missing, or when an older agent doc conflicts with the template layout. Do not create a second instruction file.

## Starting it
The user invokes it by name ("run session-start") in Grok, Claude Code or Cursor. Never add a "run session-start first" line to `AGENTS.md` or Cursor rules: it starts only when the user calls it. Once it has installed the hook, the hook covers every PR without anyone calling a skill.
