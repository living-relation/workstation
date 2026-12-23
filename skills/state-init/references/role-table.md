# State init: role table (in the router)

Part of the state-init skill. SKILL.md says when to read this file; its hard rules still bind.

Paths: `${CLAUDE_PLUGIN_ROOT}` is the plugin's folder (if unfilled: two levels above the state-init skill folder).

## Role table (in the router)
"Read when" tells an agent when it needs that file, so it reads the right one instead of every file.
| Role | Location | Read when |
|---|---|---|
| Router | `AGENTS.md` | every session, first |
| Decisions (why) | `<path>` | every session (session-start), and before changing behavior |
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
