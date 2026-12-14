---
name: domain-glossary
description: >-
  Use when work introduces, renames or argues over a domain word (an entity, a status, a part, a drawing term), or when writing or editing GLOSSARY.md: keep one plain-language word list and send real decisions to DECISIONS.md.
---
# Domain glossary

**In one line:** one canonical word for each idea, written down the moment it is settled, so agents, issues, tests and code use the same language. Adapted from Matt Pocock's `domain-modeling` skill (MIT, THIRD-PARTY.md).

## Files
- `GLOSSARY.md` at the repo root: the word list. Created the first time a term is settled, never empty.
- `GLOSSARY-MAP.md` at the root only when the repo has several separate areas (bounded contexts). It points to one `GLOSSARY.md` per area.
- Decisions are **not** a second folder: an ADR is an entry in `DECISIONS.md` (D-2026-12-14-autopilot-skills), written through `state-closeout`. Do not create `docs/adr/`.
- Add one row to the repo's router role table: `Glossary (words) | GLOSSARY.md | before naming anything`.

## Entry format
```
## <Term>
<One or two plain sentences: what it means in this project.>
_Not:_ <near-miss words people use for it, if any>
_Related:_ <other terms>
```
No implementation detail, file paths or code. A glossary is not a spec or scratch pad.

## While you work
1. **Challenge a clash.** If a word conflicts with the glossary, say so in one line and use the glossary word.
2. **Sharpen a fuzzy word.** Propose one precise term when "account", "part" or "drawing" could mean two things.
3. **Check the code.** If the code and the stated meaning disagree, surface it. That is a finding, not a silent fix.
4. **Write it down now.** Update `GLOSSARY.md` when a term settles, not at the end.
5. **ADR test.** Make a DECISIONS entry only when all three hold: hard to reverse, surprising without context, and a real trade-off. Otherwise skip it.

## Hard rules
- Ask the owner only if the meaning is a real fork (use `grill`). Otherwise pick the plain word and log it.
- Read the repo's own rules first; they win.
- Public repos stay generic: no secrets, no personal data.
