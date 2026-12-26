---
name: state-init
description: >-
  Use when a repo has no state setup yet, work starts in a repo with only an agent guide, or older agent docs
  conflict with the template: adds the role table, decisions, rules and spec, plus STATE, BACKLOG, archives and
  the repo profile (with default autopilot settings). Shows the plan before any overwrite.
---
# State init

**In one line:** give a repo the template layout. Create what is missing, and migrate an older agent doc that conflicts. Show the plan before any overwrite.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

Hooks, CI, and `CONTRIBUTING.md` still govern. The workstation-core template is the target: `AGENTS.md` is the router, the profiles below name the role files, and live state is the repo STATE (`STATE.md`, `STATE-<slug>.md`, `BACKLOG.md`, `archives/` at the repo root; decision 2026-11-22). The store keeps notes only. An older `AGENTS.md`, `CLAUDE.md`, decision log, or state, plan, or handoff file that conflicts with that layout is migrated into it. That conflict is not a blocker and not a reason to stop. Changes in the repo go through **safe-repo-preflight** (branch, checks, PR).

**New repo:** use the new-repo path (`new-repo` skill, `${CLAUDE_PLUGIN_ROOT}/scripts/new_repo.py`); never hand-make main. state-init is for a repo that already has commits.

## Profiles
| Profile | For | Repo gets | Store gets (notes only) |
|---|---|---|---|
| **Full** | projects with milestones | router, SPEC, DECISIONS, rules, data, STATE, BACKLOG, archives/; the git hook pack and the `state-files-gate` CI check | `<project>/INDEX.md` |
| **Toolkit** | shared tools, no milestone | router, DECISIONS, rules, STATE, BACKLOG, archives/; the `state-files-gate` CI check | `<project>/INDEX.md` |
| **Light** | small repos | router; STATE, BACKLOG and archives/ only when work starts | `<project>/INDEX.md` |

Add SPEC or DECISIONS to a Light repo only when one is needed. If the profile is not clear, suggest one and ask.

## Steps
1. **Read first.** `AGENTS.md`, `README.md`, and any decisions, state, spec, rules or data files. Note each one's path.
1b. **Repo profile.** Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py scan --repo <dir>`. It proposes which of code, CAD, docs, and harness this repo stores. If `repo-profile.json` is already committed, use it and do not ask again (a rerun must match). If the scan is clear, put that proposal in the plan and, after the yes, save it on the branch (`repo_profile.py save --stores ...`). If it lists unclear items, ask only those, then save. Do not guess an unclear item.
1f. **A repo that keeps no shared files** (D-2026-12-24-repo-keeps-no-shared-files). When `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py shared-files --repo <dir>` says off, copy nothing into it: skip the Rules and the CI gates of step 4, step 4c and Refresh mode. Its own state files, `AGENTS.md` and DECISIONS still work the usual way, and the session hooks bring the rules. Turn it off (`--off`, on the owner's word, on a branch) for a repo that must hold no copies, such as another plugin's own repo; in the same PR delete the copies it had and keep any protection it still needs (secret scan, tests) as its own files.
2. **Plan.** For each role, list `exists` (already at the template home; point at it), `migrate` (an older agent doc conflicts with the template layout; its content moves into the template home), `create`, or `skip` (not in this profile). Never create a second file for the same role; a split decision log the role table names (references/role-table.md) is one role, so it `exists` and stays split. A conflict with an older `AGENTS.md`, `CLAUDE.md`, decision log, or state, plan, or handoff file is not a blocker and not a reason to stop.
3. **Ask.** Show the plan and wait for the yes.
1c. **Branch mode (ask once).** Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py branch-mode --repo <dir>` (exit 2 = not chosen; use the state folder as `--repo` when state lives in a subfolder). A plain folder with no git takes no question: save `--mode no-git` and follow "No-git folder" below. If it is not chosen, ask the owner once as a lettered question with ⭐ on your pick, in plain words (glossary: `${CLAUDE_PLUGIN_ROOT}/instructions/projects-AGENTS.md` section 2, D-2026-12-08-branch-modes):
   - a) integration branch: every agent commits to one long-lived branch; one batched PR into the base, merged with a merge commit, refreshed from the base after each merge, never deleted. Fewer merges, fewer conflicts, no branch clean-up.
   - b) short-lived branches: one branch and PR per change, deleted after merge. Each change lands on its own, but parallel PRs conflict more.
   Put ⭐ on a), the default (D-2026-12-19-default-integration: most of the owner's work is several agents at once); put it on b) only when the owner says one agent works the repo. On a) also ask the branch name if no obvious one exists (`feat/<project>` style) and the base. Save the answer on the branch: `repo_profile.py branch-mode --repo <dir> --mode integration --branch <name> --base <base>` (or `--mode short-lived --base <base>`). A rerun uses the saved answer.
   Saving a git mode also writes the branch clean-up options with no question (`repo_profile.py cleanup --repo <dir> --default`, D-2026-12-18-sweep-owners-trigger): `sweep_trigger` 2 (clean up once more than two merged branches are waiting) and `branch_owners` (the accounts in `git config workstation.branchOwners` plus the signed-in gh account; only their branches are ever deleted). Short-lived: agents and the branch-sweep hook delete merged branches. Integration: the integration branch is never deleted; merged side branches and old worktrees are swept. A repo saved before this gets them the same way (`cleanup --default`). Show the mode in the plan; from then on every reply ends with `Mode: <mode>` (D-2026-12-18-mode-footer).
1d. **Autopilot profile (always, no question).** The plugin ships the default block in `${CLAUDE_PLUGIN_ROOT}/templates/autopilot-profile.json`: trust rung 3 (the agent merges its own PR once every check passes, never waiting for the owner's yes; D-2026-12-18-merge-without-asking), GitHub issues as the tracker, the triage labels, `GLOSSARY.md` (D-2026-12-14-autopilot-default). Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo <dir> --default` on the branch. It adds the block, fills the test and type-check commands the repo names (package.json scripts, pytest), and keeps a block that is already saved. Read the repo's CI for any command it did not find and add it with `--test`/`--typecheck`/`--ui` (never ask for what you can read). List the block in the plan as `create` or `exists`. A repo with no automated test stays at rung 0 or 1 until it has one; the repo's GitHub settings (required reviews, rulesets) still apply. Skills that read it: grill, domain-glossary, to-spec, to-tickets, triage-lite, issue-run.
1e. **Updates (no question here, D-2026-12-24-one-update-question).** When the workstation files in this repo go out of date later, one session asks the user "Update them now?" and does it on a yes, through a pull request. Say that in one line in the report.
4. **Repo files** (on a branch):
   - **Router (`AGENTS.md`):** if missing, write a short one (read order, map, commands). If it already matches the router, add only what is missing and keep the repo's own "Read when" wording: the role table below, the store pointer line (notes only) from `${CLAUDE_PLUGIN_ROOT}/memory/templates/project-pointer-line.txt`, and the line "No HANDOFF or handoffs/ files; STATE-<slug>.md is the handoff." If it conflicts with that layout, migrate it in the plan. Fold any `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` into it (keep every rule, drop exact duplicates), then delete the CLAUDE file in this PR. That fold is pre-approved.
   - **DECISIONS:** a header and the entry format: ID, Status, Context, Decision, Tests or No test, Rejected, Supersedes, Reopen if. Append only.
   - **Rules:** `.claude/rules/00-state-protocol.md` (always on): the seven tags and "run state-closeout at 80% context, on a pivot, a blocker, a milestone and a PR". Then `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/rules_sync.py` writes `.cursor/rules/`. Never hand-edit those.
   - **SPEC (Full only):** beside DECISIONS, with headings for milestones and done criteria, interfaces, and tolerances. Agents write it and keep it current from the owner's requests, citing where each line came from; never ask the owner to fill it in (D-2026-12-19-agents-own-repo-files). Raw values still need the owner's yes (`[SOT]`).
   - **SoT registry:** for every data (values) file this repo treats as a source of truth, add an entry to `.claude/sot.json` (create it if missing; schema in `${CLAUDE_PLUGIN_ROOT}/scripts/state/README.md`): its `paths`, the `checks` that prove it (mark quick ones `fast: true`), `regenerate` and `derived` for generated files, and `report: cells` for a CSV. A commit is checked only for the sources it changes, so the repo's CI must run the same checks on each pull request. A SoT with no check, or whose checks CI does not run, is a gap: say so in the report. Then `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/sot_guard.py lint-registry` shows no warning you have not reported.
   - **`.gitignore`:** add `TASK.md`.
   - **Git hook pack and CI gates (Full and Toolkit):** read [references/ci-gates.md](references/ci-gates.md) when the repo is Full or Toolkit: the git hook pack (goes on by itself), the state files gate, the state fresh gate, the secret scan and no-CLAUDE.md checks (repos with CI), and the optional PR base watch (on the owner's yes).
4b. **Shared repo (state in a subfolder).** When the repo's root belongs to someone else (a team repo), read [references/shared-repo.md](references/shared-repo.md) before writing anything.
4c. **Stamp the repo files.** After the template copies are in, run `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo <dir>`. It records the plugin's `TEMPLATE-ID` as `template_id` in `repo-profile.json`, so the session-start check can tell later when these files are behind (D-2026-12-14-two-markers). Commit it with the copies.
5. **State files.** `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py init --repo <dir>` creates `STATE.md` (schema v1, see state-closeout), `BACKLOG.md` and `archives/.gitkeep` at the repo root, and skips files that exist. If the tool is missing, create them by hand the same way. Older state (a store `STATE*.md`, `BACKLOG.md`, `archives/`, or a repo state, plan or open-items file) is migrated in: copied into these files with no content deleted (overflow beyond 30 lines goes to `BACKLOG.md` or `archives/`). Store copies then move to the store's `_archive\<project>\` (never deleted). The store's `<project>/INDEX.md` keeps only notes.
6. **Lint:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_lint.py --repo <dir>` exits 0.
7. **Commit** on the branch, open the PR, and report: each role, its path, and `created`, `exists`, or `migrated`.

## No-git folder (branch mode `no-git`, D-2026-12-18-no-git-mode)
A plain folder with no git (no `.git` here or above) still gets live state. Read [references/no-git.md](references/no-git.md) for how each step changes; do not run `git init` unless the owner asks.

## Refresh mode (the "Repo files are behind" notice or `doctor`)
Runs on the user's yes to the one question in the notice (D-2026-12-24-one-update-question).
When `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py repo-status --repo <dir>` prints `BEHIND` or `UNSTAMPED`, the repo already has the layout and only its copies are old. Do not redo the whole init. On a branch: run `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py <dir>`, put its rows in the PR as the plan, then `template_drift.py <dir> --apply` without waiting for a second yes. It copies only BEHIND copies (an older shipped version nobody changed). An EDITED copy was changed in the repo and is never overwritten (D-2026-12-22-refresh-keeps-hand-edits): list it in the PR under "Kept, changed in this repo" with the template diff for the owner to merge by hand, then step 1d when `repo_profile.py autopilot` exits 2 (adds the shipped default; no question), step 4c, lint, PR. A repo that has no `repo-profile.json` is not refreshed here: run the full init.

## Role table (in the router)
Read [references/role-table.md](references/role-table.md) when you write or check the router (step 4): it is the table every router carries, with "Read when" for each role.

## Hard rules
- Show the plan before any overwrite (a refresh of an already set-up repo shows it in the PR and does not wait). Ask before a delete that is not the pre-approved CLAUDE fold. A file already at its template home stays. An older agent doc that conflicts with the template is migrated into that home in the plan.
- Live state goes in the repo's STATE files only, never in the store, `INDEX.md` or a `HANDOFF` file.
- No secrets, no personal paths in repo files.
