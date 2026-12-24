---
name: grill
description: >-
  Use when the user wants to be asked before you build ("ask me what you need", "check with me", "help me
  decide"), or an issue, request or plan is vague or can be read two ways, so building it would mean guessing:
  ask one round of ID'd choices with a ⭐ pick, then stop asking. Not for facts you can look up, forks with a
  clear winner, or writing up a settled request (to-spec).
---
# Grill (one round)

**In one line:** ask the few questions only the owner can answer, once, then build. Adapted from Matt Pocock's `grilling` skill (MIT, THIRD-PARTY.md), with his many rounds cut to one so the owner is prompted less.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

## When to use
- An issue or chat request has a real fork: two or more readings that lead to different work.
- A spec is about to be written (`to-spec`) and a decision gate below is open.

## When not to use
- A fact you can look up (file, tool, setting, docs, history). Look it up. Never ask the owner for it.
- A choice the repo's rules or decisions answer, or a common-sense winner that can be changed later. Take it.

## Steps
1. **Read first.** `AGENTS.md`, `DECISIONS.md`, `GLOSSARY.md` (if any), STATE, `BACKLOG.md`, the issue and its comments, and the owner's earlier messages in this chat. Look up every fact you can. For each draft question, run `python ${CLAUDE_PLUGIN_ROOT}/hooks/ask-guard.py lookup "<question>"` and read every hit (D-2026-12-18-read-before-asking).
2. **Draw the design tree.** List the decisions. Mark each one: answered by a rule (cite it), clear winner (take it), or real fork.
3. **Take the clear winners.** Write each as one line under `## Assumptions` on the issue (or in the reply): what you picked and why. The owner can veto later.
4. **Ask the real forks, once.** Put one line under text questions: `Checked: <docs you read> - no answer` (the ask-guard hook holds an ID'd text question without it). Questions follow the owner's format: each has an ID of one capital letter and one digit (A1, B2), lettered choices a) b) c), and ⭐ on your pick right after the letter. Word each so "yes" accepts your pick. Put each on its own tappable card where a card tool exists (question-cards rule, D-2026-12-21-question-cards: one card per question, ⭐ pick recommended, a typing option on every card); text only where none exists. A question on a card needs no `Checked:` line.
5. **Stop.** Do not run a second round. Answers that open a new fork become an assumption unless they hit a decision gate (below).
6. **Record.** New words go to `GLOSSARY.md` (`domain-glossary`). A hard-to-reverse, surprising, real-trade-off decision goes to DECISIONS.md through `state-closeout`.

## Hard rules
- Questions to the owner only as ID'd lettered choices with ⭐. No numbered choices, no essay questions.
- Never ask what the rules, decisions, STATE or the owner's earlier messages already answer. When the ask-guard hook holds a question and shows lines, read them; act on the answer if they give one.
- One round. If you are unsure after it, pick, log it, and keep going.
- No edits to the repo from this skill except the issue text and GLOSSARY.md.

## Decision gates (the only reasons to ask the owner)
- G1 Direction change: new feature scope, a different architecture, a new dependency.
- G2 SPEC or data values (tolerances, IDs, sizes) change. The owner's yes is required by existing rule.
- G3 Irreversible: production change, bulk delete, publishing outside the repo.
- G4 Security, secrets, auth or payments.
- G5 A real trade-off with no clear winner in the repo's rules.
- G6 Stuck: the same failure after 3 tries. Stop and report; no loops.
- G7 Anything the repo's rules say needs the owner.
Everything else: pick, log it under Assumptions, move on.
