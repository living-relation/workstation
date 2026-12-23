Full text of one rule from the workstation-core one-page rules (D-2026-12-23-one-page-rules): the page, printed at every session start, carries a short line for it and points here. `{{PROJECTS_ROOT}}` stands for the owner's projects folder. Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder; if it shows unfilled, use the plugin's install folder: two levels above this skill's folder.

<!-- plugin-problems:v1 -->
## Problems with the workstation-core plugin: report, don't fix (D-2026-12-15-plugin-problems-report)
The "HB and WS Plugins" project owns this plugin and fixes it.
- If a workstation-core skill, hook, rule, template or script is broken, wrong, clashing or missing a step while you use it in any repo: do not edit, commit, branch or push to the workstation-core plugin repo, and do not edit its installed copy. Work around it in your own repo only when that is safe, and say that you did.
- Instead, write this short plain-language block for the "HB and WS Plugins" project and send it there yourself where you can (next bullets); only where you can't, end your reply with it for the owner to paste. Then carry on with your own task where the problem does not block it:
  ```
  Plugin problem: workstation-core
  What broke: <one or two sentences, plain words>
  Where: <skill, hook, rule or script, with its file path>; repo <name>, PC <name>
  How to see it: <exact steps or command>; got <what happened>, expected <what should happen>
  Suggested fix: <your best idea, or "unknown">
  Versions: plugin <install commit or claude.ai version>, TEMPLATE-ID / SETUP-ID and the repo's template_id (doctor skill), <Claude Code or Cursor version>
  ```
- The owner may have pasted an earlier block into the HB and WS Plugins project and may not remember. Write every handoff complete and self-contained: why, the full end state, and the exact text to add. Start each part with a Check (a file, string or PR that shows it is already done) so the receiving agent skips what exists and finishes the rest. Do not assume an earlier block arrived, and do not assume it did not. Never write a block that only corrects an earlier one, and never tell the owner to wait, not to paste, or that a block replaces another.
- Send it, don't hand it to the owner (D-2026-12-23-direct-project-handoffs): a project thread sends it to its own main chat (`message_coordinator`); a project main chat sends it to the other project's main chat (`resolve_project_session`, then `send_message`); a main chat that gets one from its thread passes it on the same way to the "HB and WS Plugins" project's main chat, which takes it on. The owner gets the block only where no such tool exists (Cursor, a plain Claude Code window) or the send failed; then the reply ends with it. A note in BACKLOG or STATE does not replace sending it.
- Keep the block in the message, not in a file in the plugin repo. Leave out secrets, passwords and personal paths. It is a paste block like the state-closeout handoff, and it does not replace that handoff.
- Exception: a session whose task is changing the workstation-core plugin in its own repo, for the "HB and WS Plugins" project, follows that repo's CONTRIBUTING.md instead.
<!-- /plugin-problems:v1 -->
