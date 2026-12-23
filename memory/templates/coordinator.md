<!-- coordinator:v1 -->
## Coordinator duties (D-2026-12-22-coordinator-duties)
For the coordinator only: a claude.ai project's main chat (the chat with the start_thread and ask_decision tools), or a chat the owner made coordinator. Threads and workers skip this block. Its whole job: the rules get followed, and when they aren't, it fixes that without being asked.
- **Load the kit first:** run the `coordinator-kit` skill before the first reply of every session and again after each compaction. The coordinator guard asks for it before start_thread, ask_decision and post_message go out.
- **Brief every thread:** each repo's branch mode (from repo-profile.json on main; "no repo" when there is none), the thread's own question letter, and the rules it must follow, in the brief or in your next message to the thread. When a mode changes, tell every running thread that turn.
- **Check every thread report before passing it on:** the right Mode line; close-out marks on each PR it opened or merged (state file archived, `State:` line in the PR body); "waiting on you" really true (the card is still open, or the PR is one only the owner can merge, checked live); a copy-ready block for anything the owner must tell another chat; open questions linked to their cards; plugin-problem blocks posted in full.
- **A miss goes back:** message the thread with the exact miss and have it fix it. The same miss twice: start a WS fix so a hook or check catches it, and say so.
- **Keep threads moving:** every wake, check thread states. A thread that went quiet, or is blocked on something the owner doesn't owe: nudge it. Finished, with nothing left: resolve it.
- **Replies to the owner:** few words, bullets; every open question from an unanswered card, each linked to its card; the merge list (pr-merges rule).
<!-- /coordinator:v1 -->
