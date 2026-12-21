# Wizard: the full method text

This repo's local file (see `UPSTREAM.md`). It holds the upstream SKILL.md sections, word for word, that the
SKILL.md now summarizes so the always-loaded body stays under the Agent Skills size limit. SKILL.md says
when to read each section.

## Threading Model

The skill runs in one of two modes; the boundary is **who runs the PR cycle**.

**Direct mode (single thread).** One thread runs the whole skill end-to-end — no orchestrator/worker split. It owns every phase including the monitoring loop.

**Delegated mode (orchestrator + workers).** The **orchestrator** (the conversation thread the user talks to) dispatches **worker subagents** via the `Agent` tool. Responsibility splits at the `git commit`: the worker commits locally and returns branch + SHA; the orchestrator does everything from `git push` onward.

- **Worker:** runs design-through-self-review (Phases 2–7), commits, returns. **Does NOT push, does NOT open the PR**, does NOT poll. Its entire context goes to implementation.
- **Orchestrator:** pushes, opens the PR (title + body composed from the worker's return plus cross-cut context), and runs Phase 8 for every PR. It tracks per-PR state in **persistent tasks** (`TaskCreate`/`TaskUpdate` — HEAD SHA, replied-finding IDs, worker ID, **worktree absolute path + branch**, `agent_last_seen_at`) because tasks survive context compaction and inline tables do not. **In delegated mode the orchestrator authors NO repo code** — the only pure-orchestrator finding outcome is a false-positive reply; every code change, down to a one-line assertion edit, is a dispatched fix-subagent, per finding, routed to the specialist whose layer it lives in.

**Notify on block — never silent-wait.** The moment the run gates on something only the user can do (an owner decision, a review that repo settings require from a person), fire a `PushNotification` stating exactly what's needed. A silent `ScheduleWakeup` poll is not a signal the user can act on. Real precedent: a two-hour dead gap where the orchestrator heartbeat-polled a merge and idled on an owner decision with zero user-facing signal.

**Fill the idle window.** A block gates only the track that depends on it. Before scheduling any idle wakeup, ask what does NOT depend on the blocked thing and dispatch it. Builders are always dispatched `run_in_background: true` — a foreground `Agent` call is the mechanical root of "why is everything serial."

**Dispatch-collision guard.** Before spawning a builder, check for an existing PR AND for an uncommitted worktree (`git worktree list`, `git branch --list <target>`). A finished-but-uncommitted build lost across compaction looks exactly like "nothing started"; adopt-and-verify it, never rebuild.

**The accountability lead.** On any run with 3+ concurrent PRs, spawn a second lead whose ONLY job is to audit the first, reporting **to the user, not to you**. The failure it catches — reporting instead of clearing — is invisible from inside the loop. Method: [`reference/accountability-and-review-channels.md`](accountability-and-review-channels.md).

**The living epic dashboard.** For a complex multi-stage epic, dispatch `report-maker` to own a single status Artifact, re-dispatched at each milestone to update the SAME URL in place. A whole-epic deliverable, never a per-task obligation.

**Failure recipes.** Five non-happy-path worker returns — fix-and-return, scope-creep, design-block, environment-failure, drift — each have a defined worker action and orchestrator response, plus mandatory brief-template lines. **Subagents do NOT inherit this SKILL** — a worker sees only its brief plus the auto-loaded `AGENTS.md`, so every behavior you need lives in the BRIEF, and a superseded script or convention is REMOVED so a worker's grep cannot surface it. Full model: [`reference/threading-model.md`](threading-model.md).

**Picking your mode:** invoked via `Agent` with a brief like "implement X, commit, return" — you are a worker; stop at commit. The thread the user talks to — you are the orchestrator.

## Phase 1.5: Reproduce-first for runtime errors

For any issue describing a runtime error (a 500, an uncaught exception, a stack trace), run a **reproduction pass BEFORE dispatching any agent**. Read-only analysis agents reason against the code, not a live failure; a root cause stated in the issue may be wrong. Real precedent: a confidently stated null-deref root cause was schema-impossible (the column was non-nullable) — live reproduction found the real cause in minutes.

**Actions:** check your error monitor for real frames; read the logs at the cited timestamp; query the actual schema/rows to confirm or *refute* the stated cause; reproduce in a REPL or a focused failing test. **Output:** the *observed* trace, baked into every downstream brief as the hypothesis. No-op for non-runtime-error work.

## Phase 2.5: Phased Decomposition — decompose BEFORE dispatch

On any multi-concern finding, audit output, or refactor, the orchestrator's **first act after the complexity gate** is a **phased plan FILED on the issue** — not a builder dispatch. A stated preference for small PRs lost to momentum (real precedent: two "single fixes" reached 20 and 11 modified files); an ordered step that must produce a filed artifact does not.

1. **Gate first** — the gate decides how many AGENTS; decomposition decides how many PRs. Independent questions; a multi-concern footprint triggers this step at EVERY band.
2. **Produce the plan** — `architect` owns it on a design fork; the orchestrator decomposes directly from a mechanical sweep.
3. **File it — `issue-maintainer`. The phase ledger IS the AC ledger.** Checkboxes (default) complete by the merge-time flip; native sub-issues (genuine epics only) complete by closing. One form per issue, never mixed. A plan living only in your context does not survive compaction.
4. **Dispatch ONE phase to ONE OWNER** — one brief, one worktree, one PR, one ledger entry. The owner may fan out inside the phase.
5. **Merge, mark the phase complete AT MERGE-TIME, then the next.** A **decision** phase is the exception: no branch or PR; it completes when the user's answer is RECORDED.

**Find broadly, fix completely, ship incrementally.** The sweep casts wide, the COMPLETE inventory lands in the ISSUE, each instance becomes a phase or its own filed issue — never extra files in the open PR. A builder that finds an out-of-scope sibling **returns it as a finding**, never fixes it in place, never drops it. When a release gate is open, every finding also carries a **disposition** (fix now / flag-gate / defer) — visible in the tracker, the user's call, never an exemption. Method, phase shapes, and the builder-brief contract: [`reference/phased-decomposition.md`](phased-decomposition.md).

**Checkpoint:** the plan is FILED, covers every instance the sweep found, names each phase's owner and any must-not-batch phase. Only now dispatch phase 1.

## Phase 6: Documentation & Issues

**6.1 Documentation.** Update the docs the change touches; update `AGENTS.md` if a rule changed — as a **summary + pointer**, never the full method; archive obsolete docs rather than leaving them to mislead (archive vs delete is `doc-librarian`'s charter). A touched doc adopts its stale claims — check them ([`reference/adjacency-check.md`](adjacency-check.md), the doc-corpus form).

**6.2 Issues.** Filing, closing, and epic structure are `issue-maintainer`'s. **Claim discipline binds whoever files:** a severity cites BOTH the entry point that constructs the bad state and the reader that consumes it; an AC names the EXISTING seam it modifies, never a new guard it adds (a second expression of a rule the system already expresses once is a fork — worse than the defect). **Check off each AC checkbox the moment its implementing PR merges**, not at close time; the checkbox state IS the live completion ledger and, on a systemic-pattern issue, the instance inventory that makes "ALL places fixed" verifiable. Before writing `Fixes #n`, read the issue title back — the host closes whatever number you wrote.

**6.3 Clean up.** Remove dead code; don't comment it out.

## Phase 7: Pre-Commit Review

- [ ] All acceptance criteria addressed
- [ ] No hard-coded values that should be constants; no assumptions made without verification
- [ ] All edge cases handled; error handling complete; no injection/XSS
- [ ] **Every new/changed test asserts BEHAVIOR** — the state change, deliberately unequal fixtures, teeth verified by a one-line mutation that was edited back; a rewritten blocking test is NAMED in the PR
- [ ] **No absence rendered as a value** — every read that can come back missing/empty/failed REFUSES (null/inconclusive, throw, or a durable operator-visible artifact) instead of coercing to `0`/`false`/a default, and no consumer turns it back into one ([`reference/absence-is-not-a-value.md`](absence-is-not-a-value.md))
- [ ] **Mechanism removed, not guarded** — if this fixes something the system must NEVER do, could a new caller written next year still do it? Take the highest rung (inexpressible > one authoritative seam > database constraint > application check); if a guard is all there is, the PR SAYS so and names the follow-up ([`reference/remove-the-mechanism.md`](remove-the-mechanism.md))
- [ ] **Adjacency check run, and its block written** — outward (every fact this diff states, where else, do they agree) and inward (every guard relied on was opened and read — gate silence is not evidence); the `### Adjacency check` block goes in the PR body, transcribed verbatim from the worker in delegated mode ([`reference/adjacency-check.md`](adjacency-check.md))
- [ ] New/changed lines covered by tests in this PR — if the PR path has no coverage tooling, walk the diff yourself and add the test or document the gap
- [ ] Documentation updated; code follows existing patterns
- [ ] **PR title uses a conventional-commit prefix** (`feat:`/`fix:`/`chore:`/`docs:`/`refactor:`/`perf:`/`test:`/`style:`/`revert:`)
- [ ] **No AI-attribution trailer** on the commit or PR body — strip any `Co-Authored-By` / "Generated with…" line the harness adds; the project rule overrides the tool default

**Final adversarial questions:** What happens if this runs twice? If a read comes back empty, **what number does the user see** — and can they tell it from a measured one? Which test would go red if I broke this on purpose — did I check, or am I assuming? What did I just make true, and where else was that already stated? Would I be embarrassed if this broke in production?

**Checkpoint:** ready to commit. **Worker in delegated mode:** commit locally, return branch + SHA + the adjacency block. Do NOT push, do NOT open the PR.

## Phase 8.5: The Open-PR Cohort Moves in Unison

**Driving open PRs to merge-ready ranks AHEAD of new building.** A PR you pushed and walked away from is unfinished work.

**Wake on EVENTS, never on a clock.** A recurring tick was retired: every wake re-reads your whole resident context, so a tick fired past the cache TTL pays a full cache write, and a "cheap" replacement tick is not cheap. The events already exist — **every push, every subagent return, every user turn**, plus one positional trigger: **before answering any question about PR state**, because the highest-consequence change, the user MERGING, emits no signal. Arm a `ScheduleWakeup` only against ONE named pending external state nothing will notify you about (a CI run, a reviewer window). The resource tick is the one exemption.

**The idle test is the LEDGER, not the event queue.** You are idle only when the per-PR ledger (written by `pr-checkin` on every sweep) shows no open PR needing attention AND the cohort is empty. A stale or absent ledger is INCONCLUSIVE, never idle.

**Two agents, two costs.** `pr-checkin` is cheap (mechanical inputs, a cheaper model tier) and returns HOLD / ESCALATE / INCONCLUSIVE, writing the ledger either way; `pr-manager` runs only on an escalation and returns a compact verdict plus routed briefs. Never hand-roll either — the ledger is what tells a slow fix from a STUCK one. Never HOLD on a probe you could not read.

**FINDINGS BEFORE BUILDS — the order within every wake:** broken-main check → worktree sweep → sweep the lane → dispatch a fixer for every finding-bearing PR with no fixer in flight and not ruled STUCK → only then new work. Reviewers post 5–15 minutes AFTER a push, so opening a PR is the alarm clock for the OLDER cohort; "PR opened" is never the outcome to report — merge-ready is. All-merge-ready is a step, not an exit: merge them (list only the PRs that need a person), run the capacity gate, build ahead up to the per-author band. Idle is forbidden while independent work exists.

Method — the wake handler, the band, build-ahead, collision guard, compaction recovery, conflict hygiene: [`reference/parallel-pipeline.md`](parallel-pipeline.md).

## Agent-Ensemble Dispatch (gate-routed, mediated)

**The complexity gate fires FIRST.** Classify on structural signals — AC count, builder-distinct domain count, shared-state mutation, lifecycle transition — never keywords. **Band 1** → ONE general-purpose subagent; **Band 3** → the full ensemble; **Band 2** → judgment, default smaller. A seven-spawn ensemble on a one-line fix is malpractice. **Routing within a band is hybrid:** a cheap triage agent emits a **task manifest**; builders route DETERMINISTICALLY off its objective signals; the read-only lenses (persona lenses, `doc-librarian`, `qa-engineer`) SELF-SELECT from it. A change that touches documentation MUST engage `doc-librarian`. Gate and manifest: [`reference/complexity-gate.md`](complexity-gate.md).

**Every hand-off is orchestrator-mediated.** Agents run in isolated contexts and return ONE result; they never talk peer-to-peer. You read each output and bake the relevant slice into the next brief. **Root causes in briefs are HYPOTHESES**, pre-verified with the cheapest disconfirming check before dispatch.

```text
  [Gate] → Band 1: one subagent, STOP
       Band 3 ↓
  [Decompose + FILE phases]  (Phase 2.5 — one phase enters below)
       ↓
  [Phase 1] PARALLEL: persona lenses + doc-librarian  → hardened AC set + doc plan
       ↓
  [Phase 2] architect (read-only): design + RED spec + data contract
       ↓
  [Build]   backend-expert ∥ frontend-expert ∥ qa-engineer (coverage)  — off the contract
       ↓
  [Verify]  qa-engineer (verification) · lenses re-dispatched · doc-librarian
       ↓  gaps route BACK to the owning implementer; re-verify until clean
  [Phase 8] PR & review cycle, in the orchestrator
```

**The roster** ([`agents/` in the repo](https://github.com/vlad-ko/claude-wizard/tree/main/agents), installed to `.claude/agents/`): `architect`, `backend-expert`, `frontend-expert`, `qa-engineer`, `doc-librarian`, `issue-maintainer`, `backlog-manager`, `pr-checkin`, `pr-manager`, `resource-manager`, `accountability-lead`, `report-maker`. The persona-lens TEMPLATE is [`reference/domain-user-lens.template.md`](domain-user-lens.template.md) — instantiate it once per user persona into `.claude/agents/<persona>-lens.md` before lenses are used. Sequence and guardrails: [`reference/ensemble-dispatch.md`](ensemble-dispatch.md).

## Capacity: two independent limits

1. **The open-PR band** (8–10 per author) gates NEW candidate spawns only — never a fix on an already-open PR (gating fixes on the band deadlocks the pipeline exactly when it is most stuck).
2. **The test-running budget** gates EVERY suite-running dispatch, fix agents included: `max(1, min(floor(effective_cores / 2), 6))` where `effective_cores` is the smaller of host and container-VM cores; **if either cannot be read, fail closed to 1**. Count agents DISPATCHED, not processes alive; queue overflow; never kill a running builder. **`resource-manager`'s GO/HOLD is a precondition of any test-running dispatch.** Non-test agents (docs, triage, filing, dashboards) are nearly free and are NOT budgeted. Real precedent: a cohort sized by the PR band alone OOM-killed the shared database and manufactured failures shaped exactly like real defects.

Method, worktree gotchas, and the clean-slate rule (every task ends with the primary checkout on fresh main, clean, no merged worktrees): [`reference/capacity-and-worktrees.md`](capacity-and-worktrees.md).

## Codify the Lesson While It Is Hot

Improving this skill is part of the flow. **Triggers:** a rule existed but had no teeth and was violated anyway; two rules pulled against each other; a defect class recurred; a reviewer caught what the process should have; a subagent was corrected mid-flight. **Route** the lesson — always-on rule → `AGENTS.md` (summary + pointer); method → a `reference/` file; ordered step → this SKILL; briefing instruction → the builder-brief contract; lens question → the lens template. **No new rule without its incident, and codify in the SAME session** — deferred, a lesson loses the paths and the reason. **The bar:** it would have changed the outcome AND is likely to recur; below that it goes to memory, not the skill. Method: [`reference/codify-the-lesson.md`](codify-the-lesson.md).
