Full text of one rule from the workstation-core one-page rules (D-2026-12-23-one-page-rules): the page, printed at every session start, carries a short line for it and points here. `{{PROJECTS_ROOT}}` stands for the owner's projects folder. Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder; if it shows unfilled, use the plugin's install folder: two levels above this skill's folder.

<!-- pr-merges:v1 -->
## PRs for the owner to merge now (D-2026-12-20-merge-list, D-2026-12-23-merge-now-list)
Agents merge their own PRs when they may (pr-watch rule). The owner clicks every PR link he sees, so the list holds only PRs he should merge right now.
- **Which PRs:** a PR goes in only when both are true: (1) only the owner can merge it (the repo's settings or rules need a person, the repo's trust rung says so, the agent's merge was refused or blocked, or the agent has no write access there), and (2) it is ready now: every check on its head commit finished and passed on the current base, no merge conflict, not a draft.
- **Never linked or numbered:** a PR that must stay open, is not ready (a check failing, running or never started, a conflict, a draft), or that the agent merges itself. Fix your own; another chat's not-ready PR is that chat's job.
- **Live check first, every time:** right before each reply, read each PR's live state on GitHub (`gh api repos/<owner>/<repo>/pulls/<n>`: state, merged, mergeable_state; and the check runs on its head commit), never from memory or an earlier reply. Can't read GitHub from here: leave the PR out and say so in one plain line, without a link.
- **Where and how:** at the very end of the reply, just above the Mode line, under `🔀 Merge now`: a bulleted list of links in merge order, one line each, `- [<repo> #<n>](<url>) <what it does, plain words>`. A PR goes before any PR that builds on it (a PR whose base is another PR's branch, a feature PR into an integration branch before that branch's PR to main, a PR another repo's PR needs); otherwise oldest first. Repeat the list in every reply until each is merged or closed.
- **Nothing to merge now:** leave the section out.
- **Enforced:** the ask-guard hook holds a reply that says a PR waits on the owner's merge with no `Merge now` section, and a merge section whose line calls a PR not ready (failing, running, conflict, draft, keep open).
<!-- /pr-merges:v1 -->
