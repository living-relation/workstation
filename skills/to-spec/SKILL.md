---
name: to-spec
description: >-
  Use when a request, plan or conversation is settled enough to hand to agents ("write it up as a spec", "spec
  this out and file it", "make it ready-for-agent"): turn it into one spec and post it as a GitHub issue
  labelled ready-for-agent, with an Assumptions list. Synthesizes; does not interview (an unclear request goes
  to grill first).
---
# To spec

**In one line:** write what was decided as one spec issue, so any agent can build it later without asking. Adapted from Matt Pocock's `to-spec` skill (MIT, THIRD-PARTY.md).

## Steps
1. **Read first.** `AGENTS.md`, `DECISIONS.md`, `GLOSSARY.md`, STATE, and `repo-profile.json` (the `autopilot` block names the tracker and labels). Use glossary words throughout. Respect decisions in the area.
2. **Open forks?** If a real fork remains, run `grill` once, before writing. Never interview here.
3. **Pick the test seams.** Where will the work be tested from? Prefer an existing seam, the highest one that works, ideally one. Name the commands from the profile (`test`, `typecheck`, `ui`). If the repo has no automated check for this kind of change, say so in the spec; it stays at trust rung 0 or 1.
4. **Write the spec** with these headings:
   - Problem statement (the user's view)
   - Solution (the user's view)
   - User stories (numbered: As a <who>, I want <what>, so that <why>; cover all of it)
   - Implementation decisions (modules, interfaces, rules; no file paths or code, they go stale)
   - Testing decisions (what a good test checks, which seams, prior art)
   - Out of scope
   - Assumptions (every clear-winner pick, one line each, with why)
   - Needs the owner (items that hit a decision gate; empty if none)
5. **Publish.** Create the GitHub issue (REST `gh api repos/<owner>/<repo>/issues`), title in plain words, label `ready-for-agent` unless "Needs the owner" is not empty (then `needs-human`). Report the issue number.

## Hard rules
- The spec lives in the issue, not in a repo file. SPEC.md (done criteria) changes only after the owner's yes.
- Outward-facing posting follows the repo's rules; the issue text carries no secrets or personal data.
- Do not start building from this skill. `issue-run` does that.
