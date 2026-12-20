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
2. **Plan.** For each role, list `exists` (already at the template home; point at it), `migrate` (an older agent doc conflicts with the template layout; its content moves into the template home), `create`, or `skip` (not in this profile). Never create a second file for the same role. A conflict with an older `AGENTS.md`, `CLAUDE.md`, decision log, or state, plan, or handoff file is not a blocker and not a reason to stop.
3. **Ask.** Show the plan and wait for the yes.
1c. **Branch mode (ask once).** Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py branch-mode --repo <dir>` (exit 2 = not chosen; use the state folder as `--repo` when state lives in a subfolder). A plain folder with no git takes no question: save `--mode no-git` and follow "No-git folder" below. If it is not chosen, ask the owner once as a lettered question with ⭐ on your pick, in plain words (glossary: `${CLAUDE_PLUGIN_ROOT}/instructions/projects-AGENTS.md` section 2, D-2026-12-08-branch-modes):
   - a) integration branch: every agent commits to one long-lived branch; one batched PR into the base, merged with a merge commit, refreshed from the base after each merge, never deleted. Fewer merges, fewer conflicts, no branch clean-up.
   - b) short-lived branches: one branch and PR per change, deleted after merge. Each change lands on its own, but parallel PRs conflict more.
   Put ⭐ on a), the default (D-2026-12-19-default-integration: most of the owner's work is several agents at once); put it on b) only when the owner says one agent works the repo. On a) also ask the branch name if no obvious one exists (`feat/<project>` style) and the base. Save the answer on the branch: `repo_profile.py branch-mode --repo <dir> --mode integration --branch <name> --base <base>` (or `--mode short-lived --base <base>`). A rerun uses the saved answer.
   Saving a git mode also writes the branch clean-up options with no question (`repo_profile.py cleanup --repo <dir> --default`, D-2026-12-18-sweep-owners-trigger): `sweep_trigger` 2 (clean up once more than two merged branches are waiting) and `branch_owners` (the accounts in `git config workstation.branchOwners` plus the signed-in gh account; only their branches are ever deleted). Short-lived: agents and the branch-sweep hook delete merged branches. Integration: the integration branch is never deleted; merged side branches and old worktrees are swept. A repo saved before this gets them the same way (`cleanup --default`). Show the mode in the plan; from then on every reply ends with `Mode: <mode>` (D-2026-12-18-mode-footer).
1d. **Autopilot profile (always, no question).** The plugin ships the default block in `${CLAUDE_PLUGIN_ROOT}/templates/autopilot-profile.json`: trust rung 3 (the agent merges its own PR once every check passes, never waiting for the owner's yes; D-2026-12-18-merge-without-asking), GitHub issues as the tracker, the triage labels, `GLOSSARY.md` (D-2026-12-14-autopilot-default). Run `python ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo <dir> --default` on the branch. It adds the block, fills the test and type-check commands the repo names (package.json scripts, pytest), and keeps a block that is already saved. Read the repo's CI for any command it did not find and add it with `--test`/`--typecheck`/`--ui` (never ask for what you can read). List the block in the plan as `create` or `exists`. A repo with no automated test stays at rung 0 or 1 until it has one; the repo's GitHub settings (required reviews, rulesets) still apply. Skills that read it: grill, domain-glossary, to-spec, to-tickets, triage-lite, issue-run.
4. **Repo files** (on a branch):
   - **Router (`AGENTS.md`):** if missing, write a short one (read order, map, commands). If it already matches the router, add only what is missing: the role table below, the store pointer line (notes only) from `${CLAUDE_PLUGIN_ROOT}/memory/templates/project-pointer-line.txt`, and the line "No HANDOFF or handoffs/ files; STATE-<slug>.md is the handoff." If it conflicts with that layout, migrate it in the plan. Fold any `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` into it (keep every rule, drop exact duplicates), then delete the CLAUDE file in this PR. That fold is pre-approved.
   - **DECISIONS:** a header and the entry format: ID, Status, Context, Decision, Rejected, Supersedes, Reopen if. Append only.
   - **Rules:** `.claude/rules/00-state-protocol.md` (always on): the seven tags and "run state-closeout at 80% context, on a pivot, a blocker, a milestone and a PR". Then `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/rules_sync.py` writes `.cursor/rules/`. Never hand-edit those.
   - **SPEC (Full only):** beside DECISIONS, with headings for milestones and done criteria, interfaces, and tolerances. Agents write it and keep it current from the owner's requests, citing where each line came from; never ask the owner to fill it in (D-2026-12-19-agents-own-repo-files). Raw values still need the owner's yes (`[SOT]`).
   - **SoT registry:** for every data (values) file this repo treats as a source of truth, add an entry to `.claude/sot.json` (create it if missing; schema in `${CLAUDE_PLUGIN_ROOT}/scripts/state/README.md`): its `paths`, the `checks` that prove it (mark quick ones `fast: true`), `regenerate` and `derived` for generated files, and `report: cells` for a CSV. A SoT with no check is a gap: say so in the report. Then `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/sot_guard.py lint-registry` shows no warning you have not reported.
   - **`.gitignore`:** add `TASK.md`.
   - **Git hook pack (Full only):** offer to install it from `${CLAUDE_PLUGIN_ROOT}/hooks/git/`, following its own notes. Install only on a yes.
   - **State files gate (Full and Toolkit, repos with CI):** copy `${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/state-files-gate.sh` to `.github/state-files-gate.sh` and `state-files-gate.yml` to `.github/workflows/`. It blocks a PR that leaves a top-level `STATE-*.md`.
   - **State fresh gate (Full and Toolkit, repos with CI):** copy `state-fresh.sh` to `.github/state-fresh.sh` and `state-fresh.yml` to `.github/workflows/` (same folder). It blocks a code PR into the trunk that leaves `STATE.md` unchanged; label `no-state-change` skips it (D-2026-12-12-state-fresh-gate). Trunk not `main`/`master`: edit the workflow's `branches` list and set `git config workstation.trunk <branch>` in each clone.
   - **Secret scan and no-CLAUDE.md checks (Full and Toolkit, repos with CI):** copy `${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/secret-scan.yml` and `${CLAUDE_PLUGIN_ROOT}/.github/workflows/no-claude-md.yml` to the repo's `.github/workflows/`, plus `${CLAUDE_PLUGIN_ROOT}/scripts/fetch-gitleaks.sh`, `run-gitleaks.sh`, `check_no_claude_md.py` and `test_check_no_claude_md.py` to the repo's `scripts/`, and `${CLAUDE_PLUGIN_ROOT}/.gitleaks.toml`, `.gitleaks-version` and `.python-version` to the repo root (keep a repo's own `.python-version`); add `.tools/` to `.gitignore`. The secret scan runs the pinned gitleaks on each PR's new commits; the other fails a commit that tracks a CLAUDE file (D-2026-12-20-new-repo-checks).
   - **PR base watch (optional, repos with CI, on the owner's yes):** copy `${CLAUDE_PLUGIN_ROOT}/skills/git-checker/hooks/pr-base-watch.yml` to `.github/workflows/`. When the trunk moves it comments on open PRs left conflicted or tested on an older base, which wakes the PR's owning agent (D-2026-12-08-pr-ci-guard). Change `branches: [main]` if the trunk has another name; in a shared repo set `HEAD_PATTERN` (for example `^claude/`) so other people's PRs get no comments. A repo whose workflow files are owner-gated (CODEOWNERS) gets it only through the owner's own merge.
4b. **Shared repo (state in a subfolder).** When the repo's root belongs to someone else (a team repo where only one module is ours), the state files go in that module's folder, not the root: set `git config workstation.stateDir <relative path>` in each clone (or env `WORKSTATION_STATE_DIR` in cloud sessions and CI), and pass the same path to the gates (`bash .github/state-files-gate.sh HEAD <path>`, `bash .github/state-fresh.sh origin/<trunk> HEAD <path>`; env `WORKSTATION_STATE_CODE` scopes state-fresh to the module's code). Every state tool and hook then uses that folder (D-2026-12-02-state-subfolder). The root router is left alone; the module's own guide names the folder.
4c. **Stamp the repo files.** After the template copies are in, run `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py stamp-repo --repo <dir>`. It records the plugin's `TEMPLATE-ID` as `template_id` in `repo-profile.json`, so the session-start check can tell later when these files are behind (D-2026-12-14-two-markers). Commit it with the copies.
5. **State files.** `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_manager.py init --repo <dir>` creates `STATE.md` (schema v1, see state-closeout), `BACKLOG.md` and `archives/.gitkeep` at the repo root, and skips files that exist. If the tool is missing, create them by hand the same way. Older state (a store `STATE*.md`, `BACKLOG.md`, `archives/`, or a repo state, plan or open-items file) is migrated in: copied into these files with no content deleted (overflow beyond 30 lines goes to `BACKLOG.md` or `archives/`). Store copies then move to the store's `_archive\<project>\` (never deleted). The store's `<project>/INDEX.md` keeps only notes.
6. **Lint:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/state/state_lint.py --repo <dir>` exits 0.
7. **Commit** on the branch, open the PR, and report: each role, its path, and `created`, `exists`, or `migrated`.

## No-git folder (branch mode `no-git`, D-2026-12-18-no-git-mode)
A plain folder with no git (no `.git` here or above) still gets live state. Do not run `git init` unless the owner asks.
- Step 1c: `repo_profile.py branch-mode --repo <dir> --mode no-git`, no question. Step 1b still applies.
- Skip step 1d (autopilot needs issues and PRs), the `.gitignore` line, the git hook pack, every CI gate, PR base watch, step 4b and step 4c.
- Step 4 router, DECISIONS, rules and SPEC are written in place after the owner's yes on the plan (no branch).
- Step 5: `state_manager.py init --repo <dir>` works here: `STATE.md` (Branch `none (no git)`), `BACKLOG.md`, `archives/` at the folder root. The other `state_manager.py` commands need git and are skipped.
- Step 6: `state_lint.py --repo <dir>` lints the folder's STATE files and the BACKLOG title; it must exit 0. Nothing runs it on its own (no hook, no CI), so state-closeout runs it each time.
- Step 7: no commit or PR; report each role, its path and `created`, `exists` or `migrated`. If the folder later becomes a git repo, rerun state-init with `--replace` on the branch mode.

## Refresh mode (the "Repo files are behind" notice or `doctor`)
When `python ${CLAUDE_PLUGIN_ROOT}/scripts/markers.py repo-status --repo <dir>` prints `BEHIND` or `UNSTAMPED`, the repo already has the layout and only its copies are old. Do not redo the whole init. On a branch: run `python ${CLAUDE_PLUGIN_ROOT}/skills/git-checker/template_drift.py <dir>`, show the DIFFERS rows as the plan, and on the user's yes overwrite only those copies from the templates (keep a deliberate local change the user names), then step 1d when `repo_profile.py autopilot` exits 2 (adds the shipped default; no question), step 4c, lint, PR. A repo that has no `repo-profile.json` is not refreshed here: run the full init.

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
| Notes | store `<project>/INDEX.md` (preferences, machine facts, gotchas; no status) | before asking the maintainer anything |
| Branch checklist | `TASK.md` at the worktree root, git-ignored | while working the branch |
| Repo profile | `repo-profile.json` (code / CAD / docs / harness, the branch mode, the `autopilot` block, and `template_id`; committed; a rerun uses it) | when rerunning state-init |
| Glossary (optional) | `GLOSSARY.md` (plain-word list; `GLOSSARY-MAP.md` when the repo has several areas; skill `domain-glossary`) | before naming anything, and when a word is unclear |
| Code map (optional) | `CODE-INDEX.md`, generated; never edited by hand | to find which file does what before searching |

## Hard rules
- Show the plan before any overwrite. Ask before a delete that is not the pre-approved CLAUDE fold. A file already at its template home stays. An older agent doc that conflicts with the template is migrated into that home in the plan.
- Live state goes in the repo's STATE files only, never in the store, `INDEX.md` or a `HANDOFF` file.
- No secrets, no personal paths in repo files.
