# Decisions

Append only. A change is a new entry that names the one it supersedes. Newest at the bottom.

Entry format: `## D-YYYY-MM-DD-<slug>: <title>`, then ID, Status, Context, Decision, Rejected, Supersedes, Reopen if.

## D-{{DATE}}-start: start from the workstation-core template
- **Status:** accepted, {{DATE}}
- **Context:** {{NAME}} is a new repo: {{DESCRIPTION}}
- **Decision:** the repo starts with the workstation-core Full layout (router, SPEC, DECISIONS, rules, live state, CI state gates) and a front-page README for people.
- **Rejected:** a bare repo with only a plain README.
- **Supersedes:** none.
- **Reopen if:** the project needs a different layout.
