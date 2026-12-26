# Repo cleanup: subagents, stale branches, apply, PR (steps 10-13)

Part of the repo-cleanup skill. SKILL.md says when to read this file; its hard rules still bind.

Paths: `${CLAUDE_PLUGIN_ROOT}` is the plugin's folder (if unfilled: two levels above the repo-cleanup skill folder).

### 10. Offer subagents when there's a lot to do
If the approved work splits into **many independent tasks** (e.g. extracting facts from hundreds of files, 50 task cards to add status lines to):
1. Group them into batches. **No two batches touch the same file.**
2. Offer: "This is N independent batches. Want me to launch N subagents, one per batch?" Show which files each batch owns.
3. Only launch after the user approves. Each subagent works on the same cleanup branch (or its own worktree), changes only its files, and logs to `## Progress`.
4. Shared files (DECISIONS, the root STATE, root `AGENTS.md`) are edited only by the main session.

### 11. Stale branches and worktrees
1. List **every** non-main branch (local and remote) and worktree: merged, unmerged and prunable (folder gone). No age rule. One row each: name, last commit (date + subject), merged yes/no, unpushed commits (`git rev-list --count origin/<b>..<b>`, or "no upstream"), open PR if any. Skip items already decided in 1b.
2. For each branch, compare its changed files with the cleanup's (`git diff --name-only main...<b>`); flag overlapping or conflicting ones first, since merging both will clash.
3. Ask the user **per item**: **keep** · **delete** · **save notes first** (tag its unique notes and graduate them with state-closeout, then ask delete again).
4. Delete only on a yes, with normal git: `git branch -d <b>` (refuses unmerged; never `-D` or force for unmerged work), `git worktree remove <path>` (no `--force`; look first with `git status --ignored`, because it also deletes files git ignores, such as a `.env` or notes, without a word), `git worktree prune` for gone folders. Unmerged work or unpushed commits need an explicit "yes, delete unmerged <b>"; save its last commit hash in `CLEANUP-PLAN.md` first (any branch, before deleting).
5. Remote branches (`git push origin --delete <b>`) are a separate yes each, except a merged short-lived or feeder branch with nothing pushed after its PR merged (head = the merged PR's `head.sha`): delete it without asking (D-2026-12-12-branch-delete-by-mode). An integration branch is never deleted.
6. Log each result in `## Progress`. Branches the user keeps go in the root STATE Pointers as `- Kept_Branches: <name> (<date>)` so session-start doesn't re-flag them until they change.

### 12. Apply
1. **Check step 1b is done** (starting commit recorded, nothing unsaved except leave-alone items).
2. **Dry run.** Show the user the exact list of docs written and docs deleted. Wait for yes.
3. **Apply** on the cleanup branch (via **safe-repo-preflight**): write the step 7 docs, `git rm` the superseded sources. Rename a heading only after grepping the whole repo for links to it.
4. **Re-check step 8** on the written docs: every kept fact appears in exactly one output doc; every deleted file is on the approved list (`git diff --name-status <start>`); `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/move_integrity.py --before <start or backup> --after <homes>` reports no lost line. Then delete the temp ledger (it stays in the PR's history).
5. Run the repo's required checks.

### 13. Open one PR
On the finished branch, re-run the checks in steps 1b, 3, 7 and 8 and report leftovers in the PR body. Prove path-scoped rules load only when intended: a fresh Claude session `/memory` shows the rule not loaded; after opening a matching file, `/context` shows it loaded.
One PR per repo. Body: fact counts (kept / superseded / dropped-stale / asked / skipped), Superseded (auto) list, docs written and deleted, Ask items still open, leftovers, starting commit + rollback. Log `PR #N opened` in `## Progress`. Never force-push or skip hooks. Merging is the user's call.
