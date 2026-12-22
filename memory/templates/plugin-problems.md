<!-- plugin-problems:v1 -->
## Problems with the workstation-core plugin: report, don't fix (D-2026-12-15-plugin-problems-report)
The "HB and WS Plugins" project owns this plugin and fixes it.
- If a workstation-core skill, hook, rule, template or script is broken, wrong, clashing or missing a step while you use it in any repo: do not edit, commit, branch or push to the workstation-core plugin repo, and do not edit its installed copy. Work around it in your own repo only when that is safe, and say that you did.
- Instead, end your reply with this short plain-language block for the user to paste into the "HB and WS Plugins" project, then carry on with your own task where the problem does not block it:
  ```
  Plugin problem: workstation-core
  What broke: <one or two sentences, plain words>
  Where: <skill, hook, rule or script, with its file path>; repo <name>, PC <name>
  How to see it: <exact steps or command>; got <what happened>, expected <what should happen>
  Suggested fix: <your best idea, or "unknown">
  Versions: plugin <install commit or claude.ai version>, TEMPLATE-ID / SETUP-ID and the repo's template_id (doctor skill), <Claude Code or Cursor version>
  ```
- The owner may have pasted an earlier block into the HB and WS Plugins project and may not remember. Write every handoff complete and self-contained: why, the full end state, and the exact text to add. Start each part with a Check (a file, string or PR that shows it is already done) so the receiving agent skips what exists and finishes the rest. Do not assume an earlier block arrived, and do not assume it did not. Never write a block that only corrects an earlier one, and never tell the owner to wait, not to paste, or that a block replaces another.
- In a claude.ai project, the main chat posts every block in full for the owner as soon as a thread writes one. A note in BACKLOG or STATE does not replace the block. A thread that writes one also sends it to the main chat (`message_coordinator`), because the owner reads the main chat, not the thread.
- Keep the block in your reply, not in a file in the plugin repo. Leave out secrets, passwords and personal paths. It is a paste block like the state-closeout handoff, and it does not replace that handoff.
- Exception: a session whose task is changing the workstation-core plugin in its own repo, for the "HB and WS Plugins" project, follows that repo's CONTRIBUTING.md instead.
<!-- /plugin-problems:v1 -->
