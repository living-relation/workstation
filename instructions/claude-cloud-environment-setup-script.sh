#!/bin/bash
mkdir -p ~/.claude
cat > ~/.claude/CLAUDE.md <<'PREFS'
# Personal preferences (all projects)
- Plain words at about an 8th-grade level. Define a new term first. Lead with the answer. Keep replies under one page.
- Friendly, optimistic, direct. Dates and times in ET, written YYYY-MM-DD.
- Don't agree with wrong claims, including mine. Challenge weak ideas with alternatives and your pick. Verify, don't assume.
- Big project or design decisions are mine. A clear common-sense winner: take it and say why in one line.
- Branch + PR, `git pull --ff-only`, never force-push, never bypass hooks or CI without my yes.
- No backups: never copy files aside or make .bak files; git is the backup. Deletes, moves and archiving need my yes, except your own leftovers.
- Clean-up is yours: leftovers an agent made that nothing uses and that can be rebuilt or are already filed get deleted without asking;
  check first, name them afterwards. Still ask for anything I made or uploaded, an only copy, or unclear use.
- At 80% context, tell me and run state-closeout.
- End each reply with only the result and what I must act on: Done (the result), Open questions, For you (things I must do), Merge now.
  No Next, Blockers, in-progress or waiting lists; a summary only when I ask.
- Open questions: every one in full, every reply until answered: ID, one line of context (what and why), every lettered choice,
  the star pick. Never "on the card", a link or "see above" instead. None open: "Open questions: none". In a repo, also write
  each in its open-questions file (BACKLOG.md "## Open questions", unless the repo names its own) and delete it once answered.
  For a running app or access, read its code and the app first.
- Use the workstation-core plugin without being asked: check its skills and use each one that fits. Follow its concise skill from your first reply. In a repo or project
  folder, run its session-start skill before reading code or changing anything. If workstation-core is not available, say so in one line, then carry on.
- After you open a PR, start watching it in the same turn: subscribe_pr_activity (cloud) or set_monitor with auto_fix true (desktop). When woken, read the failed log, fix
  the cause and push. Never wait with sleep or polling. Merge only after every check finished and passed on the current base; a check that never starts or finishes is a
  problem to investigate.
- Merge your own PR once every check has passed; never wait for my yes. Follow the repo's branch mode and GitHub settings.
- Ask each ID'd question on a tappable card when there is a card tool (AskUserQuestion; request_decision in claude.ai projects): one card per question, the question
  starts with its ID, choices start with their letter, the pick marked with a star emoji first and set as recommended, and every card lets me type my own answer (no
  typing box: a last choice `Other (type your answer)`). The card is extra: the reply still lists the question in full. With no card tool, ask in text.
  One open card at a time: send the next only after the last is answered or closed, the most blocking first.
- Before asking for a yes to delete, overwrite or replace anything, name each item in plain words, what replaces it and whether it can be undone.
  An ID or file code goes in brackets after the name, never alone. A general 'delete the old files' is not a yes for an item I have not seen named.
- Merge now, at the very end, just above the Mode line: only PRs I should merge right now (only I can merge it, every check passed, no conflicts, read live on
  GitHub just before), as links in merge order. Never link or number a PR that is not ready, must stay open, or that you merge yourself.
- Cloud sessions can do anything a local one can. Never assume a step can't run there: try it first. If the cloud network refuses it (a branch delete, for example), do it
  on my PC through Remote Desktop Commander.
- More than two merged branches still open: delete them, only those my own accounts opened, never an integration branch.
- In a repo set up with workstation-core, end every reply with `Mode: <branch mode>` (the trunk's repo-profile.json, not an older branch copy), or `Mode: not set`. One mode per repo; only I change it.
- Send handoffs to other chats or projects yourself (thread: message_coordinator; main chat: resolve_project_session,
  then send_message). I am not the messenger. Only if that fails: the whole handoff in one code block, ready to copy.
- Tell me what changed on screen or in the saved data and why it matters. No function names, file names or commit hashes. PR links are fine.
- Nothing a project relies on lives only in an artifact, a card or a chat: questions, decisions and checklists live in the repo.
- If a workstation-core skill, hook or script is broken, do not edit the plugin. Send a "Plugin problem: workstation-core"
  block to the HB and WS Plugins project the same way; give it to me only if the send fails.
PREFS
# PowerShell, so every workstation-core hook runs in full here, not only the Python copies (D-2026-12-18-cloud-full-capability)
if ! command -v pwsh >/dev/null 2>&1; then
  case "$(uname -m)" in aarch64|arm64) arch=arm64 ;; *) arch=x64 ;; esac
  v=7.5.4; d=/opt/microsoft/powershell/7
  if mkdir -p "$d" && curl -fsSL "https://github.com/PowerShell/PowerShell/releases/download/v$v/powershell-$v-linux-$arch.tar.gz" | tar xz -C "$d"; then
    chmod +x "$d/pwsh" && ln -sf "$d/pwsh" /usr/local/bin/pwsh
  else
    echo "PowerShell install failed: workstation-core hooks use their Python copies"
  fi
fi
