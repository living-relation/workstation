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
| `{{PLUGIN_ROOT}}` | NOT filled by install.ps1. Filled by the rules hook with this plugin's folder, so the one-page rules can name the skills' rule files |
| `{{PROJECT_SLUG}}` | NOT filled by install.ps1. Filled per project during migration: the `active\` folder name, lowercased, every run of non-letters/digits turned into `-` |

| File | Goes to | How |
|---|---|---|
| `rules-page.md` | Claude Code and Cursor sessions, through the plugin's SessionStart hook `hooks/rules-inject.ps1` (and `hooks/rules_fallback.py` without PowerShell) | the one-page rules (marker `rules-page:v1`, D-2026-12-23-one-page-rules), printed at every session start and after each compaction unless the user's own rule file already has the marked block. Under 9,500 characters (tests). Each rule's full text is in a skill's `references/` folder: see "Where each rule went" below. `scripts/gen-rules-copy.py` writes a copy to `skills/concise/references/rules-page.md` for chats that run no hooks (D-2026-12-26-owner-texts-one-home) |
| `working-memory-CLAUDE.md` | `<Projects>\_claude\Claude Projects\Working Memory\CLAUDE.md` | created if missing, else appended if the marker is missing |
| `projects-AGENTS.md` | `<Projects>\AGENTS.md` (the one root guide; install does not create a root `CLAUDE.md`) | created if missing, else only its marked memory + bridge section is appended if the marker is missing. A leftover root `CLAUDE.md` is warned and not edited by install. It does not skip this file. Fold it into `AGENTS.md` (REORGANIZE.md step 5). That fold is not a blocker and not a reason to stop. |
| `MEMORY.md` | `<store>\MEMORY.md` | created only if missing |
| `unassigned-INDEX.md` | `<store>\_unassigned\INDEX.md` | created only if missing |
| `repo-agent-rule.md` | the top of each repo's `AGENTS.md` | pasted by hand during migration, not by install.ps1; adapt the guide / decisions file names per repo. Do not paste it into a `CLAUDE.md`. Existing installs are not refreshed: install only appends a marked block when the marker is missing |
| `project-pointer-line.txt` | one line per project, in that project's `AGENTS.md` | added during migration, not by install.ps1; only `{{PROJECT_SLUG}}` is filled. Do not create a `CLAUDE.md` or `CLAUDE.local.md` for it |


## Where each rule went (D-2026-12-23-one-page-rules)

Until 2026-12-23 these marked blocks were all printed at every session start (about 27,000 characters in three
parts). Now the one page carries a short line for each, most important first, and the full text moved unchanged
(marker and all) to the skill that uses it. No rule was dropped. [held] on the page marks the lines a hook or check
enforces.

| Old block (marker) | Short line on the page | Full text now in |
|---|---|---|
| memory store, no backups, clean-up, named deletes (`shared-memory`, was `claude-global-memory-section.md`; Cursor copy `claude-shared-memory.mdc`, a duplicate, removed) | 4. State, notes and files | `skills/state-closeout/references/memory-store.md` |
| questions (`questions`) | 2. Questions: look first, shape, IDs | `skills/concise/references/questions.md` |
| question cards (`question-cards`) | 1. open questions in full; 2. cards, open-questions record | `skills/concise/references/question-cards.md` |
| plain reporting, Mode line, handoffs, update line, reply shape, artifacts (`plain-reporting`) | 1. Every reply to the owner; 4. artifacts | `skills/concise/references/plain-reporting.md` |
| merge list (`pr-merges`) | 1. Merge now | `skills/pr-closeout/references/pr-merges.md` |
| PR watching, merge when green, branch clean-up, cloud capability (`pr-watch`) | 3. Pull requests and git | `skills/pr-closeout/references/pr-watch.md` |
| plugin problems (`plugin-problems`) | 1. last line | `skills/doctor/references/plugin-problems.md` |
| coordinator duties (`coordinator`) | 5. Coordinator only | `skills/coordinator-kit/references/coordinator.md` |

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
