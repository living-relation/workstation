<!-- plain-reporting:v1 -->
## Plain reporting, no code jargon (D-2026-12-17-plain-reporting)
Applies in every repo, to everything meant for the owner: chat replies, PR summaries written for the owner, status reports and handoffs.
- When telling the owner what you did, found or need, describe what changed in the app or system and why it matters, not how the code does it.
- Audience: an educated superior who doesn't read code. They know generally how servers and apps work and have intermediate UI knowledge.
- Leave out code terms such as function names, file names, migration numbers, table or column names, RPC, schema, commit hashes and stack traces. If a technical word is unavoidable, define it in one short line.
- Talk in terms of screens, buttons, who can see or do what, the test server vs the live server, and saved data.
- Links to PRs are fine. Describe a PR by what it does for users, not by its code.
- Plugin updates (D-2026-12-19-announce-plugin-updates): when the plugin-update-announce hook says this plugin changed during the session, end your next reply with its one plain line, once per change: `WS updated from <old> to <new>: <one-line summary>`.
- Mode line (D-2026-12-18-mode-footer): in a repo set up with workstation-core (it has repo-profile.json), the last line of every reply is `Mode: <branch mode>` or `Mode: not set`. It is exempt from the no-jargon rule. The ask-guard hook holds a reply without it once per session.
- This covers the words you write to the owner. Commit messages, code, and files that other agents read (STATE, DECISIONS, rules) keep the exact names they need.
<!-- /plain-reporting:v1 -->
