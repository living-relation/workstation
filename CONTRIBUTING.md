# Contributing

**In scope:** installer and preflight, `workstation.lock.yaml`, `patches/`, the non-CAD skills
(`skills/`: safe-repo-preflight, dryrun-apply, agent-handoff-pack,
wizard, iterative-cleaning, deploy-project-watcher,
session-start, repo-cleanup, git-checker, concise, pr-closeout,
coordinator-kit, state-closeout, state-init, deliverable-lock,
regression-restore, debug-root-cause, review-feedback, grill, domain-glossary, to-spec,
to-tickets, triage-lite, issue-run, doctor, pc-setup, new-repo, artifact-keeper),
agent rules and instruction templates,
workstation helper scripts, the plugin manifests in `.claude-plugin/` and
`.cursor-plugin/` (no `version` field; skills stay in `skills/`; Cursor `/`
wrappers stay in `commands/`), and the plugin hooks under `hooks/`.

**Never:** CAD code or models (they belong to the CAD repo), part files, binaries, archives,
secrets, personal paths or data, batch git shortcuts (scripts that pull/push/merge many repos),
project-specific notes.

**Process:** branch -> PR -> owner's yes. No edits on `main`, no force-push.

**Follow each repo's own rules:** read and follow the repo's `AGENTS.md`, decisions,
`CONTRIBUTING.md`, hooks, and CI. Their rules and decisions still bind. Never bypass a hook or
gate (no `--no-verify`, no direct pushes of generated or bot-owned files) without the owner's
explicit yes. If an older agent doc's layout differs from the workstation-core template, that
layout is migrated into the template, keeping every rule. A layout difference is not a blocker
or a reason to stop.

**Upstream tools:** an entry in `workstation.lock.yaml` with version and sha256. Small upstream
edits are files in `patches/`, never forks.

**Changing a template** that state-init copies into repos (the list in `skills/git-checker/template_drift.py`): run
`python skills/git-checker/template_drift.py --record` so the new version is fingerprinted, or repos holding it read as
changed by hand and are never refreshed (D-2026-12-22-refresh-keeps-hand-edits; `scripts/test_template_drift.py` checks).

**INVENTORY.md** is generated - edit the lock, then run `scripts/gen-inventory.py`.

**Check and test a skill** (D-2026-12-20-skills-spec; spec: https://agentskills.io/specification):
- `python scripts/check_skills.py` (needs `pip install skills-ref==0.1.1`; CI runs it in `plugin-validate`).
  It runs the official skills-ref check and this repo's rules: description starts with "Use"; `allowed-tools`
  space-separated; body under 500 lines and about 5,000 tokens (characters / 4); no missing linked files;
  plugin files as `${CLAUDE_PLUGIN_ROOT}/...` (with the one-line fallback); each `commands/` wrapper copies
  the skill's description word for word; eval files have the right shape.
- Detail goes in the skill's own side files (`references/`, or the folder the skill already uses), with a
  "Read <file> when <situation>" line in SKILL.md. Never drop a rule when trimming; move it.
- Trigger tests: `skills/<name>/evals/trigger_queries.json` (`[{"query": ..., "should_trigger": true}]`,
  negatives are near misses) and output tests in `evals/evals.json` (`skill_name`, `evals`: `id`, `prompt`,
  `expected_output`, `assertions`). Run `python scripts/skill_trigger_eval.py <name>` by hand (signed-in
  Claude Code CLI; 3 runs per query; passes at a 0.5 trigger rate; `--split train|validation`). Not in CI.

**Decision and changelog titles are plain** (D-2026-12-22-plain-update-line): the text after `## D-<date>-<slug>:`
in `DECISIONS.md` (and a `CHANGELOG.md` heading) is shown to the owner in the plugin update line. Say what changes
for the owner, with no hook, script, file or tool names, no backticks and no code words. Detail goes in the body.
`scripts/test_decision_titles.py` checks every title from 2026-12-22 on.
