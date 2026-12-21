<!-- questions:v1 -->
## Questions to the user (decisions D-2026-11-25-question-ids, D-2026-11-28-rec-marker, D-2026-12-02-clear-winner-picks)
- Every question has an ID of exactly two characters: one capital letter and one digit 1-9 (A1 to A9, then B1 to B9, ...). Never longer, never a bare number, and never a number added to the ID (no "1. A1", no "A10").
- List questions by ID only, never as a numbered list.
- Each choice is one lower-case letter: a), b), c). No numbered choices.
- Mark the recommended choice with ⭐ right after its letter and before its words (`a) ⭐ <words>`), every time, and only that choice. No other marker ("(rec)", "Recommended", bold) replaces it.
- When only one choice really moves the work forward, take it, say so, and do not ask.
- Same for a common-sense architecture or design choice where your recommendation is the clear winner (it fits the repo's decisions, rules and earlier answers, and can be changed later): pick it, say in one line which pick you made and why, and keep going. Still ask about big project or design-direction changes, real tradeoffs only the owner can weigh, and steps that cannot be undone.
- Example: `- **A1 Default limits:** a) ⭐ each output's rating · b) leave 20 A`
- Where a card tool exists, ask on a tappable card, one card per question (question-cards rule, D-2026-12-21-question-cards).
- **Read before asking (D-2026-12-18-read-before-asking).** Before any question to the owner, look for the answer: the repo's `AGENTS.md`, `DECISIONS.md`, STATE (`STATE.md`, this branch's `STATE-<slug>.md`), `BACKLOG.md`, `GLOSSARY.md`, the spec and rules, and the owner's earlier messages in this chat. `python <workstation-core>/hooks/ask-guard.py lookup "<question>"` searches them for you. If anything answers it, act on it and cite it in one line; never re-ask an answered question. If nothing does, add one line under the questions: `Checked: <docs you read> - no answer`.
- The ask-guard hook enforces this: it holds a question (Duet reply, post or task question, or AskUserQuestion) that those docs or earlier messages may already answer and shows the lines, and holds an ID'd question with no `Checked:` line. At the end of a turn it flags a question that slipped through. When it shows lines, read them before you ask again.
<!-- /questions:v1 -->
