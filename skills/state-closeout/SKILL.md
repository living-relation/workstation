---
name: state-closeout
description: >-
  Use when context nears 80%, on a pivot, blocker, milestone or PR, or the user says "save where we are",
  "record this before we stop" or "graduate the tagged lines": tag live notes, move each to its home, rewrite
  STATE to 30 lines. Handoff mode prints a paste-ready resume block for a new chat. Not the PR wrap-up
  (pr-closeout).
---
# State closeout

**In one line:** empty the live notes into their permanent homes, then leave a STATE file of 30 lines or less.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

Two modes: `closeout` (the default) and `handoff`. Read and follow the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI. Their rules and decisions still bind. If an older agent doc's layout differs from the workstation-core template, that layout is migrated into the template, keeping every rule; a layout difference is not a blocker or a reason to stop.

## When to use
- **Context near 80%** (the one shared threshold). Do not `/compact` again and again. Close out, print the handoff block, and tell the user to start a new chat.
- **Pivot or interruption.** Before doing the new ask, write the new goal and next step to your STATE file. Move the old unfinished steps to `TASK.md` (still this branch) or `BACKLOG.md` (dropped).
- **Blocker.** Write the exact failing command and error under Active Blocker. Stop after 2 guesses at a fix.
- **Milestone or finished deliverable.** Close out, then run deliverable-lock.
- **PR.** pr-closeout runs this skill.
- **Mode `handoff`:** the user asks for a handoff, or another chat or agent takes over.

## Where things live
Live state lives in the repo (decision 2026-11-22). `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_paths.py` prints the state folder (this worktree's root), your STATE file and slug, and the store's notes folder (`<store>/<project>/`, notes only).

| File | Where | Who writes it |
|---|---|---|
| `STATE.md` | repo root, on the trunk | the coordinator, or the only agent |
| `STATE-<slug>.md` | repo root, committed on that branch | the agent on that branch or job |
| `BACKLOG.md` | repo root | anyone; append only |
| `archives/` | repo root | `state_manager.py archive-branch` (the PR's last commit) |
| `TASK.md` | worktree root, git-ignored | the branch |
| DECISIONS, `.claude/rules/`, SPEC, data | the repo, where the router's role table says | the repo, by PR |
| preference, machine-fact and gotcha notes | the store's `<project>/INDEX.md` | anyone, signed; never project status |

Write only your own STATE file. The root STATE's `Branch_States` line is generated from every branch's `STATE-<slug>.md` (`state_manager.py branches` reads pushed branches through `git fetch --prune` + `git show origin/<branch>:STATE-<slug>.md` and unpushed ones from each worktree): it reads `generated`, or the coordinator pastes that output; never type the list by hand. A worker never edits the root STATE, the router, SPEC or DECISIONS unless its brief says so; the one exception is pr-closeout's last commit on a PR, which rewrites the trunk `STATE.md` (D-2026-12-12-state-fresh-gate; ask first if a guard or rule says so). It appends findings to BACKLOG and reports.

The memory store's full rules (folder layout, junction, signing, loop rules, no backups, clean-up, named deletes) are in [references/memory-store.md](references/memory-store.md); the one-page rules printed each session start carry their short form.

## The seven tags
| Tag | Means | Goes to |
|---|---|---|
| `[DONE]` | finished and committed | dropped; git history is the record |
| `[NEXT]` | the one next action | stays in STATE under Next Single Step (1, at most 2) |
| `[TASK]` | later work on this branch | `TASK.md`; STATE may name the step number |
| `[ADR]` | why a choice was made | appended to DECISIONS (ID, Status, Context, Decision, Tests or No test, Rejected, Supersedes, Reopen if). `Tests:` names the test, hook or check that fails when the decision is broken; `No test:` says why none can hold it. A new entry with neither fails the PR close-out check (D-2026-12-26-new-rules-name-their-test). STATE keeps only the ID in `Latest_ADR` |
| `[RULE]` | how files must be made, named, ordered or checked | `.claude/rules/<domain>.md`, naming its enforcer (a check, a hook, or "none yet"); then `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/rules_sync.py`. Never hand-edit `.cursor/rules/` |
| `[SOT]` | raw values: numbers, pins, IDs, sizes, tolerances | the data file or SPEC the router names, **only after the owner's yes**. Until then: a BACKLOG line marked `needs owner yes` |
| `[BKLG]` | out of scope now | appended to `BACKLOG.md` with the date and where it came from |

Only `[NEXT]` may stay in a STATE file.

## Sorting an untagged line (ask in order; the first yes wins)
1. Is it already committed and passing the repo's checks? Then `[DONE]`.
2. Does it hold raw values (numbers, pins, IDs, sizes, tolerances)? Then `[SOT]`.
3. Would a future session break the project if it forgot this?
   - It explains **why** a choice was made: `[ADR]`.
   - It says **how** files must be made, named, ordered or checked: `[RULE]`.
4. Is it work still to do?
   - Needed for the current SPEC milestone, and the very next action: `[NEXT]`.
   - Needed for the milestone, but later on this branch: `[TASK]`.
   - Not needed for the current milestone: `[BKLG]`.

If nothing fits, ask the user. Do not guess.

**2-run rule.** A line kept in STATE through a closeout gets `(carried 1)`. It may not be carried again: `(carried 2)` fails the lint. Graduate it now, as `[ADR]`, `[RULE]`, `[TASK]` or `[BKLG]`.

## Mode `closeout` (default)
1. **Find your file.** Run `state_paths.py`. Coordinator or single agent on main: `STATE.md`. Otherwise `STATE-<slug>.md`. Read it, `TASK.md`, and this session's notes in chat.
2. **Tag every line.** Sort untagged lines with the 4 questions. If the project asks for a proposal first, show the tag list and wait for the yes.
3. **Graduate** in this order: `[SOT]` (ask first), `[ADR]`, `[RULE]` (then rules_sync), `[TASK]`, `[BKLG]`, then drop `[DONE]`.
4. **Check nothing was lost.** Every line that is not `[DONE]` now lives in exactly one home. For a big move, run `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/move_integrity.py --before <copy> --after <files>`.
5. **Rewrite STATE** (overwrite, never append) to the schema below. Add `(carried 1)` to a `[NEXT]` line kept from the last run.
6. **Lint:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_lint.py <file>`. Exit 2: fix it and run it again.
   In a plain folder with no git (branch mode `no-git`), run `state_lint.py --repo <folder>` here, and skip step 7's commit: nothing else checks those files.
7. **Commit** your STATE file, `BACKLOG.md` and the repo homes (DECISIONS, rules, SPEC, data) on the branch, following the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, the hooks, and CI. Never commit to the trunk directly; the root `STATE.md` changes only through a PR: the coordinator's, or the last commit pr-closeout adds to a PR.
8. **Report** in a few lines: what moved where (counts per home), the STATE line count, and the lint result.

## Mode `handoff`
1. If the STATE file has untagged lines or fails the lint, run `closeout` first.
2. Print one fenced `text` block, filled from the STATE file (no placeholders):
```text
RESUME: paste this as the first message in a new chat.
Repo: <repo>   Branch/worktree: <branch> <path>
State file: <repo root>/STATE-<slug>.md (committed on <branch>)
Last_Verified_SHA: <sha or none>
Goal: <objective>
Blocker: <NONE, or the exact failing command>
Next: [NEXT] <one action, with file path>
Task list: TASK.md step <n>, or none
Run session-start, then confirm goal, last good commit and next step in 3 lines before acting.
```
3. Any words for the owner around the block follow the plain-reporting rule (`plain-reporting:v1`, D-2026-12-17-plain-reporting): what changed for users and why it matters, no code names. The block itself keeps the exact paths and names the next agent needs.
4. Change no file in this mode. The block is a copy; the STATE file is the record. No `HANDOFF` or `handoffs/` files; `STATE-<slug>.md` is the handoff.

## STATE schema v1
```
# STATE (max 30 lines, overwrite only)
Repo: <repo>
Branch: <branch>
Last_Verified_SHA: <sha or none>
Updated: <YYYY-MM-DD> -- <agent>

## Current Goal
- Objective: <one sentence>
- Spec_Ref: <path#anchor or none>

## Active Blocker
- Status: NONE | BLOCKED
- Detail: <exact failing command / question, or none>

## Next Single Step
- [NEXT] <one action, with file path>

## Pointers
- Branch_States: <generated (root STATE), or the `state_manager.py branches` list, or none>
- Backlog: BACKLOG.md
- Latest_ADR: <id or none>
```
Optional Pointers lines (root STATE only): `- Last_Cleanup:`, `- Kept_Branches:`, `- Question_Counter:`. `Question_Counter` is one capital letter and one or two digits (an older counter such as `U16` passes); new questions to the owner still use one digit (questions rule). Any other Pointers key fails `state_lint.py`.

## Before merge: archive the state file
pr-closeout's last commit on a branch archives the state file: `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py archive-branch` runs `git mv STATE-<slug>.md archives/STATE-<slug>-<YYYYMMDD>.md`; commit and push it. The `state-files-gate` CI check blocks a PR into the trunk that still has a top-level `STATE-*.md`. The same last commit rewrites the trunk `STATE.md` (pr-closeout step 6); the `state-fresh` CI check blocks a code PR that leaves it unchanged.

## Store unreachable (PC offline, cloud session)
Live state is in the repo, so close out as usual on the branch. Only notes are missing: put a new preference or fact note you would save in the final reply under "notes to save". Never create a store anywhere else.

## Hard rules
- STATE: 30 lines max, the headers above, only `[NEXT]` tags, overwritten each time. Each line under 300 characters; Next Single Step at most 2 entries; Latest_ADR at most 3 ids; Last_Verified_SHA re-verified when it is more than 10 trunk commits old. Open or waiting items go to BACKLOG.md or the owner's question list, never under Next Single Step (`state_lint.py` warns; `--strict` fails; D-2026-12-22-state-lint-short).
- BACKLOG is append only. Close an item with a new `[closed <date>] <item>` line.
- DECISIONS is append only. A change is a new entry that names the one it supersedes. Split log (the role table has a by-entry decisions file): the new entry goes in the log, never in the archive, and the line of an archived entry it replaces says so.
- SPEC and data change only after the owner's yes.
- No secrets in any of these files.
