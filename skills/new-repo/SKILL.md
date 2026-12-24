---
name: new-repo
description: >-
  Use when the owner asks to create, start or make a new repo: asks the owner private or public, creates the GitHub repo, seeds main with the full workstation-core template and a front-page README in one starter commit, then leaves agents on a feature branch.
---
# New repo

**In one line:** every new repo is born complete: the full state-init layout plus a front page for people, in one starter commit on `main`. Never hand-make `main` (D-2026-12-19-new-repo-path).

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

For a repo that already has commits, use **state-init** instead.

## What the starter commit holds
The Full state-init profile, ready so that state-init run afterwards reports every role `exists`:
- `AGENTS.md` router with the role table and the store pointer line, `SPEC.md`, `DECISIONS.md` (first entry: start from the template), `GLOSSARY.md`.
- `.claude/rules/00-state-protocol.md` and its generated Cursor copy in `.cursor/rules/`.
- `STATE.md`, `BACKLOG.md`, `archives/` (Objective = the one-line description).
- `repo-profile.json`: stores, branch mode with the clean-up options, the default `autopilot` block, and the `template_id` stamp.
- `.gitignore` with `TASK.md` and `.tools/`; the `state-files-gate`, `state-fresh`, `secret-scan` (pinned gitleaks) and `no-claude-md` CI checks in `.github/` with their scripts.
- `README.md` front page for users (from `${CLAUDE_PLUGIN_ROOT}/templates/new-repo/README.md`): banner picture (`docs/images/hero.svg`, swap for a screenshot later), CI badges, quick start, features table, how to use it, file layout table, tests, links to SPEC, DECISIONS and GLOSSARY; `docs/` for longer guides.
- The clone's git points at the hook pack (`core.hooksPath` = `${CLAUDE_PLUGIN_ROOT}/hooks/git`), so the starter commit already runs the state lint and secret scan.

## Steps
1. **Read before asking.** Take the name and one-line description from the owner's message. Ask only for what is missing, in one round.
   **Visibility: always ask, every new repo (D-2026-12-20-ask-visibility).** In that same round ask `- **A1 Visibility:** a) ⭐ private (only you and people you add) · b) public (anyone can see it)`, unless the owner already said private or public for this repo in this request. Never pick it yourself and never carry it over from another repo; the script refuses to run without `--visibility`.
   **Automatic updates: always ask too (D-2026-12-24-pc-update-switch).** The next question: "Should the workstation-core files in this repo update themselves? They are the shared rules, checks and templates it put here. a) ⭐ Off (the default): I tell you in one line when they are out of date. b) On: I bring them up to date without asking, through a pull request and this repo's own checks. You can switch it any time: just say 'turn automatic workstation updates on for this repo' or 'off'." Never pick it yourself.
2. **Picks you make without asking (say them in one line):** branch mode ⭐ integration, the default (`--integration-branch` defaults to `feat/<name>`; D-2026-12-19-default-integration); pass `--mode short-lived` only when the owner says one agent works the repo; stores from what the repo is for (`code`, `cad`, `docs`, `harness`; default `code`); owner = the signed-in GitHub account unless the owner named an organization.
3. **Create it.** On a PC:
   `python ${CLAUDE_PLUGIN_ROOT}/scripts/new_repo.py create --owner <owner> --name <name> --description "<one line>" --visibility <private|public>`
   In a cloud session git reaches only attached repos, so split it: run it with `--github-only`, attach the new repo to the session (`add_repo`), then run it again with `--no-github`. Pass the owner's answer as `--visibility` on both runs.
4. **What happens:** it checks the remote is empty (else it stops and points at state-init), builds the starter set in `./<name>`, makes the one starter commit on `main`, pushes `main` once, and switches to the integration branch (`feat/<name>`), or in short-lived mode to the feature branch (`--branch`, default `start/first-work`). git-safety-guard allows only that commit and that push, because the repo has no commit yet and the remote has no branches; force pushes and hook skips stay blocked.
5. **Check it.** The script prints each role as `exists`; `python ${CLAUDE_PLUGIN_ROOT}/scripts/new_repo.py check --repo <dir>` repeats it (exit 1 if any role is missing). Fix a missing role before any other work.
5b. **Save the automatic updates answer** on the work branch: `python ${CLAUDE_PLUGIN_ROOT}/scripts/auto_update.py on --repo <dir>` (or `off`), and commit `repo-profile.json` there. No answer yet: leave it unset (off, and the next session asks).
6. **Report** in plain words: the repo link, private or public, this repo's automatic updates on or off and that it can be switched, the branch the work continues on, and the next step: you fill SPEC.md and the README feature table from the owner's requests, citing where each came from, and keep them current (D-2026-12-19-agents-own-repo-files; never ask the owner to edit a repo file). All later work goes branch, pull request, merge.

## Never
- Never `git init` and commit `main` by hand, and never push a seeded `main` into a remote that already has branches.
- Never `--no-verify`, never force-push, never create a repo before the owner chose private or public.
