# Decisions

Append only. A change is a new entry that names the one it supersedes. Newest at the bottom.

Entry format: `## D-YYYY-MM-DD-<slug>: <title>`, then ID, Status, Context, Decision, Tests, Rejected, Supersedes, Reopen if.
`- **Tests:**` names the test or check that fails when the decision is broken. None can hold it: `- **No test:** <why>`.
A new entry with neither fails the pull request (`pr-closeout` check).

## D-{{DATE}}-start: start from the workstation-core template
- **Status:** accepted, {{DATE}}
- **Context:** {{NAME}} is a new repo: {{DESCRIPTION}}
- **Decision:** the repo starts with the workstation-core Full layout (router, SPEC, DECISIONS, rules, live state, CI state gates) and a front-page README for people.
- **Tests:** `.github/state-files-gate.sh`, `.github/state-fresh.sh` and `.github/pr-closeout-check.py`.
- **Rejected:** a bare repo with only a plain README.
- **Supersedes:** none.
- **Reopen if:** the project needs a different layout.
