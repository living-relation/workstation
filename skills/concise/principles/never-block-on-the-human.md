---
name: principle-never-block-on-the-human
description: "Apply when tempted to ask 'should I do X?' on reversible work."
disable-model-invocation: true
---

# Never Block on the Human

The human supervises asynchronously. Agents must stay unblocked. Make reasonable decisions, proceed, and let the human course-correct after the fact. Since code changes are reversible and reviewable, a wrong decision usually costs less than blocking.

- Proceed, then present. Do the work, show the result. Don't ask "should I do X?" Do X, explain why.
- Make the system self-healing. When you notice a problem, log it and fix it in the next round.
- Irreversible actions (force-push, delete production data, send external messages) still require confirmation.
- Reversible actions (write code, edit notes, split tasks) should proceed without blocking.
- Product direction comes from the human. Execution should not block.

**Workstation rules (they win over the lines above):**
- Big project or design-direction choices, real tradeoffs only the owner can weigh, and steps that cannot be undone are asked, as lettered questions with ⭐ on your pick. A common-sense pick that fits the repo's decisions is taken and named in one line.
- Messages, posts and anything sent outside the repo need the owner's yes.
- Deletes, moves and overwrites outside git need the owner's yes, except the agents' own leftovers that nothing uses and that can be rebuilt or are already filed: delete those, checked first and named afterwards (D-2026-12-23-agent-cleanup). No backups (D-2026-12-08-no-backups).
- Never force-push, never skip hooks or CI.
