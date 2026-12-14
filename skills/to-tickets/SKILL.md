---
name: to-tickets
description: >-
  Use when a spec or plan is too big for one pass: split it into thin end-to-end tickets that say what blocks them, and post them as GitHub issues linked to the spec.
---
# To tickets

**In one line:** cut a big spec into slices that each work on their own, in an order agents can run in parallel. Adapted from Matt Pocock's `to-tickets` skill (MIT, THIRD-PARTY.md).

## Steps
1. **Read.** The spec issue and its comments, `GLOSSARY.md`, DECISIONS for the area.
2. **Prefactor first.** If a small cleanup makes the rest easy, that is ticket 1.
3. **Cut vertical slices.** Each ticket is a narrow but complete path through every layer it touches (data, logic, screen or drawing output, tests), can be checked on its own, and fits one fresh agent context.
4. **Wide refactors are the exception.** A mechanical change that breaks many callers goes expand, migrate in batches, contract: three kinds of ticket, each blocked by the one before.
5. **Say what blocks what.** Each ticket lists `Blocked by #N`. A ticket with no blockers can start now.
6. **Check size.** More than about 8 tickets, or one ticket with many files that overlap another's: merge or re-cut. Tickets that touch the same files run in order, never in parallel.
7. **Publish.** One GitHub issue per ticket, body: what it delivers, how to check it (the profile's commands), `Blocked by`, link to the spec. Label `ready-for-agent`. Add the list to the spec issue.
8. **Owner check only for big specs.** For more than about 8 tickets, or any ticket that touches a decision gate, show the breakdown as ID'd lettered choices with ⭐ (granularity, blockers). Otherwise publish and say what you did.

## Hard rules
- Tickets use glossary words and respect DECISIONS entries.
- No file paths or code in ticket bodies unless a prototype produced a decision that needs it.
- Do not implement here; `issue-run` does.
