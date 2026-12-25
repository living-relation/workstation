# Session start: drift check and follow-up chain (step 8)

Read by the session-start skill at step 8. Every check here is read-only; every action is one question to the user, run only on a yes.

## The chain
**a. Cheap drift check, every session (read-only, seconds).** Read `Last_Cleanup: <date> @ <commit>` from the STATE file's Pointers. If that commit equals `HEAD` and git-checker found nothing new, **skip to 8e**. Otherwise check these thresholds; any one crossed = drift:

| # | Threshold | How to check |
|---|---|---|
| T1 | More than one file of the same role (decisions, spec, plan) beyond the one the role table names; a handoff, open-items or progress file inside the repo other than the template's `STATE.md`, `STATE-<slug>.md`, `BACKLOG.md` and `archives/` | case-insensitive file names (`state*`, `decisions*`, `*plan*`, `open-items*`, `handoff*`); the one named file per role is not a duplicate, nor is any part of a split decision log the table names (short list, log, archive); part specs and CAD pages that only contain "plan" in the name count only if they hold status or decisions |
| T3 | Any non-main branch or worktree (merged, unmerged or prunable) not marked keep at the last cleanup | git-checker notes, `git branch -a`, `git worktree list`, `Kept_Branches` in STATE Pointers |
| T4 | Any `STALE-OUTPUT`, `ORPHAN-SCRIPT`, `UNDECLARED-OUTPUT` or `DUPLICATE-OUTPUT`, or scripts/workflows but no `automation.yml` | git-checker Generated outputs / registry check |
| T5 | Docs changed since last cleanup commit | `git diff --name-only <last-cleanup>..HEAD -- '*.md' docs/` non-empty |
| T6 | Task cards without status lines, rules repeated across agent files, or read-first / auto-loaded lookup-only content | step 1 reads |
| T7 | After-merge / "not done here" steps from merged PRs missing from STATE, TASK.md and BACKLOG | PR bodies (and their `State:` lines) since last cleanup |
| T8 | Project progress (where work stopped, next steps, open items) in `INDEX.md` notes, a store `STATE*.md` / `BACKLOG.md`, or other local agent memory instead of the repo's STATE files | read-only scan of the agent's local memory/notes for this project's name or path |
| T9 | A STATE line with `(carried 2)` or more, or a top-level STATE-<slug> left on the trunk | step 1.6 |

T2 is retired; the other numbers stay the same so older notes still match.

No `Last_Cleanup` pointer at all = treat as drift (first run).

**Shared files off** (the scan's `shared-files` line; D-2026-12-24-repo-keeps-no-shared-files): the repo keeps none of the plugin's files on purpose. Skip d2 and e, and never offer or report its CI checks, state rule or registry check as missing.

Report the findings first, then ask one question per step below, in order, each quoting its trigger. Skip steps with no trigger.
**b. Full cleanup (T1, T3, T6, T7, or step 5 outside-file / unsigned-index findings).** Add "Cleanup needed, see CLEANUP-PLAN.md" to the note. Ask: "Drift found: <threshold + evidence>. Run **repo-cleanup**?"
**c. Docs sweep (T5).** Ask: "Docs changed since last cleanup: <files>. Run **iterative-cleaning** (report-only)?"
**d. Fixes (T4 or approved cleanup results).** Ask: "Fix <item> on a branch + PR via **safe-repo-preflight**?" No force-push; each deletion is its own yes.
**d2. Automation registry (T4).** If there's no `automation.yml`, ask: "This repo has <N> scripts/workflows and no automation registry. Run repo-cleanup's automation inventory to draft one (read-only until you approve)?" Installing `registry-check.py` with the hook is part of the hook question below.
**d3. Graduate (T9).** Ask: "<file> has <line> carried 2 runs (or is a branch state file left on the trunk). Run **state-closeout** (or archive the state file in a PR)?"
**e. Hook.** If no graduation-check hook is installed, show the git-checker **Install question** (git-checker `references/pr-hook.md`) word for word. On yes, install the chosen mode as its own PR via safe-repo-preflight. On no: nothing is installed, note `Hook: declined <date>` in the chat note, never re-ask this session; ask again only on a later session-start. Once merged, the hook runs on every PR by itself.
**e2. Progress in the wrong place (T8).** Live state goes in the repo's STATE files. Ask: "<file> holds project progress: <note + line>. Run **state-closeout** to tag it and move it to its home? Delete the old copy after that?" Move it only on yes. Never delete a memory note without its own yes.
**f. Stopped early?** If this session runs out of room mid-chain, run **state-closeout** `handoff` (or say so in the last reply if there's no room).
