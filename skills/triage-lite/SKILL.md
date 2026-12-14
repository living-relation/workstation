---
name: triage-lite
description: >-
  Use when issues pile up or a new issue arrives and its state is unclear: label each as needs-info, ready-for-agent, in-progress, needs-human or wontfix, so agents pick up only work that is ready.
---
# Triage (lite)

**In one line:** five labels so an agent can tell which issues it may take. Adapted from Matt Pocock's `triage` skill (MIT, THIRD-PARTY.md), cut down.

## Labels (names live in `repo-profile.json`, `autopilot.labels`)
| Label | Means | Who moves it on |
|---|---|---|
| `needs-info` | Cannot be built yet: a fact or a real fork is missing | the agent asks once (`grill`), then relabels |
| `ready-for-agent` | Spec is clear, has test seams and commands | `issue-run` takes it |
| `in-progress` | An agent has it on a branch | `issue-run` sets it, PR closes it |
| `needs-human` | Hits a decision gate or fails after 3 tries | the owner |
| `wontfix` | Out of scope or rejected | the owner |

## Steps
1. List open issues without a state label (REST `gh api`).
2. For each: read it, check it against DECISIONS and the glossary, decide the label. A clear issue with checkable seams is `ready-for-agent`; an issue that touches a gate is `needs-human`; anything missing a fact is `needs-info` with one comment saying what is missing.
3. Apply labels and report one line per issue. Never close an issue as `wontfix` without the owner's yes.

## Hard rules
- Triage never edits code and never comments more than once per issue per pass.
- An issue with no automated way to check it stays `needs-info` or `needs-human`, not `ready-for-agent`.
