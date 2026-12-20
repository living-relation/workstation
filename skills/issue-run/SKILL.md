---
name: issue-run
description: >-
  Use when given a GitHub issue number (or told to run the next ready-for-agent issue) in a repo with an autopilot profile: take it from issue to a reviewed PR with no questions except the decision gates.
---
# Issue run

**In one line:** one issue in, one checked PR out, asking the owner only at a decision gate. Adapted from Matt Pocock's `implement` and `implement-spec` skills (MIT, THIRD-PARTY.md).

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in the Cursor copy), use the plugin's install folder: two levels above this skill's folder.

## Before you start
- Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/repo_profile.py autopilot --repo <dir>`. Exit 2 means no block yet: run it again with `--default` on your branch (the shipped default, rung 3: merge when every check passes, D-2026-12-18-merge-without-asking; state-init step 1d) and commit `repo-profile.json` with the PR. Never guess the test commands: a check it did not find stays empty, and the run stays at rung 0 or 1.
- Trust rung from the profile: 0 = no code, finish at the spec; 1 = open the PR, the owner merges; 2 = merge your own `low-risk` PR when CI is green; 3 = same for all but gate items. Never raise it yourself.
- A repo with no automated check (test, type check, render or geometry check) runs at rung 0 or 1 only. Say so if the issue needs a check that does not exist, and add it as the first ticket.

## Steps
1. **Pick up.** Run `session-start` and `safe-repo-preflight`. Fetch the issue and its comments (`gh api repos/<o>/<r>/issues/<n>` and `/comments`). Say the title back in one line. Work only an issue labelled `ready-for-agent` (or one the owner named); label it `in-progress`.
2. **Shape.** Unclear request: run `grill` once, then stop asking. Clear winners go under `## Assumptions` on the issue. Too big for one pass (about 8 files, or parts that can run apart): run `to-tickets`, then do the tickets in order (parallel only when they touch different files, at most 3 workers, `coordinator-kit`).
3. **Gate check.** Does the work hit G1 to G7 (see `grill`)? If so, stop and ask that one question as ID'd lettered choices with ⭐. If not, go on.
4. **Branch.** Follow the profile's branch mode. One `STATE-<slug>.md` per branch.
5. **Test first.** Pick the test seam (the one place a check can see the result: a function, a command, a rendered or geometry output). Write a failing test, see it fail, then write the code. Use glossary words. Run the single test file and the type check often, the full suite once before the PR. Re-run only what failed.
6. **Prove it.** Run the profile's `ui` command or render, geometry and drawing check when the change shows on screen or in a model. Look at the output (image, numbers), do not assume.
7. **Stuck rule.** The same failure 3 times: stop, report what you tried (G6). No loops.
8. **Review on two axes.** Read your own diff twice: (a) repo rules and style (AGENTS.md, DECISIONS, CONTRIBUTING, hooks); (b) fit to the issue and its Assumptions, with nothing extra. Large diff: use a fresh sub-agent for each axis, given pointers (issue number, branch), not pasted text. Fix findings.
9. **Open the PR.** `pr-closeout`: state-closeout, gates, archive the state file as the last commit. PR body: the repo's template, the attribution lines it requires, `Closes #<n>`, the Assumptions list, what you checked and the output. Subscribe to PR activity.
10. **Watch.** Fix red CI, conflicts and review comments (`review-feedback`). `pr-ci-guard` still applies.
11. **Hand over or merge.** Rung 1: say the PR is ready and stop; the owner merges. Rung 2 or 3: merge only when CI is green on the current base, the repo's own checks pass, and the issue is labelled `low-risk` (rung 2). If auto mode blocks the merge, post one decision card naming the merge.
12. **Clean up.** Remove your own scratch files, and branches per the branch mode (`pr-closeout` step 7). Anything in the PR that you were unsure about goes in `BACKLOG.md` as `[BKLG]`, not in a new file.

## Hard rules
- Questions only at a decision gate, as ID'd lettered choices with ⭐. Everything else: pick, log under Assumptions, go on.
- Never change SPEC or SOT values, tolerances or IDs without the owner's yes (G2).
- Never skip, disable or delete a test to get green. No force-push, no `--no-verify`, no empty commits.
- One issue per run. New ideas found on the way become new issues (`triage-lite`), not extra changes.
- The PR is for the owner's eyes: lead with what changed and what to check, in plain words.
