# Contributing

**In scope:** installer and preflight, `workstation.lock.yaml`, `patches/`, the non-CAD skills
(`skills/`: safe-repo-preflight, dryrun-apply,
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

**Process:** branch -> PR -> every check finished and passed on the current base -> the agent merges its own PR (D-2026-12-18-merge-without-asking, D-2026-12-18-merge-after-all-checks). The owner's yes is needed only where GitHub's rules for the repo need a person. No edits on `main`, no force-push.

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
  Screen with `--model haiku` (a run on the default model costs about 40 times more) and check a query that misses there
  on a larger model before rewording for it. Each run is a new chat, so a query must name its own subject.

**A replaced decision says so** (D-2026-12-23-decision-back-links): when a new entry's `Supersedes:` line names an older
decision, add `superseded by <new id>` (or `part superseded by <new id>`, with a few words on which part) to the older
entry's Status line in the same PR. A `Supersedes:` line that starts with `none` names nothing replaced.
`scripts/test_decision_links.py` checks it.

**Replaced and finished decisions move to the archive** (D-2026-12-23-decision-archive): an entry that is fully replaced,
or only records finished one-off work, moves word for word from `DECISIONS.md` to `archives/DECISIONS-<date>.md`. An
entry with any part still in force, or unclear, stays. Every decision id written in this repo must lead to an entry in
one of the two; the same test checks it.

**The short decision list is generated** (D-2026-12-23-short-decision-list): after any change to `DECISIONS.md` or
`archives/DECISIONS-*.md`, run `python3 scripts/gen-decision-list.py` and commit `SHORT-DECISION-LIST.md`. Never edit it
by hand; after a merge conflict in it, run the script again. Sessions choose what to read from it, so a title must
say what the decision is about, and a Status line which part was replaced.

**Decision and changelog titles are plain** (D-2026-12-22-plain-update-line): the text after `## D-<date>-<slug>:`
in `DECISIONS.md` (and a `CHANGELOG.md` heading) is shown to the owner in the plugin update line. Say what changes
for the owner, with no hook, script, file or tool names, no backticks and no code words. Detail goes in the body.
`scripts/test_decision_titles.py` checks every title from 2026-12-22 on.

## Plugin layout and updates

Moved here from `AGENTS.md` on 2026-12-23 (repo cleanup) so the start-here guide stays short; every rule is kept as written.

Plugin manifests may be committed: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`,
`.cursor-plugin/plugin.json`, and `.cursor-plugin/marketplace.json`. They have no `version` field.
The only plugin catalog is `.claude-plugin/marketplace.json` (`workstation-plugins`:
`workstation-core` at `./`). On Claude, turn that plugin on at claude.ai (Customize, Plugins;
paste catalog `living-relation/workstation`, and turn Sync automatically on so updates arrive after merges to main). That synced copy is the only plugin channel: it reaches chat, Cowork and Claude Code (D-2026-12-18-one-plugin-channel). On Cursor, PC setup (part `cursor`) copies the plugin to
`~/.cursor/plugins/local/workstation-core` and it refreshes itself from main (D-2026-12-18-cursor-copy-refresh). PC setup needs no clone (`pc-setup` skill, D-2026-12-18-no-clone-setup).
`.cursor-plugin/marketplace.json` lists only this repo's plugin (`source` `.`).
**Plugin updates** (D-2026-12-08-plugin-auto-update, replaces D-2026-12-02-plugin-update-after-merge): installed copies update by themselves (claude.ai sync at each Claude Code start; claude.ai sync is the only plugin channel, D-2026-12-18-one-plugin-channel). On a PC, the SessionStart hook `hooks/plugin-autoupdate.py` (D-2026-12-16-plugin-autoupdate-hook) also updates any leftover command-line copy, in every Claude config and every project scope, in the background, then says so once. The Cursor copy refreshes itself the same way through the Cursor sessionStart hook `hooks/cursor-copy-refresh.py` (D-2026-12-18-cursor-copy-refresh); reload the Cursor window to load it. Every update is announced in the chat: the hook `hooks/plugin-update-announce.py` (D-2026-12-19-announce-plugin-updates) makes the agent end its next reply with `WS updated: <what changed>` (D-2026-12-23-short-update-line). No manual "update plugins" step and no `[BKLG]` line for it; `/reload-plugins` loads a change in an open session (pr-closeout step 2). After a merge, agents delete their own leftovers without asking (pr-closeout step 7), and the SessionStart hook `hooks/branch-sweep.py` (D-2026-12-18-branch-sweep) deletes merged branches and old clean worktrees in the background; kept and integration branches are never touched.
Skills stay in `skills/<name>/SKILL.md`. Cursor `/` menu entries stay in plugin-root `commands/<name>.md` (default discovery; thin wrappers that say `Read and follow skills/<name>/SKILL.md`). Every skill gets one (the old `agent-handoff-pack` forwarder is gone, D-2026-12-23-retire-handoff-forwarder). Do not set a `commands` field in `.cursor-plugin/plugin.json` unless discovery must change. `.claude-plugin/plugin.json` keeps `"commands": []` so Claude Code loads only the skills (a same-named wrapper would replace the skill there; D-2026-12-14-claude-skips-commands). The plugin ships Claude hooks in `hooks/hooks.json` and Cursor hooks in `hooks/cursor-hooks.json` (the Cursor manifest `hooks` path). No MCP server and no `bin/`.
