# Upstream

This skill is this repo's copy of [claude-wizard](https://github.com/vlad-ko/claude-wizard) `skill/`, based on `43756e1` (full `43756e1fe74672f35694ff2312847fc9aa037e04`).

This repo is the source of truth. Skills get in only by installing the workstation-core plugin (see `INSTALL.md`). No zip upload.

## Local changes

From pull request 57, plus the Agent Skills spec fixes of 2026-12-20 (D-2026-12-20-skills-spec) and the agent-merges change of 2026-12-21 (below). Every other file under this folder matches that upstream commit, except `reference/skill-detail.md` (local, below).

- **Shorter description.** Upstream's description is one long paragraph. This copy uses a short "Use when..." description.
- **"When to use" section.** Upstream goes straight from the title into the architect paragraph. This copy puts the same ideas in a short "When to use" section first.
- **AGENTS.md is the only agent instruction file.** Follow-lists and "put the always-on rule here" lines that named `CLAUDE.md` now name `AGENTS.md`. Measured token notes in `reference/context-economics.md` still say `CLAUDE.md` because they describe an upstream measurement.

- **`allowed-tools` is space-separated** (2026-12-20). Upstream separates the tools with commas; the Agent Skills spec (agentskills.io/specification) says space-separated. Claude Code reads both.
- **Body under the spec's size limit** (2026-12-20). Upstream's SKILL.md body is about 7,700 tokens; the spec asks for under 5,000. These sections are now short summaries that keep every must-follow rule and say when to read the full text: Threading Model, Phase 1.5, Phase 2.5, Phase 6, Phase 7, Phase 8.5, Agent-Ensemble Dispatch, Capacity, Codify the Lesson. Their upstream text, word for word (only the link paths changed, to point from `reference/`), is in the local file `reference/skill-detail.md`.

- **The agent merges, not the human** (2026-12-21). Upstream has the human do the final merge and bans auto-merge. This copy follows the owner's rule (D-2026-12-18-merge-after-all-checks, D-2026-12-18-merge-without-asking): once every check has finished and passed on the current base, the agent merges its own PR, following the branch mode; when repo settings require a person, it tells the owner the PR is ready, with the link. Changed lines: SKILL.md ("The human's job" Merge bullet, Phase 8 merge-ready bullet), `CHECKLISTS.md`, and in `reference/`: `pr-review-cycle.md`, `threading-model.md`, `parallel-pipeline.md`, `accountability-and-review-channels.md`, `skill-detail.md` (its two merge-list lines are no longer word for word upstream). Keep these on every upstream merge.

**Merging upstream** (`check-upstream.ps1`): when upstream changes one of the summarized sections, the three-way merge marks a conflict in SKILL.md. Put upstream's new text into `reference/skill-detail.md`, then update the summary in SKILL.md if a must-follow rule changed. Keep the space-separated `allowed-tools`. Run this repo's `scripts/check_skills.py wizard` before the PR.

The `metadata` block (`upstream`, `upstream-path`, `upstream-base`) is how this repo's `workstation/check-upstream.ps1` finds this skill. Upstream does not have that block.

## agents/ folder

Upstream has 12 agent files in `agents/`, next to `skill/`, not inside it:

- `accountability-lead.md`
- `architect.md`
- `backend-expert.md`
- `backlog-manager.md`
- `doc-librarian.md`
- `frontend-expert.md`
- `issue-maintainer.md`
- `pr-checkin.md`
- `pr-manager.md`
- `qa-engineer.md`
- `report-maker.md`
- `resource-manager.md`

The skill tells Claude to dispatch those names. Upstream's `install.sh` copies them into the project's `.claude/agents/`. They are not part of the skill folder. Installing the skill does not install `.claude/agents/`. This copy does not vendor them. The skill text already points at the upstream `agents/` tree.
