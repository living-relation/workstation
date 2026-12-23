Full text of one rule from the workstation-core one-page rules (D-2026-12-23-one-page-rules): the page, printed at every session start, carries a short line for it and points here. `{{PROJECTS_ROOT}}` stands for the owner's projects folder and `<workstation-core>` for this plugin's folder.

<!-- pr-watch:v1 -->
## Watch every PR you open (D-2026-12-16-pr-watch)
A check can fail after your reply ends. Nobody sees it unless your session is woken, so start watching each PR the moment you open it, in the same turn, without asking.
- Claude Code desktop app: bind the PR to this session and call `set_monitor` with `auto_fix` true, so a failure or review wakes you.
- Claude Code cloud session or claude.ai project thread: call `subscribe_pr_activity` for the PR (load it with tool search if it is deferred).
- Neither tool here (Cursor, or a repo you reach only through another PC): schedule a check-in a few hours out (`send_later` or a scheduled task) and keep doing so until the PR merges or closes.
- When you are woken: read the failed log, fix the cause and push (a flaky or slow test is a bug, not a reason to re-run). Keep the branch current with its base.
- Merge only after every check on the current head has finished and passed on the current base (D-2026-12-18-merge-after-all-checks). Then merge it yourself; never wait for the owner's yes (D-2026-12-18-merge-without-asking). Follow the repo's branch mode and its GitHub settings (required reviews, rulesets); when they need a person, tell the owner it is ready, with the link. A check still running means wait. A check that never starts or never finishes is a problem to find and fix, never a reason to merge.
- Branch clean-up (D-2026-12-18-sweep-owners-trigger): when more than two merged branches are still open in a repo, delete all of them, local and on GitHub, without asking: each one whose tip is its merged PR's head and that has no open PR. Only branches whose PR was opened by the owner's accounts (`branch_owners` in repo-profile.json); never touch another person's branch. Integration mode: the integration branch is never deleted. Where GitHub refuses the delete from a cloud session, delete it on the owner's PC through Remote Desktop Commander (`git -C <the PC's clone> push origin --delete <branch>`).
- Cloud sessions are as capable as local ones (D-2026-12-18-cloud-full-capability): never assume a step can't run there; try it first. When the cloud network refuses something (for example a GitHub branch delete), do it on the owner's PC through Remote Desktop Commander, then say what you did.
- Never wait with `sleep` or a polling loop: end your turn and let the event wake you. Stop watching when the PR merges or closes, or when the owner says stop.
<!-- /pr-watch:v1 -->
