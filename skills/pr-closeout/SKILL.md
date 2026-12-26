---
name: pr-closeout
description: >-
  Use after a pull request opens and again after it merges, or when the user says "close out" or "wrap up this
  PR": save where things stand (state-closeout), commit the moved notes on the PR branch, add a state line to the
  PR body, save new preferences, run the checks, archive the branch state file as the last commit, delete the
  merged branch, prove it with the close-out check, report.
---

# PR close-out

**In one line:** after a PR opens, graduate the branch's live notes to their homes and say in the PR body what moved.
Memory gets a new preference, rule or cross-project fact only, each fact once. Then check, push and report.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

## When to use
Right after a pull request is opened (the local pr-closeout hook says so when it is wired), or
when the user says "update state and memory" / "close out" / "run pr-closeout". Runs
**state-closeout** for this branch, commits the repo homes it touched (DECISIONS, rules, SPEC,
data) on the **same PR branch**, and writes a `State:` line in the PR body. Live state lives in
the repo's STATE files (`STATE-<slug>.md` committed on this branch); the PR's last commit before
merge archives it. Shared memory (`INDEX.md`) gets only preferences,
rules and cross-project facts (signed, each fact once). Then runs the repo's gates and doc
hygiene, and reports in a few lines. Any repo.

Full text of the two PR rules behind this skill (the one-page rules printed each session start carry their short form): watch every PR you open and merge it yourself once green, [references/pr-watch.md](references/pr-watch.md); the merge-now list for PRs only the owner can merge, [references/pr-merges.md](references/pr-merges.md).

## Gotchas
- In a cloud session the GitHub network refuses branch deletes (403), from `gh api` and `git push origin --delete` alike. Do not retry: delete on the owner's PC through Remote Desktop Commander (step 7; D-2026-12-18-cloud-full-capability).

## Hard rules
- **Repo homes go on the PR's own branch.** Add a commit to the branch you just opened. Never open
  a second PR for it (stacked-PR rule, [[feedback-stacked-prs]]).
- **Read the repo's rules first.** Read and follow the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI. Their rules and decisions still bind, including a freeze. The router role table names DECISIONS, rules, SPEC, and data. If an older agent doc's layout differs from the template, that layout is migrated, keeping every rule. A layout difference does not freeze this closeout and is not a reason to stop.
- **Progress only in the STATE files.** Live state is the repo's STATE / STATE-<slug> / BACKLOG,
  never `INDEX.md`, the store or a `HANDOFF` file. Memory notes get preferences, corrections,
  machine facts, gotchas and external pointers.
- **SPEC and data change only after the owner's yes.**
- **Sign every memory note and index line** `-- <agent>, YYYY-MM-DD` (ET dates).
- **Never force-push, never skip hooks.** Merge your own PR once every check has finished and passed on the current base; never wait for the owner's yes (D-2026-12-18-merge-without-asking). Follow the branch mode and the repo's GitHub settings (required reviews, rulesets): when they need a person, say the PR is ready.
- **Branch mode** (`repo_profile.py branch-mode`, D-2026-12-08-branch-modes). In integration mode the PR is the one batched PR: run this closeout each time a batch of work lands on it, keep its `State:` line current, and archive the state file only right before the batch merges (step 6). After the merge, refresh the integration branch from the base and start a new `STATE-<slug>.md` on it for the next batch. The batch merges with a merge commit, and the branch is never deleted.
- **Skip what doesn't apply.** A PR that changes no state (a typo fix, a bot regen) needs no
  graduation. Write `State: no change` and move on.

## Steps
1. **What changed.** Read the PR's diff and body (`gh pr view <n> --json title,body,files`, or
   the GitHub tools if there is no `gh`). List each effect: a decision made, a rule learned, a
   value changed, work finished, work left for later, an after-merge step.
2. **Graduate.** Run **state-closeout** (closeout mode) on this branch's `STATE-<slug>.md`, with
   the effects from step 1 as input. Commit the repo homes it changed (DECISIONS, `.claude/rules/`
   plus the generated Cursor copies, SPEC or data after a yes) on the PR branch and push.
   After-merge steps become `[TASK]` or `[BKLG]` lines, never PR-only text.
   **Plugin repo** (it has `.claude-plugin/marketplace.json`): no "update plugins" step and no
   `[BKLG]` line for it (D-2026-12-08-plugin-auto-update). claude.ai copies re-sync when Claude Code
   starts; command-line installs update by themselves once auto-update is on for the catalog (`/plugin`,
   Marketplaces, or `autoUpdate: true` on its `extraKnownMarketplaces` entry). `/reload-plugins` loads
   the change in an open session. The state pack's `post-merge` hook says this too.
3. **`State:` line.** Add one line to the PR body (`gh pr edit <n> --body-file <file>`), e.g.
   `State: STATE-<slug>.md -> 1 ADR (<id>), 1 RULE (<file>), 2 BKLG; NEXT updated` or
   `State: no change`. A router line that names another PR-body field stays. A line that puts a handoff file or a `CLAUDE.md` in the repo does not.
   The `closeout` CI check fails the PR until the line is there, and re-runs when you edit the body (D-2026-12-22-closeout-check).
   A repo that keeps no shared files (D-2026-12-24-repo-keeps-no-shared-files) has none of the CI checks named here: before the merge, run step 8's command yourself and merge only when it says complete.
4. **Memory (notes only).** Find the store with `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_paths.py` (`notes_dir`).
   - **Where you run decides how you reach it.** On the PC (Claude Code, Cursor): write
     the files directly. In a cloud session or the Grok Bot: use Desktop Commander or Remote
     Control to reach the PC folder. If no route works, don't create a memory anywhere else.
     Put the facts in the report under "to save" so the user or the next PC session saves them.
     (STATE is in the repo, so it never needs this route.) Claude desktop online Memory is not this store and is not synced.
   - Save new durable things the user said or that turned up this session: preferences,
     corrections, machine or tool gotchas, external links. One note per fact, with frontmatter
     (name, description, type) and the **Why:** / **How to apply:** lines.
   - Update a note that is now wrong; don't add a duplicate.
   - Add a signed index line for every new note.
   - If a memory note holds project progress, tag it and move it with state-closeout. Tell the
     user the memory copy is stale. Do not delete it without a yes.
5. **Hygiene.** Run the repo's gates from `AGENTS.md` "Commands" (example: `python tools/check_all.py`),
   plus its warn-only doc checks if it has them. Report new warnings only, not old ones. A PR that touches DECISIONS,
   `AGENTS.md` or `.claude/rules/`: also `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/pr-closeout-check.py --rules origin/<trunk>`
   (a new decision names its test or why none can hold it, no rule twice, no rule file too long; D-2026-12-26-new-rules-name-their-test).
6. **Archive the state file (last commit before merge).** When the PR is ready to merge (gates
   green, no more work planned on it), run `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py archive-branch`
   on the branch. It runs `git mv STATE-<slug>.md archives/STATE-<slug>-<YYYYMMDD>.md`. Commit it
   ("Archive the state file") and push; it is the PR's last commit. The `state-files-gate` CI check
   blocks a PR that still has a top-level `STATE-*.md`. More work lands later: restore the file with
   `git mv` back, update it, and archive again before merge.
   **In the same last commit, rewrite the trunk `STATE.md`** from the branch file (D-2026-12-12-state-fresh-gate):
   the goal, the one `[NEXT]` step for the trunk after this merge, `Latest_ADR`, and the `Updated:` line
   (date and who). Keep it to 30 lines and lint it (`state_lint.py`): the `closeout` CI check runs the same
   format rules on the trunk file and fails the PR when it breaks them. The `state-fresh` CI check blocks a
   PR into the trunk that changes code without it. The `closeout` CI check (`pr-closeout` workflow) fails the PR until it
   archives **this branch's own** state file; no branch state file yet (an agent removed it, or the branch never had
   one): write it with state-closeout first, then archive it. The batch PR from an integration branch also passes with the
   state files its feeder branches archived in their own PRs into it (D-2026-12-23-closeout-batch-pr). The `no-state-change` label waives only the archived branch state file, only on a PR that changes no code and no state file, and never when it was put on after the merge (D-2026-12-22-closeout-label-limits):
   the check then prints `close-out: complete (waived: no state change)`, and anywhere else it ignores the label and
   says why. Never add the label to turn a check green, and never to a merged PR: do the close-out.
7. **After the merge: clean up what you made that nothing else cleans** (D-2026-12-09-agent-cleanup-scope; the reminder hook says so after every merge that worked, and pr-ci-guard holds your turn while a PR you opened has merged but its branch is still on GitHub, D-2026-12-22-closeout-check). Without
   asking, delete your own scratch clones, scratch and temp files, temp backups, duplicates and anything
   you made outside the working repo folder, plus a worktree of yours that is abandoned or orphaned
   (look first with `git status --ignored`: `git worktree remove` also deletes files git ignores, such as a `.env` or notes, without a word).
   Branches follow the branch mode (D-2026-12-12-branch-delete-by-mode): in short-lived mode, once the
   PR has merged, delete its branch, local and remote, when nothing was pushed to it after the merge
   (its head is the merged PR's `head.sha`; this also covers squash merges); a feeder branch merged into an integration branch
   counts as short-lived. An integration branch is never deleted; it is refreshed and reused. The
   branch-sweep SessionStart hook (D-2026-12-18-branch-sweep) catches any merged branch or old clean worktree
   you missed; raise the leftovers it lists as needing a yes. When more than two merged branches are still
   open in the repo (`sweep_trigger`), delete all of them that pass the same test, but only those whose PR an
   account in `branch_owners` opened; never another person's branch (D-2026-12-18-sweep-owners-trigger). Where
   GitHub refuses the delete from a cloud session, delete it on the owner's PC through Remote Desktop Commander
   (`git -C <the PC's clone> push origin --delete <branch>`; D-2026-12-18-cloud-full-capability). Leave
   what you did not make alone, and ask only about a clear rule breaker (see repo-cleanup).
8. **Prove it, then report.** Run the close-out check on the PR (after the merge, once the branch is deleted):
   `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/pr-closeout-check.py --repo <owner>/<repo> --pr <n>`.
   Fix every `MISSING` line it prints. Report in at most 6 lines:
   - close-out: the check's last line, word for word (`close-out: complete`)
   - state: what moved where (or "no change"), and the STATE lint result
   - memory: the notes added or updated (or "none")
   - checks: pass/fail
   - the full PR link
   - anything left for the user (a conflict between rules, a decision, a SPEC/data yes)
   Write it in plain words (`plain-reporting:v1`, D-2026-12-17-plain-reporting): say what the PR does for users
   and what changed in the app or system, not file, function or table names or commit hashes. The PR link is fine.

## Where it runs
Enforced, not only reminded (D-2026-12-22-closeout-check): the `closeout` CI check fails a PR whose marks are
missing (State line, trunk STATE rewritten and in the state format, its own archived state file), pr-ci-guard refuses the merge and holds the turn
while any check fails, and after the merge it holds the turn while the branch is still on GitHub. One skill file for every agent. The workstation-core plugin runs `${CLAUDE_PLUGIN_ROOT}/context/claude/pr-closeout-nudge.ps1`
as a PostToolUse hook in Claude Code (`${CLAUDE_PLUGIN_ROOT}/hooks/hooks.json`) and Cursor (`${CLAUDE_PLUGIN_ROOT}/hooks/cursor-hooks.json`).
Skills get in from the workstation-core plugin in the workstation-plugins catalog (`INSTALL.md`): turned on at claude.ai
for Claude desktop and chat (Sync automatically on, so updates arrive after merges to main), and installed with
`claude plugin install workstation-core@workstation-plugins` for Claude Code. Do not copy skills into `~\.claude\skills` and do not upload a skill zip. Where no hook runs (Grok, cloud), the description
above is the trigger: run it as soon as you open a PR, or when the user says "run pr-closeout" /
"close out".

## Not this skill's job
Merging, deleting branches before the merge, CI fixing (the opening agent owns that until merge; the `pr-ci-guard` hook enforces it), and
new docs, scripts or gates in a frozen repo. A local `post-merge` hook never archives or edits a
STATE file on the trunk (it only warns about one left there); archiving the state file is step 6,
on the PR branch.
