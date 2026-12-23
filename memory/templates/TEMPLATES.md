# Templates

install.ps1 fills these placeholders at install time. Nothing here holds memory or machine names.

| Placeholder | Filled with |
|---|---|
| `{{USERPROFILE}}` | the user's profile folder (`$env:USERPROFILE`), backslashes |
| `{{USERPROFILE_FWD}}` | same, forward slashes |
| `{{PROJECTS_ROOT}}` | the Projects root (`-ProjectsRoot`, default `%USERPROFILE%\Projects`), backslashes |
| `{{PROJECTS_ROOT_FWD}}` | same, forward slashes |
| `{{CLAUDE_PROJECT_KEY}}` | Claude Code's folder name for the Projects root: the full path with every character that is not a letter or digit turned into `-` |
| `{{USERNAME}}` | the Windows user name (`$env:USERNAME`) |
| `{{DATE}}` | install date, `yyyy-MM-dd` |
| `{{TOOLKIT_PATH}}` | the full path of the toolkit inside the workstation repo clone (`<clone>\<PackageFolder>`, `PackageFolder` in `toolkit.psd1`); the toolkit runs from there |
| `{{TOOLKIT_STATUS}}` | the toolkit status script (`StatusScript` in `toolkit.psd1`) |
| `{{PROJECT_SLUG}}` | NOT filled by install.ps1. Filled per project during migration: the `active\` folder name, lowercased, every run of non-letters/digits turned into `-` |

| File | Goes to | How |
|---|---|---|
| `claude-global-memory-section.md` | Claude Code sessions, through the plugin's SessionStart hook `hooks/rules-inject.ps1` | printed at session start unless `~\.claude\CLAUDE.md` already has the marked block (older installs appended it there). Install no longer writes it to `~\.claude\CLAUDE.md` Its no-backups line now also says to name each item before asking to delete it (D-2026-12-22-name-deletes). |
| `working-memory-CLAUDE.md` | `<Projects>\_claude\Claude Projects\Working Memory\CLAUDE.md` | created if missing, else appended if the marker is missing |
| `projects-AGENTS.md` | `<Projects>\AGENTS.md` (the one root guide; install does not create a root `CLAUDE.md`) | created if missing, else only its marked memory + bridge section is appended if the marker is missing. A leftover root `CLAUDE.md` is warned and not edited by install. It does not skip this file. Fold it into `AGENTS.md` (REORGANIZE.md step 5). That fold is not a blocker and not a reason to stop. |
| `claude-shared-memory.mdc` | Cursor sessions, through the plugin's sessionStart hook `hooks/rules-inject.ps1` (body only) | printed at session start unless a `~\.cursor\rules` file already has the marked block. Install no longer creates `~\.cursor\rules\claude-shared-memory.mdc` |
| `questions.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- questions:v1 -->`. The question-format rule: two-character IDs, lower-case choices, ⭐ on the recommended choice (D-2026-11-25-question-ids, D-2026-11-28-rec-marker); one ID per repo across all chats, and a "not yet" answer leaves the open list (D-2026-12-22-question-id-per-repo). Install does not write it anywhere Each thread asks with its own letter; a clash is re-IDed (D-2026-12-22-thread-letters). |
| `plugin-problems.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- plugin-problems:v1 -->`. Report, don't fix: an agent that finds a problem with this plugin while using it never changes or pushes the plugin; it gives the user a paste block for the "HB and WS Plugins" project (D-2026-12-15-plugin-problems-report); in a claude.ai project the main chat posts every block in full (D-2026-12-22-question-id-per-repo). Install does not write it anywhere |
| `plain-reporting.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- plain-reporting:v1 -->`. Plain reporting, no code jargon: replies, PR summaries, status reports and handoffs for the owner say what changed in the app or system and why it matters, in terms of screens, buttons, who can do what, test vs live server and saved data (D-2026-12-17-plain-reporting). Install does not write it anywhere The last line of every reply in a set-up repo is `Mode: <mode>`, the live mode (the trunk's saved answer wins over an older branch copy); ask-guard holds a wrong one every time and a missing one once (D-2026-12-22-mode-line-guard, D-2026-12-22-live-branch-mode). A reply that asks the owner to pass something to another chat carries the handoff in a code block; ask-guard holds one without it (D-2026-12-22-copy-ready-handoffs). A longer reply ends with the end-of-turn sections (Done, Found, Next, Blockers, Open questions); ask-guard holds one with none once, and a merge wait with no merge list (D-2026-12-22-reply-shape-checks). |
| `pr-watch.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- pr-watch:v1 -->`. Watch every PR you open, right away: desktop `set_monitor` with `auto_fix`, cloud and claude.ai project threads `subscribe_pr_activity`, else check-ins; fix failures, merge when green where the repo allows (D-2026-12-16-pr-watch). Install does not write it anywhere |
| `pr-merges.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (part 3 of 3 in Claude Code; and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- pr-merges:v1 -->`. PRs waiting for the owner's merge: listed under the open questions in merge order, every reply until merged or closed, each read live from GitHub first (D-2026-12-20-merge-list). Install does not write it anywhere |
| `question-cards.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (part 3 of 3 in Claude Code; and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- question-cards:v1 -->`. Question cards: every ID'd question to the owner goes on a tappable card where a card tool exists (`request_decision`, `AskUserQuestion`, Cursor `AskQuestion`), one card per question, ⭐ pick recommended, a typing option on every card; text is the fallback (D-2026-12-21-question-cards). Install does not write it anywhere One open card at a time (D-2026-12-22-one-card-at-a-time); a delete question names each item in plain words (D-2026-12-22-name-deletes). |
| `coordinator.md` | Claude Code and Cursor sessions through `hooks/rules-inject.ps1` (part 3 of 3 in Claude Code; and `hooks/rules_fallback.py` without PowerShell) | printed at session start unless the user's rule file already has `<!-- coordinator:v1 -->`. Coordinator duties for a claude.ai project's main chat or a chat the owner made coordinator (threads skip it): load the coordinator-kit skill first, brief threads with branch mode and question letter, check each thread report, send misses back, keep threads moving; `hooks/coordinator-guard.py` enforces what a hook can see (D-2026-12-22-coordinator-duties). Install does not write it anywhere |
| `MEMORY.md` | `<store>\MEMORY.md` | created only if missing |
| `unassigned-INDEX.md` | `<store>\_unassigned\INDEX.md` | created only if missing |
| `repo-agent-rule.md` | the top of each repo's `AGENTS.md` | pasted by hand during migration, not by install.ps1; adapt the guide / decisions file names per repo. Do not paste it into a `CLAUDE.md`. Existing installs are not refreshed: install only appends a marked block when the marker is missing |
| `project-pointer-line.txt` | one line per project, in that project's `AGENTS.md` | added during migration, not by install.ps1; only `{{PROJECT_SLUG}}` is filled. Do not create a `CLAUDE.md` or `CLAUDE.local.md` for it |

The project pointer line uses `<Projects>\_claude\Claude Projects\Working Memory\memory\<slug>\INDEX.md`.
`<Projects>` stays written that way (it is the Projects root from install, not a filled placeholder). Only
`{{PROJECT_SLUG}}` is filled. The line does not use `~\.claude\working-memory`. Install does not create that
junction. A leftover from an older Claude chat setup is harmless.

The Claude instruction texts (the account Instructions, Project instructions, Project memory and Code Personal instructions) are not
templates: they are in the package's `instructions\` folder, have no placeholders, and are pasted by hand once
per account (MIGRATION.md step f). They must never hold `{{PROJECTS_ROOT}}`, `{{USERPROFILE}}` or `{{USERNAME}}`.
Since 2026-11-22 live project state (STATE, BACKLOG, archives) lives in each repo; local Working Memory keeps notes only (preferences, machine facts, gotchas) for Claude Code and Cursor. Account Memory is a separate allowed store and is not synced. These texts must not point at `~\.claude\working-memory`.

Toolkit files have no placeholders and are not copied: they run straight from the package folder named
`PackageFolder` in `toolkit.psd1` inside the workstation repo clone. install.ps1 writes
`%LOCALAPPDATA%\<StateFolder>\<ConfigFile>` (the Projects root) for them; their runtime files go there too.
`toolkit.psd1` is the one place that names the toolkit folder, its scripts and its shortcuts; install.ps1,
uninstall.ps1 and preflight.ps1 all read it.

Marker: `<!-- shared-memory:v1 -->` ... `<!-- /shared-memory:v1 -->`. install.ps1 records in the manifest each section it creates or appends; uninstall.ps1 removes the text between the
markers only for those. A marked section that was already there (or marked by hand) is never removed.
