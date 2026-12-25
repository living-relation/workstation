# Repo cleanup: automation inventory and fact pass (steps 2b-6)

Part of the repo-cleanup skill. SKILL.md says when to read this file; its hard rules still bind.

### 2b. Automation inventory (read-only, before the fact pass)
1. List every automation: CI workflows, git hooks, cron/scheduled jobs, agent-settings allowlists, Makefile / package scripts, and every script file. For each: trigger, what it reads, what it writes (from reading it; mark "inferred" if guessed), whether it commits on its own, any protection bypass.
2. Draft `automation.yml` (format: git-checker "Automation registry", in git-checker `references/optional-checks.md`). **Intentional auto-writers stay** as declared entries with exact `writes`, `trigger`, `auto_commit: true` and `enabled` (ask the user: on or paused?). List any bypass in `bypass`.
3. Run `registry-check.py` on the draft and group what it finds into **one yes** for consolidation fixes:
   - merge duplicate generators (two scripts writing the same output)
   - fold per-batch runner copies into one parameterized runner
   - delete one-off scripts nobody calls (git history keeps them)
   - drop revision/date-named output folders (old revisions live in git)
   - gitignore pure build outputs
   Show each change in the list; a no or skip leaves that item as-is in the registry. Fixes go in the cleanup PR with the registry.

### 3. Save outside-only decisions into the ledger first
Decisions that live only in chats, memory, email or another machine (session-start lists them as "outside the repo"): add each to the fact ledger (step 4) with where it came from and its date, so it's compared like everything else.

**Files outside the repo that agents load** (a parent-folder `AGENTS.md`, the memory index, and similar): check them against this repo's sources of truth. List needed edits as **Local changes (not in the PR)** in the plan — each needs its own yes, and none of those files go in the cleanup PR. Unsigned memory-index lines are a low-priority cleanliness item: add the missing signature (`-- <agent>, YYYY-MM-DD`); don't rewrite the line.

### 4. Extract facts (agent does this, not the user)
Read every agent / state / plan / handoff / task / decision / notes file (not the by-entry part of a split decision log, which stays as it is: references/output-docs.md). If a line looks like it holds an actual secret value (a password, token or key written out, not just a mention such as "login is kept in the credentials file"), log only "possible secret at file:line" and ask about rotating it; never copy the value. Before raising it, confirm the value is really in a tracked file (`git ls-files`); a line that only points to an untracked or external credentials store is not a finding. Pull out **atomic facts**: decisions, rules, open items, specs, status. One row each in the **fact ledger**: `## Fact ledger` in `CLEANUP-PLAN.md` (or a temp file outside the main docs; deleted at the end, git keeps it in the PR history).

| ID | Fact | Type | Source (file:line) | Date | Who / context |
|---|---|---|---|---|---|
| F12 | Use Postgres, not SQLite | decision | `OPEN-ITEMS.md:40` | 2026-10-22 (stated) | user, chat plan |

Date = decision date if stated, else the file's last-commit date (`git log -1 --format=%cs -- <file>`); use `git blame -L` only for the facts that end up in a conflict. Large repos: offer subagent batches (step 10); no two batches read the same file; each writes its own ledger part.

### 5. Cluster and resolve automatically
1. **Cluster** facts about the same subject (e.g. "database", "relay box", "release process").
2. **Resolve** each cluster:
   - **Agree:** keep one canonical statement, cite all sources.
   - **Superseded:** a newer explicit decision clearly replaces an older one on the same subject and context: newer wins, logged in **Superseded (auto)** (winner, loser, why) for the user to spot-check.
   - **Stale:** status or history with no ongoing effect (done tasks, old progress notes): drop, with the reason.
   - **Repo reality:** if code/config shows which is true, that wins; cite the file.
   - **Can't tell:** goes to the Ask list (step 6).
3. **Single-source facts** (nothing confirms or contradicts): important ones (rules, specs, decisions that drive work) go to the Ask list; trivial ones are kept with a `(low confidence)` flag.

### 6. Ask only what the agent can't settle
**Re-check before asking.** For every Ask-list item, look for a newer clear decision on the same subject in the newest decision sources: the decisions doc, answered items in the tracker (OPEN-ITEMS / state file), bodies and review comments of PRs merged since the fact's date, and any decision log or memory the agent's app provides (recent chats included, if the app exposes them). If one exists and is dated after both sides, resolve it automatically (it moves to **Superseded (auto)** with the source and date) and write it into the decisions doc if it lives only in chat or memory. Ask only what is still open after this check.
Ask list = true conflicts + important single-source facts. Order by importance; batch them (grouped or multi-select) with the app's question tool: Grok → choice widget · Claude Code → `AskUserQuestion` · Cursor → ask-question; else a list by question ID (coordinator-kit: two-character IDs, lower-case choices, ⭐ on the recommended one).
- Conflict: **A** (quote, date, source) · **B** (quote, date, source) · **something else** (type it) · **skip for now**.
- Single-source: **confirm** · **change** (type it) · **drop** · **skip for now**.
Skipped items stay on the list and keep their current wording in the output, marked `(unconfirmed)`. Log each answer as a dated DECISIONS entry. Also show the **Superseded (auto)** list for spot-checking; any line the user flips becomes an answer.
