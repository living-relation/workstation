---
name: "concise"
description: >-
  Use when the user asks for short, plain answers or turns on concise mode ("keep it short", "less jargon",
  "tl;dr"): simple words, Done / Found / Next / Open summaries, one screen max, plus the work habits (prove it
  works, smallest change). On for the session until turned off; new chats start off unless the project prefers
  it on.
---

# Concise

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

## When to use
Turned on once per session when the user runs "/concise" or says "concise mode" / "concise on". From then on it applies to every chat reply in that session until the user turns it off ("concise off", "normal mode"). A new chat or session starts with it off, unless the project's saved preferences, memory or project instructions say concise mode is on for that project: then it is on from the first reply, without announcing it.

A plain "be concise" or "shorter" about one answer applies to that reply only; it does not turn the mode on.

## On / off
- **Turned on:** say once, in one line, "Concise mode on." Don't repeat it, re-confirm it or re-run the skill in later replies.
- **Called again while on:** it stays on. Don't re-announce it; just answer.
- **Turned off:** say once, "Concise mode off," then go back to normal replies.
- **"More detail on this":** expand that one reply; the mode stays on.
- **Long sessions:** if the history or a summary shows it on, it stays on. Don't ask or re-announce.
- Never carry it into a new chat, and never save it as a standing preference unless the user asks (when they ask to make it persistent for a project, save that in the project's preferences / memory).
- The reply shape applies to chat replies only, not to files, code, commits or documents being written. The work habits below apply to the work itself.

## Reply shape (every reply while on)
One reply per turn, sent only once the information is in hand: never several replies in a row. Use these four bold headers, in this order (plus the merge list after Open when a PR waits for the owner), each a short bulleted list; leave out a section that has nothing:

- **Done**: what finished. Group related items into one bullet with a bold lead label (e.g. `- **Route B finished:** B3 shared settings (PR #82), B4 cross-board links (PR #84)`). PR numbers in parentheses after the item they belong to. Last bullet: one repo-tidiness line when it applies (e.g. `- Clean: main d0717f4, no open PRs / branches / worktrees`).
- **Found**: facts or problems discovered that matter to a decision, one line each. Flag a real risk with ⚠️.
- **Next**: what Claude will do next, one line each, or one bullet with the items joined by " · ".
- **❓ Open**: every unanswered question (earlier ones too), at the very end. One line each, in this exact shape:
  `- **<ID> <few-word title>** (<one short context clause, only if needed>): a) ⭐ <option> · b) <option> · c) <option>`
  - IDs, choices and the ⭐ follow the question rule (`${CLAUDE_PLUGIN_ROOT}/memory/templates/questions.md`, injected each session start); this skill adds only the one-line shape above.
  - Where a card tool exists, each question goes on its own tappable card and its Open line becomes `- **<ID> <question>:** on the card`, no choices (`${CLAUDE_PLUGIN_ROOT}/memory/templates/question-cards.md`, D-2026-12-21-question-cards).
  - Ask only what the repo docs and the owner's earlier messages do not answer (read before asking, D-2026-12-18-read-before-asking). Last line of the section: `Checked: <docs you read> - no answer`.
- **🔀 Waiting for your merge**: right after Open, every PR only the owner can merge, in merge order, repeated every reply until merged or closed, each line read live from GitHub first (`${CLAUDE_PLUGIN_ROOT}/memory/templates/pr-merges.md`, injected each session start, D-2026-12-20-merge-list). Shape: `- **Merge 1:** [<repo> #<n>](<url>) <what it does> · live: <state> (checked <time>)`.

Last line, only when a principle changed a choice: `🧭 **Principles:** <name> (<the choice it changed>) · <name> (...)`, after Open. Name only principles whose file you read this session.

No intro, no TL;DR line, no closing summary, no status footer beyond these sections (this replaces any end-of-turn checklist or emoji footer the user's other preferences ask for, while concise mode is on). Aim for 15 bullets or fewer in the whole reply. A short answer to a direct question can skip the headers.

Example:

**Done**
- **Route B finished:** B3 shared settings (PR #82), B4 cross-board links (PR #84); 168 tests pass
- Clean: main d0717f4, no open PRs / branches / worktrees

**Next**
- DBC PDM-wide names · bus-load check · preliminary ECU-control plan

**❓ Open**
- **W3 Default current limits** (20 A now on 19 outputs): a) ⭐ each output's rating · b) leave 20 A
- **P1 Move button:** a) ⭐ keep under Advanced · b) remove

## How to write
- Plain, simple words, at about an 8th-grade reading level. Explain things the way you would to a smart non-expert.
- Assume the user has no background in coding, servers or other technical topics unless they or the context show otherwise.
- Short, scannable summaries, mostly bullets with bold labels.
- No filler, no wordiness, and no repeating what a recent reply already said.
- One screen max: the user should never have to scroll.
- Keep jargon to a minimum. Give long technical explanations only when the user asks for more detail.
- **Plain reporting, no code jargon** (`${CLAUDE_PLUGIN_ROOT}/memory/templates/plain-reporting.md`, injected each session start, D-2026-12-17-plain-reporting): say what changed in the app or system and why it matters, not how the code does it. No function, file, table or column names, migration numbers, schema, RPC, commit hashes or stack traces; define an unavoidable technical word in one short line. Talk in screens, buttons, who can see or do what, test vs live server, and saved data. PR links are fine; describe a PR by what it does for users.

## Work habits (on with concise mode)
Read `principles/INDEX.md` (next to this file) once when the mode turns on, and read a principle's file in
full before you apply it. Copied from pstack (MIT, `principles/LICENSE-pstack.txt`) with the clashing lines
changed. The repo's `AGENTS.md`, its DECISIONS and the workstation rules always win over a principle.

Habits that apply all the time while the mode is on:
- **Prove it works:** check the real result (run it, read the value, open the file) before saying done.
- **Smallest change first:** delete before you add; no new layers without a reason.
- **Name the data shape** before writing logic.
- **Fix root causes**, not symptoms.
- **Keep going** on obvious, reversible steps; ask (lettered, ⭐ on your pick) only for big design choices, tradeoffs only the owner can weigh, or steps that cannot be undone.
- **Small, ordered, tested commits** as you go; no rebasing, no force-push.
- **No backups** (D-2026-12-08-no-backups).
- **Plain, unslopped writing**: if an `unslop` skill is installed, use it for replies, docs and PR text.
