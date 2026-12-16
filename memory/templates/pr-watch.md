<!-- pr-watch:v1 -->
## Watch every PR you open (D-2026-12-16-pr-watch)
A check can fail after your reply ends. Nobody sees it unless your session is woken, so start watching each PR the moment you open it, in the same turn, without asking.
- Claude Code desktop app: bind the PR to this session and call `set_monitor` with `auto_fix` true, so a failure or review wakes you.
- Claude Code cloud session or claude.ai project thread: call `subscribe_pr_activity` for the PR (load it with tool search if it is deferred).
- Neither tool here (Cursor, or a repo you reach only through another PC): schedule a check-in a few hours out (`send_later` or a scheduled task) and keep doing so until the PR merges or closes.
- When you are woken: read the failed log, fix the cause and push (a flaky or slow test is a bug, not a reason to re-run). Keep the branch current with its base.
- Merge when every check on the current head passed on the current base, where this repo's rules let agents merge (its trust level or standing order). Otherwise tell the owner it is ready, with the link.
- Never wait with `sleep` or a polling loop: end your turn and let the event wake you. Stop watching when the PR merges or closes, or when the owner says stop.
<!-- /pr-watch:v1 -->
