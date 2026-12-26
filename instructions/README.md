# Instructions to paste by hand

Texts pasted by hand, once per account or per environment. They hold no PC paths and no memory paths.
install.ps1 never edits them and cannot check them on disk (checked against the Claude docs 2026-12-10).
Each text goes in ONE place, because each place is for something different:

| File | Paste into | Applies to |
|---|---|---|
| `instructions-for-claude.md` | Claude (claude.ai or desktop) > Settings > Your Claude > **Instructions**. Do it on each account (personal and work). | every chat on that account: how to talk, honesty, and where the working rules are |
| `claude-project-instructions.md` | A Project > Settings > General > **Project instructions** (16,000 characters). Every new thread reads it. | that project only: where the working rules are, then that project's own rules |
| `claude-project-memory.md` | A Project > Settings > Memory > **Initial goal** (8,000 characters). Fill in the `<>` parts. | that project only: its goal, repos, key decisions. Auto memory below it fills itself while you work. |
| `claude-code-user-claude-md.md` | Claude desktop > Settings > Code > **Personal instructions** (local to the PC, so do it on each PC). It is the file `~/.claude/CLAUDE.md`. | Claude Code on that PC, all projects |
| `claude-cloud-environment-setup-script.sh` | A cloud environment > **Setup script** (your own environment, not a shared one) | Claude Code cloud sessions: the script writes `~/.claude/CLAUDE.md` there |
| `cursor-user-rules.md` | Cursor > Settings > Rules > **User Rules** | every Cursor Agent chat |

What goes in Project memory and what does not:
- Goes in: the project's goal and what done looks like, which repos it uses, the few key decisions, what is out of scope, where the live state is.
- Stays out: working rules (those go in Project instructions), live status or task lists (those live in the repo's `STATE.md` and `BACKLOG.md`), secrets, anything a PC-specific path would break.
- Auto memory is notes Claude writes itself while it works in the project. You can edit it by hand any time.

All the texts hold no personal names or PC paths (the plugin name, workstation-core, is allowed), so they work on any computer and both accounts. The Projects folder is found by the plugin, not written into the texts.

**The working rules are not in these texts (D-2026-12-26-owner-texts-one-home).** They live once, on the plugin's one page (`memory/templates/rules-page.md`), so a changed rule reaches every chat with the next plugin update and nothing has to be pasted again. Each text only says: use workstation-core, and if its page of rules is not in this chat, read it from the concise skill, else from GitHub. What stays in a text is what the plugin can't do: how to talk in a chat that loads no page, and lines about one PC, one account or one project. A new working rule goes on the page or in a skill, never in a text; `scripts/test_paste_texts.py` fails when a text grows or repeats one.

Where the page loads by itself (checked 2026-12-26):

| Where | Skills | Hooks, so the page | What the text is for |
|---|---|---|---|
| Claude Code on a PC, cloud sessions | yes | yes | nothing more than a fallback |
| claude.ai project main chat and threads | yes | yes (seen in both) | the same |
| Plain claude.ai chat: web, phone, desktop Chat | yes | **no** (claude.com/docs/plugins/platform-support: hooks are ignored in chat) | sends Claude to the copy in the concise skill |
| Cursor editor | yes | wired, not proven | sends the agent to the page |
| Cursor command line, Cursor worker | yes | **no** | the same |
| Cursor cloud, web, phone | **no** | **no** | loads the plugin from GitHub first |

An owner's private lines (account names, tokens' variable names, another tool's lock) are added to the pasted copy only: this repo is public.

Why this split (Claude docs, checked 2026-12-10):
- Account Instructions apply to all chats; Project instructions apply only inside that Project (help center, "personalization features").
- Claude Code reads CLAUDE.md files. `~/.claude/CLAUDE.md` is your personal file for every project; a repo's `CLAUDE.md` or `AGENTS.md` is that repo's shared rules (code.claude.com, "How Claude remembers your project"). Keep each file under about 200 lines.
- The docs do not say that account Instructions reach Claude Code, so the Claude Code text stands on its own.
- A cloud environment has no instructions box. It holds network access, environment variables and a setup script. A cloud session does not load your PC's `~/.claude/CLAUDE.md`, so the setup script writes a short one (code.claude.com, "Configure cloud environments").
- Memory rules and the question format reach Claude Code through the plugin's SessionStart hook, and repo rules come from each repo's `AGENTS.md`, so those are not repeated in any text.

How:
1. Open the file in a text editor (Notepad is fine), select all, copy.
2. Paste it into the place named above, replacing what is there, and save.
3. `scripts/paste-instructions.ps1` (run at the end of install.ps1) does the copy and open for you, one file at a time.
4. After each text it asks "Pasted? Enter = yes, s = skip" and remembers your yes on this PC. When a plugin update changes a text, the next session on each PC names the changed texts and offers to open just those (`-Only <names>`), to record them as already done on another PC (`-Ack <names>`), or to remind you in 24 hours (`-Snooze`) (D-2026-12-17-paste-prompt).

## Setup checklist
`scripts/paste-instructions.ps1` prints this list after the last paste (and with `-WhatIf`).
<!-- setup-checklist -->
- Both claude.ai accounts: turn on Sync automatically for the workstation-plugins marketplace (claude.ai/customize/plugins).
- Both accounts: paste instructions-for-claude.md into Settings > Your Claude > Instructions.
- Each Code project: paste claude-project-instructions.md into Settings > General > Project instructions, and pick the cloud environment under Settings > Environment (a thread uses a default one until you do).
- Each cloud environment you own: paste claude-cloud-environment-setup-script.sh into Setup script. The Setup script box takes at most 100 lines of 200 bytes, plain text, no emoji.
- Each PC: paste claude-code-user-claude-md.md into Settings > Code > Personal instructions. Cursor: paste cursor-user-rules.md into User Rules.
- Another PC: nothing to install for the plugin. Sign Claude Code in to an account that has workstation-core on (claude.ai sync is the only plugin channel); run PC setup there with the pc-setup skill or the INSTALL.md one-liner (no clone needed).
- 30-second test, in a new chat, a project thread and a cloud session: ask "Quote any instruction text you were given that is marked shared-memory:v1 or questions:v1, and list the workstation-core skills you can see. If none, say none. Do not search files." Text quoted = hooks ran. Skills listed but no text = the plugin loads but its hooks did not. None = the plugin is not loaded.
<!-- /setup-checklist -->

## Memory split (verified 2026-11-03, personal account)

Claude desktop Store app **4.4212.0.0** no longer writes memory to local files. A "remember" in chat saved a
topic to account **online Memory** (Settings > Your Claude > Memory) and changed no local folder.

- **Claude Code file store** (`<Projects>\_claude\Claude Projects\Working Memory\memory\`) holds notes
  only (preferences, machine facts, gotchas). Since 2026-11-22 the repo holds the router `AGENTS.md`, SPEC,
  DECISIONS, rules, data and live state (`STATE.md`, `STATE-<slug>.md`, `BACKLOG.md`, `archives/`). Claude Code reaches the store
  through the `autoMemoryDirectory` junction. The guard hook keeps that junction.
- **Claude online Memory** is account-level facts about the user. It is separate and not synced with the file store.
- The **work account** is very likely the same and is **unverified**.

install.ps1 does not create or check `%USERPROFILE%\.claude\working-memory`. A leftover link is harmless; leave it.
Old local chat notes are stranded: copy the ones worth keeping into the Claude Code store, or use the
app's **Import memory** button to bring them into online Memory.

`cursor-user-rules.md` holds behavior only: no memory paths (Cursor gets the memory rule from the workstation-core
plugin's sessionStart hook `hooks/rules-inject.ps1` as part of the one-page rules, or an older `claude-shared-memory.mdc` an earlier install wrote into `~/.cursor/rules`) and no repo rules beyond pointing at each repo's `AGENTS.md`. Cursor stores User Rules in the account, not on disk, so install.ps1
cannot check them.

`repo-rules.mdc` is the Cursor user-rule version of the repo-rules section (copy to `~/.cursor/rules/`).

`state-sot.mdc` is a one-line alwaysApply Cursor rule: read and keep current the project's state and source of truth (copy to `~/.cursor/rules/`).

The paste texts do not ask the agent to check for a `rules-inject:` header (D-2026-12-03-no-paste-header-check). A failed hook still says so itself (D-2026-11-24-hook-loud-fail).
