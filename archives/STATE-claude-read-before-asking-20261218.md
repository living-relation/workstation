# STATE (max 30 lines, overwrite only)
Repo: workstation
Branch: claude/read-before-asking
Last_Verified_SHA: none
Updated: 2026-12-18 -- Claude (read before asking)

## Current Goal
- Objective: Agents look up every question in the repo docs and the owner's earlier messages before asking. The question rule says so; hooks/ask-guard.py enforces it (PreToolUse on AskUserQuestion and the Duet reply, post and task-question tools; Stop in Claude Code and Cursor) and does the search itself; ask-guard.py lookup lets an agent search first.
- Spec_Ref: DECISIONS.md D-2026-12-18-read-before-asking

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge when every check passes on current main; installed copies update by themselves (claude.ai sync, Cursor copy refresh).

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: D-2026-12-18-read-before-asking
