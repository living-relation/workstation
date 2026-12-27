---
name: doctor
description: >-
  Use when the user asks whether this plugin, a repo's template files (state files, autopilot block) or this
  PC's setup is up to date or missing something ("am I current?", "is anything behind?", "are my pasted
  settings texts the latest?"), or after a "behind" notice. Covers this plugin's rules, hooks and repo files,
  not app or CAD setup. One read-only table, then offers the fix.
---
# Doctor

**In one line:** answer "is everything current?" with one table, then fix what is behind: repo files without asking, the rest on a yes.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

The layers (D-2026-12-14-two-markers):
- **Plugin**: the workstation-core copy from claude.ai. It updates itself.
- **Repo files**: what state-init copied into this repo (CI scripts, rules, AGENTS block). Compared by `TEMPLATE-ID`. A repo can keep none on purpose (`repo_profile.py shared-files --off`; D-2026-12-24-repo-keeps-no-shared-files): then the row is OK and nothing is offered.
- **Autopilot** (part of the repo files): the `autopilot` block in `repo-profile.json` that the plugin ships (rung 3; D-2026-12-18-merge-without-asking). MISSING when the repo has none.
- **PC setup**: what the workstation-core:pc-setup skill (or the Workstation setup shortcut) set up on this computer (once per PC, not per repo). Compared by `SETUP-ID`. No clone needed.
- **Paste texts**: the instruction texts the owner pastes by hand (account Instructions, Project instructions, Code personal instructions, cloud Setup script, Cursor User Rules). Compared by `PASTE-ID.json` against what the owner confirmed pasting on this PC (D-2026-12-17-paste-prompt). OK or BEHIND, with the file list.

A broken plugin piece found while using it elsewhere is reported, not fixed: the block format and rules are in [references/plugin-problems.md](references/plugin-problems.md) (short form in the one-page rules printed each session start).

## Steps
1. Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py --repo .`. Show the table as it is.
2. If it says "Up to date", stop.
3. If not, do the repo files without asking (D-2026-12-27-repo-files-update-themselves) and offer each other fix in plain words, asked once and applied only on the user's yes (D-2026-12-24-one-update-question):
   - **Repo files behind:** do it now, no question, unless an open PR already does: branch, run the state-init refresh (its plan goes in the PR, then `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py . --apply` copies only the BEHIND files and keeps EDITED ones, which were changed in the repo; D-2026-12-22-refresh-keeps-hand-edits), `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo .`, open a PR (safe-repo-preflight).
   - **Autopilot missing:** on a branch, `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo . --default`, check the commands it found, open a PR. Can ride in the same PR as a repo-files refresh.
   - **PC setup behind:** ask, then on a yes step 0 of the workstation-core:pc-setup skill (the same parts as last time, no dry run). Windows PC only; in a cloud session say "run this on your PC".
   - **Paste texts behind:** offer a) ⭐ open them now (`${CLAUDE_PLUGIN_ROOT}/scripts/paste-instructions.ps1 -Only <names>` in a window the user answers; only their Enter records a paste), b) already pasted on another PC or account (`-Ack <names>`), c) later (`-Snooze`, 24 hours). Every Claude Code project and every cloud environment needs the same text.
   - **Plugin behind:** it updates by itself (claude.ai sync at the next session start; the Cursor copy refreshes itself through its own Cursor hook, D-2026-12-18-cursor-copy-refresh); `/reload-plugins` loads it now.
4. Re-run the doctor after a fix and show the new table.

## No switch: repo files by themselves, the PC on a yes
There is no automatic update switch (D-2026-12-24-one-update-question). If the user asks for one, say so: a repo's files update without a question, and for this PC Claude asks once.

**This PC:** "The Workstation setup on this PC is out of date. Update it now?" a) ⭐ Yes: I update it for you, with the same parts as last time. b) No: I ask again only when the next version is out.
- One session per PC asks, once: the one the behind notice speaks to. If this chat or the project already asked it, don't ask again.
- **Yes:** do it yourself, with nothing for the user to paste.
- **No:** `python "${CLAUDE_PLUGIN_ROOT}/scripts/update_ask.py" not-now` on that PC; every session there stays quiet until the next version.
- **10 minutes, this question only.** Only where the card does not hold up your turn and you can wake yourself up (a claude.ai project thread: `request_decision` with `send_later`): add "No answer in 10 minutes = Yes, it installs." to the question, set the wake-up for 10 minutes and end the turn. When it fires and nobody answered, close the card and do the update as on a yes. An answer that came in first wins. Without that sentence on the card, no answer is never a yes.
- Everywhere else (AskUserQuestion, Cursor, plain text) the question waits. Never change Claude Code's `askUserQuestionTimeout`; it covers every question.
- **Refused** (auto mode, a permission check, or your own judgment): that is the answer. No second try and no other way; say so plainly.

**A repo's files:** no question (D-2026-12-27-repo-files-update-themselves). One session updates them through a pull request and that repo's own checks. A file that was changed in the repo is never overwritten: it stays, and the PR and the report name it. Only when the user says by themselves not to update: the same command with `--repo .`, then commit `repo-profile.json` with the repo's next pull request; it holds until the next version.

## Gotchas
- Updating a command-line plugin copy by hand: `claude plugin update` trusts the local catalog copy and can say "already at the latest version" when it is not. Run `claude plugin marketplace update <catalog>` first, then the update (this plugin's plugin-autoupdate hook does the same).

## Hard rules
- Apart from the repo files: read-only until the user says yes, or the 10-minute rule above counts as one. No backups, no force-push, no `--no-verify`.
- Do not mention any other plugin. This table covers workstation-core only.
