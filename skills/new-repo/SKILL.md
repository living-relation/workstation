---
name: new-repo
description: >-
  Use when the owner asks to create, start or make a new repo: creates the GitHub repo (private), seeds main with the full workstation-core template and a front-page README in one starter commit, then leaves agents on a feature branch.
---
# New repo

**In one line:** every new repo is born complete: the full state-init layout plus a front page for people, in one starter commit on `main`. Never hand-make `main` (D-2026-12-19-new-repo-path).

For a repo that already has commits, use **state-init** instead.

## What the starter commit holds
The Full state-init profile, ready so that state-init run afterwards reports every role `exists`:
- `AGENTS.md` router with the role table and the store pointer line, `SPEC.md`, `DECISIONS.md` (first entry: start from the template), `GLOSSARY.md`.
- `.claude/rules/00-state-protocol.md` and its generated Cursor copy in `.cursor/rules/`.
- `STATE.md`, `BACKLOG.md`, `archives/` (Objective = the one-line description).
- `repo-profile.json`: stores, branch mode with the clean-up options, the default `autopilot` block, and the `template_id` stamp.
- `.gitignore` with `TASK.md` and `.tools/`; the `state-files-gate`, `state-fresh`, `secret-scan` (pinned gitleaks) and `no-claude-md` CI checks in `.github/` with their scripts.
- `README.md` front page for users (templates/new-repo/README.md): banner picture (`docs/images/hero.svg`, swap for a screenshot later), CI badges, quick start, features table, how to use it, file layout table, tests, links to SPEC, DECISIONS and GLOSSARY; `docs/` for longer guides.
- The clone's git points at the hook pack (`core.hooksPath` = `<workstation>/hooks/git`), so the starter commit already runs the state lint and secret scan.

## Steps
1. **Read before asking.** Take the name and one-line description from the owner's message. Ask only for what is missing, in one round. Visibility is private: never make a repo public unless the owner said so for this repo.
2. **Picks you make without asking (say them in one line):** branch mode `short-lived` (pass `--mode integration --integration-branch <name>` when several agents will work it at once); stores from what the repo is for (`code`, `cad`, `docs`, `harness`; default `code`); owner = the signed-in GitHub account unless the owner named an organization.
3. **Create it.** On a PC:
   `python <workstation>/scripts/new_repo.py create --owner <owner> --name <name> --description "<one line>"`
   In a cloud session git reaches only attached repos, so split it: run it with `--github-only`, attach the new repo to the session (`add_repo`), then run it again with `--no-github`. Add `--public` only after the owner's yes.
4. **What happens:** it checks the remote is empty (else it stops and points at state-init), builds the starter set in `./<name>`, makes the one starter commit on `main`, pushes `main` once, and switches to the feature branch (`--branch`, default `start/first-work`). git-safety-guard allows only that commit and that push, because the repo has no commit yet and the remote has no branches; force pushes and hook skips stay blocked.
5. **Check it.** The script prints each role as `exists`; `python <workstation>/scripts/new_repo.py check --repo <dir>` repeats it (exit 1 if any role is missing). Fix a missing role before any other work.
6. **Report** in plain words: the repo link, private or public, the branch the work continues on, and the next step (fill in SPEC.md and the README feature table). All later work goes branch, pull request, merge.

## Never
- Never `git init` and commit `main` by hand, and never push a seeded `main` into a remote that already has branches.
- Never `--no-verify`, never force-push, never make the repo public without the owner's yes.
