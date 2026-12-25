---
name: repo-cleanup
description: >-
  Use when a repo's agent, state, plan, handoff or decision files have sprawled or duplicated ("this repo's docs
  are a mess"), or session-start flagged "Cleanup needed": merges them into the standard layout in one PR,
  losing no rule.
---
# Repo cleanup

**In one line:** turn a messy repo into the role layout (router, DECISIONS, rules, SPEC, data, STATE, BACKLOG and archives in the repo; notes only in the store), without losing anything, and only with the user's yes.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

## When to use
Works the same in Grok, Claude Code and Cursor, on any project folder. It is also the migration tool for repos that still keep state, open items or handoffs outside the template's STATE files (in other repo files or in the memory store): each line is tagged and sorted with state-closeout's 4 questions, and the repo's profile comes from state-init. Its only helper is **safe-repo-preflight** (read and follow the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI; work on a branch, run checks, open a PR); git history is the backup (step 1b), and every fact is accounted for (step 8). Their rules and decisions still bind. If an older agent doc's layout differs from the workstation-core template, that layout is migrated into the template, keeping every rule. A layout difference is not a blocker or a reason to stop.

---

## When to run
0. **From session-start:** only when its drift check crosses a threshold (T1-T9, session-start step 8) **and the user says yes**. Never every session. Alone: when the user asks.
1. **Normally after the first task** of the day is done. Cleanup should never block real work.
2. **Run it first only if** the mess hides the true state (you can't tell what's current), **or** the repo has a rule saying cleanup comes first.
3. **Freeze rule?** If `AGENTS.md`, a decision log, `CONTRIBUTING.md`, or the user says the repo is frozen, that freeze is honored: wait until the freeze ends or the user says "go". Don't even create the branch. When this cleanup migrates that file, the freeze text moves into its template home (DECISIONS or rules) and stays in force. Only the layout moves. A layout difference is not a blocker or a reason to stop. If the user says the freeze is a "no new docs/rules" freeze, ask whether a cleanup that only merges and deletes counts as allowed, and record the answer.

## Hard rules
- **Nothing changes before the user says yes** to the plan.
- **Merge, then delete.** Git history is the backup: superseded source docs are deleted in the cleanup PR, not moved to `docs/archive/`.
- **Context decides, not file dates.** A newer explicit decision replaces an older one only on the same subject in the same context. Explicit dated user decisions outrank agent notes. What the repo's code/config actually does outranks what docs say. Never "newest file wins". True conflicts are asked (step 6).
- **Facts, not documents.** Never paste whole documents together; move atomic facts with their sources.
- **Log every step** so a usage-limit stop can resume (step 2).
- **Never read or print secrets.**

---

## Steps

### 1. Start safely
1. Run **safe-repo-preflight**: read and follow the repo's `AGENTS.md`, decisions, `CONTRIBUTING.md`, hooks, and CI; note required checks. Their rules and decisions still bind. If an older agent doc's layout differs from the template, that layout is migrated in this cleanup, keeping every rule. A layout difference is not a reason to stop.
2. Read the session-start note if there is one.

### 1b. Make everything safe in git first (no separate backup)
Git history is the backup. Before any change, list (read-only) and ask the user **per item**: **commit to a branch** · **push** · **leave alone** (leave-alone items are never touched by the cleanup).
- Uncommitted changes (`git status --porcelain`, CRLF-only ignored)
- Untracked files, and ignored files that look like real work (notes, drafts, exports; not build output or caches): `git status --porcelain --ignored`
- Empty leftover worktree folders, prunable worktrees (registered, folder gone), and untracked notes that point at gone paths. Ask per item; never delete without a yes, except what the agent itself made and nothing else cleans (scratch clones and files, temp backups, duplicates, things outside the repo folder, its own abandoned worktree), which it deletes without asking (D-2026-12-09-agent-cleanup-scope). Files the agent did not make are left alone without a question, unless they are a clear rule breaker: a new folder in the projects root, something very old and clearly forgotten, or an obvious duplicate repo. Merged branches and old clean worktrees of merged branches are deleted by the branch-sweep hook (D-2026-12-18-branch-sweep); an integration branch is never deleted
- Local-only branches and unpushed commits (`git branch -vv`, `git rev-list --count origin/<b>..<b>`)
- Stash entries (`git stash list`): offer "save as a branch" (`git stash branch <name> stash@{n}`) or leave
Then record in `CLEANUP-PLAN.md`: **Starting commit:** `<hash>` (optionally a lightweight tag `cleanup-start-<date>`, pushed only on a yes). **Rollback:** revert the cleanup PR, or reset a branch to that commit.

### 2. Make it resumable
1. Create or open `CLEANUP-PLAN.md` at the repo root (if the repo's doc checks flag it, e.g. for naming deleted files, keep it untracked via `.git/info/exclude` and paste it into the PR body) (on the cleanup branch once it exists; until then, show it in chat).
2. It has a `## Progress` log. Add one line after every finished step: `2026-10-23 22:10 step 4 done: 1,840 facts from 212 files`.
3. **On start, read `## Progress` first.** If earlier steps are logged, skip them and continue from the next one.

### 2b-6. Automation inventory and the fact pass
Read [references/fact-pass.md](references/fact-pass.md) when you reach step 2b. It holds, in order: the automation inventory and `automation.yml` draft (2b), outside-only decisions into the ledger (3), extracting atomic facts into the fact ledger (4), clustering and resolving them (5), and the Ask list (6). Must-follow: never copy a secret value (log only "possible secret at file:line"); re-check for a newer decision before asking; ask only true conflicts and important single-source facts, batched, with ⭐ on the recommended choice; log each answer as a dated DECISIONS entry.

### 7. Plan the output docs (written in step 12, after the yes)
Exactly **one doc per type**, at the state-init template home; an older doc at another path is migrated into it, keeping every rule. A split decision log the role table names (short list, log, archive) counts as one doc: never merge it back or delete a part (references/output-docs.md). `AGENTS.md` is the only agent instruction file (fold any CLAUDE file in, then delete it; pre-approved). Plan to delete every source doc whose facts are fully moved, asking **one yes per group** of similar docs. Read [references/output-docs.md](references/output-docs.md) when you plan the docs: it lists each home and what goes there.

### 8. Account for every fact (before asking for the yes)
Name exactly one home for current state (the repo's STATE files). `AGENTS.md` and memory notes only point to it — they never repeat status.
Each ledger row ends as exactly one of: **kept** (where), **superseded** (winner ID), **dropped-stale** (reason), **asked** (answer or skipped). Zero rows unaccounted. Counts go in the PR body.

### 9. Get the yes
Show the user: fact counts (kept / superseded / dropped / asked), the Superseded (auto) list, the Ask list, the output docs and which source docs get deleted, and the subagent offer (step 10) if it applies. **Wait for yes.** Changes to the plan → update and ask again.

### 10-13. Subagents, stale branches, apply, one PR
Read [references/apply.md](references/apply.md) after the yes in step 9. It holds: offering subagent batches (10; no two batches touch the same file; launch only on a yes), stale branches and worktrees (11; ask per item; `git branch -d`, never `-D` or force for unmerged work; an integration branch is never deleted), the apply steps (12; dry run first, then write and `git rm` on the cleanup branch, then re-check step 8 with `move_integrity.py`), and the one PR (13; never force-push or skip hooks; merging is the user's call).

### 14. Finish
Update the root STATE with state-closeout: note the PR, and set the Pointers line `- Last_Cleanup: <date> @ <merge commit>` (fill the commit after merge); run `state_lint.py`. Then session-start skips full cleanup until something changes. Tell the user what's left on the Ask list.

### Hook template
The PR hook lives in `git-checker/hooks/`; its install question is in the git-checker skill (`references/pr-hook.md`). If missing, suggest it; session-start asks the user before installing it.

## Run alone vs. from session-start
Run by hand, this skill does only its own job and never loads another skill. If it finds something worth fixing, it may **suggest** one ("want me to run iterative-cleaning?"). Only `session-start` offers the full chain, and it asks the user before each step.
