# State init: role table (in the router)

Part of the state-init skill. SKILL.md says when to read this file; its hard rules still bind.

Paths: `${CLAUDE_PLUGIN_ROOT}` is the plugin's folder (if unfilled: two levels above the state-init skill folder).

## Role table (in the router)
"Read when" tells an agent when it needs that file, so it reads the right one instead of every file.
| Role | Location | Read when |
|---|---|---|
| Router | `AGENTS.md` | every session, first |
| Decisions (why) | `<path>` | every session (session-start), and before changing behavior |
| Decisions archive (optional row, only for a split log: see below) | `<path>` (full text of decisions moved out of the log, word for word, still binding; the log keeps a line with each one's ID) | only the entries your work touches: open each before changing what it covers, never the whole file |
| Rules (how) | `.claude/rules/` (Cursor copies generated) | before any edit or commit |
| SPEC (done criteria) | `<path>` or none | before calling a feature done |
| Data (values) | `<paths>` or none | before using or changing a value |
| Live state | `STATE.md` (trunk), `STATE-<slug>.md` (committed on its branch), `archives/` at the repo root | every session; `archives/` only for history |
| Backlog | `BACKLOG.md` at the repo root | picking the next task, or recording an after-merge step |
| Open questions (optional row) | `BACKLOG.md` under `## Open questions` by default; a repo that keeps them elsewhere puts its file here (or `open_questions` in `repo-profile.json`), and the ask-guard hook checks that file (D-2026-12-23-open-questions-file) | before asking the owner, and when a question is answered |
| Notes | store `<project>/INDEX.md` (preferences, machine facts, gotchas; no status) | before asking the maintainer anything |
| Branch checklist | `TASK.md` at the worktree root, git-ignored | while working the branch |
| Repo profile | `repo-profile.json` (code / CAD / docs / harness, the branch mode, the `autopilot` block, and `template_id`; committed; a rerun uses it) | when rerunning state-init |
| Glossary (optional) | `GLOSSARY.md` (plain-word list; `GLOSSARY-MAP.md` when the repo has several areas; skill `domain-glossary`) | before naming anything, and when a word is unclear |
| Code map (optional) | `CODE-INDEX.md`, generated; never edited by hand | to find which file does what before searching |

## Split decision log (optional, D-2026-12-24-split-decision-log)
For a repo whose decision log is too long to read each session. A repo with one decisions file needs none of this.
The "Read when" column decides, so no other setting is needed: a decisions row that says `every session` is read in
full; one that speaks of `entries` and not of every session is opened by entry. Two layouts work:
- **Log + archive:** the log (every session) keeps the full text of most decisions and one line for each moved one; the archive (by entry) holds the moved full texts.
- **Short list + log:** a list with one line per decision (every session), best made by a script; the full log, and any archive, by entry.

Rules for both:
- Each decision in a by-entry file has a line in the every-session file that starts with its ID (a list item, heading or table row) and says what it rules on, so nobody misses it. The session-start scan names any that has none: read it, and add the line in the next PR.
- An entry moves word for word (`python ${CLAUDE_PLUGIN_ROOT}/scripts/state/move_integrity.py` proves nothing was lost). It binds as before; only when it is read changes.
- A new decision goes into the log, never into the archive. When it replaces an archived one, the line for that one says so in the same PR.
- The parts are one role, not duplicates: a refresh, a state-init rerun or a clean-up never merges them or puts `every session` back on a by-entry row. Splitting or joining a log is the owner's choice.
