# Decisions

Append only. A change is a new entry that names the one it supersedes. Newest at the bottom.

Start with `SHORT-DECISION-LIST.md` (one line per decision), then read here, in full, each entry your work touches. An
entry that is fully replaced, or that only records finished one-off work, moves word for word to
`archives/DECISIONS-<date>.md` (D-2026-12-23-decision-archive); the short list says which.

## D-2026-11-22-state-in-repo: live state lives in each repo
- **Status:** accepted, 2026-11-22 (Dan)
- **Source:** Claude Code cloud chat session_01LBrZysuHzUuaj22cwXLigG; confirmed in Dan's Grok Bot chat answers G, H, I, J, K, L, N (2026-11-22/23).
- **Context:** the PR #90 tier rule (2026-11-18) put live state in the PC memory store. Cloud and phone sessions could not reach it, a new coordinator session could not see worker state, and state drifted between the store and the repos.
- **Decision:**
  - All live state lives in each repo, at the worktree root: `STATE.md` (the trunk's, coordinator only), `STATE-<slug>.md` (one per branch, committed on that branch), `BACKLOG.md` (append only) and `archives/`. The PC memory store keeps notes only (preferences, machine facts, gotchas) and can be rebuilt.
  - pr-closeout's final step runs `git mv STATE-<slug>.md archives/STATE-<slug>-<date>.md` as the PR's last commit before merge ("archive the state file"). The `state-files-gate` CI check (block mode) fails a PR into main when any top-level `STATE-*.md` exists outside `archives/`.
  - The coordinator reads worker state with `state_manager.py branches`: `git fetch --prune`, then `git show origin/<branch>:STATE-<slug>.md`, plus each local `git worktree list` path for unpushed work.
  - No HANDOFF/handoffs files; STATE-<slug> is the handoff.
  - State is committed as written (all repos are public; gitleaks still runs). No secrets in state files.
  - Workstation core supersedes all: a repo whose state does not match the template migrates to it with no content deleted (overflow goes to `BACKLOG.md` or `archives/`), and its pointers are updated. Store state copies move to the store's `_archive\` after they are copied into the repo (never deleted).
- **Rejected:** keeping live state in the memory store (PR #90 tier rule); per-branch state left untracked in the worktree; deleting archived branch state.
- **Supersedes:** the 2026-11-18 tier rule (PR #90, "live state in the memory store project folder").
- **Reopen if:** a repo must hold state that cannot be public, or the CI gate blocks real merges it should not.

## D-2026-11-23-claude-code-catalog: Claude Code installs workstation-core from the repo catalog
- **Status:** accepted, 2026-11-23 (Dan); part superseded by D-2026-11-24-install-runs-catalog (install runs the commands); Claude Code part superseded by D-2026-12-18-one-plugin-channel (claude.ai sync is the only channel)
- **Source:** Dan's Grok Bot chat answers Y and Z (2026-11-23 ET).
- **Context:** the claude.ai synced copy in Claude Code did not refresh after merges (DansPC stayed on the 2026-11-21 copy after Check for updates, a full restart and `claude plugin update workstation-core@synced`, which Claude Code refuses for synced plugins). The work PC had no synced copy at all. So Claude Code never got `hooks/rules-inject.ps1`.
- **Decision:**
  - Claude Code gets workstation-core from this repo's `workstation-plugins` catalog: `claude plugin marketplace add living-relation/workstation`, then `claude plugin install workstation-core@workstation-plugins`. Refresh later with `claude plugin marketplace update workstation-plugins`, then `claude plugin update workstation-core@workstation-plugins`.
  - That copy takes precedence over the claude.ai synced copy of the same name; Claude Code lists the synced one as not loaded. Nothing needs disabling.
  - Claude desktop, Cowork and chat still get the plugin from claude.ai (Sync automatically on). The Cursor copy is unchanged (`install-plugins.ps1`).
  - The commands are in INSTALL.md and README.md, one per block. No script runs them; `install-plugins.ps1` only points to them.
- **Rejected:** claude.ai as the only Claude Code route (it went stale); having install scripts run the commands.
- **Supersedes:** the 2026-11-19 "Claude install is claude.ai only" rule (BACKLOG.md, 2026-11-19 entry), for Claude Code only.
- **Reopen if:** the claude.ai sync reliably refreshes Claude Code's copy, or the two copies stop resolving by precedence.

## D-2026-11-24-hook-loud-fail: a failed rules hook says so
- **Status:** accepted, 2026-11-24 (Dan); run-ps.sh bullet superseded by D-2026-11-24-no-powershell-quiet; paste-text bullet superseded by D-2026-12-03-no-paste-header-check
- **Source:** Dan approved the loud-fail and SubagentStart items in the Grok Bot chat that opened this change.
- **Context:** `rules-inject.ps1` and `state-inject.ps1` exited 0 with no output on any error, and `run-ps.sh` did the same when PowerShell was missing. A session could start with no memory-store or lock rules and no sign that they were missing. Claude Code `SessionStart` `additionalContext` also does not reach a Task-tool subagent.
- **Decision:**
  - An unexpected error in those two hooks exits 0 and prints a loud fail. Claude Code gets `systemMessage` (shown to the user) and `hookSpecificOutput.additionalContext` (`https://code.claude.com/docs/en/hooks`). The context tells the agent to open its reply with `WORKSTATION RULES NOT LOADED: <reason>`. Cursor `sessionStart` cannot show a user message, so the same instruction goes in `additional_context` only (`https://cursor.com/docs/hooks`).
  - `run-ps.sh` prints that same Claude JSON when `powershell` and `pwsh` are both missing. `hookEventName` comes from the payload.
  - Expected skips stay quiet: no projects root, nothing to add, not a git repo, repo not migrated, no state file.
  - Claude Code `SubagentStart` (`hooks/subagent-rules.ps1`, no matcher) gives each subagent a short form of the existing memory-store rules and the harness.design lock rule. Output is `hookSpecificOutput.hookEventName` `SubagentStart` plus `additionalContext` (`https://code.claude.com/docs/en/hooks`, SubagentStart).
  - Cursor stays unwired. Its `subagentStart` output is only `permission` `allow` or `deny` (`https://cursor.com/docs/hooks`).
  - The two paste texts say to speak first if a `rules-inject:` header is missing. No other new rule.
- **Rejected:** staying silent on hook errors; a Cursor subagent hook (it cannot carry the rules); blocking the session (these events cannot block).
- **Supersedes:** none.
- **Reopen if:** Cursor's `subagentStart` grows an `additional_context` field, or Claude Code starts passing `SessionStart` context into Task-tool subagents.

## D-2026-11-24-install-runs-catalog: install runs the catalog commands; no npm and no local MCP
- **Status:** accepted, 2026-11-24 (Dan); catalog install commands superseded 2026-12-18 by D-2026-12-18-one-plugin-channel (the paste helper, the setup guide and "no npm, no local MCP" still hold)
- **Source:** Dan's approval of items AL, AK, AM, and AQ (2026-11-24).
- **Context:** D-2026-11-23-claude-code-catalog put the Claude Code catalog commands in the docs and rejected having install scripts run them. PC setup also depended on an agent freely reading SETUP-PROMPT.txt. A local npm package or MCP server was considered as another way to ship the same tools.
- **Decision:**
  - `install.ps1` runs `claude plugin marketplace add living-relation/workstation`, then `claude plugin install workstation-core@workstation-plugins`. `install.cmd` starts `install.ps1`, so it runs them too. If the claude CLI is missing, those two commands are skipped and the install continues. Nothing is uninstalled or disabled. Refresh and update stay manual, one command per block, in INSTALL.md and README.md.
  - At the end of a real install, a paste helper does one instruction file at a time: copy it to the clipboard, open it in Sublime Text (`C:\Program Files\Sublime Text\subl.exe`, or notepad if that program is missing), print where to paste, and wait for Enter. Places: Claude Desktop > Settings > General > Instructions for Claude (`instructions/instructions-for-claude.md`); Cowork Global instructions (`instructions/cowork-global-instructions.md`) only if that box exists; Cursor Settings > Rules > User Rules (`instructions/cursor-user-rules.md`). `-Quiet` skips the helper.
  - PC setup is a printed guide with numbered phases (`scripts/setup_guide.py`). SETUP-PROMPT.txt is only a pointer to that script. `scripts/setup_verify.py` fails when a phase was missed. Per-repo setup lives in state-init: the agent scans the repo, proposes which of code, CAD, docs, and harness it stores, asks only the unclear items, and saves the answers in committed `repo-profile.json`. A rerun uses that file.
  - No npm package and no local MCP server for now. The tools are Windows-only PowerShell. The plugins already ship through the Claude catalog and the Cursor copy. MCP tools are model-optional, so they do not replace the start-of-chat rules.
- **Rejected:** leaving the catalog commands as docs-only (the rejected line in D-2026-11-23-claude-code-catalog); an npm package; a local MCP server.
- **Supersedes:** the "No script runs them" decision and the "Rejected: having install scripts run the commands" line of D-2026-11-23-claude-code-catalog. The rest of that entry stays.
- **Reopen if:** Claude Code's catalog install must stay manual, or a non-Windows host needs these tools as an npm package or a local MCP server.

## D-2026-11-23-health-indicators: health check marks running, stopped and plugin versions
- **Status:** accepted, 2026-11-23 (Dan); Cursor copy bullet superseded by D-2026-12-15-cursor-copy-full-compare
- **Source:** Dan's Grok Bot chat answers AA-AH and AO (2026-11-23 ET, "reask").
- **Context:** the health check printed `[ OK ]` for a stopped Desktop Commander remote and a stopped Cursor worker, missed a worker that died right after Start ("Authentication required for worker mode"), missed the worker the Cursor app starts by itself, said nothing about which workstation-core version each app had, and passed the Claude Code lock check on any stray `rules-inject.ps1` under `.claude\plugins`. The lock-script loop also ran `status -Name h` twice.
- **Decision:**
  - Marks: `[ OK ]` checked and fine, `[ RUN ]` running, `[STOP]` off (normal for a manual tool), `[ -- ]` not checked or info only, `[WARN]` / `[FAIL]` needs a fix.
  - Desktop Commander: 0 copies STOP, 1 healthy RUN, 1 stale or extra copies WARN.
  - Cursor worker: STOP or RUN for workers Start started; RUN for the Cursor app's own worker (never stopped by Stop, command line never printed); FAIL for a worker Start recorded that exited with an error since the last boot; WARN when the Cursor app restarts its own worker at app launch (`<worker>.restart.json`). The startup line only claims sign-in and reboot.
  - Start Cursor worker waits up to 8 s and fails (exit 1, error line, `agent login` advice) when the worker exits right away.
  - Plugins section: Claude Code catalog copy vs this clone's `origin/main` (WARN when behind, with the two update commands); Cursor copy vs this clone's tracked plugin files; the claude.ai synced copy is info only (a script cannot see the website). A synced copy turned off in Claude Code still counts as on claude.ai.
  - The Claude Code lock check passes on the hook only from the enabled `workstation-core@workstation-plugins` record in `installed_plugins.json`. The lock script check passes on exit 0 only, once.
- **Rejected:** `[ OK ]` for stopped manual tools; printing worker command lines (they carry a key); narrowing the plugin to fewer files (AR, not approved).
- **Supersedes:** none.
- **Reopen if:** Claude Code changes the `installed_plugins.json` layout, or the Cursor app stops keeping `<worker>.restart.json`.

## D-2026-11-24-no-powershell-quiet: no PowerShell means no Stop output and a once-only warning
- **Status:** accepted, 2026-11-24 (Dan)
- **Source:** Dan's bug report in the Grok Bot chat, 2026-11-23 9:25 PM ET: a Linux cloud Claude Code session looped on Stop.
- **Context:** with `powershell` and `pwsh` both missing, `run-ps.sh` printed the loud fail for every hook event, Stop included, so the "open your reply with" instruction came back after every reply.
- **Decision:**
  - Without PowerShell, `run-ps.sh` prints nothing for any event other than `SessionStart` and `SubagentStart`.
  - On those two events, `rules-inject`, `state-inject` and `subagent-rules` run `hooks/rules_fallback.py` (python3, else python), which prints the same rules or state text.
  - If Python is missing or the fallback fails, the loud fail prints at most once per session and event (marker file in `${TMPDIR:-/tmp}` keyed by `session_id`).
- **Rejected:** keeping the loud fail on every event; a separate POSIX sh copy of the rules text (it would drift from the templates).
- **Supersedes:** the `run-ps.sh` bullet of D-2026-11-24-hook-loud-fail. The rest of that entry stands.
- **Reopen if:** Claude Code cloud sessions ship PowerShell, or Python goes missing from them.

## D-2026-11-23-read-when-code-index: role table says when to read each file; generated code index
- **Status:** accepted, 2026-11-23 (Dan)
- **Source:** Dan's Grok Bot chat answer AN (2026-11-23 ET, "reask").
- **Context:** agents read every doc at session start or searched the tree to find which script does what. The router role table said where each file is, not when it is needed.
- **Decision:**
  - The router role table (this repo's `AGENTS.md`, and the state-init template) has a "Read when" column.
  - `CODE-INDEX.md` is generated by `scripts/gen-code-index.py` from `git ls-files`: one line per tracked script (tests and `archives/` left out) with its first comment line. Never edited by hand. The `code-index` CI check runs `--check` and fails when it is out of date. Both are in `automation.yml`.
- **Rejected:** a hand-kept code map (it drifts); narrowing the plugin to fewer files (AR, not approved).
- **Supersedes:** none.
- **Reopen if:** the index gets too long to be useful, or the CI check blocks unrelated PRs often.

## D-2026-11-23-workstation-repo-tests: full suite on Windows and Linux, this repo only
- **Status:** accepted, 2026-11-23 (Dan)
- **Source:** Dan's Grok Bot answers t1390s6026 (fix the installer test leak), t1391u (catch failures before a last-minute PR), t1391s6035 (save the full-suite-before-PR rule), and t1392u (workstation PRs only, not repos that only use workstation).
- **Context:** `scripts/test_install_catalog.py` (from #120) ran the paste helper unsealed. On Linux CI that only asserted "Sublime Text and notepad were not found," so the test passed. On DansPC it opened Sublime Text and wrote the real clipboard. Python tests were only partly run in CI, and only on Ubuntu, so Windows-only failures were missed until after the fact.
- **Decision:**
  - Before opening a PR in `living-relation/workstation`, run the full Python test suite and the PowerShell/launcher tests on Linux and on Windows.
  - This repo's `.github/workflows/repo-tests.yml` runs that suite on `ubuntu-latest` and `windows-latest`, and fails if the paste helper writes a real clipboard or opens an editor. The helper is sealed by `WORKSTATION_PASTE_HOOK_DIR` (logs only; no `Set-Clipboard` / `Start-Process` / `subl` / notepad / `clip.exe` / `pbcopy` / `xclip`). Under CI or pytest, a missing hook directory is a hard refusal.
  - This job, runner, and rule apply only to this repo. Do not copy them into state-init, git-checker templates, the plugin install path, or repos that only use workstation.
- **Rejected:** applying the Windows CI job or the full-suite-before-PR rule to every repo that uses workstation.
- **Supersedes:** none.
- **Reopen if:** a consumer repo needs its own Windows suite (add it there, do not reuse this workflow as a template).

## D-2026-11-24-no-fusion-mcp: no Fusion MCP and no Fusion add-ins in this repo
- **Status:** accepted, 2026-11-24 (Dan); "nothing is scheduled" wording superseded by D-2026-11-28-maintenance-auto-prune
- **Source:** Dan's Grok Bot message t1401u (2026-11-24 ET): "the fusion MCP isn't need to be in the workstation or handbuilt any more. not using it anymore. just keep all fusion specific add ins out of it because they really need to be up to the user"
- **Context:** D-2026-11-24-fusion-desktop-lock named the Fusion Desktop MCP (`127.0.0.1:27182`) and the Fusion Compute and Data MCP servers in the lock rule, the paste files, the hooks and the app-locks template. Dan no longer uses any Fusion MCP.
- **Decision:**
  - The Fusion Desktop lock stays (`app-lock.ps1 -Name fusion-desktop`, same commands and stale rule). It now covers using local Fusion Desktop: running a script in the Fusion app, or driving or clicking the app. No rule, template, hook, paste file or doc here names a Fusion MCP server.
  - Fusion add-ins are up to the user; this repo carries none and gives no add-in rules.
  - `install.ps1` replaces an older `Local Fusion Desktop` line that names the MCP with the template's line in an `<!-- app-locks:v1 -->` block, and still drops the retired `Fusion work uses Autodesk's official` line. Nothing is scheduled.
  - Repo only: no live PC config (Claude, Cursor or MCP registrations) is changed by this decision.
- **Rejected:** dropping the Fusion Desktop lock with the MCP (agents still use Fusion Desktop).
- **Supersedes:** the Fusion MCP parts of D-2026-11-24-fusion-desktop-lock (its built-in MCP wording, "Fusion Compute and Fusion Data MCP need no lock", and its Reopen-if line).
- **Reopen if:** Dan starts using a Fusion MCP again.

## D-2026-11-25-question-ids: two-character question IDs, listed by ID only
- **Status:** accepted, 2026-11-25 (Dan); (rec) wording superseded by D-2026-11-28-rec-marker
- **Source:** Dan in a claude.ai coordinator chat (2026-11-24/25): question IDs are one letter and one digit; "All questions must be one letter and number question id. Not numbered also."; "Moving forward if there's only one 'real' choice to move project forward, use your recommendation. No reason to ask me everything"; B2a: put the rule in workstation-core as its own PR.
- **Context:** coordinator-kit only said IDs come from `Question_Counter`; counters had grown past 2 characters (H55), and the end-of-turn line in the paste files asked for a numbered list, so questions got both a number and an ID.
- **Decision:**
  - A question ID is one capital letter and one digit (A1 to A9, then B1, ...); choices are one lower-case letter with a recommendation.
  - Questions are listed by ID only, never as a numbered list (coordinator-kit, `instructions/instructions-for-claude.md`, `instructions/cursor-user-rules.md`, repo-cleanup's fallback).
  - When only one choice really moves the work forward, the agent takes its recommendation and says so instead of asking.
- **Rejected:** keeping the rule per repo only.
- **Supersedes:** the "numbered list" wording of the end-of-turn line.
- **Reopen if:** more than 26 x 9 open questions are ever needed in one counter.

## D-2026-11-26-hooks-in-plugin: the three workstation hooks ship in the workstation-core plugin
- **Status:** accepted, 2026-11-26 (Dan); pluginConfigs part superseded by D-2026-11-26-no-third-party-installs
- **Source:** Dan's Grok Bot chat answers t1414u ("Yes", move the hooks into the plugin) and t1416u ("They work. Put them in the package"), 2026-11-26 ET.
- **Context:** `install.ps1` copied memory-link-guard, context-guard and pr-closeout-nudge into `~\.claude\hooks`, wired them (and a context-guard `statusLine`) in `~\.claude\settings.json`, and copied `handoff-at-80.py` into `~\.cursor\hooks` with `~\.cursor\hooks.json` entries and an `armed` flag. A plugin user who never ran install got none of them.
- **Decision:**
  - `hooks/hooks.json` runs memory-link-guard (SessionStart, PreToolUse `Write|Edit`), context-guard (Stop, PreCompact) and pr-closeout-nudge (PostToolUse) with `-FromPlugin`. `hooks/cursor-hooks.json` runs memory-link-guard, pr-closeout-nudge and `handoff/cursor/run-handoff-at-80.ps1` (preCompact, stop).
  - `install.ps1` copies no hook files and writes no hook entries, no `statusLine`, no `~\.cursor\hooks.json` and no armed flag. It still sets `autoMemoryDirectory` (not when that folder is a real folder holding notes) and `pluginConfigs`. It no longer writes `memory-link-guard.config.json`; the guard finds the store through the junction target, and an existing config is still read.
  - A plugin copy stays quiet for an event while the user's settings (or `~\.cursor\hooks.json`) still wire an older installed copy of the same script for that event, so nothing runs twice. Older copies stay until the owner says to remove them; `uninstall.ps1` still removes what an older install recorded.
  - A plugin cannot set a `statusLine`, so context-guard stop mode reads the transcript's last `usage` when no statusline file exists. The compaction point is `CLAUDE_CODE_AUTO_COMPACT_WINDOW` or `autoCompactWindow`, else 200K (1M once usage passes 200K; unverified on 1M-context models).
  - In plugin mode memory-link-guard does nothing on a PC with no memory setup (no `WORKSTATION_MEMORY_STORE`, no guard config, no `autoMemoryDirectory`). The Cursor handoff is armed by default from the plugin; the file `~\.cursor\hooks\state\handoff-at-80\disarmed` turns it off.
- **Rejected:** keeping install-time copies; installing a `statusLine` from the plugin (not supported); removing the existing PC copies in this change.
- **Supersedes:** install.ps1 steps 5 (guard script and config), 6c (hook copies), 7 (hook and statusLine wiring) and 7b (Cursor hooks.json and armed flag).
- **Reopen if:** a client runs plugin hooks differently from its docs (Cowork, Cursor My Machines workers), or the transcript usage reading proves wrong on a 1M-context model.

## D-2026-11-26-no-third-party-installs: workstation installs only workstation-core items
- **Status:** accepted, 2026-11-26 (Dan); amended 2026-11-26 (Dan): our own Desktop Commander remote scripts and shortcuts stay; Desktop Commander shortcut count superseded by D-2026-11-30-dc-account-shortcuts
- **Source:** Dan's Grok Bot chat, 2026-11-26 ET: "Any plugins that are not managed by us are none of our business and should not be included in an install... The only things we should install are those items related to the workstation core repo package"; card answer t1416s6192 ("Remove claude/, Desktop Commander and the CLAUDE.md+AGENTS.md setting from workstation"); amendment t1417u ("I want the shortcuts we made because we made them").
- **Context:** `install.ps1` step 7c ran `claude/claude-setup.ps1`, which merged 6 MCP servers from `claude/mcp-servers.json` into `~\.claude.json` (prompting for API keys) and installed the official-marketplace plugins listed in `claude/plugins.json`. The toolkit also ships our own Desktop Commander phone-remote scripts, shortcuts and health checks (they run `npx @wonderwhy-er/desktop-commander@latest remote` only when Start is clicked; install never installed Desktop Commander), and install set `pluginConfigs` (Project instructions = claude-md-and-agents-md) in `~\.claude\settings.json`. The `claude/` items and `pluginConfigs` are not workstation-core items.
- **Decision:**
  - `install.ps1` installs only workstation-core items. It adds no MCP servers, installs no other Claude Code plugins and does not set `pluginConfigs`. Which plugins and MCP servers a PC has is the user's choice.
  - Removed from the repo: `claude/` (`mcp-servers.json`, `plugins.json`, `claude-setup.ps1` and its test), the Desktop Commander version pin in `workstation.lock.yaml` (a third-party pin nothing read; Start uses `@latest`), and the `pluginConfigs` code in install, preflight and the Health check.
  - Nothing already installed is removed. `uninstall.ps1` lists MCP servers, plugins and `pluginConfigs` an older install recorded and leaves them as they are. No cleanup step is added.
  - Our own Desktop Commander tooling stays (amendment): `workstation/desktop-commander-remote/` (Start, Stop, status, lib, test), the 3 manual shortcuts in `toolkit.psd1`, the retired Startup-link cleanup, and the Desktop Commander sections in the Health check, orphan tool, `cleanup-legacy.ps1` and `ownership-notes.ps1`. The `windows-mcp` entry in `workstation.lock.yaml` (listed only, never installed) also stays.
- **Rejected:** keeping a curated MCP server and plugin list; removing our own Desktop Commander shortcuts and scripts (first version of this entry; Dan reversed it); removing what older installs added (that stays the user's call).
- **Supersedes:** the 2026-10-29 rule (BACKLOG.md, 2026-10-29) that install makes Claude Code MCP connectors and official-marketplace plugins match `claude\mcp-servers.json` and `claude\plugins.json`; the `pluginConfigs` part of D-2026-11-26-hooks-in-plugin (install no longer sets Project instructions to claude-md-and-agents-md).
- **Reopen if:** workstation-core itself needs an MCP server or another plugin to work.

## D-2026-11-27-agents-pointer-claude-md: a pure `@AGENTS.md` CLAUDE.md is allowed
- **Status:** accepted, 2026-11-27 (Dan)
- **Source:** Dan's choice in the ST185 Link ECU Config project session, 2026-11-27: add an exception for files a repo keeps on purpose by decision.
- **Context:** the SessionStart hook `hooks/agents-md-only-warn.ps1` warned on every CLAUDE file, and session-start and repo-cleanup said to fold and delete every one. A project repo keeps a one-line root `CLAUDE.md` whose only content is `@AGENTS.md`, by its own decision, so Claude Code loads the `AGENTS.md` router (install no longer sets Project instructions, D-2026-11-26-no-third-party-installs). The hook flagged it every session.
- **Decision:**
  - A `CLAUDE.md` or `.claude/CLAUDE.md` whose whole content, ignoring whitespace, is exactly `@AGENTS.md` is an import pointer that adds no rules. The hook does not warn on it, and session-start and repo-cleanup leave it alone when a repo decision keeps it.
  - `CLAUDE.local.md` is never exempt. A CLAUDE file with any other content still warns and is still folded and deleted.
  - The `no-claude-md` CI job and `scripts/check_no_claude_md.py` stay as they are: they guard only this repo, which has no such pointer.
- **Rejected:** a per-repo allow list file; exempting any CLAUDE file a repo names in its decisions (too wide, the hook cannot read decisions).
- **Supersedes:** none; narrows the "AGENTS.md is the only instruction file" rule in session-start and repo-cleanup.
- **Reopen if:** Claude Code reads `AGENTS.md` on its own, so the pointer is no longer needed.

## D-2026-11-28-rec-marker: every recommended choice is marked with ⭐, and the question rule loads in every session
- **Status:** accepted, 2026-11-28 (Dan); Question_Counter part superseded by D-2026-12-18-item-id-two-digits
- **Source:** Claude Code cloud chat session_01LBrZysuHzUuaj22cwXLigG, 2026-11-28: "Workstation core needs to enforce questions that get asked using 2 character ids, 1 letter, and 1 number. Never more. Each multiple choice answer uses a lower case letter. No normal numbered questions, and no numbers used in combination with the 2 character question id."; "every recommended answer for questions needs to be marked with the same emoji"; answers A1a (enforce it in workstation-core) and A2b (Claude Code opens the PR).
- **Context:** D-2026-11-25-question-ids put the ID rule in coordinator-kit and the paste files only. The concise skill had no ID rule (its examples used `w3`, `p1`) and marked the recommendation with `(rec)`, so agents drifted to IDs such as `q10`. `state_lint.py` accepted any `Question_Counter` value (its test used `Q22`).
- **Decision:**
  - The recommended choice is marked with ⭐ right after its letter and before its words (`a) ⭐ <words>`), every time and only there. No other marker replaces it (Dan, 2026-11-28: "after the recommended question's letter, before the answer's words, not at the end of the answer").
  - The question rule (`memory/templates/questions.md`, marker `questions:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py`, next to the memory and app-lock blocks, so it applies in every Claude Code, Cowork and Cursor session with the plugin.
  - The concise skill, coordinator-kit, repo-cleanup's fallback and both paste files state the same rule.
  - `state_lint.py` fails a `- Question_Counter:` value that is not exactly one capital letter and one digit 1-9.
- **Rejected:** a different emoji per agent; leaving the rule in coordinator-kit only.
- **Supersedes:** the "with your recommendation" / `(rec)` wording in the concise skill, coordinator-kit and the paste files (D-2026-11-25-question-ids stays for the ID format).
- **Reopen if:** an app cannot show ⭐.

## D-2026-11-28-maintenance-auto-prune: install keeps no backups; caches are pruned on a schedule
- **Status:** accepted, 2026-11-28 (Dan); scheduled-task parts superseded by D-2026-12-07-prune-caches-manual; no-backups part widened by D-2026-12-08-no-backups
- **Source:** Claude Code cloud chat session_01LBrZysuHzUuaj22cwXLigG, 2026-11-28: "I do not need backups for any install. stop workstation from making backups every time. i don't want to keep any backups for installs, that's not normal practice."; "we need to change workstation rules about 'nothing runs auto' because that's not correct. that comment was in regards to batch pull or ff requests, not everything everywhere. i want those to auto prune at intervals or when things get to certain age."; answer E3a: the health check shows cache sizes; caches auto-prune by age.
- **Context:** every `install.ps1` and `uninstall.ps1` run copied changed files into `<Projects>\_archive\automation-install-backup-<time>` / `automation-uninstall-backup-<time>` and left `.bak-<time>` copies next to `settings.json`, `workstation.json` and `~\.cursor\hooks.json`; `make-shortcuts.ps1` copied a retired Startup link into `%LOCALAPPDATA%\Workstation\backups`. The rule text said nothing runs on its own and no scheduled task exists, as a blanket rule, while it was meant for batch git pull, push or merge jobs. The uv and npm caches, Claude Desktop logs and `~\.claude\compaction-backups` grew without limit.
- **Decision:**
  - `install.ps1` and `uninstall.ps1` (and `make-shortcuts.ps1`, which install runs) keep no backups: no `.bak` files and no `_archive` backup folder. A JSON write still checks that the file parses; the original goes to a temp copy in `%TEMP%` only while writing, is put back if the new JSON does not parse, and is deleted either way. An older manifest that lists a backup does not stop uninstall.
  - New `workstation\maintenance\prune-caches.ps1` (with `prune-lib.ps1`): `uv cache prune` and `npm cache verify` when the tools are on PATH; deletes rotated `*.log` copies in `%LOCALAPPDATA%\Claude\Logs` and files in `%USERPROFILE%\.claude\compaction-backups` older than `-MaxAgeDays` (default 30). Never anything else; `~\.claude\plugins\.trash` is left to Claude Code. `-WhatIf` only lists. One summary line per run in `%LOCALAPPDATA%\Workstation\logs\prune-caches.log`. Always exits 0.
  - `install.ps1` registers one per-user scheduled task, `Workstation-PruneCaches` (weekly, and 15 minutes after sign-in), that runs that script; re-running replaces it, `-WhatIf` and test mode only report it, and `uninstall.ps1` removes it while it still runs `prune-caches.ps1`. Preflight knows the task, so a re-install is not a conflict.
  - Health check has a Caches section: sizes of the uv cache, npm cache and Claude Desktop logs, the task's state and last run, and the last prune line; `[WARN]` when the task is missing, disabled or runs something else.
  - The rule is now: no batch git pull, push or merge scripts, and no auto-start of workers or remotes (the Cursor worker, Desktop Commander and the shortcuts stay manual). Scheduled maintenance such as cache pruning is allowed.
- **Rejected:** keeping a capped number of install backups; pruning `~\.claude\plugins\.trash` (Claude Code cleans it); a size-based trigger instead of age (age is simpler and needs no running watcher).
- **Supersedes:** the blanket "no scheduled task" / "nothing auto-starts" / "nothing is scheduled" wording in `install.ps1`, `uninstall.ps1`, `toolkit.psd1`, `README.md`, `INSTALL.md`, `memory/templates/projects-AGENTS.md`, `scripts/setup_phases.py` and the "Nothing is scheduled" line of D-2026-11-24-no-fusion-mcp (that entry's Fusion rule stays); the "Backs up settings.json" and backup-folder steps of `install.ps1` and `uninstall.ps1`. `cleanup-legacy.ps1` (a separate manual tool) still archives with hashes and is unchanged.
- **Reopen if:** a pruned cache or log turns out to be needed, or a PC refuses the per-user task.

## D-2026-11-30-prune-task-elevation: the maintenance task asks once for admin when Windows refuses it; the phone remote starts with a clean environment
- **Status:** accepted, 2026-11-30 (Dan)
- **Source:** Claude Code cloud chat session_01LBrZysuHzUuaj22cwXLigG, 2026-11-30: answer E7a (one UAC prompt to register the task, then fix install in a workstation PR); "i dont start desktop commander manually. i use the shortcuts in projects/shortcuts. check them to make sure they are set up properly to do what they should. workstation repo owns the shortcuts, so make changes there on a feature branch".
- **Context:** on RESEARCH-SPARK-ENGR, `Register-ScheduledTask` failed with "Access is denied" from a normal window, even with the weekly trigger only, so install left `Workstation-PruneCaches` unregistered (the "Reopen if" of D-2026-11-28-maintenance-auto-prune). A hard-coded `<PC>\Administrator` user name also failed ("No mapping between account names and security IDs"). Separately, a Desktop Commander remote started from a PowerShell 7 window passed PowerShell 7 module folders in `PSModulePath` to the Windows PowerShell 5.1 shells it opens; those lost built-in commands (`Import-PowerShellDataFile`) and could not load the profile, which broke `install.ps1` run from the phone. The shortcuts themselves were correct (Windows PowerShell 5.1, `-NoProfile -ExecutionPolicy Bypass -File`).
- **Decision:**
  - New `workstation\maintenance\register-prune-task.ps1` holds the task definition (and `-Remove`). It uses the signed-in user's own name. `install.ps1` runs it normally; only on "Access is denied" it runs it once more as admin (`Start-Process -Verb RunAs`, one UAC prompt) and reads a one-line result file. `uninstall.ps1` does the same for removal. The task still runs as the user with RunLevel Limited. A declined prompt is reported as a failed step, not hidden.
  - `start-dc-remote.ps1` calls `Set-DcRemoteLaunchEnv` (`dc-remote-lib.ps1`) before it starts the remote: `PSModulePath` keeps the Windows PowerShell folders first and drops PowerShell 7 ones, and `UV_CACHE_DIR` / `npm_config_cache` are taken from the user's saved settings, so the remote uses the shared caches even from an older window.
- **Rejected:** making install always run as admin (most steps must run as the user); a task that runs with highest privileges (not needed for pruning).
- **Reopen if:** a PC refuses the task even as admin, or the remote needs a PowerShell 7 module.

## D-2026-11-30-dc-account-shortcuts: one Start Desktop Commander shortcut per account
- **Status:** accepted, 2026-11-30 (Dan); one-at-a-time part superseded 2026-12-03 by D-2026-12-03-dc-accounts-side-by-side
- **Source:** Dan's Claude Code chat, 2026-11-30 ET: one shortcut per Desktop Commander account so either account can be put online at any time, replacing the single Start Desktop Commander shortcut in the workstation shortcuts.
- **Context:** the remote keeps one sign-in per PC in `<home>\.desktop-commander-device` (a fixed path in the Desktop Commander package). Using a second account meant `remote --logout`, then a fresh sign-in, every time.
- **Decision:**
  - `start-dc-remote.ps1 -Account <name>` (default `personal`; `a-z`, `0-9`, `-`, up to 32). Each account has `<home>\.desktop-commander-device-<account>`, and `.desktop-commander-device` becomes a directory junction to it (`Switch-DcSignInAccount` in `dc-remote-lib.ps1`).
  - A healthy copy already serving that account: "already online", as before. Otherwise Start stops the running copy, points the junction at the account, and starts one. A first start for an account prints the sign-in link from the remote's log and waits up to 3 minutes.
  - First switch on a PC: the existing real folder holds the default account and is moved to `-personal`. If `-personal` already exists too, Start stops and changes nothing. A junction is only removed as a link, never recursively.
  - `toolkit.psd1`: `Start Desktop Commander - Personal` (`-Show -Account personal`) and `Start Desktop Commander - Work` (`-Show -Account work`) replace `Start Desktop Commander`. New `RetiredShortcuts`: `make-shortcuts.ps1` removes the old link (no backup kept) only while it still runs `start-dc-remote.ps1`.
  - DC remote status also shows which account the sign-in folder points at. `WORKSTATION_DC_HOME` overrides the home folder in tests.
- **Rejected:** copying `device.json` in and out per account (a running copy refreshes it, so a copy goes stale); `--no-persist-session` (a sign-in on every start).
- **Supersedes:** the "3 manual shortcuts" for Desktop Commander in D-2026-11-26-no-third-party-installs; they are now 4 (two Start, Stop, status).
- **Reopen if:** Desktop Commander adds its own profile or config-folder option, or a junction there stops working.

## D-2026-12-02-clear-winner-picks: agents pick common-sense choices with a clear winner and say why
- **Status:** accepted, 2026-12-02 (Dan)
- **Source:** Dan in the Spark Robotic Projects claude.ai project, 2026-12-02: "For architecture decisions that are common sense where your recommendation is the clear winner, you pick for me so we stop less. Update workstation repo to include that if it doesn't already, and follow it moving forward."
- **Context:** D-2026-11-25-question-ids already said "when only one choice really moves the work forward, take it". Agents read that narrowly: a choice with two workable options but one obvious best (it fits the repo's decisions and earlier answers, and is easy to change) still went to Dan as a question, so work stopped more than needed.
- **Decision:**
  - When a common-sense architecture or design choice has a clear winner (it fits the repo's decisions, rules and earlier answers, and can be changed later), the agent picks its recommendation, says in one line which pick it made and why, and keeps going. No question is asked.
  - Still asked: big project or design-direction changes, real tradeoffs only the owner can weigh, and steps that cannot be undone ("Never make big project or design decisions without asking me" stays).
  - Stated in the question rule loaded every session (`memory/templates/questions.md`, `questions:v1`), coordinator-kit, and both paste files (Decisions section and end-of-turn line).
- **Rejected:** a separate rule block (it would repeat the questions:v1 rule); a list of which decisions count as small (too rigid; the test is "clear winner, fits the decisions, can be changed later").
- **Supersedes:** none; widens the "only one choice" line of D-2026-11-25-question-ids.
- **Reopen if:** an agent's one-line pick turns out to be a direction change Dan wanted to decide.

## D-2026-12-02-git-safety-guard: a plugin hook blocks git commands that skip safety steps
- **Status:** accepted, 2026-12-02 (Dan)
- **Source:** Dan in a claude.ai chat, 2026-12-02: hooks that enforce the hard habits should live in workstation-core so every account gets them (answers A16a, C1a); non-ff pulls warn only (C2b).
- **Context:** CONTRIBUTING.md and the shared rules say no `--no-verify`, no force-push, branch then PR, and `git pull --ff-only`, but no hook enforced them. With two Claude accounts working the same repos, the rules need to hold for both without per-account setup. Several shipped hooks also read `~\.claude` directly, so a second account's config folder (`CLAUDE_CONFIG_DIR`) was ignored.
- **Decision:**
  - New PreToolUse hook `hooks/git-safety-guard.ps1` (Claude `hooks/hooks.json`, Cursor `hooks/cursor-hooks.json`) for shell tools. It denies: `--no-verify`, `git commit -n`, `-c core.hooksPath=` overrides, force pushes (`--force`, `--force-with-lease`, `-f` in any flag group, `+refspec`), commits while on main/master, and pushes to main/master. It warns (does not block) on `git pull` without `--ff-only`.
  - Quoted text is ignored, so commit messages that mention a flag are allowed. There is no bypass switch: a blocked command is run by the owner, outside the agent.
  - Hooks that read Claude Code's config folder use `CLAUDE_CONFIG_DIR` when it is set, else `~\.claude`: `handoff/claude/context-guard.ps1`, `handoff/claude/pr-closeout-nudge.ps1`, `memory/hooks/memory-link-guard.ps1`, `hooks/rules-inject.ps1`.
- **Rejected:** blocking non-ff pulls (Dan chose warn); an environment-variable bypass (an agent could set it); per-account hand-wired hooks in `settings.json` (drift between accounts).
- **Supersedes:** none.
- **Reopen if:** the guard blocks a command the owner needs agents to run, or a git form slips past it.

## D-2026-12-02-state-subfolder: the state folder can be a subfolder of a shared repo
- **Status:** accepted, 2026-12-02 (Dan, through the clear-winner rule D-2026-12-02-clear-winner-picks; the coordinator picked it for the IAP install)
- **Source:** Spark Robotic Projects, 2026-12-02: O2a puts the SparkCAD module's state files under `docs/spark_cad_design/` in the shared internal-apps-platform repo, with the shared root `AGENTS.md` untouched. A check that day found every state tool, hook and the `state-files-gate` looked only at the repo root, so they would see nothing there.
- **Context:** `state_paths.state_dir` was always `git rev-parse --show-toplevel`. A team repo's root belongs to its owners; putting our `STATE.md`, `BACKLOG.md` and `archives/` there is not ours to do.
- **Decision:**
  - The state folder is the worktree root, or the subfolder named by env `WORKSTATION_STATE_DIR`, else `git config workstation.stateDir` (a relative path inside the repo). An absolute path or one with `..` is ignored with a note.
  - `state_paths.py` (`state_dir`, new `state_subdir`, `resolve`) is the one place that decides it, so `state_manager.py` (init, new-branch, archive-branch, branches, verify), `state_lint.py --repo`, the git hook pack and the Claude state hooks all follow it. `branches` reads `<branch>:<subfolder>/STATE-<slug>.md`.
  - `state-files-gate.sh [<tree-ish> [<state folder>]]` (or `WORKSTATION_STATE_DIR`) checks that folder; a folder not in the tree yet passes.
  - `VERIFIED.lock` and `.claude/sot.json` stay at the repo root. The state-init skill has a step for shared repos.
- **Rejected:** a marker file at the repo root (it would touch the shared root); scanning the repo for `STATE.md` files (slow, and ambiguous with more than one).
- **Supersedes:** none; the root stays the default.
- **Reopen if:** a shared repo needs two state folders, or cloud sessions keep missing the env setting.

## D-2026-12-03-drift-checks: weekly read-only drift checks, shown as a Claude Code session banner
- **Status:** accepted, 2026-12-03 (Dan); weekly-task part superseded by D-2026-12-07-prune-caches-manual; session-banner part superseded by D-2026-12-22-dead-pieces-out
- **Source:** Dan, 2026-12-03, handoff TODO 5 and answer "a) Claude session banner" instead of the retired phone watcher.
- **Context:** two Claude accounts, the Claude Desktop app and the terminal CLI share one PC and drift apart without notice: plugin copies at different versions, a hook wired by hand and by a plugin, junctions whose target moved, a repo inside OneDrive, a terminal Claude Code older than the one Desktop bundles. Nothing looked for these, and there is no phone alert to report them.
- **Decision:**
  - New `workstation\health\drift-lib.ps1` (checks) and `drift-check.ps1` (runner). Five checks, report only, never fix, delete or change anything: (1) a plugin installed in more than one Claude config folder (`CLAUDE_CONFIG_DIR`, `~\.claude`, and any `~\.claude-*` folder that has `plugins\installed_plugins.json`) with different versions or commit SHAs, marketplaces `synced` and `builtin` skipped; (2) a hook script wired by hand in a config folder's `settings.json` and by an enabled plugin's `hooks.json`, or the same command twice for one event; (3) junctions and symlinks whose target is missing, in a bounded set (each config folder's `projects\*\memory`, `~\.desktop-commander-device*`, the Projects root top level and its `active\*` entries); (4) a `.git` folder under `OneDrive`, `OneDriveConsumer` or `OneDriveCommercial` (folders only, depth 4, never follows links or reads file contents); (5) `claude --version` on PATH vs the Claude Code version Claude Desktop keeps in a `claude-code` folder under `%APPDATA%\Claude`, `%LOCALAPPDATA%\Claude*` or the `Claude-Data` folders (not found is INFO, not a warning).
  - No second scheduled task. `prune-caches.ps1`, which the existing `Workstation-PruneCaches` task runs weekly, ends by running `drift-check.ps1` in a child process (`-SkipDrift` or `WORKSTATION_SKIP_DRIFT=1` skips it; `-WhatIf` only says it would run it). A drift failure never changes the exit code. The task action is unchanged, so a pull is enough; `install.ps1` only refreshes the task description.
  - The runner writes the latest result to `%LOCALAPPDATA%\Workstation\drift.json` (timestamp, WARN count, re-check command, findings) and one summary line per run to `%LOCALAPPDATA%\Workstation\logs\drift.log` (last 200 lines). No phone alert (owner's choice).
  - New small Claude Code SessionStart hook `hooks/drift-banner.ps1` (wired last in the SessionStart group of `hooks/hooks.json`, not in `cursor-hooks.json`; `rules-inject.ps1` stays about rules). It only reads `drift.json`: when it has WARN findings and is under 8 days old it prints a `systemMessage` banner (one line per finding, at most 8, plus the re-check command) and the same text as `additionalContext`. Silent when clean, missing, unreadable or older; always exit 0. INFO findings never show. Cursor does not show the banner yet (BACKLOG).
  - Health check gets a Drift section that runs the five checks live (`[ OK ]` no drift, `[WARN]` drift, `[ -- ]` info), and warns when the last scheduled `drift.json` is 8 or more days old.
- **Rejected:** a second scheduled task (the existing one already runs weekly); a phone alert (watcher retired, owner's choice); scanning inside the SessionStart hook (slow, can fail a session); auto-fixing any finding (the owner decides); flagging hand-wired plus plugin hooks only in `rules-inject.ps1` (a separate hook keeps rules and drift apart).
- **Supersedes:** none. Adds to D-2026-11-28-maintenance-auto-prune: the scheduled task now also runs the read-only drift checks.
- **Reopen if:** the weekly run is too slow or noisy on a PC, a finding keeps firing on something intended, or Cursor gains a way to show a session banner.

## D-2026-12-03-hook-pass-through: the git hook pack passes every other client hook through
- **Status:** accepted, 2026-12-03 (Dan's O3a: install the pack on the work PC IAP clone alongside Cursor's hooks, both working)
- **Source:** Spark Robotic Projects, 2026-12-03. The IAP clone's old hooks folder has `commit-msg` and `prepare-commit-msg` (a co-author line). The pack only had `pre-commit`, `post-checkout` and `post-merge`, and chains only from those, so pointing `core.hooksPath` at it would have dropped the other two silently.
- **Decision:**
  - `hooks/git/` gets identical pass-through files for `applypatch-msg`, `pre-applypatch`, `post-applypatch`, `pre-merge-commit`, `prepare-commit-msg`, `commit-msg`, `post-commit`, `pre-rebase`, `post-rewrite`, `pre-push` and `pre-auto-gc`. Each only runs the repo's own hook of the same name (`chain_hook`, `workstation.chainHooksPath`, else `.git/hooks`) and returns its exit code.
  - `reference-transaction` and other per-ref or tool-specific hooks are not passed through (cost on every ref update; none in use).
  - `chain_hook` has a loop guard (`WORKSTATION_HOOK_CHAINING`): a chained hook that calls the pack back (a dispatcher such as Cursor's agent-hooks, if it records the pack as its original hooks path) does not chain again for the same hook.
  - Test: `scripts/test_git_hook_passthrough.py` (commit-msg and prepare-commit-msg still run; a failing own hook still blocks; no loop).
- **Rejected:** a per-repo list of hooks to chain (easy to forget); symlinks (do not work in every Windows clone).
- **Reopen if:** a repo needs `reference-transaction` or another hook not listed.

## D-2026-12-03-dc-accounts-side-by-side: Desktop Commander accounts run at the same time, one copy each
- **Status:** accepted, 2026-12-03 (Dan)
- **Source:** Dan via the coordinating Claude Code session, 2026-12-03 ET: the Personal and Work Desktop Commander remotes must run at the same time on one PC; no duplicate copies per account (Start twice, two Starts at once, stale pid files, a copy started by hand, Stop leaves no orphans).
- **Context:** D-2026-11-30-dc-account-shortcuts switched one junction (`~\.desktop-commander-device`) between accounts, so starting one account stopped the other. The remote reads its sign-in from `os.homedir()\.desktop-commander-device` and hands its whole environment to the tool server and every shell it opens, so changing `USERPROFILE`/`HOME` for the remote would give every tool and shell a fake home (git, ssh, `~`, `.claude`).
- **Decision:**
  - Each account is its own copy with its own home: `%LOCALAPPDATA%\Workstation\desktop-commander-remote\accounts\<account>\home`. In it, `.desktop-commander-device` is a junction to the account's real sign-in folder `~\.desktop-commander-device-<account>` (unchanged, never moved or deleted), and `.claude-server-commander`, `.claude-server-commander-logs` and `.desktop-commander` are junctions to the user's own folders, so both accounts keep the same tool settings (`Initialize-DcAccountHome`).
  - `start-dc-remote.ps1` starts the remote with `NODE_OPTIONS=--require dc-home-preload.cjs` and `WORKSTATION_DC_HOME_DIR=<account home>`. The preload changes `os.homedir()` in the remote process only (matched by `desktop-commander\dist\index.js remote`), then puts the environment back, so the tool server and its shells keep the real home and the user's own `NODE_OPTIONS`. `USERPROFILE`, `HOME`, `APPDATA` and `LOCALAPPDATA` are never changed (npm and npx caches stay shared).
  - A copy is named by `WORKSTATION_DC_ACCOUNT=<account>` on its outer cmd's command line (`cmd /d /c set WORKSTATION_DC_ACCOUNT=<account>&& npx.cmd ... remote`). A copy without it was started outside the shortcuts and counts as the account `~\.desktop-commander-device` points at; Start of that account starts nothing and says so (Stop, then Start, to move it to the shortcuts). Verdicts (online, duplicate, stale) are per account.
  - Start takes a per-account lock (an exclusive open of `accounts\<account>\start.lock`), stops only that account's leftovers, says "already online" (or "starting" while a copy launched in the last 3 minutes is not online in its log yet), and never stops or starts another account's copy. A pid file (`accounts\<account>\remote.pid`) counts only while that pid's command line still carries the account's marker; a stale one is removed.
  - Stop stops all accounts (the one Stop shortcut) or `-Account <name>`: taskkill /T on each copy's outer cmd, then any process of that tree still running with the same name. Logs per account: `accounts\<account>\remote.out.log` / `remote.err.log`; the first start for an account still prints its sign-in link.
  - DC remote status lists each account: running or stopped, pid, device id and the signed-in email (decoded from the saved session token), plus copies started outside the shortcuts. Health check and the orphan tool treat one copy per account as normal.
  - `~\.desktop-commander-device` stays as it is (a junction to the personal sign-in); Start no longer switches it. A never-split real folder there is moved to `-personal` the first time Personal is started (as before), and the old path becomes a junction to it.
- **Rejected:** setting `USERPROFILE`/`HOME` for the remote (leaks a fake home into every tool and shell it opens); moving the sign-in folders into the account homes (a running copy holds its log files open, and junctions keep the sign-ins where they were); a pid file alone to name a copy (pids are reused).
- **Supersedes:** the one-at-a-time part of D-2026-11-30-dc-account-shortcuts (one junction switched per Start; starting one account stopped the other). The two Start shortcuts, Stop and status stay.
- **Reopen if:** Desktop Commander adds its own profile or config-folder option, stops honoring `os.homedir()` for its sign-in, or no longer runs as `dist\index.js remote` under Node.

## D-2026-12-03-no-paste-header-check: the paste texts no longer ask for the rules-inject header
- **Status:** accepted, 2026-12-03 (Dan)
- **Source:** Dan removed the line from his live Claude instructions and from both paste files on RESEARCH-SPARK-ENGR (uncommitted edit, 2026-12-03 07:29 ET), then asked in the sparkCAD project chat (P2) to check it and update if safe.
- **Context:** the line "If you don't see a 'rules-inject:' header at the start, say so first." sat at the top of `instructions/instructions-for-claude.md` and `instructions/cowork-global-instructions.md`. Cloud sessions, claude.ai chat and phone sessions run no local hook, so the header is never there and every such reply opened with a false alarm.
- **Decision:**
  - Both paste texts drop that line. Nothing else in them changes.
  - The hooks keep their loud fail (D-2026-11-24-hook-loud-fail): a hook that errors still tells the agent to open with `WORKSTATION RULES NOT LOADED: <reason>`.
  - The repo tests now check that the paste texts carry no header check.
- **Rejected:** keeping the line only in the Claude Code paste text (the same account text reaches cloud and phone sessions).
- **Supersedes:** the paste-text bullet of D-2026-11-24-hook-loud-fail.
- **Reopen if:** a session that does run the hooks starts without the rules and nothing says so.

## D-2026-12-07-claude-code-shortcuts: Claude Code shortcuts are generated on each PC
- **Status:** accepted, 2026-12-07 (the user); Windows Terminal command shape superseded by D-2026-12-08-wt-semicolon; Desktop-link backup exception superseded by D-2026-12-08-no-backups
- **Source:** the user asked for the same Claude Code Personal and Work Desktop shortcuts on any PC, from per-PC values, instead of hand-made `.lnk` files.
- **Context:** a hand-made Desktop shortcut stored a full `C:\Users\<user>\...` path. The Desktop folder is not redirected to OneDrive, so a shortcut file copied from one PC does not work on another: the user folder differs, and there is no shared Desktop to put one copy on.
- **Decision:**
  - `workstation\claude-launch\start-claude-code.ps1 -Account personal|work` reads `projectsRoot` from `%LOCALAPPDATA%\Workstation\workstation.json` (the per-PC file `install.ps1` writes; the same fallback as `paths.ps1` when that file is missing). Personal sets `CLAUDE_CONFIG_DIR` to `$HOME\.claude-personal`. Work clears it. The window title is `Claude Code (Personal)` or `Claude Code (Work)`, the working directory is the projects root, and the command is `powershell -NoExit` running `claude`, in Windows Terminal (`wt.exe`) when that program exists, otherwise PowerShell. `-Wsl` uses the default or first distro from `wsl -l -q`, `--cd` to the `/mnt/<drive>/...` form of the projects root, and in bash creates `$HOME/.claude-personal` and exports `CLAUDE_CONFIG_DIR` for Personal (unsets it for Work), then runs `claude; exec bash`. No distro: a clear message and exit 0. No Startup item, no Run key, no scheduled task.
  - `toolkit.psd1` lists `Claude Code (Personal)`, `Claude Code (Work)`, `Claude Code WSL (Personal)` and `Claude Code WSL (Work)`, each with `Desktop = $true` and an icon path of `$HOME\.local\bin\claude.exe` (used when that file is present). `make-shortcuts.ps1` writes those on the Desktop as well as in `shortcuts\`. A file-path icon works as well as a shell32 index. WSL entries are created only when `wsl -l -q` lists a distro. Running it again overwrites the same links.
  - A hand-made Desktop link with one of those names is a replace item in preflight and in `install.ps1`. Before it is replaced, it is copied into `%LOCALAPPDATA%\Workstation\backups\desktop-shortcuts-<time>` with a SHA256 line in `HASHES.txt` (the same backup shape as `cleanup-legacy.ps1`). `-WhatIf` only reports that and changes nothing. This is the one backup install still makes: those links belong to the user. Install still keeps no `.bak` files and no `_archive` folder.
  - The drift checks warn, and never delete, when a plain skill in a Claude config `skills` folder (`CLAUDE_CONFIG_DIR` when set, otherwise `~\.claude`, and the other config folders the drift check already walks) has the same name as a skill in an installed workstation-core plugin, and when a `skillOverrides` key names one of those plugin skills. `skillOverrides` only affects plain skills in `~/.claude/skills` or `.claude/skills`, so a key that names a plugin skill does nothing.
- **Rejected:** committing `.lnk` files (they embed one PC's user path); copying one PC's Desktop links to another (the Desktop is not in OneDrive, and the path would still be wrong).
- **Supersedes:** none. Narrows D-2026-11-28-maintenance-auto-prune only for these hand-made Desktop links.
- **Reopen if:** the Desktop is redirected to a shared folder, or Claude Code grows a per-account switch that does not need `CLAUDE_CONFIG_DIR`.

## D-2026-12-07-prune-caches-manual: cache cleanup is manual and asks how many days to keep
- **Status:** accepted, 2026-12-07 (the user); uv launch part superseded by D-2026-12-07-prune-uv-and-wsl
- **Source:** the user, 2026-12-07: the cache cleanup (`maintenance/prune-caches.ps1`, the Workstation-PruneCaches scheduled task) must be manual only and must ask how many days of data to keep before it cleans.
- **Context:** D-2026-11-28-maintenance-auto-prune registered a per-user task, Workstation-PruneCaches, with a Sunday weekly trigger and a trigger 15 minutes after sign-in. It pruned with a silent 30-day default and always exited 0. The health check warned when that task was missing.
- **Decision:**
  - Cache pruning is manual only. Nothing registers Workstation-PruneCaches. `register-prune-task.ps1` only removes that task. `install.ps1` unregisters it when one is found and reports that as a remove; `-WhatIf` only reports the remove and does not unregister it.
  - Health check and preflight do not warn when the task is missing. They warn when it is present.
  - `prune-caches.ps1` takes `-KeepDays`. When it is omitted, the script asks `How many days of data to keep?` with no silent default, accepts only a non-negative whole number, and asks again on a bad answer. It uses that number for rotated Claude Desktop logs and for `~\.claude\compaction-backups` (the same paths as before; this script does not switch folders for `CLAUDE_CONFIG_DIR`). Before it deletes, it shows the counts and size and asks for y/N unless `-Yes` is passed. `uv cache prune` and `npm cache verify` stay as they are, and the output says they have no age option. It still never follows a junction or symlink and never touches `~\.claude\plugins\.trash`. A failed prune step exits non-zero. A drift failure still does not change the exit code.
  - `toolkit.psd1` has a `Prune caches` shortcut. `make-shortcuts.ps1` writes it in the clone's `shortcuts\` folder, not on the Desktop.
- **Rejected:** keeping the weekly or sign-in trigger; a silent 30-day default; always exiting 0 when a prune step fails.
- **Supersedes:** the scheduled-task parts of D-2026-11-28-maintenance-auto-prune (the no-backups part stays) and the "the weekly task runs the drift checks" part of D-2026-12-03-drift-checks. Drift checks still run at the end of a manual prune, and the session banner still reads `drift.json`.
- **Reopen if:** the owner wants cache pruning on a schedule again.

## D-2026-12-07-prune-uv-and-wsl: prune uses whichever uv is first on PATH, and cleans the default WSL distro
- **Status:** accepted, 2026-12-07 (the user)
- **Source:** the user, 2026-12-07: `uv cache prune` exits 2 when an older uv is first on PATH and the command runs where this repo's `pyproject.toml` pins `uv==0.13.0`. Also clean user-level caches in the default WSL distro with the same KeepDays.
- **Context:** `[tool.uv] required-version` is `==0.13.0`. uv reads that file from the working directory and its parents. An older uv then refuses `uv cache prune` and exits 2. Checked with uv 0.12.0: from this repo, and from a child directory of this repo, the exit code is 2. `uv --no-config cache prune` from this repo exits 0. The same command from a directory outside this repo exits 0 without the flag. `UV_NO_CONFIG=1` also exits 0. None of those runs update uv. The fix must not update uv and must not change another tool's copy of uv.
- **Decision:**
  - `prune-caches.ps1` runs the first `uv` on PATH. It runs `uv --no-config cache prune` with `UV_NO_CONFIG=1` from a new empty directory under the temp folder, then deletes that directory. The summary names that uv's path and the first line of `uv --version`. It does not run `uv self update` and does not replace any uv binary.
  - When `wsl -l -q` lists a distro, the same run also cleans the default distro as the default user, with `wsl.exe -e bash -lc`. It runs `uv --no-config cache prune` there when uv exists, and `npm cache verify` when npm exists. It deletes files older than the same KeepDays in `~/.claude/compaction-backups`, `~/.claude-personal/compaction-backups`, and `~/.cache/pip` when that folder exists. It does not raise privileges and does not install packages. It does not follow symlinks, does not cross a mount point, and does not enter `/mnt`. No distro: it says so and continues. Counts and sizes are in the same preview and the same y/N prompt. A failed step still exits non-zero.
- **Rejected:** switching to the uv that `setup.ps1` downloads under `.tools` (that would ignore the uv that is actually first on PATH); running `uv self update` (that would change a uv that belongs to another tool).
- **Supersedes:** the "uv cache prune and npm cache verify stay as they are" sentence of D-2026-12-07-prune-caches-manual, only for how uv is launched and for the added WSL clean. The rest of that decision stays.
- **Reopen if:** uv stops treating `--no-config` as "do not read pyproject.toml", or a distro we care about has no bash.

## D-2026-12-08-wt-semicolon: Windows Terminal arguments escape semicolons
- **Status:** accepted, 2026-12-08 (the user)
- **Source:** the user, after the generated shortcuts failed: Windows Terminal 1.25 treats `;` as its own command separator even inside quotes, so the text after the first `;` never reaches PowerShell or bash.
- **Context:** `Format-ClaudeWindowsTerminalArgs` put the whole launch command in one quoted `wt.exe` argument. Personal then ran only the `CLAUDE_CONFIG_DIR` assignment. `claude` never started. WSL tabs exited, and the window title became the leftover text. The WSL personal command uses `$HOME` so bash sets `CLAUDE_CONFIG_DIR` to the WSL home (`~/.claude-personal`). That `$HOME` must stay literal: the command is built in single quotes and passed through `-f`, so PowerShell does not expand `$` or `~` before WSL sees it.
- **Decision:**
  - `Format-ClaudeWindowsTerminalArgs` escapes every `;` as `\;`, the escape Windows Terminal documents. The shell command itself is unchanged. A direct PowerShell or `wsl.exe` launch (when `wt.exe` is missing) is not escaped, because those programs do not split on `;`.
  - Tests require the `wt` argument to have no unescaped `;`, and require the full command (including `claude`, and the literal `$HOME/.claude-personal` for Personal WSL) to be present once `\;` is read back as `;`.
- **Rejected:** dropping the semicolons by encoding the command (the argument would no longer show the command it runs); leaving the separator unescaped.
- **Supersedes:** the Windows Terminal command-line shape in D-2026-12-07-claude-code-shortcuts. The shortcuts, accounts, and WSL behavior stay.
- **Reopen if:** Windows Terminal stops treating `;` as a separator, or a quoted semicolon starts reaching the shell unchanged.

## D-2026-12-08-plugin-auto-update: installed plugin copies update by themselves; no manual "update plugins" step
- **Status:** accepted, 2026-12-08 (the user, answer E4 a in the plugin boundary cleanup); hook rejection superseded by D-2026-12-16-plugin-autoupdate-hook
- **Source:** the user, Claude project "Plugin Analysis and Fixing", 2026-12-08 ET: rely on auto-update and drop the manual chore and its BACKLOG lines.
- **Context:** the after-merge "update plugins" step named an update-plugins skill that never existed, and left one `[BKLG]` line per merge per PC (about ten open). Claude Code's plugin docs (code.claude.com/docs/en/plugins/loading) say a plugin turned on at claude.ai re-syncs each time Claude Code starts, command-line catalogs auto-update when `autoUpdate` is on (the `/plugin` Marketplaces toggle or the `extraKnownMarketplaces` entry), and `/reload-plugins` applies a change in an open session.
- **Decision:**
  - No manual "update plugins" step after a merge and no `[BKLG]` line for it. pr-closeout step 2 and the state pack's `post-merge` message say copies update by themselves and how to reload now.
  - README and INSTALL tell command-line installs to turn on auto-update once; the manual commands stay as a fallback.
  - The open "update plugins" BACKLOG lines are closed. Lines with other after-merge PC steps keep those steps.
- **Rejected:** keeping the manual step (it was not done reliably, and the skill it named did not exist); a hook that runs `claude plugin update` (rejected before, for the same reasons). *Reversed 2026-12-16 by D-2026-12-16-plugin-autoupdate-hook.*
- **Supersedes:** D-2026-12-02-plugin-update-after-merge.
- **Reopen if:** auto-update stops covering repo catalogs, or a plugin needs a restart that `/reload-plugins` cannot do.

## D-2026-12-08-cloud-git-guard: a Python git-safety guard for sessions with no PowerShell
- **Status:** accepted, 2026-12-08 (the user delegated the plugin boundary fixes to Claude's recommendation)
- **Source:** plugin boundary cleanup, row 8: in Linux cloud sessions every safety hook is PowerShell, and `run-ps.sh` printed nothing for PreToolUse, so nothing stopped a force push or `--no-verify`.
- **Decision:** `hooks/git_safety_guard.py` (stdlib) has the same deny and warn rules and messages as `git-safety-guard.ps1`. `run-ps.sh` runs it for the git-safety-guard PreToolUse hook when `powershell` and `pwsh` are both missing; with no Python it stays silent. Other PreToolUse, Stop and PostToolUse hooks still print nothing there (D-2026-11-24-no-ps-stop-silent).
- **Rejected:** shipping PowerShell into cloud sessions; a repo-level deny list in every repo (it only covers that one repo).
- **Reopen if:** the two guards' rules drift; the parity test compares their deny reasons.

## D-2026-12-08-keep-hooks-path: setup keeps an existing core.hooksPath
- **Status:** accepted, 2026-12-08 (plugin boundary cleanup, hook table); "setup sets `.githooks` when the path is empty" part superseded by D-2026-12-23-git-checks-on-pcs
- **Context:** this repo's `setup.sh` (and handbuilt-cad's setup) always set `core.hooksPath .githooks`, which switched off the state hook pack (`hooks/git/`) wherever it was installed, so `state_lint` never ran on commit.
- **Decision:** setup sets `core.hooksPath .githooks` only when it is empty or already `.githooks`. Otherwise it keeps the pack and sets `workstation.chainHooksPath .githooks` (when unset), so the repo's own guard and gitleaks still run through the pack.
- **Reopen if:** the pack stops chaining.

## D-2026-12-08-template-drift: template copies stay; git-checker reports drift
- **Status:** accepted, 2026-12-08 (plugin boundary cleanup, row 13)
- **Context:** state-init copies templates (state check, state-files gate, registry check, no-CLAUDE.md check, gitleaks scripts, the state rule) into each repo. An earlier review proposed deleting the copies and calling this clone instead; CI and cloud sessions cannot reach a clone on a PC, so the copies are needed. They had drifted (handbuilt-cad's state check predated the graduation check).
- **Decision:** keep the copies; `skills/git-checker/template_drift.py` lists each as SAME, DIFFERS or MISSING. A repo refreshes a DIFFERS copy or keeps a deliberate local change (for example pinned action SHAs).
- **Reopen if:** templates become installable from a pinned package that CI can fetch.

## D-2026-12-08-pr-ci-guard: the agent that opens a PR fixes its CI failures and conflicts, also after a base move
- **Status:** accepted, 2026-12-08 (the user); the "matched by the checked-out branch" part superseded by D-2026-12-23-guard-own-prs-only
- **Source:** the user, 2026-12-08, Spark Robotic Projects thread: "Can you create a hook that forces a ci failure to be fixed? Even if it only appears after an earlier pr gets merged before it?" and "build it so that it's something that can go into the workstation repo". The user had found four red or conflicted PRs by hand that day, one with a PDF test over its 5 s limit.
- **Context:** agents opened PRs and moved on. A red check, or a conflict or hidden failure that appeared only after another PR merged into the base, sat until the user noticed. The PowerShell hooks print nothing in Linux cloud sessions (D-2026-11-24-no-powershell-quiet), where most PR work happens. A hook runs only when its session acts, so a base move needs a wake-up from outside.
- **Decision:**
  - `hooks/pr-ci-guard.py` (Python, through `hooks/run-py.sh`; Cursor runs it with python): on Stop it blocks the turn from ending while the session's own open PR (matched by the checked-out branch) has a failed check or status, a merge conflict, or a base that moved since it was tested. On PreToolUse it blocks a merge call while the PR has failing or pending checks, a conflict, or a moved base. REST `gh api` only; read-only; fails open.
  - Loop limit: each problem (PR, head commit, problem, behind count) blocks at most 3 times per session, then one notice goes to the user and the stop goes through. A new push or a new base move starts a new count.
  - Wake-up: `instructions/projects-AGENTS.md` says to watch every PR one opens (PR activity subscription, else a check-in schedule). The optional workflow template `skills/git-checker/hooks/pr-base-watch.yml` comments once per PR head and problem when the trunk moves, so the subscribed session wakes. This repo runs its own copy; other repos get it through state-init on the owner's yes.
  - Off switch for the owner only: `WORKSTATION_PR_GUARD=off`.
- **Rejected:** blocking on pending checks (it would loop while CI runs); blocking without a limit (a fix that needs the owner would trap the session); re-running checks or pushing `update-branch` from the workflow (re-runs test the old merge commit, and pushes made with the workflow token start no CI); GitHub merge queue (not available for user-owned repos); a PowerShell hook (silent in cloud sessions).
- **Reopen if:** Claude Code adds a base-branch event to PR subscriptions, cloud sessions ship PowerShell, or the 3-try limit lets real failures slip through.

## D-2026-12-08-branch-modes: each repo picks integration-branch or short-lived-branch mode once
- **Status:** accepted, 2026-12-08 (the user)
- **Source:** the user, 2026-12-08, Spark Robotic Projects: "More merge conflicts after 213. Can we do less merges, more commits into a single PR to reduce the number of merge and branches i have to delete?" and "Let's put that language into workstation, with two modes the user sets at the beginning of a project, or as soon as workstation gets installed or initialized in a project".
- **Context:** many agent threads each opened a short-lived branch and PR. Each merge into the base left the others conflicted or tested on an old base, and every merged branch had to be deleted. One project moved to one long-lived integration branch to stop that.
- **Decision:**
  - `repo-profile.json` holds `branch_mode` (`integration` or `short-lived`), and for integration `integration_branch` and `base_branch`. `scripts/repo_profile.py branch-mode` shows and saves it; saving the stores keeps it. Where state lives in a subfolder (a module of a shared repo), the file sits in that state folder.
  - The owner picks once: state-init step 1c asks a lettered question with ⭐ (on integration when several agents work the repo at once); session-start asks when it is missing. Until then agents work as short-lived.
  - Integration mode: every agent commits to the integration branch (own worktree, ff-only pull first); one batched PR into the base; it merges with a merge commit, never squash or rebase; the branch is never deleted and is refreshed from the base by a merge after each batch merges and whenever the base moves. pr-closeout archives the state file only right before the batch merges.
  - Short-lived mode: one branch and PR per change, deleted after merge (the earlier behaviour).
  - pr-ci-guard follows the mode: in integration mode it checks the batched PR from any branch in that repo, and blocks a squash or rebase merge of it. The plain-word glossary is in `instructions/projects-AGENTS.md` section 2; safe-repo-preflight, pr-closeout and session-start follow the mode.
- **Rejected:** one mode for every repo (projects differ); a squash-merged integration PR (the branch could then only be refreshed by a reset and force-push); asking at the PC-level `install.ps1` (it sets up a PC, not a project; the per-project setup is state-init).
- **Reopen if:** a repo needs both modes at once (for example several integration branches), or GitHub merge queues become available for these repos.

## D-2026-12-09-uninstall-owned-only: uninstallers remove only what the repo owns
- **Status:** accepted, 2026-12-09 (the user, answer F1 in the plugin boundary cleanup)
- **Source:** the user, Claude project "Plugin Analysis and Fixing", 2026-12-09 ET: "uninstallers should only uninstall packages owned by the repo ... we can install stuff that's not ours if [a repo] needs it, but we never uninstall it."
- **Decision:** a repo's setup may install outside software it needs (Python, Node, uv, apt or winget packages, CAD apps). No uninstaller removes that software, or the user's files. An item counts as the repo's own only when it can prove it: a manifest entry with a matching hash (this repo's `uninstall.ps1`), a marker file, or a tagged line. No PC-specific package lists in a repo. Rule text: `instructions/projects-AGENTS.md` section 3.
- **Reopen if:** an owned item cannot carry a marker or a manifest entry.

## D-2026-12-09-templates-fit-every-repo: templates are copied word for word
- **Status:** accepted, 2026-12-09 (the user: every repo has the same "start here" content, and plugin repos stay independent); part superseded by D-2026-12-24-no-plugin-overlap (a plugin's own repo holds no copies)
- **Decision:** the state rule, state-check workflow and other templates read correctly in any repo, so `state-init` copies them unchanged and `template_drift.py` reports SAME. The state-check template now pins `actions/checkout` by SHA, turns off persisted credentials and names the repo for `gh pr comment` (from the copy that had drifted ahead). Plugin repos keep their shipped parts free of any mention of this repo.
- **Reopen if:** a repo needs a deliberate local change to a template.

## D-2026-12-09-agent-cleanup-scope: agents clean what they made that nothing else cleans
- **Status:** accepted, 2026-12-09 (the user); its merged-branches bullet is replaced by D-2026-12-12-branch-delete-by-mode; long-lived-branch protection finished by D-2026-12-18-branch-sweep; part superseded by D-2026-12-23-agent-cleanup (agent-made leftovers in the repo and the project too, checked first and named afterwards)
- **Source:** the user, Claude project "Plugin Analysis and Fixing", 2026-12-09 ET: deleting everything after a merge "doesn't work with my 2 working styles change, for long lived branches"; GitHub and Claude have their own settings for merged branches; cleanup "should be more about old abandoned or orphaned worktrees or unmerged changes, scratch files, temporary backups, duplicates, stale files ... things it created outside of the working repo folder", and it should not ask about files it did not make "unless they are blatant rule breakers".
- **Decision:**
  - An agent deletes, without asking, what it made and no setting cleans: scratch clones, scratch and temp files, temp backups, duplicates, anything it made outside the working repo folder, and its own abandoned or orphaned worktree.
  - Merged branches are left to GitHub and Claude settings. An integration branch is never deleted (D-2026-12-08-branch-modes).
  - Files the agent did not make are left alone with no question, unless they are a clear rule breaker: a new folder in the projects root, something very old and clearly forgotten, or an obvious duplicate repo. Those are asked about, never deleted on the agent's own word.
- **Supersedes:** D-2026-12-08-agent-cleanup-after-merge.
- **Reopen if:** an agent deletes something it did not make, or leftovers pile up that no setting cleans.

## D-2026-12-09-app-locks-moved-out: the app locks are not part of this package
- **Status:** accepted, 2026-12-09 (the user, decision card "Move both locks to HB")
- **Source:** the user, Claude project "Plugin Analysis and Fixing", 2026-12-09 ET.
- **Context:** this package held one-agent-at-a-time locks for two CAD desktop apps (Fusion Desktop, harness.design). The user ruled that CAD programs belong with the CAD tooling, and that this package covers only rules for every project.
- **Decision:** the lock tool, its tests, its rule text, the session-start lock note, the health-check lock view and the memory template are removed here. `install.ps1` removes the marked `<!-- app-locks:v1 -->` block that older installs wrote. Supersedes D-2026-11-24-fusion-desktop-lock and the harness.design lock lines for this repo.
- **Rejected:** keeping the locks here; keeping a pointer here to the new owner (the user: no pointers between packages).
- **Reopen if:** a lock is needed for an app that is not a CAD program.

## D-2026-12-08-no-backups: no backups anywhere; git history is the backup
- **Status:** accepted, 2026-12-08 (the user); part superseded by D-2026-12-23-agent-cleanup (the agents' own leftovers need no yes to delete)
- **Source:** the user, Claude chat on pstack and concise mode, 2026-12-08 ET: "no backups. No asking to backup. There's too many things making too many backups for no reason ... I really need everyone to stop trying to back up everything all the time!!" and "I need all those backups it made to go away."
- **Context:** D-2026-11-28-maintenance-auto-prune stopped install and uninstall backups only. The shared rule still said "Back up before config changes", the backup-dryrun-apply skill backed up every move and reorganization, link-skills.ps1 moved old skills into `~\.skills-backup`, context-guard.ps1 copied every transcript into `~\.claude\compaction-backups` on each compaction, make-shortcuts.ps1 and cleanup-legacy.ps1 kept copies under `%LOCALAPPDATA%\Workstation\backups`, and MIGRATION.md and REORGANIZE.md copied files aside first. On 2026-12-08 they held about 3.7 GB on DansPC and 3 GB on RESEARCH-SPARK-ENGR.
- **Decision:**
  - No agent, skill, hook or script copies files aside, writes `.bak` files or backup folders, or asks the owner whether to back something up, for any change (moves, renames, edits, skills, configs, installs). Git history is the backup for repo files; a settings write is checked to still parse.
  - Deletes, moves and overwrites outside git still need the owner's yes, after a dry-run where there is one.
  - The skill is renamed `dryrun-apply` (heads-up, dry-run, owner's yes, apply, verify, all-clear).
  - context-guard keeps no transcript copy; link-skills replaces a stale link, leaves a same-name real folder alone, and deletes a retired skill's old copy; make-shortcuts replaces a hand-made Desktop link; cleanup-legacy deletes instead of archiving.
  - `install.ps1` step 9f deletes the copies older versions made: `~\.skills-backup`, `~\.claude\compaction-backups` (except its `.state` folder), `%LOCALAPPDATA%\Workstation\backups`, `~\.claude\settings.json.bak-*`, and workstation-named backup folders in `<Projects>\_archive` and `_scratch`. Other folders, including a backup the owner named, are left.
- **Supersedes:** the "Back up before config changes" rule in `instructions/projects-AGENTS.md`, and the Desktop-link backup exception in D-2026-12-07-claude-code-shortcuts. The no-backups part of D-2026-11-28-maintenance-auto-prune stays and now covers everything.
- **Rejected:** a capped number of backups; backups only for files outside git.
- **Reopen if:** a change loses data that is not in git and that a dry-run and the owner's yes would not have caught.

## D-2026-12-09-concise-principles: concise mode also turns on the pstack work-habit principles
- **Status:** accepted, 2026-12-09 (the user)
- **Source:** the user, Claude chat on pstack and concise mode, 2026-12-08/09 ET: wants "habits and skills that I normally want applied all the time" from pstack, activated with concise mode by one command (answer C2a: keep `/concise`, add work habits); conflict table notes: pstack's small ordered commits, its stricter merge check and a principles line at the bottom win; the owner's rules win on asking for design decisions, messages, the reply format and STATE handoffs.
- **Decision:**
  - The 24 `principle-*` texts from pstack v0.15.51 (Lauren Tan, MIT, github.com/cursor/plugins commit 848dd7c) live in `skills/concise/principles/` as reference files with `INDEX.md` and the license. They are not separate skills.
  - Changed on copy: never-block-on-the-human (owner still decides big design choices, messages, deletes; no force-push), guard-the-context-window (subagents only when allowed), explain-the-number (no link to a skill not copied), sequence-verifiable-units in the index (commit as you go, never rebase).
  - Concise mode reads the index once and applies the always-on habits; a reply ends with a `🧭 Principles:` line after Open when a principle changed a choice.
  - Merging in both branch modes: checks must have run on the current base (D-2026-12-08-pr-ci-guard), not just be green.
  - Not copied: the poteto-mode router, its playbooks, worker.md, subagent model rules, and pstack's `unslop` (the owner has one installed).
- **Rejected:** installing all of pstack (its playbooks clash with workstation rules and need Cursor); a separate `/focus` command.
- **Reopen if:** upstream pstack changes a principle in a way worth taking, or the habits make replies longer than one screen.

## D-2026-12-09-deep-clean: BACKLOG keeps open work only; finished records and repeated chores go to archives
- **Status:** accepted, 2026-12-09 (the user asked for a deep clean of both plugin repos; ⭐ picks W1 a and W2 a taken under the user's delegation)
- **Decision:**
  - `BACKLOG.md` lines that only record finished work, and the 19 repeated "after X merges, on each PC pull and run install.ps1" lines, move verbatim to `archives/BACKLOG-20261209.md` (checked with `move_integrity.py`: 0 lost). One "PC catch-up" line and one "owner's-yes deletions" line replace the chores, since `install.ps1` is re-runnable and one run covers every earlier merge.
  - New per-PC steps are added to the catch-up line instead of a new line per merge.
  - `automations/README.md` (only a retired row) is deleted. `MIGRATION.md` and `REORGANIZE.md` stay (install points to them) with agent-neutral titles and signatures.
  - The `handoff/` hook folder keeps its name for now; the rename is a BACKLOG item (it touches manifests and tests).
- **Rejected:** appending a `[closed]` line per item (doubles a file that is already mostly history); deleting the records outright (the archive keeps them searchable).
- **Reopen if:** a PC needs a step the catch-up line does not cover.

## D-2026-12-09-no-backups-dedupe: last backup wording removed; one home for each universal rule
- **Status:** accepted, 2026-12-09 (the user's audit of both plugin repos; ⭐ picks A1 a to A4 a taken under the user's delegation)
- **Decision:**
  - The no-backups rule is one line in every paste-in instruction file and in the injected shared-memory block, so every session sees it.
  - MIGRATION and REORGANIZE keep no copy of anything they retire (`_bridge`, `_workstation` are deleted after the user's yes, not moved to `_archive` or `_scratch`). The Desktop-shortcut copy in D-2026-12-07-claude-code-shortcuts is superseded: the link is replaced with no copy kept (what `install.ps1` already does).
  - The question format lives only in `memory/templates/questions.md` (injected each session). The concise and coordinator-kit skills point to it; the paste-in texts keep their own one-line version because they are pasted, not read from the repo.
  - `skills/EXCLUDE.txt` lives only here, beside its one reader `link-skills.ps1` (install does not run it; it has its own automation entry).
  - `git-safety-guard` warns (never blocks) on `git branch -D` and `git worktree remove --force`: bulk cleanup commands such as the third-party `/clean_gone` go against D-2026-12-09-agent-cleanup-scope. A warn, not a deny, so an agent can still remove its own squash-merged branch.
  - The Cursor copy skips the PC-only items `.tools` and `local.toml`.
- **Rejected:** blocking `branch -D` outright (squash merges leave branches git calls unmerged, so an agent could not clean its own); keeping `EXCLUDE.txt` in handbuilt-cad (nothing there reads it).
- **Reopen if:** a session copies files aside again, or a second reader of `EXCLUDE.txt` appears.

## D-2026-12-10-paste-texts-by-place: one paste text per place, no Cowork
- **Status:** accepted, 2026-12-10 (the user: there is no more Cowork, only Claude Code and Claude chat; Projects and environments have their own instructions)
- **Decision:**
  - Six paste files (the list below plus `claude-project-memory.md`, the starter for a Project's Memory > Initial goal; the user's screenshots 2026-12-10 show the places: Project General, Project Memory, account Instructions, Code Personal instructions). All hold no names and no PC paths, so they work on any PC and both accounts. Five paste files, each for one place, checked against the Claude docs on 2026-12-10: `instructions-for-claude.md` (account Instructions for Claude, all chats), `claude-project-instructions.md` (one Claude Project), `claude-code-user-claude-md.md` (`~/.claude/CLAUDE.md`, Claude Code user instructions), `claude-cloud-environment-setup-script.sh` (a cloud environment has no instructions box; its setup script writes a short `~/.claude/CLAUDE.md`, because cloud sessions do not load the PC's), `cursor-user-rules.md`.
  - All paste files are plain text with no markdown fence. `cowork-global-instructions.md` is deleted. The paste helper, setup guide, preflight and install notes name the five places.
  - Memory rules and the question format reach Claude Code through the plugin hook, and repo rules through each repo's `AGENTS.md`, so the Claude Code texts do not repeat them. Talk style, honesty and no-backups appear in each place that does not inherit them (the docs do not say account Instructions reach Claude Code).
  - The App locks line names `handbuilt-cad\tools\app-lock\app-lock.ps1`.
- **Rejected:** one shared text for every place (the Project text would repeat account rules, and the cloud environment cannot hold more than a script).
- **Reopen if:** the Claude docs say account Instructions apply to Claude Code, or a cloud environment gets an instructions box.

## D-2026-12-11-no-cowork-wording: Cowork removed from shipped texts
- **Status:** accepted, 2026-12-11 (the user: there is no more Cowork; K2 ⭐ pick taken under their delegation)
- **Decision:** Shipped texts, templates, install output and docs say Claude Code, Claude chat or Claude desktop, never Cowork. Memory signature examples are `-- Claude Code` and `-- Cursor`. Kept on purpose: the `claude-cowork` skill name that preflight scans for. Archives and past DECISIONS entries are history and stay as written.
- **Reopen if:** a product named Cowork returns.

## D-2026-12-11-cursor-commands: Cursor slash wrappers + clean local copy + User Rules prompt
- **Status:** accepted, 2026-12-11 (Dan: Cursor gap only; Claude marketplace unchanged; squash-merge when green; smallest change) ; the agent-handoff-pack exception part superseded by D-2026-12-23-retire-handoff-forwarder (the skill is gone, so every skill has a wrapper)
- **Context:** Cursor skills do not auto-become `/` menu entries. Merge-copy left renamed skill folders. Cursor User Rules are account cloud (not a disk file).
- **Decision:**
  - Plugin-root `commands/<name>.md` thin wrappers for every skill except `agent-handoff-pack`. Default discovery; no `commands` field in `.cursor-plugin/plugin.json`. Claude `/plugin:skill` unchanged.
  - Wipe-then-copy `~/.cursor/plugins/local/workstation-core`. Fully quit and reopen Cursor after copy.
  - `install-plugins.ps1` opens `instructions/cursor-user-rules.md` and waits once when its SHA256 differs from `%LOCALAPPDATA%\Workstation\cursor-user-rules.sha256`. Claude marketplace / `.claude-plugin` flow unchanged.
- **Rejected:** redoing Claude install; writing into Cursor's cloud User Rules store; slash for `agent-handoff-pack`.
- **Reopen if:** Cursor exposes a file-backed User Rules path.

## D-2026-12-12-state-fresh-gate: trunk STATE moves with every merge; cloud sessions get the Stop hooks
- **Status:** accepted, 2026-12-12 (the user, V7 a: all six fixes from the workstation-core audit); part superseded by D-2026-12-23-context-guard-python-first (the 80% context check runs in Python first); part superseded by D-2026-12-23-state-fresh-no-label (the label no longer skips the check)
- **Context:** an audit of two project repos found the trunk `STATE.md` six days and ten merges stale in one, while the user expected state to move at every merge. Nothing in the template asked for it: no hook writes `STATE.md`, `state-check` looks only at DECISIONS/rules/SPEC/data, and `state-files-gate` only checks that no branch file is left. Cloud sessions have no PowerShell, so `run-ps.sh` silenced the Stop STATE lint, the 80% context handoff and the pr-closeout nudge there; the nudge also matched only `gh pr create`, while cloud sessions open PRs with `gh api`. A shared repo whose working trunk is `dev` got a stray `STATE-dev.md` from post-checkout. Cursor took over `core.hooksPath` in a second repo (the 2026-12-07 BACKLOG line), and nothing reported it.
- **Decision:**
  - The PR's last commit archives the branch `STATE-<slug>.md` **and rewrites the trunk `STATE.md`** from it (goal, next step, Latest_ADR, Updated). The root `STATE.md` still has no hook writer; it changes only in PRs.
  - New BLOCK check `state-fresh` (template `skills/git-checker/hooks/state-fresh.sh` + `.yml`, copied to `.github/`): a PR into the trunk that changes code without changing the trunk `STATE.md` fails. Label `no-state-change` skips it. A state subfolder is the third argument (or `WORKSTATION_STATE_DIR`); `WORKSTATION_STATE_CODE` scopes "code" in a shared repo. `template_drift.py` lists both files. This repo runs its own copy.
  - Trunk names: besides main/master/trunk, env `WORKSTATION_TRUNK`, git config `workstation.trunk`, or `base_branch` in `repo-profile.json` (state tools and post-merge).
  - `hooks/hook_fallback.py`: Python twins of `state-lint-stop`, `context-guard` (Stop, PreCompact) and `pr-closeout-nudge`, run by `run-ps.sh` only when PowerShell is missing. They print only when they act and honour `stop_hook_active`.
  - The pr-closeout nudge (PowerShell and Python) also fires on `gh api` POST to `repos/<o>/<r>/pulls`.
  - Drift check 7 `hookspath` warns when a migrated repo under `<Projects>\active` has another tool's hook dispatcher as `core.hooksPath`.
- **Rejected:** a bot that commits `STATE.md` after merge (a second writer, and no one to write the next step); a post-merge PR comment instead of a gate (easy to ignore, as the audit showed with state-check comments); making `state-check` block (its "no DECISIONS change" warning would block most PRs).
- **Reopen if:** parallel PRs conflict on `STATE.md` often enough to cost more than the stale state did.

## D-2026-12-12-branch-delete-by-mode: merged branches are deleted or kept by branch mode
- **Status:** accepted, 2026-12-12 (the user, answer X3); "only the agent that opened or merged it" limit superseded by D-2026-12-18-branch-sweep
- **Source:** the user, 2026-12-12: "if using the short lived mode, branches delete after merge. If using the integration mode, they don't so the branch gets reused." Before that, the same day, the user kept six merged feeder branches deleted when asked.
- **Context:** D-2026-12-09-agent-cleanup-scope left merged branches to GitHub and Claude settings, while D-2026-12-08-branch-modes says a short-lived branch is deleted after merge. With GitHub's "Automatically delete head branches" turned off (it also deletes an integration branch when its batched PR merges), merged short-lived branches piled up and agents read the two rules differently.
- **Decision:**
  - Short-lived mode: after its PR merges, the agent that opened or merged it deletes the branch, local and remote, without asking, when nothing was pushed to it after the merge: its head is the head its merged PR had (GitHub `pulls/<n>` `head.sha`). That test also covers squash merges, where `git rev-list --count <base>..<branch>` stays above 0. A feeder branch whose PR merged into an integration branch counts as short-lived. Any other branch an agent finds that meets the same test may also be deleted without asking.
  - Integration mode: the integration branch is never deleted; it is refreshed from the base and reused (D-2026-12-08-branch-modes).
  - A branch with commits pushed after its PR merged, with no merged PR, or with an open PR, is never deleted without the owner's yes (repo-cleanup step 11).
- **Supersedes:** the "Merged branches are left to GitHub and Claude settings" bullet of D-2026-12-09-agent-cleanup-scope; its other bullets stand.
- **Rejected:** leaving merged branches to repo settings (auto-delete also removes integration branches, so it stays off); asking the owner about each merged branch.
- **Reopen if:** GitHub can auto-delete head branches except named ones, or an agent deletes a branch that held unmerged work.

## D-2026-12-14-autopilot-skills: issue-driven "autopilot" skills, adapted from Matt Pocock's MIT skills
- **Status:** accepted, 2026-12-14 (the user); optional-block part superseded 2026-12-14 by D-2026-12-14-autopilot-default; spark CAD pilot and roll-out to other repos dropped 2026-12-18 by the owner (this project works only in the WS and HB repos)
- **Source:** the user, project thread "Plan hands-off issue-driven workflow", 2026-12-13/14: asked for a hands-off, issue-driven workflow in workstation-core for iterative improvement, domain-driven work and UI testing; answered A1 (copy and adapt), A2 (pilot on the spark CAD module), A3 (start at trust rung 1), B1 (specs in GitHub issues), B2 (plain skill names), G1 (go, Phase 1). Plan: hands-off-workflow/plan.md in the project files.
- **Context:** agents asked many questions and each request needed hand-holding. Matt Pocock's public skills (MIT) split work into grill, spec, tickets, implement, review and retro, but he grills at length; the owner wants fewer prompts.
- **Decision:**
  - Phase 1 adds five skills: `grill` (one round of ID'd ⭐ questions, only for real forks; decision gates G1 to G7), `domain-glossary`, `to-spec`, `to-tickets`, `triage-lite`. Phases 2 and 3 add `issue-run`, `tdd-seams`, `code-review-2axis`, `ui-test-fix` and `retro`.
  - Specs live in GitHub issues, not repo files. Clear-winner picks go under an `Assumptions` heading on the issue for later veto.
  - `GLOSSARY.md` (root; `GLOSSARY-MAP.md` for several areas) is the word list. An ADR is a DECISIONS.md entry; no `docs/adr/` folder.
  - `repo-profile.json` gets an optional `autopilot` block (tracker, spec home, labels, trust rung 0-3, test/typecheck/ui commands), set by state-init step 1d and `repo_profile.py autopilot`. Rung 1 (agent opens the PR, owner merges) is the default; rung 2 (merge when green) only on the owner's explicit yes, and pr-ci-guard still applies.
  - Skills are copied and adapted with the MIT notice in `THIRD-PARTY.md`. Matt's plugin is not installed beside WS (skill names would clash, e.g. `wizard`).
- **Rejected:** installing his plugin as is (name clashes, many question rounds); `docs/adr/` (second home for decisions); specs as repo files; a new merge hook (pr-ci-guard already covers it).
- **Supersedes:** none.
- **Reopen if:** the skills still prompt too often, a pilot PR ships a wrong guess the Assumptions list did not show, or his skills change in a way worth re-adapting.

## D-2026-12-14-two-markers: two short ids say when repo files or the PC setup are behind the plugin
- **Status:** accepted, 2026-12-14 (the user, "Drop it. Your recommendations on all": A1 a, A2 a, A3 b, A4 a, A5 a, A6 a, A7 a); part superseded by D-2026-12-23-auto-pc-setup
- **Source:** the user, 2026-12-13 and 2026-12-14: updates to WS and HB had to be pushed to every repo by hand, they forgot to ask whether a repo was current, and "install" meant three different things. They proposed comparing one value on the plugin side with one on the installed side and prompting when they drift.
- **Context:** the plugin copy updates itself (claude.ai sync, or the catalog with auto-update). Two other layers do not: the files `state-init` copies into each repo (CI scripts, workflows, rules text) and the PC setup `install.ps1` makes (junction, settings, shortcuts, Projects layout). A plugin copy cannot do either: Claude Code plugins hold skills, hooks, agents, MCP/LSP servers, monitors and a `bin/` folder, and auto-install only Node packages (code.claude.com plugin docs, components and loading pages).
- **Decision:**
  - Plugin words: **Plugin** (updates itself), **PC setup** (`install.cmd`, once per PC, not per repo), **Repo files** (what state-init copies into a repo).
  - `TEMPLATE-ID` and `SETUP-ID` are committed at the plugin root: a 12-character fingerprint of the template files (the list in `template_drift.py`) and of the PC setup files (`scripts/markers.py` SETUP_FILES). Line endings are ignored. `scripts/test_markers.py` fails when a file is stale, so a change cannot merge without its new id.
  - A repo records `template_id` in `repo-profile.json` (state-init step 4c, `markers.py stamp-repo`). `install.ps1` writes `%LOCALAPPDATA%\Workstation\setup-id.json` (`setup_id`, `clone`) after a run with no ERROR.
  - SessionStart hook `hooks/markers-check.py` compares the two pairs and prints one message only on a difference. It tells the agent to ask the user, then run a dry run first (`install.ps1 -WhatIf`, or the state-init refresh plan), then the real run. A hook never installs anything by itself.
  - `doctor` skill and `scripts/doctor.py`: one read-only table for Plugin, Repo files, PC setup and State, ending with "Up to date" or the fixes.
  - A3 b: CI keeps committed template copies, refreshed through the repo-files marker, instead of calling shared workflows from this repo.
- **Rejected:** a hook that runs the installer (breaks the dry-run-and-pause rule, runs minutes of setup at session start and in cloud sessions, and would set up a laptop); a scheduled Action that opens refresh PRs in every repo (needs a token with write access to all repos); a full drift scan at every session start (two values are enough to know when to scan); shared CI workflows (one bad merge here turns every repo red).
- **Reopen if:** the ids fire so often that the notice becomes noise, or a PC runs install from a clone that is not the plugin's current main (the notice says to pull first).

## D-2026-12-14-issue-run: `issue-run` is one skill with test-first and two-axis review inline
- **Status:** accepted, 2026-12-14 (clear-winner pick; the owner chose the autopilot plan in D-2026-12-14-autopilot-skills)
- **Source:** hands-off-workflow plan, Phase 2.
- **Context:** the plan lists `issue-run`, `tdd-seams` and `code-review-2axis` as three skills. The loop only works with all three ideas present, and three small skills to chain add prompts and failure points.
- **Decision:** `issue-run` carries a short test-first step and a two-axis self-review. `tdd-seams` and `code-review-2axis` stay in BACKLOG as separate skills to split out only if `issue-run` grows too long. Trust rungs and merge rules are as in D-2026-12-14-autopilot-skills; rung 1 is the default and the pilot starts there.
- **Rejected:** three chained skills now; a new merge hook.
- **Supersedes:** none (refines the Phase 2 list in D-2026-12-14-autopilot-skills).
- **Reopen if:** `issue-run` passes about 80 lines or agents skip the review step.

## D-2026-12-14-autopilot-default: the plugin ships the autopilot profile and every repo gets it
- **Status:** accepted, 2026-12-14 (the user: "autopilot profile was supposed to be included in WS plugin. it would install as part of that plugin"); rung 1 default superseded by D-2026-12-18-merge-without-asking
- **Source:** project thread "Ship autopilot profile in WS plugin", 2026-12-14.
- **Context:** D-2026-12-14-autopilot-skills made the `autopilot` block in `repo-profile.json` optional and asked for it once per repo. No default file shipped, the script's own fallback rung was 0, the doctor did not check it, and `issue-run` stopped in any repo without it, so the owner had to set it up by hand per repo.
- **Decision:**
  - The plugin ships `templates/autopilot-profile.json`: tracker GitHub, specs in GitHub issues, the triage labels, `GLOSSARY.md`, trust rung 1 (the agent opens the PR, the owner merges). `repo_profile.py` reads its defaults from that file.
  - `repo_profile.py autopilot --default` adds it to a repo and fills only the test and type-check commands the repo writes down (package.json scripts, pytest config). It never guesses and never changes a saved rung or command.
  - state-init step 1d always adds it, with no question; the refresh mode adds it when missing; session-start and `issue-run` add it on their branch when missing. The `doctor` shows an `Autopilot` row (MISSING with the fix, or OK with the rung).
  - Raising the rung stays the owner's call (rung 2 only on an explicit yes). A repo with no automated test stays at rung 0 or 1.
- **Rejected:** a hook that writes the block into every repo at session start (writes outside a branch and PR); counting the block in `TEMPLATE-ID` (it is merged into a JSON file, not copied, so the doctor checks it directly).
- **Supersedes:** the "optional, ask once" part of D-2026-12-14-autopilot-skills (the rest stands).
- **Reopen if:** a repo needs a different default tracker or rung often enough to justify per-repo-type defaults.

## D-2026-12-14-claude-skips-commands: Claude Code does not load the commands/ wrappers
- **Status:** accepted, 2026-12-14 (clear-winner pick; the user asked why Claude Code would list each command twice and how to fix it)
- **Context:** D-2026-12-11-cursor-commands added `commands/<name>.md` wrappers for Cursor. Checked on the work PC with Claude Code 2.1.346: Claude Code does not list them twice. A plugin command and a plugin skill with the same name collapse into one entry and the command wins, so `/workstation-core:<skill>`, and Claude picking a skill by its description, loaded only "Read and follow skills/<name>/SKILL.md" with no base folder. Outside this repo that path points at the wrong place.
- **Decision:** `.claude-plugin/plugin.json` sets `"commands": []`. Per the Claude Code plugin manifest reference, `commands` replaces its default folder, so Claude Code loads only the skills, each with its base folder; `claude plugin validate` passes. `.cursor-plugin/plugin.json` still has no `commands` field and Cursor keeps the wrappers (D-2026-12-11-cursor-commands stands). `scripts/check_cursor_plugin.py` expects the new Claude manifest.
- **Rejected:** `user-invocable: false` on the skills (hides them from the `/` menu, and the wrapper would still win); `${CLAUDE_PLUGIN_ROOT}` in the wrappers (Cursor does not expand it); deleting the wrappers (Cursor needs them).
- **Reopen if:** Claude Code starts preferring the skill over a same-named command.

## D-2026-12-15-plugin-problems-report: agents report plugin problems, they don't fix the plugin
- **Status:** accepted, 2026-12-15 (the user: "if they find problems with it they should not push their own changes but they need to give me a handoff to give to this project"); part superseded by D-2026-12-23-one-page-rules (full text now in the doctor skill, a short line on the one-page rules) and D-2026-12-23-direct-project-handoffs (in a project the block is sent, not handed to the owner)
- **Source:** project thread "Add report-don't-fix rule to both plugins", 2026-12-15.
- **Context:** agents using the plugin in other repos could edit or push the plugin repo, or its installed copy, when they hit a problem. The "HB and WS Plugins" project owns the plugin and is responsible for fixing it.
- **Decision:** `memory/templates/plugin-problems.md` (marker `plugin-problems:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py` (Claude Code, Cursor, cloud), next to the question rule. An agent that finds a problem never edits, commits or pushes the plugin repo or its installed copy; it ends its reply with a short paste block (what broke, where, how to see it, suggested fix, versions) for the user to bring to the "HB and WS Plugins" project. Sessions changing the plugin in its own repo for that project follow CONTRIBUTING.md.
- **Rejected:** a separate Cursor `rules/*.mdc` copy (Cursor already gets the rule from the sessionStart hook; two copies would drift); a handoff file in the plugin repo (the block lives in the reply, like the state-closeout handoff).
- **Reopen if:** agents in Cursor sessions without hooks keep missing the rule.

## D-2026-12-15-dc-chrome-signin-profile: the device-verify link can open in a chosen Chrome profile
- **Status:** accepted, 2026-12-15 (the user: the work account's first sign-in opened in the last-used personal Chrome profile); -ArgumentList bullet superseded by D-2026-12-15-dc-chrome-profile-spaces
- **Source:** the user's request, 2026-12-15. Desktop Commander 0.3.6 calls `open(verification_uri_complete)`. `open` 11.0.4 on Windows spawns PowerShell `-EncodedCommand` running `Start '<url>'`, which uses the default browser. `open` ignores `BROWSER`. Desktop Commander has no profile option.
- **Context:** one PC keeps two Desktop Commander accounts. The verify link `https://mcp.desktopcommander.app/device/verify?user_code=...` opened in whichever Chrome profile was used last, so the work copy was signed in as the personal account.
- **Decision:**
  - Optional file `%LOCALAPPDATA%\Workstation\desktop-commander-remote\chrome-profiles.json` maps an account name to a Chrome profile directory (`Default`, `Profile 1`). The file stays on the PC. No file, or no entry for that account: the link opens as it does today.
  - The profile value has to be a plain folder name (letters, digits, space, `.`, `_`, `-`; no path, no quotes, no `..`). Start looks for `chrome.exe` only in the usual Chrome install folders. A bad value or a missing `chrome.exe` does not change the launch.
  - `start-dc-remote.ps1` passes the exe and the profile in `WORKSTATION_DC_CHROME_EXE` and `WORKSTATION_DC_CHROME_PROFILE`. `dc-home-preload.cjs` rewrites only the PowerShell command that opens that verify URL, into `Start '<chrome.exe>' -ArgumentList '--profile-directory=<dir>','<url>'`. Any other spawn, and any mismatch, is the original launch. The preload then drops those env vars so shells do not keep them.
  - The rewrite stays inside the PowerShell `Start` that `open` already uses, so Chrome is a grandchild. Stopping the remote does not close Chrome.
- **Rejected:** spawning `chrome.exe` as a child of the remote (Stop's `taskkill /T`, and Node's job object, would kill Chrome); setting `BROWSER` (`open` ignores it); putting profile names in the repo; forking Desktop Commander.
- **Reopen if:** Desktop Commander can choose a browser or a profile, or `open` on Windows stops using PowerShell `-EncodedCommand` for a URL.
- **Superseded in part:** the `-ArgumentList` shape in the decision above is replaced by D-2026-12-15-dc-chrome-profile-spaces (Windows PowerShell 5.1 split a profile name that contains a space).

## D-2026-12-15-dc-chrome-profile-spaces: a profile directory with a space stays one Chrome argument
- **Status:** accepted, 2026-12-15 (the user: the work sign-in created a new empty Chrome profile folder named `Profile`)
- **Source:** a real Windows run of the profile map. The start log said `account work: first sign-in link opens in Chrome profile Profile 1`, and Chrome created a folder named `Profile` at that same second.
- **Context:** Windows PowerShell 5.1 `Start-Process -ArgumentList` joins an array with spaces and does not add quotes. The launch was `-ArgumentList '--profile-directory=Profile 1','<url>'`, so Chrome received `--profile-directory=Profile` and a stray `1`. `Profile 1` and `Profile 2` are the usual Chrome folder names.
- **Decision:** The preload still uses PowerShell `Start` (Chrome stays a grandchild, so Stop does not close it). `-ArgumentList` is one string that already contains the quotes: `--profile-directory="Profile 1" "<url>"`. A profile name with a space, and a URL that contains `/`, `?`, or `&`, each stay one argument.
- **Rejected:** spawning `chrome.exe` as a direct child of the remote (Stop's `taskkill /T` would close Chrome); leaving the two-element array (that is what split `Profile 1`).
- **Supersedes:** the `-ArgumentList '--profile-directory=<dir>','<url>'` bullet of D-2026-12-15-dc-chrome-signin-profile. The rest of that decision stands.
- **Reopen if:** the start script moves off Windows PowerShell 5.1, or Desktop Commander opens the link itself.

## D-2026-12-15-cursor-copy-full-compare: the health check hashes every file the Cursor copy includes
- **Status:** accepted, 2026-12-15 (bug report: the Plugins line said the Cursor copy matched when files outside a short git list differed)
- **Source:** the user's report, 2026-12-15. The line `Cursor: workstation-core copy matches this clone (N files)` was `[ OK ]` on a PC whose `~/.cursor/plugins/local/workstation-core` was stale. A full content compare, skipping only `.git`, `.venv`, `.tools`, and `local.toml`, found 32 differing entries, including `workstation/desktop-commander-remote/*.ps1`, `dc-home-preload.cjs`, and the root `README.md`, `STATE.md`, `DECISIONS.md`, and `BACKLOG.md`.
- **Context:** `install-plugins.ps1` wipes that folder and copies every top-level item except those four names (the same one-liner is in README.md and INSTALL.md). The health check instead hashed only git-tracked files under `hooks`, `skills`, `rules`, `memory/templates`, and `.cursor-plugin`. A stale file outside that list never counted.
- **Decision:**
  - One list, `Get-WsCursorCopySkipNames` in `workstation/cursor-copy-lib.ps1`. The copier and the health check both use it. The names stay top-level only, matching the documented copy.
  - The check walks those files by relative path and SHA256. A different length is a change. The same length is still hashed, so a same-size stale file counts. It reports missing, extra, and changed counts, plus up to three example paths. It does not write anything.
  - Files the copy skips (`.git`, `.venv`, `.tools`, `local.toml` at the top level) are not missing and not extra. A `local.toml` inside a copied folder is still compared.
- **Rejected:** keeping the git-tracked plugin subset (that is what reported the false match); a second skip list in the health check; skipping `.zip` files unless the copier skips them.
- **Supersedes:** the "Cursor copy vs this clone's tracked plugin files" bullet of D-2026-11-23-health-indicators. The rest of that decision stands.
- **Reopen if:** the documented copy starts skipping more names, or hashing the whole copy gets too slow to run by hand.

## D-2026-12-15-hook-pack-gitleaks: the git hook pack's pre-commit runs gitleaks
- **Status:** accepted, 2026-12-15 (plugin problem report from custom-pdm on DansPC)
- **Context:** state-init copies the gitleaks files (`.gitleaks.toml`, `.gitleaks-version`, `scripts/run-gitleaks.sh`, `scripts/fetch-gitleaks.sh`) into each repo, but only a repo with its own `.githooks/pre-commit` ran them. custom-pdm has `core.hooksPath` on the pack and no `.githooks`, so a fake secret committed with no scan.
- **Decision:** `hooks/git/pre-commit` runs `gitleaks git --pre-commit --staged` itself (`gitleaks_step` in `state-hook-lib.sh`) and blocks on a finding. Binary order: `WORKSTATION_GITLEAKS`, the repo's `.tools`, the pack clone's `.tools` (setup's pinned copy), PATH. Missing gitleaks skips with a printed note, never a failure, and the hook installs nothing. When the repo's chained `pre-commit` already mentions gitleaks, the pack skips its scan (no double scan). A version other than `.gitleaks-version` warns only. No template file changes, so TEMPLATE-ID stays the same and no repo needs a refresh.
- **Rejected:** making `run-gitleaks.sh` the pack's step (it fails hard when gitleaks is missing); adding `.githooks/pre-commit` to every repo (one more copy to drift); fetching gitleaks into each repo's `.tools` from the hook (an install from a commit hook, and `.tools/` is not git-ignored everywhere).
- **Reopen if:** gitleaks changes its `git --pre-commit --staged` interface, or a repo needs the scan to fail when gitleaks is missing.

## D-2026-12-16-plugin-autoupdate-hook: a SessionStart hook updates stale plugin copies by itself
- **Status:** accepted, 2026-12-16 (the user: "make it auto update every time they're found in the future")
- **Source:** the user, 2026-12-16, after six stale installs were found and updated by hand on two PCs.
- **Context:** auto-update was on for both repo catalogs in every config on both PCs, yet copies went stale. Claude Code's catalog auto-update (code.claude.com/docs/en/plugins/loading) runs in the background only after a session starts in that config, so a second account's config that is rarely opened stays behind, and project-scope copies stayed days behind while the user copies moved. The 2026-12-08 reasons against an update hook no longer hold: the hook runs only on a PC with `claude` on PATH (not in WSL git hooks or cloud sessions), and `/reload-plugins` loads a new copy without a restart.
- **Decision:**
  - New SessionStart hook `hooks/plugin-autoupdate.py` (Claude Code, through `run-py.sh`). It returns at once and starts a detached background pass at most once every 30 minutes per PC.
  - The pass covers every Claude config folder on the PC and every scope, for each catalog with auto-update on (its own setting, so the owner's on/off switch still rules) and a git source. A copy whose commit differs from `git ls-remote <catalog> HEAD` gets `claude plugin update <plugin>@<catalog> --scope <scope>` in its own process (300 s limit), with `CLAUDE_CONFIG_DIR` set and, for project scope, run from that folder. It is generic: it names no plugin.
  - Before the first update in a config, the pass runs `claude plugin marketplace update <catalog>` once: the first real run on a PC showed `claude plugin update` answering "already at the latest version" from a stale local catalog copy.
  - Update only: no install, uninstall, enable, disable or delete. It skips old `.claude/worktrees` copies, missing project folders, and plugins whose code lives in another repo.
  - The next session start shows one note: what was updated (then `/reload-plugins`), or what failed and where the log is. Off switch for the owner only: `WORKSTATION_PLUGIN_AUTOUPDATE=off`.
- **Rejected:** a scheduled task (D-2026-12-07-prune-caches-manual dropped them); updating inside the hook itself (it would hold the session start on the network); only telling the agent to ask (the user's standing rule is plugin updates without asking).
- **Supersedes:** the "a hook that runs `claude plugin update`" rejection in D-2026-12-08-plugin-auto-update. The rest of that decision stands.
- **Reopen if:** Claude Code's own auto-update starts covering every config and scope, or `claude plugin update` starts prompting.

## D-2026-12-16-pr-watch: agents start watching every PR they open, in the same turn
- **Status:** accepted, 2026-12-16 (the user's plugin-problem report: "Agents are told to fix CI on their own pull requests, but not to start watching them, so a failure after the turn ends is never seen and I have to ask for the fix by hand."); part superseded by D-2026-12-23-one-page-rules (full text now in the pr-closeout skill, a short line on the one-page rules); the "every worktree's branch is checked" part superseded by D-2026-12-23-guard-own-prs-only
- **Source:** project thread "Make agents watch their PRs for CI", 2026-12-16. Seen on DANSPC; auto-fix was off on the PRs checked.
- **Context:** the watch step lived only in `instructions/projects-AGENTS.md` (the projects-root guide), which claude.ai project threads and cloud sessions never read, and it did not name the tools. `pr-ci-guard` only runs while a session acts. Its Stop scan also stopped after 10 child repos and looked only at each main checkout, so repos late in the alphabet and PR branches in worktrees were never checked from a projects root.
- **Decision:**
  - `memory/templates/pr-watch.md` (marker `pr-watch:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py` (Claude Code, Cursor, cloud, claude.ai project threads), next to the plugin-problems rule. Right after opening a PR: desktop app binds it and calls `set_monitor` with `auto_fix` true; cloud sessions and project threads call `subscribe_pr_activity`; elsewhere a check-in is scheduled until the PR merges. Fix failures; merge when green on the current base where the repo lets agents merge, else tell the owner it is ready. No sleep or polling loops.
  - `hooks/pr-ci-guard.py` Stop: no cap on child repos, every worktree's branch is checked, and a time budget (`WORKSTATION_PR_GUARD_BUDGET`, default 40 s) keeps it under the 60 s hook timeout.
- **Rejected:** a separate Cursor `.mdc` copy (two copies drift, as in D-2026-12-15-plugin-problems-report); having the Stop hook start the watch itself (hooks cannot call session tools); always merging when green (repos on trust rung 1 leave merging to the owner).
- **Reopen if:** Claude Code renames the PR-monitor tools, or a projects root grows past what the 40 s budget covers.

## D-2026-12-17-stop-hook-fixes: context handoff assumes a 400K window on 1M models; PR guard reads the session's own PRs
- **Status:** accepted, 2026-12-17 (patch from a desktop scratch session, applied by the "HB and WS Plugins" project).
- **Context:** `context-guard` read the transcript with `Get-Content -Tail`, which took 45 s+ on multi-megabyte lines (hook timeout 15 s), so the 80% handoff never fired. Above 200K it assumed a 1M window (trigger near 773K), but Claude Code compacts 1M models near 400K by default, so nothing fired before compaction. `pr-ci-guard` Stop only saw PRs whose branch was checked out under the session's folder.
- **Decision:** read the transcript backwards in growing chunks (PS and Python fallback). Window: 200K up to 200K used; 400K above that, unless usage is past 400K or `CLAUDE_CODE_AUTO_COMPACT_WINDOW` / `autoCompactWindow` is set (then 1M). `pr-ci-guard` Stop also checks the newest 10 PRs the session opened (create-PR calls in its transcript and subagent transcripts), and each `gh` call's timeout is cut to the remaining budget. Hook stdin, JSON config and git output are read as UTF-8.
- **Also:** from a projects root (cwd not a repo), the PR guard scans repos one folder below it and under its `active/` folder. `protected-files-guard` lets a branch session write the trunk `STATE.md` once its own `STATE-<slug>.md` is archived (gone from the root, `archives/STATE-<slug>-*.md` present): that is pr-closeout's last commit (D-2026-12-12-state-fresh-gate). Before that it still asks.
- **Rejected:** dropping the root-STATE ask entirely (mid-branch edits by workers would go unchecked); asking on every pr-closeout (every PR would stop for the owner).
- **Reopen if:** Claude Code puts the context window in the Stop payload, or changes the default compaction point for 1M models.

## D-2026-12-17-plain-reporting: plain reporting to the owner, no code jargon
- **Status:** accepted, 2026-12-17 (owner's rule request: "Plain reporting, no code jargon", for every repo and every report to the owner).; part superseded by D-2026-12-23-one-page-rules (full text now in the concise skill, the essentials on the one-page rules)
- **Source:** project thread "Add plain reporting rule to workstation-core", 2026-12-17.
- **Context:** the concise skill already asked for plain words, but only while concise mode is on, and nothing told agents to leave code names out of replies, PR summaries and handoffs. Reports kept naming files, functions, tables and commits the owner does not read.
- **Decision:**
  - `memory/templates/plain-reporting.md` (marker `plain-reporting:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py` (Claude Code, Cursor, cloud, claude.ai project threads), next to the other injected rules. Audience: an educated superior who doesn't read code. Say what changed in the app or system and why it matters; leave out function, file, table and column names, migration numbers, RPC, schema, commit hashes and stack traces; define an unavoidable technical word in one line; talk in screens, buttons, who can see or do what, test vs live server and saved data; PR links are fine, described by what they do for users. Applies to chat replies, PR summaries meant for the owner, status reports and handoffs.
  - The concise skill's writing rules, the pr-closeout report and the state-closeout handoff point to it. Commit messages, code and agent-read files (STATE, DECISIONS, rules, the handoff block itself) keep exact names.
- **Rejected:** putting it only in the concise skill (it is off in most sessions); a separate Cursor `.mdc` copy (two copies drift, as in D-2026-12-15-plugin-problems-report).
- **Reopen if:** the owner wants code-level detail back in reports.

## D-2026-12-17-guard-hardening: hooks read commands as words, never delete notes, and ask on exact matches
- **Status:** accepted, 2026-12-17 (owner's plugin-problem report, follow-up to PR 190; owner accepted the loosenings below the same day).
- **Source:** project thread "Apply missing WS fixes after stop-and-start", 2026-12-17 (patches 0001-0010 tested on 54b8d01).
- **Context:** a review after PR 190 found guards that matched raw text: quoted, wrapped or split commands slipped through and mere mentions were blocked. memory-link-guard could delete notes when a move failed and its PreToolUse warnings never reached the agent. PR 190's trunk STATE.md rule matched archived state files by prefix.
- **Decision:**
  - memory-link-guard moves each note or leaves the folder in place (no junction, warning lists what was kept); never deletes a note that did not move. On PreToolUse its warnings go out as additionalContext.
  - git-safety-guard (ps1 + py) splits commands into words (`shell-words.ps1`, `shell_words.py`) and follows `cd` and `git -C`. Allowed from main: pushing another named branch or tag.
  - pr-ci-guard merge gate runs for PowerShell too, reads `gh -R ... pr merge`, any GitHub host, and ignores mere mentions.
  - protected-files-guard catches an unlock split over two lines and ignores text that only mentions unlock; non-ASCII repo folders still ask on SPEC.md; trunk STATE.md lets pr-closeout's rewrite through only when `archives/STATE-<exact slug>-<yyyymmdd>[-n].md` exists.
  - projects-root-guard judges what a command creates (cp, mv, mkdir with `..` paths); reads are allowed. Items made by tar, dd or inline code are not checked.
  - PR-opened reminder runs only after shell and create-PR calls (`gh pr create` and `gh pr new`), not on mentions.
  - Context reminder in a chat with no repo says to keep notes in the memory store and give a resume block, not to write STATE or BACKLOG or commit. Early trigger (about 155K) kept.
  - Hook tests ignore CLAUDE_CONFIG_DIR.
- **Rejected:** keeping text matching (false blocks and easy bypasses); prefix match on archived state files (branch `feat` matched `feat/x`).
- **Reopen if:** a guard blocks a safe everyday command, or a command shape slips past the word splitter. Some shell commands run up to about 75 ms slower.

## D-2026-12-18-no-git-mode: a plain folder with no git still gets checked state files
- **Status:** accepted, 2026-12-18 (owner's plugin-problem report from repo rtr-v2-router).
- **Context:** state-init and state_lint assumed git. In a plain folder `state_lint.py --repo` exited 0 with "not a git repo; nothing linted", `state_manager.py init` failed, and `repo_profile.py branch-mode` kept asking for a mode that needs branches. The state files were never checked.
- **Decision:**
  - New branch mode `no-git`, saved with no question when the folder has no git (`repo_profile.py branch-mode --mode no-git`; refused inside a git repo, takes no `--branch` or `--base`).
  - `state_manager.py init` creates STATE.md (Branch `none (no git)`), BACKLOG.md and archives/ in a plain folder; its other commands still need git.
  - `state_lint.py --repo <plain folder>` lints the folder's STATE files like a repo's. In `--repo` mode it also checks that BACKLOG.md, when present, starts with a `# BACKLOG` title (git repos too).
  - state-init skips autopilot, hooks, CI gates, `.gitignore` and the template stamp there; state-closeout runs the lint and skips the commit.
- **Rejected:** `git init` in every folder (owner's folder, owner's call); a separate no-git lint script (two copies of the schema).
- **Reopen if:** a no-git folder needs a stamp or drift check, or the BACKLOG title check fails a repo whose BACKLOG is deliberately different.

## D-2026-12-18-item-id-two-digits: STATE Question_Counter takes one or two digits
- **Status:** accepted, 2026-12-18 (owner decision 2026-12-17 in the internal-apps-platform drift-check handoff: keep U16, relax the lint).
- **Context:** `state_lint.py` failed a STATE.md whose `- Question_Counter:` was `U16`, because D-2026-11-25-question-ids allows one digit only. Changing the repo's STATE to fit would rewrite an ID the owner already uses.
- **Decision:** the lint accepts one capital letter and one or two digits, no leading zero (`A1` ... `A9`, `A10` ... `Z99`). The question rule for new questions to the owner (questions:v1, one letter and one digit 1-9) is unchanged.
- **Rejected:** renaming U16 (owner said keep it); dropping the counter check (three-digit or lower-case values would pass).
- **Supersedes:** the `state_lint.py` bullet of D-2026-11-28-rec-marker ("exactly one capital letter and one digit 1-9") for the Question_Counter line only.
- **Reopen if:** the owner wants new questions to use two digits too; then the questions:v1 rule changes with it.

## D-2026-12-18-paste-texts-name-plugin: every paste text tells Claude to use workstation-core
- **Status:** accepted, 2026-12-18 (owner's plugin-problem report); widened by D-2026-12-17-paste-texts-name-the-plugin; part superseded by D-2026-12-26-owner-texts-one-home (the four-line block is now one that also leads to the page of rules)
- **Context:** the chat, project, cloud and Cursor paste texts never told Claude to use workstation-core, so a session with no hook (claude.ai chat, cloud, Cursor worker) found the skills only by matching. hooks/README.md said "chat runs no hooks"; the plugin platform page (claude.com/docs/plugins/platform-support, checked 2026-12-18) says chat ignores plugin hooks and Cowork loads them, and chat and Cowork are merging into one app.
- **Decision:** `instructions-for-claude.md`, `claude-project-instructions.md`, `claude-cloud-environment-setup-script.sh` and `cursor-user-rules.md` open with the same four-line `## workstation-core` block (use the plugin, concise from the first reply, session-start in a repo, say so in one line when it is missing). hooks/README.md marks hooks in the unified chat experience "unverified". The block names only workstation-core (HB and WS stay independent).
- **Rejected:** relying on skill matching alone; claiming chat hooks work before it is tested.
- **Reopen if:** the unified experience is tested and runs (or skips) plugin hooks: then replace "unverified" with the result.

## D-2026-12-18-cursor-copy-refresh: the Cursor copy refreshes itself from main
- **Status:** accepted, 2026-12-18 (the user: "Yes" to making Cursor copies update by themselves too)
- **Source:** the user, 2026-12-18, follow-up to D-2026-12-16-plugin-autoupdate-hook, which covers Claude Code only.
- **Context:** Cursor loads workstation-core from `~/.cursor/plugins/local/workstation-core`, a plain copy with no git and no update channel. It went stale after every merge until someone re-ran the copy. Cursor's own Auto Refresh works only for team marketplaces (Cursor docs, Plugins page), which this setup does not use. Cursor runs the copy's `hooks/cursor-hooks.json`, so the copy can refresh itself.
- **Decision:**
  - New Cursor sessionStart hook `hooks/cursor-copy-refresh.py`. It acts only when it runs from a `.cursor/plugins/local` folder with no `.git`, returns at once, and starts a detached background pass at most once every 30 minutes per PC.
  - The pass compares the copy's `.source-commit` stamp with `git ls-remote <repository> HEAD` (repository from `.claude-plugin/plugin.json`). On a difference it shallow-clones main to `%LOCALAPPDATA%\Workstation\cursor-refresh-tmp`, replaces each top-level item of the copy, drops top-level items main no longer has, keeps the skip names (`.git`, `.venv`, `.tools`, `local.toml`, now also `.source-commit` in `Get-WsCursorCopySkipNames`), writes the stamp and deletes the temp clone. A failed clone leaves the copy untouched.
  - The next Cursor chat gets one `additional_context` note: ask the user to reload the window, or where the log is after a failure. Off switch for the owner only: `WORKSTATION_CURSOR_REFRESH=off`.
  - It touches only workstation-core's own copy. Another plugin's Cursor copy is that plugin's job.
- **Rejected:** a Cursor team marketplace with Auto Refresh (needs a team plan and the Cursor GitHub App); wiping the whole folder like `install-plugins.ps1` (a longer window with no plugin while Cursor runs); refreshing from the PC's workstation clone (it may be on a branch or behind main).
- **Reopen if:** Cursor adds update channels for personal marketplaces or local plugins, or the copy layout changes.

## D-2026-12-18-branch-sweep: a SessionStart hook deletes merged branches and old clean worktrees by itself
- **Status:** accepted, 2026-12-18 (the user); extended by D-2026-12-18-sweep-owners-trigger and D-2026-12-25-sweep-keeps-ignored-files; "silent in cloud sessions" part superseded by D-2026-12-18-cloud-full-capability
- **Source:** the user, project "HB and WS Plugins", 2026-12-18: "Auto cleanup of old worktrees and merged branches ... I don't turn on GitHub auto delete because that would hurt repos using integration mode. So it's got to be part of WS", and "I want that to be an automatic thing or hook that prompts you, built into ws". A project repo had two old worktrees, and merged agent branches had piled up on GitHub.
- **Context:** D-2026-12-12-branch-delete-by-mode left deleting to the agent that opened or merged the PR (pr-closeout step 7). Agents end before the merge, or forget, so merged branches and worktrees stayed. The 2026-12-09 reason for not deleting after merge (long-lived branches get reused) still holds, so the sweep must never touch them.
- **Decision:**
  - New SessionStart hook `hooks/branch-sweep.py` (Claude Code, through `run-py.sh`). It returns at once and starts a detached background pass per repo (the session's repo, or each repo under a projects root), at most once every 12 hours per repo.
  - Kept, never deleted: the default branch, `base_branch` and `integration_branch` from `repo-profile.json`, a new optional `keep_branches` list (names or globs) there, and main, master, dev, develop, development, trunk, staging, production, release/*, hotfix/*.
  - Deleted without asking: a branch whose tip is the head of a merged pull request and with no open pull request (the D-2026-12-12 test; local, and on GitHub through `gh api`); a local branch whose tip is already in the base and that had no activity for 7 days; a worktree (not the main one, not locked, not the session's own) of such a branch, or with a detached HEAD inside the base, that `git status` shows clean (untracked files count), holds no non-empty `TASK.md` and was untouched for 24 hours (`git worktree remove`, no force). Worktree records whose folder is gone are pruned.
  - Only listed, never deleted: a branch with commits pushed after its pull request merged, and an old merged worktree with uncommitted work or a `TASK.md`. The next session start shows what was cleaned and tells the agent to ask the owner about those, as an ID'd question.
  - Without gh only the local inside-the-base test runs. Silent in cloud sessions (`CLAUDE_CODE_REMOTE=true`): their clone is fresh and their GitHub proxy refuses branch deletes, so the PC does the sweeping (amended 2026-12-18 after the first real run). Off switches for the owner: `WORKSTATION_BRANCH_SWEEP=off`, `git config workstation.branchSweep off`, `"branch_sweep": false` in `repo-profile.json`.
- **Rejected:** GitHub's "Automatically delete head branches" (also deletes an integration branch); a scheduled task (D-2026-12-07-prune-caches-manual dropped them); only prompting the agent to delete (it already had that rule and leftovers still piled up); deleting worktrees with uncommitted work.
- **Supersedes:** the "only the agent that opened or merged it" limit of D-2026-12-12-branch-delete-by-mode (its tests and kept branches stand), and finishes D-2026-12-09-agent-cleanup-scope's long-lived-branch protection with the kept list above.
- **Reopen if:** the sweep deletes a branch or worktree that held work, or GitHub can auto-delete head branches except named ones.

## D-2026-12-17-paste-texts-name-the-plugin: paste texts carry the plugin rules where hooks may not run, and install prints a setup checklist
- **Status:** accepted, 2026-12-18 (owner's handoff "put workstation-core into every paste text that setup and install hand out", written 2026-12-17 against d6c96b1); part superseded by D-2026-12-26-owner-texts-one-home (the texts no longer carry PR-watch, plain-reporting or plugin-problem lines)
- **Context:** the rule "use workstation-core in every chat and task, without being asked" lived only in the owner's own `~/.claude/CLAUDE.md`. None of the shipped paste texts named the plugin, so a new account, project, cloud environment or Cursor install never got it. Where hooks may not run (project threads, cloud, Cursor workers) the PR-watch, plain-reporting and plugin-problem rules never arrived either.
- **Decision:**
  - Snippet 1 (`## workstation-core`, four lines) opens the account, project, Claude Code and Cursor texts; in the Claude Code text it replaces the "Follow the concise skill" line.
  - PR-watch lines go in the project text (under "Repos and git") and the Cursor text (under "Git and project folders"); plain-reporting and plugin-problem lines go in the project text (under "Read before asking"). The cloud setup script carries all four as single lines. The Claude Code text leaves out 2-4: its SessionStart hook injects them. Project memory text unchanged.
  - The setup checklist and 30-second test live once, in `instructions/README.md` between `setup-checklist` markers; `scripts/paste-instructions.ps1` prints them after the last paste and with `-WhatIf`.
  - `scripts/test_install_catalog.py` checks each text names workstation-core and session-start, the hookless texts carry the PR-watch wording, and the project text stays under 16,000 characters.
- **Rejected:** a second copy of the checklist in install.ps1 or SETUP-PROMPT.txt (two copies drift).
- **Supersedes:** widens D-2026-12-18-paste-texts-name-plugin (which added only snippet 1).
- **Reopen if:** hooks are confirmed to run on every surface; then snippets 2-4 can leave the paste texts.

## D-2026-12-18-handoff-blocks-stand-alone: every plugin-problem handoff stands on its own
- **Why:** the owner often does not remember whether a block was pasted into the HB and WS Plugins project. A block that only corrects an earlier one fails if the earlier one never arrived; one that ignores earlier work duplicates a PR.
- **Decision:** `memory/templates/plugin-problems.md` (plugin-problems:v1) adds one bullet: write every handoff complete (why, full end state, exact text), start each part with a Check so the receiver skips what exists, assume nothing about earlier blocks, never write a correction-only block or tell the owner to wait or skip pasting.
- **Extends:** D-2026-12-15-plugin-problems-report.

## D-2026-12-18-custom-memory-store: autoMemoryDirectory may point straight at a custom store
- **Why:** a test thread saw "shared memory folder is missing" when `autoMemoryDirectory` named an existing plain folder (no junction, no config). Reproduced 2026-12-18: the hook fell back to the default store path and warned.
- **Decision:** supported. With no `WORKSTATION_MEMORY_STORE`, no `memory-link-guard.config.json`, and no default store on disk, an existing plain folder named by `autoMemoryDirectory` is the store: no warning, nothing moved, no junction made. `state_paths.find_store` follows the same rule. When the default store exists, the old repair (move notes in, make the junction) still runs.
- **Reopen if:** an app recreates the link folder as a plain folder while the default store is missing, and notes end up split.

## D-2026-12-18-throwaway-repos: commit and push on main are allowed in throwaway temp test repos
- **Why:** git-safety-guard denied `git commit` on main in a brand-new repo under the system temp folder (checked 2026-12-18), so agents building test fixtures had to make a feature branch for nothing. Owner's pick, 2026-12-18 (card, option a).
- **Decision:** a repo whose top folder is under the system temp folder and that has no remote is a throwaway. There, git-safety-guard (PowerShell and Python twin) allows a commit on main, and a push on main or to main when it has no destination or its destination is a folder under the temp folder. Still denied there: force pushes, `--mirror`, `--no-verify` / `commit -n`, `core.hooksPath` overrides, and any push to a URL or `user@host:` address. Every other repo keeps the D-2026-12-02-git-safety-guard rules.
- **Rejected:** keep blocking everywhere (owner chose a); allowing any repo with no remote (a real repo before its first push would lose the guard).
- **Reopen if:** a real working repo is made under the temp folder, or an agent pushes a throwaway repo somewhere real.

## D-2026-12-18-one-plugin-channel: claude.ai sync is the only way the plugin arrives
- **Status:** accepted, 2026-12-18 (the owner: A1 a, "as long as the sync reaches every Claude surface, and Cursor").
- **Source:** project thread "Install plugins without cloning", 2026-12-18; simplify plan pick A1 a (2026-12-13).
- **Context:** install.ps1 also ran `claude plugin marketplace add` and `claude plugin install workstation-core@workstation-plugins`. That command-line copy outranks the claude.ai synced copy, so a PC had two copies to keep current. claude.ai docs (plugins platform-support page, 2026-12): a plugin added on the account syncs to chat, Cowork and every Claude Code session signed in to that account (terminal, desktop Code tab, IDE). Cursor cannot read it (handled by D-2026-12-18-cursor-copy-refresh).
- **Decision:**
  - install.ps1 and install-plugins.ps1 run no `claude plugin` install command. `scripts/install-catalog-plugin.ps1` is gone.
  - Part `cleanup` runs `scripts/retire-cli-copy.ps1`: in each Claude config folder that already has the synced copy, `claude plugin uninstall workstation-core@workstation-plugins --scope user`, then `claude plugin marketplace remove workstation-plugins --scope user` when nothing else uses it. A config with no synced copy keeps its command-line copy (WARN: add the plugin on claude.ai for that account first). Project and local scope copies are only reported, because removing them edits that project's settings file.
  - INSTALL.md keeps the catalog commands only as a fallback for a machine not signed in to the account.
  - WSL keeps its own Claude Code config folders with their own copies, so the Windows script then runs `scripts/retire-cli-copy.py` inside WSL with the same rules (`-NoWsl` skips it). The same file does the cleanup on a Linux PC. Tested on throwaway configs with the real Claude Code in cloud Linux, Windows and WSL (the owner, 2026-12-18: the one-time cleanup "needs a test run on a disposable clone, in Windows and WSL").
- **Rejected:** keeping both channels (two copies to update, and the command-line one hides the synced one); `marketplace remove` with no scope (it would edit project settings files too).
- **Supersedes:** D-2026-11-24-install-runs-catalog; the Claude Code part of D-2026-11-23-claude-code-catalog.
- **Reopen if:** a Claude surface the owner uses stops getting synced plugins.

## D-2026-12-18-no-clone-setup: PC setup runs from the plugin copy, and every part is optional
- **Status:** accepted, 2026-12-18 (the owner: B2 a, "install must be optional for any piece the user doesn't want").; part superseded by D-2026-12-23-auto-pc-setup
- **Context:** PC setup needed a clone of this repo because the toolkit, shortcuts and stamp pointed at it. The synced plugin copy already holds every file setup needs, but its folder name changes with each version.
- **Decision:**
  - `install.ps1` run from anything that is not a git clone copies the package into `%LOCALAPPDATA%\Workstation\package` (the package home) and runs from there with the same parameters. A clone stays the package. uninstall.ps1 removes the package home (manifest kind `package-home`).
  - No duplicates on a re-run (the owner asked, 2026-12-18): the package home, shortcut names, Cursor folder and stamp are fixed and replaced in place. A PC whose stamp names a git clone keeps that clone: a run from a plugin copy or download stops (exit 5) and names the clone, unless `-UsePackageHome`. The copy skips the plugin's `.in_use` lease folder, and `ownership-notes.ps1` calls git only in a checkout.
  - Parts: `memory`, `shortcuts`, `cursor`, `cleanup`, `paste` (`-Pieces`, `-Skip`, or a menu when a person double-clicks). Default: the parts saved in the PC setup stamp (`pieces`), else all. Preflight, the runtime config, the stamp and Health check always run.
  - Start it with the `pc-setup` skill (dry run, ask which parts, run), the new **Workstation setup** Desktop shortcut (`workstation/pc-setup.ps1`: newest synced copy, else catalog copy, else a download of main, else the package home), or the INSTALL.md one-liner on a brand-new PC.
  - The "PC setup is behind" notice and the doctor point at the pc-setup skill and this plugin copy's install.ps1, not at a clone and a pull. SETUP-ID also covers pc-setup.ps1, install-plugins.ps1 and retire-cli-copy.ps1.
- **Rejected:** running straight from the plugin cache (path changes each version, shortcuts would break); a hook that runs setup (D-2026-12-14-two-markers still stands); removing the clone route (needed to change this repo).
- **Reopen if:** a synced copy on Windows turns out to be incomplete, or the package home and a clone fight over the shortcuts.

## D-2026-12-18-merge-after-all-checks: merge only after every check has finished and passed
- **Status:** accepted, 2026-12-18 (the owner)
- **Source:** the owner, 2026-12-18: "I will not merge until CI completes and if it doesn't that means there's an issue".
- **Context:** pr-watch:v1 said "merge when every check passed", and pr-ci-guard blocked merges while checks were pending or failing. A PR head where CI never started (zero checks) passed the guard, and nothing named a check that ran for hours.
- **Decision:**
  - The shipped rules (pr-watch:v1, `instructions/projects-AGENTS.md` section 2, the project, Cursor and cloud paste texts) say: merge only after every check on the current head has finished and passed on the current base; a check that never starts or never finishes is a problem to investigate, never a reason to merge.
  - pr-ci-guard (merge) also blocks when the PR head has no check runs and no statuses while the base's newest commit has some (CI never ran), and names checks unfinished after `WORKSTATION_PR_GUARD_STUCK_MINUTES` (default 60) as stuck. A repo with no CI at all is not blocked.
- **Rejected:** blocking every merge with zero checks (repos with no CI could never merge); reading required checks from branch protection (needs admin rights the token often lacks).
- **Reopen if:** a repo's CI runs only on some paths, so a PR legitimately gets no checks while the base has them.

## D-2026-12-18-sweep-owners-trigger: the branch sweep deletes only the owner's branches, once more than two are waiting
- **Status:** accepted, 2026-12-18 (the owner)
- **Source:** the owner, 2026-12-18: "Always make sure working threads clean up their merged branches if they are not using workstation integration mode. I would trigger this anytime there is more than two merged branches that are still open. This is restricted to feature branches that we have created under the username living relation or research 655 branches opened by any other user do not apply and should not be touched", and "make it set up options based on the working mode".
- **Decision:**
  - `repo-profile.json` gets `sweep_trigger` (default 2) and `branch_owners` (GitHub accounts, lower case). `repo_profile.py cleanup --default` writes them with no question, and saving a git branch mode runs it: owners come from `git config workstation.branchOwners` (set once per PC, global) plus the signed-in gh account. The plugin names no account; each repo's file does.
  - branch-sweep never touches a branch with a pull request opened by an account outside the owners (also `WORKSTATION_BRANCH_OWNERS`; none set: the signed-in gh account; none known: nothing with a pull request is deleted). A local branch with no pull request was made on that PC and counts as the owner's.
  - Branches are deleted only once more than `sweep_trigger` done branches are waiting; then all of them go. Worktree clean-up is not counted or delayed.
  - Per mode: short-lived, agents (pr-closeout step 7, pr-watch:v1) and the hook delete merged branches. Integration: the integration branch is never deleted, and agents do not delete it after its batch merges; merged side branches and old worktrees are still swept (reading of "if they are not using integration mode" that keeps the 2026-12-17 rule "auto-clean merged feature branches ... never delete trunk/integration/long-lived branches"). No-git: nothing to clean.
  - Cloud sessions cannot delete branches (the GitHub proxy answers 403, checked again 2026-12-18), so they say so and the PC's sweep does it. `--dry-run` now runs in cloud sessions to count what is waiting.
- **Rejected:** hard-coding the two account names in the plugin (the plugin stays generic); deleting at the first merged branch (the owner set the trigger at more than two).
- **Supersedes:** extends D-2026-12-18-branch-sweep (its kept list and tests stand).
- **Reopen if:** a branch the owner made under another account is skipped, or someone else's branch is deleted.

## D-2026-12-18-mode-footer: every session gets the repo's branch mode, and every reply ends with it
- **Status:** accepted, 2026-12-18 (the owner)
- **Source:** the owner, 2026-12-18: "Make sure mode is listed at the bottom of every response where ws is used and is set up. Or list "not set" if not set yet ... It should apply per project, not allow threads or sessions in other chats or agents to use a different mode while one is already set. So it needs to poll the mode in every new chat."
- **Context:** the SessionStart hooks (no matcher, so new chats, resumes, clears and every compaction) load the rules and the STATE file, but none told the agent the repo's mode; only pr-ci-guard read it.
- **Decision:**
  - `state_paths.py --json` adds `has_profile`, `branch_mode` and `mode_line`. state-inject (PowerShell, and `rules_fallback.py` with no PowerShell) prints the mode line after the STATE text in a set-up repo (STATE.md or repo-profile.json present), and alone in a no-git folder that has a profile: "Branch mode for this repo: X ... End every reply to the owner with a last line `Mode: X`", or `Mode: not set` with a reminder that the owner can set it.
  - The mode is the one saved answer in `repo-profile.json`; every session, thread and agent works in it, and only the owner changes it (`branch-mode --replace`). session-start, `projects-AGENTS.md` and the hookless paste texts say the same.
- **Rejected:** a separate hook (state-inject already runs at every start and after compaction); a per-session mode setting (the owner wants one per project).
- **Reopen if:** the footer clutters short replies, or a surface ignores SessionStart output.

## D-2026-12-18-sweep-reused-branches: a branch that several merged pull requests came from is never swept
- **Status:** accepted, 2026-12-18 (fix after the first owner-filtered run); part superseded by D-2026-12-25-sweep-reused-by-mode (repos saved as short-lived delete such a branch after its merge)
- **Context:** the first run after D-2026-12-18-sweep-owners-trigger, on the work PC, deleted a company repo's long-lived feature branch (its tip was its last merged PR's head, and that repo had no saved branch mode or `keep_branches`). It was restored at the same commit within minutes. The same run failed to delete six local branches already inside the remote base, because `git branch -d` compares with the local HEAD.
- **Decision:** a branch with two or more merged pull requests is "reused": the sweep never deletes it (remote, local or its worktree) and lists it for the owner, suggesting `keep_branches`. Local deletes use `git branch -D` once the plan has proved the branch done.
- **Rejected:** keeping every branch in a repo with no saved mode (merged agent branches would pile up again); keeping `feat/*` by name (names differ per repo).
- **Reopen if:** a long-lived branch with only one merged pull request is deleted, or reused agent branch names keep too many leftovers.

## D-2026-12-18-cloud-full-capability: cloud sessions try everything first, and reach the owner's PC through Remote Desktop Commander
- **Status:** accepted, 2026-12-18 (the owner)
- **Source:** the owner, 2026-12-18: "How do we get hooks to run in cloud sessions? Cloud sessions can delete branches. They have to use remote desktop commander. Cloud sessions can access and do anything a local session can. Never assume a cloud session is less capable. Always try it first."
- **Context:** plugin hooks already run in cloud sessions (SessionStart output seen in a project-thread cloud session, 2026-12-18), but the PowerShell hooks there fell back to Python copies, and seven have none. branch-sweep went silent in the cloud because the cloud network refuses GitHub branch deletes (checked again 2026-12-18: `gh api -X DELETE .../git/refs/...` and `git push origin --delete` both answer 403, even for the session's own branch). Several texts said "cloud can't".
- **Decision:**
  - The shipped rules (pr-watch:v1, `projects-AGENTS.md` section 2, the project, Cursor and cloud paste texts) say: cloud sessions are as capable as local ones; never assume a step can't run there; try it first; when the cloud network refuses, do it on the owner's PC through Remote Desktop Commander and say so.
  - The cloud setup script installs PowerShell 7 (Linux tarball, x64 or arm64) when it is missing, so every `.ps1` hook runs in full; a failed install leaves the Python copies.
  - branch-sweep runs in cloud sessions too. A GitHub delete tries `gh api`, then `git push origin --delete`; when both are refused, the session-start note names the branches and gives the Desktop Commander command for the owner's PC.
  - Hooks that check the PC itself (markers PC row, plugin auto-update) still skip cloud sessions: the cloud box is not the PC, and its plugin copy comes from claude.ai sync. An agent there checks the PC through Desktop Commander when needed.
- **Rejected:** keeping the sweep quiet in the cloud (leftovers waited for a PC session); asking the owner to delete by hand.
- **Supersedes:** the "silent in cloud sessions" part of D-2026-12-18-branch-sweep.
- **Reopen if:** the cloud network starts allowing branch deletes (then the PC step is not needed), or PowerShell install slows cloud start-up noticeably.

## D-2026-12-18-merge-without-asking: agents merge their own PRs once every check passes, without waiting for the owner
- **Status:** accepted, 2026-12-18 (the owner)
- **Source:** the owner, 2026-12-18: "Never wait for my yes to merge. Always follow the workstation rules and setup mode and respect GitHub repo settings."
- **Decision:**
  - pr-watch:v1, `projects-AGENTS.md`, pr-closeout and the paste texts: once every check has finished and passed on the current base (D-2026-12-18-merge-after-all-checks), the agent merges its own PR. It follows the branch mode (integration PRs merge with a merge commit) and the repo's GitHub settings; when those need a person (a required review), it says the PR is ready.
  - The wizard skill (2026-12-21, from an owner's plugin-problem report): its "human does the final merge / never auto-merge" lines now say the agent merges once every check passes (SKILL.md, CHECKLISTS.md, reference/ files; listed in skills/wizard/UPSTREAM.md).
  - The shipped autopilot default is trust rung 3 (`templates/autopilot-profile.json`). A saved rung 1 came from the old default and is raised to 3 in the repo's next PR, unless the repo's own rules say the owner merges. A repo with no automated test still runs issue-run at rung 0 or 1.
- **Supersedes:** the rung 1 default of D-2026-12-14-autopilot-default.
- **Reopen if:** an agent merge ships a break that a person's review would have caught.

## D-2026-12-17-paste-prompt: a third marker says which paste texts changed since the owner pasted them
- **Why:** paste steps were left to memory, and the texts did not name the plugin (fixed by D-2026-12-17-paste-texts-name-the-plugin). After an auto-update changed a text, nothing told the owner to paste it again. A hook cannot read the claude.ai account Instructions, Project instructions, a cloud environment's Setup script or Cursor's User Rules, and an agent-side header check in the paste texts was removed for false alarms (D-2026-12-03-no-paste-header-check), so the PC records what the owner confirmed pasting and compares it with the shipped texts.
- **Decision:** extends D-2026-12-14-two-markers with a third marker.
  - `PASTE-ID.json` at the plugin root: one 12-character fingerprint per paste text (the six files `scripts/paste-instructions.ps1` lists; line endings ignored; built like TEMPLATE-ID and SETUP-ID in `scripts/markers.py`). `scripts/test_markers.py` fails when it is stale (`python scripts/markers.py write`).
  - `%LOCALAPPDATA%\Workstation\paste-ack.json`: per text, the fingerprint and date the owner last confirmed pasting, plus an optional `snooze_until`.
  - `scripts/paste-instructions.ps1` asks "Pasted? Enter = yes, s = skip" after each text and records a yes. No input at all (an agent's shell) records nothing. New options: `-Only <names>`, `-Ack <names>` (record without opening: already done on another PC or account), `-Snooze` (24 hours). install.ps1's paste step uses the same script. With WORKSTATION_PASTE_HOOK_DIR set the record goes to that folder, never the real LOCALAPPDATA.
  - `hooks/markers-check.py` (SessionStart), after the two existing checks and only on a PC with `workstation.json`: when a text is unconfirmed or changed and no snooze is active, one finding names the texts and where each is pasted (read from paste-instructions.ps1), says every Code project and cloud environment needs the same text, and has the agent ask a) open them now in a window the owner answers (`-Only`), b) already done (`-Ack`), c) later (`-Snooze`). Never run without a yes.
  - `scripts/doctor.py` and the doctor skill: a "Paste texts" row, OK or BEHIND with the file list.
- **Defaults chosen:** one fingerprint per text, so only changed texts are re-pasted; "later" snoozes 24 hours.
- **Not covered:** cloud sessions and PCs without install.ps1 get no prompt (no workstation.json); the prompt covers the owner's PCs. A project or environment created later is not known to the plugin; the prompt says to paste into each one. A version stamp inside the Code personal text and the cloud script, compared by the session-start hook, is an open idea the owner has not decided; not built.
- **Reopen if:** hooks become able to read the pasted places, or the prompt nags after a confirmed paste.

## D-2026-12-18-read-before-asking: a hook makes agents look up every question in the repo docs first
- **Status:** accepted, 2026-12-18 (the owner); what counts as an answer narrowed by D-2026-12-24-open-question-not-an-answer and D-2026-12-24-one-hold-per-question
- **Source:** the owner, 2026-12-18: "Add a new rule to Workstation automatically forces the agent to go back and read the repo documents and decisions before it asks me any questions. All too often I get re-asked questions that have been answered over and over again ... This must be enforced ... Make it work make it reliable."
- **Context:** the rule was already written in AGENTS.md, `projects-AGENTS.md`, grill and coordinator-kit ("never ask what the rules already answer"), and agents still re-asked settled questions. Nothing checked it.
- **Decision:**
  - The question rule (`memory/templates/questions.md`, injected every session) says: before any question, look in AGENTS.md, DECISIONS.md, STATE, BACKLOG, GLOSSARY, the spec and rules, and the owner's earlier messages; act on and cite an answer; ask only what is still open, with one line `Checked: <docs you read> - no answer`. grill, session-start, concise and coordinator-kit say the same.
  - `hooks/ask-guard.py` enforces it in Claude Code (PreToolUse on AskUserQuestion and the Duet reply, post and task-question tools; Stop) and Cursor (stop). It does the lookup itself, so it does not depend on the agent: it searches those docs (of the repo at the cwd and of repos the session's tool calls touched) and the owner's earlier messages in the transcript for the question's key words. A possible answer the session was not shown yet holds the question (pre) or makes the agent correct itself (Stop, where the reply has already gone out). An ID'd text question with no `Checked:` line is held too.
  - Python only, like pr-ci-guard, so one script covers Windows (Git Bash or `py -3`), WSL and cloud sessions. Each hit blocks once per session, the `Checked:` block at most twice in a row, short questions (under three key words) are not searched, and any error lets the question through.
- **Rejected:** wording only (already there, not followed); asking the agent to log its own lookups (it can skip that too); a PowerShell copy (Python runs everywhere the hooks run).
- **Not covered:** claude.ai chat runs no plugin hooks, so there the rule is wording only (the owner's own preferences say the same). Matching is by words, so an answer worded very differently can be missed.
- **Reopen if:** the guard holds questions that the docs do not answer often enough to annoy the owner, or still lets answered ones through.

## D-2026-12-19-new-repo-path: every new repo is born with the full template and a front page
- **Why:** an agent asked to create a new repo got stuck (git-safety-guard blocks the first commit on main, and an empty repo has nothing to open a pull request against), and the repo it ended with was bare (plain README, no workstation-core layout). Seen in a cloud session. Owner's decision, 2026-12-19: every new repo, every project type, starts complete and with a front page that looks better than a plain README.
- **Decision:** the `new-repo` skill and `scripts/new_repo.py` create the GitHub repo (private unless the owner says public), check it is empty, and make one starter commit on main with the Full state-init profile (router with role table, SPEC, DECISIONS, GLOSSARY, rules and Cursor copies, STATE, BACKLOG, archives/, repo-profile.json with the default autopilot block and template_id stamp, .gitignore with TASK.md, state-files-gate and state-fresh CI gates; the clone's git points at the hook pack) plus a user-facing README from `templates/new-repo/` (banner picture, CI badges, quick start, features, how to use, file layout, tests, links to SPEC, DECISIONS and GLOSSARY; `docs/` for longer guides). It pushes main once and leaves the clone on a feature branch. git-safety-guard (PowerShell and Python) allows a commit on main only when the repo has no commit yet, has a remote, and every remote answers with no branches; and a push of main only when the destination answers with no branches. Force pushes, `--all`, `--mirror`, hook skips and pushes of other branches onto main stay denied; an unreachable remote counts as not empty. state-init and safe-repo-preflight say: new repo, use the new-repo path; never hand-make main.
- **Rejected:** a bypass switch for the guard; allowing a repo with no remote (a real repo before its first push would lose the guard; D-2026-12-18-throwaway-repos); GitHub's auto_init README (it makes a commit, so the template would need a PR into a bare repo).
- **Extends:** D-2026-12-02-git-safety-guard, D-2026-12-18-throwaway-repos.
- **Reopen if:** an agent seeds main in a repo that already had work, or a new repo needs a different starter layout.

## D-2026-12-20-new-repo-checks: new repos also get the secret scan and the no-CLAUDE.md check
- **Why:** PR 207 gave new repos only the two state gates. Owner, 2026-12-20 (via the project coordinator): the full template is wanted, universal.
- **Decision:** new_repo.py also copies `no-claude-md.yml` with `check_no_claude_md.py`, its test and `.python-version`, and a new `secret-scan.yml` (skills/git-checker/hooks; runs the sha256-pinned gitleaks from `fetch-gitleaks.sh` on a PR's new commits or the pushed commits on main) with `run-gitleaks.sh`, `.gitleaks.toml` and `.gitleaks-version`; `.tools/` is git-ignored. state-init offers the same copies to repos with CI. All of them join the template-drift list, so TEMPLATE-ID changes.
- **Extends:** D-2026-12-19-new-repo-path, D-2026-12-15-hook-pack-gitleaks.
- **Reopen if:** the gitleaks download in CI is blocked or too slow for small repos.

## D-2026-12-19-default-integration: integration is the default branch mode
- **Status:** accepted, 2026-12-19 (the owner)
- **Source:** the owner's plugin handoff of 2026-12-19, part 2: "Default branch mode is integration: most of his work is multi-agent."
- **Decision:** `scripts/new_repo.py create` defaults to `--mode integration` with `--integration-branch feat/<name>`; short-lived only when passed. The new-repo skill (step 2) and state-init (step 1c) put ⭐ on integration; short-lived only when the owner says one agent works the repo. `repo_profile.py branch-mode` names integration as the starred default when the mode is not chosen.
- **Not changed:** a repo that already saved its branch mode keeps it.
- **Reopen if:** most new repos end up worked by one agent.

## D-2026-12-19-agents-own-repo-files: agents write and keep every repo file; the owner never edits one by hand
- **Status:** accepted, 2026-12-19 (the owner)
- **Source:** the owner's plugin handoff of 2026-12-19, part 3: "The owner never edits repo files by hand; agents write and keep SPEC, README, GLOSSARY and all template files current."
- **Decision:** the new-repo SPEC template, state-init (SPEC line), the new-repo skill (step 6) and the new-repo STATE `[NEXT]` line say agents fill SPEC.md and the README feature table from the owner's requests, citing where each line came from, and keep them current. No WS line asks the owner to edit a repo file. Raw values (`[SOT]`) still go in only after the owner's yes.
- **Reopen if:** the owner wants to write a file himself.

## D-2026-12-19-automode-entries: PC setup offers the owner's auto mode entries, written only on his yes
- **Status:** accepted, 2026-12-19 (the owner)
- **Source:** the owner's plugin handoff of 2026-12-19, part 4: agents kept getting blocked by Claude Code auto mode when they merged their own PRs, though repo-profile.json autopilot trust rung 3 allows it.
- **Fact:** auto mode reads `autoMode` only from `~/.claude/settings.json`, managed settings or `--settings`, never from a repo's `.claude/settings*.json` (code.claude.com/docs/en/auto-mode-config), so it cannot ship inside repos.
- **Decision:** `templates/automode-entries.json` holds one environment entry (living-relation and research655 on GitHub) and two allow entries (merge an own PR there once every check on its head passed, per autopilot rung 3; delete a merged feature branch the agent made, never an integration branch or another person's). The pc-setup skill shows them as an optional step and runs `scripts/automode_entries.py apply --yes` only on the owner's yes; it keeps `"$defaults"` in each list and every existing entry and adds nothing twice. doctor reports whether they are present. Never written by an agent on its own.
- **Reopen if:** auto mode starts reading rules from repos, or cloud environments gain a place for user auto mode rules.

## D-2026-12-19-announce-plugin-updates: every plugin update is announced in the chat
- **Status:** accepted, 2026-12-19 (the owner); line wording superseded by D-2026-12-23-short-update-line (no version or ID in the line)
- **Source:** the owner's plugin handoff of 2026-12-19, part 5: plugins update mid-chat with no notice (the synced folder changed from `workstation-core` to `workstation-core~g2` and a new skill appeared); every update must be announced.
- **Decision:** `hooks/plugin-update-announce.py` runs on SessionStart (startup, resume) and UserPromptSubmit (Claude Code) and on Cursor's sessionStart. It reads the running copy's version (claude.ai synced counter, Cursor `.source-commit`, command-line install commit or git HEAD, else TEMPLATE-ID) plus a fingerprint of plugin.json, TEMPLATE-ID, SETUP-ID, DECISIONS.md and CHANGELOG.md, and compares it with the last one this session saw (`<Claude config>/plugin-update-seen/<session id>.workstation-core.json`, never in a repo; own files older than 14 days removed). First run only records; an unchanged version says nothing; a change tells the agent to end its next reply with one plain line, once: `WS updated from <old> to <new>: <one-line summary>`, the summary taken from the decision entries new since the old version. The line format is in the injected plain-reporting rule.
- **Not covered:** Cursor's prompt hook cannot add context, so Cursor announces at the next chat start (compared with the last Cursor chat on that PC). If an update deletes the old folder before Claude Code reloads its hooks, that prompt's check cannot run; the next prompt or resume catches it.
- **Reopen if:** the line shows when nothing changed, or an update goes unannounced.

## D-2026-12-20-ask-visibility: every new repo asks private or public; no default
- **Status:** accepted, 2026-12-20 (the owner)
- **Source:** the owner, 2026-12-20: "Change private by default, to a prompt that must fire, asks for user choice."
- **Decision:** `scripts/new_repo.py create` takes `--visibility private|public` with no default and stops (exit 2, nothing created) without it. The new-repo skill asks the owner every time, in the same round as any other missing detail, unless he already said private or public for this repo in the request. `--public` is gone. Replaces the "private by default" part of D-2026-12-19-new-repo-path.
- **Reopen if:** the owner wants a default again.

## D-2026-12-20-merge-list: PRs waiting for the owner's merge are listed under the open questions, every reply, read live
- **Status:** accepted, 2026-12-20 (the owner); part superseded by D-2026-12-23-merge-now-list (only PRs ready to merge now are listed, as links at the end of the reply); repeating part superseded by D-2026-12-25-merge-list-read-live (listed again only when a fresh read shows it still open and ready); printing part superseded by D-2026-12-23-one-page-rules (full text now in the pr-closeout skill)
- **Source:** the owner, 2026-12-20: "Any time merges have to be done by the user, the agent lists every pr needing a merge, in merge order, under the open questions. Just like questions, it repeats until they're merged. And it always checks the live state of the pr in GitHub before hand."
- **Decision:** `memory/templates/pr-merges.md` (marker `pr-merges:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py`, the same way as the question rule. Every PR only the owner can merge (repo settings or rules need a person, trust rung, the agent's merge refused or blocked, no write access) goes in a `🔀 Waiting for your merge` section right under the open questions, one `- **Merge N:**` line each, in merge order (a PR goes before any PR that builds on it; else oldest first), in every reply until it merges or closes. Right before each reply the agent reads each PR's live state on GitHub (state, merged, mergeable state, check runs on its head); a merged or closed PR is reported once, then dropped; failing, running or missing checks and conflicts are shown and fixed if the PR is the agent's; when GitHub can't be read the line says `live: not checked (<why>)`. PRs the agent merges itself are not listed. The concise skill, `instructions/projects-AGENTS.md` and the hookless paste texts (account, project, cloud, Cursor) carry the same rule.
- **Fix found on the way:** Claude Code caps each hook's output at 10,000 characters and shows only a 2,000-character preview of the rest without asking the agent to read it (code.claude.com/docs/en/hooks, "JSON output"). The rules-inject text was already about 12,600 characters, so the PR-watch and plain-reporting rules were cut off in Claude Code sessions. `hooks.json` now runs rules-inject twice, `-Part 1` (memory store, questions, plugin problems) and `-Part 2` (PR watch, plain reporting, merge list); `run-ps.sh` passes the argument to `rules_fallback.py`. Each part stays under 9,500 characters (repo test). Cursor still gets one block.
- **Not in handbuilt-cad:** the rule is universal workflow, owned by workstation-core (WS universal, HB CAD only; HB gets no reference to WS).
- **Rejected:** a numbered list (question lists never use numbers; `Merge N:` keeps the order without looking like a question ID); trusting the last known state (the owner asked for a live check each time).
- **Reopen if:** the list shows PRs the agent could merge itself, or the hook cap changes.

## D-2026-12-20-skills-spec: skills follow the Agent Skills spec, checked in CI
- **Status:** accepted, 2026-12-20 (the owner)
- **Source:** the owner, 2026-12-20: review the plugin's skills against https://agentskills.io/specification and its guides, then fix every finding.
- **Decision:**
  - Every `skills/*/SKILL.md` passes the official skills-ref check (pinned `skills-ref==0.1.1`) plus this repo's rules, in `scripts/check_skills.py`, run by `plugin-validate` and by the repo tests: frontmatter is valid YAML (a description with `: ` is a `>-` block); only the spec's fields and Claude Code's own skill fields; `allowed-tools` space-separated; the description starts with "Use" in the user's words (no internal file or field names), under about 350 characters; body under 500 lines and about 5,000 tokens (characters / 4); no link to a missing file.
  - Plugin files are written `${CLAUDE_PLUGIN_ROOT}/...` (Claude Code fills it in inside SKILL.md bodies; forward slashes work on Windows). Each skill that uses it carries one fallback line (the plugin's install folder, two levels above the skill's folder); side files say the same, since only SKILL.md bodies are filled in. A skill's own files use `${CLAUDE_SKILL_DIR}` or a path relative to the skill. Files in the user's repo are worded "the repo's ...". The old `<plugin>`, `<workstation>` and `<workstation-core>` placeholders and bare plugin top-level paths fail the check.
  - Detail moves to the skill's side files (`references/`, or the folder it already has) with a "Read <file> when <situation>" line; must-follow rules and gotchas stay in SKILL.md; no rule is dropped. Gotchas are added only when the repo shows the trap (code, decisions, backlog, tests).
  - `commands/<name>.md` wrappers copy the skill's description word for word (checked).
  - Skills with trigger risk keep `evals/trigger_queries.json` (near-miss negatives) and `evals/evals.json`; `scripts/skill_trigger_eval.py` measures trigger rates by hand with a signed-in CLI, never in CI.
  - wizard (upstream copy) records its local changes in `skills/wizard/UPSTREAM.md` (space-separated `allowed-tools`; sections summarized, upstream text kept in `reference/skill-detail.md`).
- **Rejected:** renaming the existing skill subfolders (`principles/`, `reference/`, `hooks/` are allowed by the spec); a CI trigger-rate run (needs a sign-in and model calls).
- **Reopen if:** the spec or Claude Code changes the frontmatter fields or the size guidance, or Claude Code stops filling `${CLAUDE_PLUGIN_ROOT}` in skill bodies.

## D-2026-12-21-question-cards: every ID'd question goes on a tappable card, always on
- **Status:** accepted, 2026-12-21 (the owner); part superseded by D-2026-12-23-questions-in-full (the reply writes every open question out in full, never one line "on the card"); printing part superseded by D-2026-12-23-one-page-rules (full text now in the concise skill); part superseded by D-2026-12-23-questions-open-elsewhere (in a project session, sending the text again lets only those questions through); part superseded by D-2027-01-01-no-other-without-a-box (no `Other` choice on a card with no typing box)
- **Source:** the owner, 2026-12-21: tappable question cards "should be built into WS as an always on feature", and "Every question card needs to have an other option for me to type in an answer".
- **Decision:**
  - `memory/templates/question-cards.md` (marker `question-cards:v1`) is printed at every session start by `hooks/rules-inject.ps1` and `hooks/rules_fallback.py` (part 2 of 2 in Claude Code; part 1 has no room under the 10,000-character cap), with a one-line pointer in the question rule. Every ID'd question to the owner goes on a tappable card when the surface has a card tool (claude.ai project threads `request_decision`, Claude Code `AskUserQuestion`, Cursor `AskQuestion` where the model has it); plain text in the question-rule format is the fallback (subagents, headless runs, surfaces with no card tool).
  - One card per question. The question starts with its ID, each choice label with its letter, the ⭐ pick is first (`a) ⭐ ...`) and is the card's recommended choice where the tool has that field. Every card lets the owner type an answer: `AskUserQuestion` has its own "Other" box; a card without one (`request_decision`) ends with `<letter>) Other (type your answer)`, and the agent acts on the typed words and closes the card with that choice.
  - The reply still lists every open question under ❓, one line each (`- **A1 <question>:** on the card`, no choices); no second card while one is open. A question on a card needs no `Checked:` line; the doc search still runs on the card's text.
  - `hooks/ask-guard.py` enforces it: it records each card's question IDs (card call and transcript); a text message (PreToolUse on the hearthbot reply and post_message tools) or a finished reply (Stop, Claude and Cursor) with an ID'd question with lettered choices that never had a card is held once with the card steps. Sending the same text again means no card tool here: no more card holds that session. A badly shaped card (no ID, unlettered labels, no ⭐, no Other choice on `request_decision`) is held once per session. A doc hit is shown before the card ask, so an answered question is never carded. `request_decision` joins the PreToolUse matcher.
  - The hookless paste texts (project, account, Cursor, cloud, Claude Code CLAUDE.md), `projects-AGENTS.md`, grill and concise carry the same rule.
- **Rejected:** holding every text question until a card is posted (blocks surfaces with no card tool); several questions on one card (the owner answers one at a time); a second Other choice on `AskUserQuestion` (it already has one).
- **Reopen if:** a surface's card tool changes name or shape, or the owner finds the one-time hold noisy on a surface with no cards.

## D-2026-12-21-mit-license: the plugin is MIT licensed
- **Status:** accepted, 2026-12-21 (the owner's B2 answer: "Open license (MIT)")
- **Source:** the owner, 2026-12-21, after `claude plugin validate .` warned that the plugin directory refuses a plugin with no license.
- **Decision:** `LICENSE` at the repo root is the MIT license (copyright living-relation); `.claude-plugin/plugin.json` says `"license": "MIT"`. Third-party parts keep their own notices (THIRD-PARTY.md).
- **Rejected:** a private, all-rights-reserved notice; no license.
- **Reopen if:** the owner changes the license.

## D-2026-12-21-session-start-rules-stay: session-start keeps its working-session rules in SKILL.md
- **Status:** accepted, 2026-12-21 (the owner's B3 answer: "Keep them in place")
- **Source:** the owner, 2026-12-21: session-start's body is about 3.2k tokens after the skills-spec work; its "Rules for the working session" (about 450 tokens) could move to a side file.
- **Decision:** they stay in `skills/session-start/SKILL.md`, because they apply every session and a side file is read only when pointed to.
- **Rejected:** moving them to `references/`.
- **Reopen if:** session-start's body nears the 5,000-token limit.

## D-2026-12-22-cloud-git-hooks: a SessionStart hook switches the git hook pack on in cloud clones
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from sr-tools, cloud environment Default); cloud-only limit and "any other value is left alone" part superseded by D-2026-12-23-git-checks-on-pcs
- **Source:** the owner, 2026-12-22: "The plugin's git hooks (state lint, source-of-truth check, secret scan at commit) never run in cloud sessions. Nothing switches them on in a cloud clone."
- **Context:** (Corrected 2026-12-23: this entry first said that setup points `core.hooksPath` at `hooks/git` on a PC. It never did; there it was set by hand per repo, and only after a yes to state-init's hook question.) A cloud clone is fresh every session and nothing set it, so commits there skipped the state lint, the source-of-truth check and the secret scan. Checked 2026-12-22 in a fresh cloud session: `git config core.hooksPath` was empty in both clones. A cloud environment setup script may run before the synced plugin folder exists, and a plugin update can rename that folder (`handbuilt-cad` became `handbuilt-cad~g2`).
- **Decision:**
  - New SessionStart hook `hooks/cloud-git-hooks.py` (Claude Code, through `run-py.sh`), run every session, only when `CLAUDE_CODE_REMOTE=true`.
  - It sets each clone's local `core.hooksPath` to the running copy's `hooks/git` when the value git uses is empty or an older copy of this plugin's pack (its plugin folder is `workstation-core`, or a gone path under `.claude/plugins`). Any other value is left alone.
  - When it sets the path and the repo has `.githooks` with no `workstation.chainHooksPath`, it sets that to `.githooks` (as setup does, D-2026-12-08-keep-hooks-path).
  - No gitleaks found (repo `.tools`, plugin `.tools`, PATH): it downloads the pinned version into `~/.local/bin` (on PATH in cloud sessions), sha256-checked against `scripts/fetch-gitleaks.sh`. A repo `.githooks/pre-commit` that runs `run-gitleaks.sh` fails without it.
- **Rejected:** the cloud environment setup script (may run before the plugin folder exists, and a renamed folder would break it); setting the path once (a plugin update can rename the folder); overriding a repo's own hooks path.
- **Reopen if:** Claude Code stops setting `CLAUDE_CODE_REMOTE` in cloud sessions, or cloud clones start arriving with a hooks path set.

## D-2026-12-22-question-id-per-repo: question IDs are unique per repo, "not yet" is an answer, plugin problems reach the main chat
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from custom-pdm and claude.ai project chats, parts 1 to 4); letter habit superseded by D-2026-12-22-thread-letters; three-part printing superseded by D-2026-12-23-one-page-rules (one page); main chat posting every plugin-problem block for the owner superseded by D-2026-12-23-direct-project-handoffs
- **Source:** the owner, 2026-12-22: the main chat's `ask_decision` cards were never checked by the ask-guard hook; in custom-pdm, K1, J4, J5 and J7 each meant two different questions (both K1 cards open at once on 2026-12-21); E3 stayed on the open list after a "not yet" answer; an HB plugin-problem block from 2026-12-22 sat in a thread until the owner asked.
- **Decision:**
  - The ask-guard PreToolUse matcher in `hooks/hooks.json` also covers `mcp__hearthbot__ask_decision` (the guard already handled it). A test checks that every card tool Claude Code can call (`AskUserQuestion` and each hearthbot name in the guard's `CARD_TOOL`) matches the matcher. The question-card rule names `ask_decision` for a claude.ai project's main chat.
  - Question rule (`memory/templates/questions.md`): an ID is used once per repo, across all chats. Before asking, read `Question_Counter` in the root STATE.md and the open questions in the project's other threads, take the next free ID, and record it in the same turn; if another chat already has the ID, take the next one. A chat that runs beside others keeps to its own letter while it can.
  - Question rule: a "not yet", "hold" or "later" answer is an answer. The question leaves the open list and goes into STATE with what it waits for; ask again only when that has happened.
  - Plugin-problem rule (`memory/templates/plugin-problems.md`): in a claude.ai project, the main chat posts every block in full for the owner as soon as a thread writes one, and the thread sends it there. A note in BACKLOG or STATE does not replace the block.
  - The project paste text (`instructions/claude-project-instructions.md`) carries the same three rules, like the card and merge-list rules already there: the paste text is the backup when the plugin's session-start rules don't load, and its card-tool list would otherwise miss `ask_decision`. (The main chat does load the session-start rules; whether its PreToolUse hooks run is unverified.)
  - The session-start rules now print in three parts (`rules-inject -Part 1/2/3`; part 1 memory store and questions, part 2 plugin problems, PR watching and plain reporting, part 3 merge list and question cards), because part 1 had no room under Claude Code's 10,000-character hook cap (D-2026-12-20-merge-list). Each part stays under 9,500 characters (tests).
- **Rejected:** an ask-guard check that an ID is free across chats (the hook cannot see other chats; a check against `Question_Counter` alone would also hold a re-listed open question); a fixed reserved letter per thread as a hard rule (a plain repo with no coordinator has no one to hand out letters, so it stays a "keep to your own letter while you can" habit); trimming older rule text to fit two parts (risks losing a rule).
- **Reopen if:** two chats still reuse an ID after this, or a hook can read the project's other threads.

## D-2026-12-22-thread-letters: each thread asks with its own question letter, and a clash is re-IDed
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-1)
- **Source:** the owner, 2026-12-22: on 2026-12-21 "N1" was a sign-in card in one thread and, minutes later, a card about deleting 7 old files in another; N1 was also used in the main chat on 2026-12-18; PRs 731 and 732 both took H4. The STATE counter only moves when a PR merges, so parallel threads read the same value, and "N1 b" could have hit the delete question.
- **Decision:** an ID is unique across every open question in the project, not just one chat. The coordinator gives each thread its own letter in its brief, and the thread uses only that letter. With no letter given, the chat checks the counter on the trunk, the counter in every open PR and the other chats' open cards, then takes the next letter nobody is using. If two open questions share an ID, the newer one is re-IDed and the chat says so. In `memory/templates/questions.md`, `skills/coordinator-kit/SKILL.md` (the brief names the letter) and the project paste text.
- **Supersedes:** the "keep to your own letter while you can" habit and the rejected "fixed reserved letter per thread" in D-2026-12-22-question-id-per-repo: where a coordinator exists, the letter is now handed out; a repo with no coordinator uses the check above.
- **Reopen if:** two open questions still share an ID after this.

## D-2026-12-22-state-lint-short: the state check flags long lines, extra next steps and an old verified commit
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-2)
- **Source:** the owner, 2026-12-22: that repo's STATE.md passed the lint with one 1,471-character line, 6 entries under Next Single Step (5 tagged [OPEN] or [WAIT]), over 20 decisions in Latest_ADR and a Last_Verified_SHA a month old. Both plugins' own STATE files also had very long lines.
- **Decision:** `scripts/state/state_lint.py` warns on a line over 300 characters, more than 2 entries under Next Single Step, any bracketed tag there except [NEXT], more than 3 ids in Latest_ADR, and (with `--repo`, root STATE.md) a Last_Verified_SHA more than 10 first-parent commits behind HEAD. Warn mode first: warnings print as `WARN` lines and exit 0; `--strict` or `WORKSTATION_STATE_LINT_STRICT=1` makes them fail. The Stop hook and pre-commit still block only on the schema violations. Rule text in `.claude/rules/00-state-protocol.md` and state-closeout: open or waiting items go to BACKLOG.md or the owner's question list, never under Next Single Step.
- **Reopen if:** repos are cleaned up (then make strict the default), or the limits prove too tight.

## D-2026-12-22-mode-line-guard: a reply without its Mode line is held once
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-3)
- **Source:** the owner, 2026-12-22: asked on 2026-12-18 for the branch mode at the bottom of every reply (D-2026-12-18-mode-footer); in one thread 3 of 18 replies since had it. Nothing checked it.
- **Decision:** the plain-reporting rule says the last line of every reply in a set-up repo (one with repo-profile.json) is `Mode: <mode>` or `Mode: not set`, exempt from the no-jargon rule. The ask-guard hook holds a hearthbot reply or post, or a finished reply (Stop), without it once per session, then lets it through. The Stop check skips a turn that talked to the owner through hearthbot tools, because its final text is not shown to the owner.
- **Reopen if:** the line is still missing often (then hold every time), or it gets in the way where the owner doesn't want it.

## D-2026-12-22-live-branch-mode: every session reads the live branch mode, and a wrong Mode line is held
- **Status:** accepted, 2026-12-22 (the owner)
- **Source:** the owner, 2026-12-22: "Your threads are not using the same Branch mode that you are. You failed to communicate it or something did not enforce it. That's something that needs to be fixed." Earlier the same day: "set the WS mode to short lived" and "a branch mode should be set already ... It should be communicating the mode to all of the threads."
- **Context:** three gaps let a project thread show `Mode: not set` for hours after the owner saved short-lived on main (HB PR 166). (1) The mode came from the checkout's own repo-profile.json: a branch that started before the change still had the old file, so state-inject and the guard both said "not set", and the guard enforced that stale value. (2) A cloud or claude.ai project session starts in the folder that holds the clones (for example /home/user), not inside one; state-inject printed nothing there and the guard checked nothing. (3) The guard only checked that some `Mode:` line existed, never its value, and only once per session, and nothing told a running session that the mode changed.
- **Decision:**
  - The binding mode is the newest saved answer (`state_paths.live_profile`): this checkout's repo-profile.json, unless a remote trunk (origin's integration branch, base branch or default branch) saved a different mode that this branch has not changed since it split off; then the trunk wins. A branch that changed the mode itself (committed or not) keeps its answer. `--fetch` refreshes the trunk refs first, at most every 10 minutes per clone (stamp in the git folder's workstation/ folder, 6-second limit, no credential prompts).
  - A folder that holds set-up clones one level down gets one mode per clone (`state_paths.py --modes`; more than 6 means a projects root: none). The footer is `Mode: <mode>` when they agree, else `Mode: <repo> <mode> · <repo> <mode>`.
  - state-inject (and its Python fallback) fetches and prints the live mode at every session start and compaction, in a repo or in such a folder. session-start's scan says when the trunk's mode overrides this branch's copy. pr-ci-guard reads the same live profile for integration-mode handling.
  - ask-guard re-reads the live mode (with the throttled fetch) before each reply: a Mode line with the wrong value is held every time with the exact line to use and an order to work in that mode; a missing line is held once per session, and once more after the live mode changes.
  - The project paste text: when the owner changes a repo's mode, the main chat tells every open thread at once.
- **Rejected:** a per-session mode setting (D-2026-12-18-mode-footer); trusting the coordinator to relay every change (it missed one); always taking the trunk's file (the branch that saves a new mode would be held to the old one until it merged).
- **Reopen if:** the fetch slows replies, or a repo's trunk is not on origin.

## D-2026-12-22-copy-ready-handoffs: a reply that asks the owner to pass something on carries the handoff
- **Status:** accepted, 2026-12-22 (the owner); part superseded by D-2026-12-23-direct-project-handoffs (projects send handoffs themselves; the copy-ready block is the fallback)
- **Source:** the owner, 2026-12-22: "If you need me to tell another chat to do something you need to do it with a handoff so that I can copy it" and "That also needs to be enforced as a rule."
- **Context:** agents ended replies with to-dos like "tell the HB chat to rerun the check", leaving the owner to write the message. The self-contained handoff rules existed only for plugin-problem blocks (D-2026-12-15-plugin-problems-report).
- **Decision:** when a reply asks the owner to tell, pass, paste or forward anything to another chat, thread, project, agent or session, the same reply carries the whole handoff in one fenced code block, ready to copy, written as self-contained as a plugin-problem block (who it is for, why, the full end state, exact steps or text, each part opening with a Check). An agent that can reach that chat itself (`message_coordinator`, `message_thread`) does it instead. In the plain-reporting rule and the account, project, cloud and Cursor paste texts. ask-guard holds a message (pre) whose lines ask for such a relay and that has no code block, at most twice in a row; a finished reply (Stop) once. Lines in the agent's own sections (Done, Next, Found) and lines asking the owner themselves ("tell me") do not count.
- **Reopen if:** the guard holds messages that ask no relay, or the owner wants files to count as the handoff.

## D-2026-12-22-project-session-guard: the reply guard fits claude.ai project sessions
- **Status:** accepted, 2026-12-22 (found the same evening, right after D-2026-12-22-reply-shape-checks went live)
- **Problem:** two things the guard assumed are not true in a claude.ai project session (main chat or thread). Plain text at the end of a turn never reaches the owner there (only hearthbot calls do), yet the stop side held it for a missing Mode line. And such a session keeps no transcript on disk, so the check for a second question card while one is open, which read the transcript, never fired on the one surface that has those cards.
- **Decision:**
  - The stop side skips the handoff, merge-list, end-of-turn and Mode checks when the session is a project session: `CLAUDE_CODE_PROJECTS_SESSION=1`, a hearthbot call in the turn, or a hearthbot call this guard saw earlier in the session. Every hearthbot reply or post is still checked before it is sent.
  - The open-card check keeps its own record when no transcript can be read: the IDs of the last request_decision or ask_decision card the guard let through. A new card with another ID is held once; sent again it goes out and becomes the open card. A `close_decision` call clears the record, so the guard now also runs before that tool.
- **Known limit:** a card the owner answered by tapping is not seen by any hook, so the next card is held once with a note to send it again if the earlier one was answered.
- **Reopen if:** project sessions start to keep a transcript, or the one extra hold after a tapped answer costs more than it saves.

## D-2026-12-22-reply-shape-checks: three reply rules that were text only are now checked
- **Status:** accepted, 2026-12-22 (the owner's rule audit); part superseded by D-2026-12-23-owner-action-replies (the end-of-turn sections) and D-2026-12-23-merge-now-list (the merge section)
- **Source:** the owner, 2026-12-22: "make sure they're all actually enforced otherwise they're a waste and it's just bloat." The audit of that day found the end-of-turn sections, the merge list and one-card-at-a-time written down but checked by nothing.
- **Decision:** ask-guard also checks, on a hearthbot reply or post before it is sent and on a finished reply:
  - End-of-turn sections: a reply of 60 words or more in a set-up repo with none of the section headings (Done, Found, Next, Blockers, Open) is held once per session. A short direct answer is exempt. The rule is now in the plain-reporting rule, where every session reads it.
  - Merge list (D-2026-12-20-merge-list): a reply that says a pull request waits on the owner's merge, with no `Waiting for your merge` section, is held, at most twice in a row. The agent's own planned merges do not count.
  - One card at a time (D-2026-12-22-one-card-at-a-time): one AskUserQuestion call with more than one question is a card-shape problem (held once per session); a request_decision or ask_decision card sent while an earlier card has no answer or close after it is held once per new card. Unsure whether the earlier card was answered means not held.
- **Rejected:** holding every reply without sections (short answers are allowed to skip them); requiring both Done and Next (a section with nothing in it is left out).
- **Reopen if:** these hold replies that follow the rules, or the rules are still broken often (then hold every time).

## D-2026-12-22-one-card-at-a-time: one open question card at a time, most blocking first
- **Status:** superseded by D-2027-01-01-every-question-on-a-card (every open question gets its card, many open at once); was accepted, 2026-12-22; part superseded earlier by D-2026-12-26-cards-once-text-repeats (the owner's plugin-problem report from st185-link-ecu-config, part WS-4)
- **Source:** the owner's standing rule of 2026-12-18: "ask all questions using a mult choice card i can click, one at a time". The card rule allowed up to 4 per call and never said to wait.
- **Decision:** one open card at a time in each chat; the next card goes out only after the last one is answered or closed. Ask the question that blocks the most work first and keep working on the rest meanwhile; the other open questions wait in the reply's question list. In `memory/templates/question-cards.md` and every paste text that carries the card rule.
- **Reopen if:** the owner wants several cards at once again.

## D-2026-12-22-name-deletes: before asking to delete anything, name each item in plain words
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-6); part superseded by D-2026-12-23-agent-cleanup (the agents' own leftovers are named after the delete, with no question)
- **Source:** the owner, 2026-12-15, after an agent listed files to delete by bare codes and the owner almost approved one they wanted: "rather than giving arbitrary file names as a string of letters and numbers, tell me what it is next time. you almost deleted something i didn't want you to."
- **Decision:** before asking for a yes to delete, overwrite or replace anything, say what each item is in plain words, what replaces it and whether it can be undone. An ID or file code goes in brackets after the name, never alone. A general "delete the old files" is not a yes for an item the owner has not seen named. The standing permission to clean up merged branches is unchanged. In `memory/templates/question-cards.md`, the shared memory section and every paste text.
- **Reopen if:** the owner wants a different format for delete lists.

## D-2026-12-22-plain-update-line: plugin update lines show one plain item, with no repeats
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-7)
- **Source:** the owner, 2026-12-22: update lines repeated themselves ("One tolerance block per part type; One tolerance block per part type, in one table"), used jargon, and one reply carried three of them.
- **Decision:** the update announcer uses the changelog titles when there are any, otherwise the decision titles; drops a title that repeats another (same words, or one starts the other); shows one item plus "(+N more)". When an earlier line was not sent yet (no assistant message in the transcript carries it), the new line covers from the oldest unsent version to the newest and replaces it. Decision and changelog titles say what changes for the owner, with no hook, script or file names (CONTRIBUTING; a test checks new titles).
- **Reopen if:** the line still repeats or carries jargon.

## D-2026-12-22-template-refresh-ask: the "repo files are behind" question is asked once and remembered
- **Status:** accepted, 2026-12-22 (the owner's plugin-problem report from st185-link-ecu-config, part WS-8); "ask once on a card" part superseded by D-2026-12-22-auto-template-refresh
- **Source:** the owner, 2026-12-22: the session-start notice told agents to ask about refreshing a repo's template files; st185-link-ecu-config fell behind and no such question ever reached the owner.
- **Decision:** the notice says to ask once, on a card, after the current task's first result: a) refresh now, b) not until the next version. In a claude.ai project thread only the main chat asks. On b), `scripts/markers.py defer-repo` saves the answer with the current TEMPLATE-ID as `template_refresh_deferred` in repo-profile.json (committed in the branch's PR), and the notice stays quiet until the TEMPLATE-ID changes. `stamp-repo` clears it.
- **Reopen if:** the question is still never asked, or the owner wants refreshes without asking.

## D-2026-12-22-auto-template-refresh: a repo whose workstation-core files are behind is refreshed without asking
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat); "no question" superseded by D-2026-12-24-auto-update-switch, then by D-2026-12-24-one-update-question (one yes/no question); no question again since D-2026-12-27-repo-files-update-themselves
- **Source:** the owner, 2026-12-22, on the "repo files are behind" question: "It should just do it automatically".
- **Decision:** when the session-start notice says a repo's template files are behind (or not stamped), the agent refreshes them itself after the current task's first result, with no card and no question: branch, state-init refresh mode (its plan goes in the PR), `markers.py stamp-repo`, and the PR goes through the repo's normal route (checks, merge per its branch mode). The repo's own rules still bind; a repo that the rules or the owner's notes keep out of workstation-core rollouts is skipped with a one-line note. In a claude.ai project thread, the thread tells the main chat and the main chat starts the refresh, so two threads never refresh the same repo. The doctor skill and state-init refresh mode say the same. `markers.py defer-repo` stays as a quiet switch for one TEMPLATE-ID.
- **Supersedes:** the "ask once on a card" part of D-2026-12-22-template-refresh-ask.
- **Reopen if:** an automatic refresh breaks a repo's own files, or the owner wants to be asked again.

## D-2026-12-22-python-finder-time-limit: git commits and Claude sessions look for a real Python first and never wait long on one
- **Status:** accepted, 2026-12-22 (owner's plugin-problem report in the HB and WS Plugins project)
- **Source:** on a Windows Server PC every git commit, switch and pull hung with no message: the hook pack ran the Microsoft Store python3 placeholder (first on PATH), which never returned.
- **Decision:** `find_python` (`hooks/git/state-hook-lib.sh`, also sourced by `hooks/run-py.sh` for the Claude hooks) tries python, `py -3`, then python3; PATH folders outside `Microsoft\WindowsApps` first, WindowsApps last (a real Store Python lives there), then `command -v`. Each try must answer within `WORKSTATION_PY_PROBE_SECS` (default 5 s) or it is stopped, named on stderr and skipped. Python 3.8+ is required in both.
- **Reopen if:** a hook still hangs on a Python lookup, or the extra lookup time is noticed on commits.

## D-2026-12-22-setup-shortcut-always: the Workstation setup shortcut is made on every setup run
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat)
- **Source:** the owner, 2026-12-22: "If the desktop shortcuts are required for installing the setup, Claude needs to put them there automatically when you tell it to set the plug-in up".
- **Decision:** `install.ps1` makes the **Workstation setup** shortcut (toolkit shortcuts folder and Desktop) on every real run, whichever parts are chosen; it is the owner's way to re-run setup later. The entry carries `Always = $true` in `toolkit.psd1`; when part `shortcuts` is off, install runs `make-shortcuts.ps1 -AlwaysOnly`, which makes only that link and does no other shortcut clean-up. The other shortcuts (Health check, Desktop Commander, Claude Code, Cursor worker, Prune caches) still come only with part `shortcuts`. The pc-setup skill never asks about it. Setup itself does not need the shortcut: Claude runs `install.ps1` straight from the synced plugin copy.
- **Reopen if:** the owner wants all shortcuts made every run, or none without asking.

## D-2026-12-22-memory-all-profiles: setup links every Claude Code profile, and Claude Code in WSL, to the one memory store
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat)
- **Source:** the owner, 2026-12-22: "My PCs currently have a working shared memory store", "Verify that's true for both PCs and very that ws can set it up as is", and on Claude Code in WSL: "I do". A test on both PCs found that the second profile (~\.claude-personal) shares the store only through a setting added by hand, and that setup left it out.
- **Decision:** part `memory` of `install.ps1` also sets `autoMemoryDirectory` in each second profile (`ClaudeProfiles` in `toolkit.psd1`, today `.claude-personal`, plus any `~\.claude-*` folder with `plugins\installed_plugins.json`) to the same value as `~\.claude`: the main profile's link, which is how the owner's PCs already work. Inside WSL (default distro) `scripts/wsl-memory-link.py` makes the same kind of link (`~/.claude/projects/<key>/memory` -> the store under `/mnt/...`) and sets the same setting in each WSL profile. Nothing that is already set to another folder is changed (WARN), a folder with notes is never replaced, and no notes move. A PC with no WSL, or no Claude Code in WSL, is skipped. `uninstall.ps1` takes back only what install set.
- **Reopen if:** a second profile should keep its own notes, or WSL should use a different store.

## D-2026-12-22-doc-paths: the up-to-date check lists file names in agent docs that point at missing files
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat, card M1 a)
- **Source:** review of an outside tool (caliber-labs/ai-setup, MIT, read only, no code copied) that scores agent docs on whether the paths they name exist. Our skill checker only checked links inside skills; a renamed or removed file left the start-here guide and rules pointing at nothing.
- **Decision:** `scripts/check_doc_paths.py` (stdlib, no AI, read-only) reads every `AGENTS.md`, `.claude/rules/*.md`, `CONTRIBUTING.md` and the root STATE files, and lists each link target or backticked path whose first folder is in the repo but which exists neither from the repo root, nor from the doc's folder, nor in the plugin. History files (DECISIONS, BACKLOG, archives, CHANGELOG), placeholders, web links, home and absolute paths, git-ignored names and names in `.doc-paths-ignore` are skipped; bare file names with no folder are not checked (too many are files a tool makes later). The doctor report shows each miss with its doc and line and the fix; this repo's own docs must pass (a repo test).
- **Reopen if:** it flags names that are fine often enough to be ignored, or misses dead names the owner finds.

## D-2026-12-22-refresh-keeps-hand-edits: the automatic repo-file refresh never overwrites a file someone changed in the repo
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat, card M1 a)
- **Source:** same review: that tool records what it wrote and refuses to overwrite a file edited by hand since. Our refresh became automatic the same day (D-2026-12-22-auto-template-refresh), and the drift check could only say a copy DIFFERS, not whether it was old or changed on purpose.
- **Decision:** `skills/git-checker/template-history.json` holds a fingerprint (sha256, line endings ignored) of every version of each template the plugin has shipped, seeded from git history and never pruned. `template_drift.py` now reports SAME, BEHIND (an older shipped version: safe), EDITED (matches no shipped version: changed in the repo) or MISSING. `--apply` copies only BEHIND copies; the refresh lists EDITED ones in its PR with the template diff, for the owner to merge by hand. A template change must run `template_drift.py --record` (a repo test fails otherwise). The doctor shows BEHIND and EDITED copies.
- **Replaces:** the DIFFERS status and "copy the DIFFERS files" in the state-init refresh and the doctor skill.
- **Reopen if:** a copy that was never edited shows EDITED (a lost shipped version), or the owner wants edited copies overwritten.

## D-2026-12-22-profile-follows-state-folder: the up-to-date check finds the repo profile the same way the state tools find the state folder
- **Status:** accepted, 2026-12-22 (plugin problem report from the owner, HB and WS Plugins project)
- **Source:** in a repo whose template files live in a sub-folder named only by `WORKSTATION_STATE_DIR` (a cloud session, no git config), the doctor said "no repo-profile.json here" while its State row read that folder fine. So the repo was never reported BEHIND and the automatic refresh notice never fired. The Autopilot row read the repo root even when git config named the sub-folder.
- **Decision:** `markers.profile_file` (doctor Repo files row, `repo-status`, `stamp-repo`, `defer-repo`) uses `state_paths.state_subdir`: env `WORKSTATION_STATE_DIR`, then git config `workstation.stateDir`. The doctor's Autopilot row reads the same profile and its fix command names that folder. The `markers-check` session-start hook reads the env value before git config. A profile at the repo root still wins. The doctor skill gives the full path of `template_drift.py` (`skills/git-checker/`).
- **Reopen if:** a repo keeps one profile at the root and another in its state folder on purpose.

## D-2026-12-22-cloud-rules-pwsh: cloud sessions get the start-of-session rules again
- **Status:** accepted, 2026-12-22 (rule audit thread, HB and WS Plugins project; the owner asked for every rule to be enforced or dropped)
- **Source:** the audit ran each start-of-session hook in a cloud project thread. The cloud setup script now installs pwsh, so `hooks/run-ps.sh` runs `rules-inject.ps1` there instead of the Python fallback. That script quit silently on a machine with no projects root, so every cloud session (project main chat and threads) got none of the plugin's rules (memory store, questions, plugin problems, PR watching, plain reporting, merge list, question cards). On DansPC the same hook printed in 30 sessions in 7 days.
- **Decision:** with no projects root and `CLAUDE_CODE_REMOTE=true`, `rules-inject.ps1` prints the rules with `<Projects>` labels in place of the paths, the same as `hooks/rules_fallback.py`. A Windows PC with no projects root (not set up) stays silent, as before.
- **Reopen if:** the cloud setup stops installing pwsh, or cloud sessions get these rules some other way.

## D-2026-12-22-merge-guard-gaps: the merge guard also checks auto-merge, merges written with a variable, and Cursor merges
- **Status:** accepted, 2026-12-22 (rule audit thread, HB and WS Plugins project)
- **Source:** the audit read every merged PR of the last weeks against its check times: WS PRs 219 and 170 merged while tests were still running, WS 204 and HB 137 before one check finished. The merge guard did not see turning on auto-merge (`pulls/<n>/ccr/auto_merge`, which merges the moment GitHub's required checks pass, and HB requires none), a PR number held in a shell variable, or any merge in Cursor (its hook list had the guard on stop only).
- **Decision:** the guard treats turning on auto-merge like a merge, blocks a merge call whose PR number is a shell variable (it asks for the number written out), and runs on Cursor's preToolUse for Shell and the GitHub merge tool (exit 2 blocks there too).
- **Reopen if:** GitHub's own required checks cover every PR check in both repos, so the guard is only a second line.

## D-2026-12-22-artifact-keeper: a manual-only skill keeps one project's artifacts current and its library slim
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat); part superseded by D-2026-12-23-status-board-everywhere (the board itself is now made unasked)
- **Source:** the owner ran a trial thread whose only job was the project's artifacts, then asked for it in this plugin: "any project can use you basically as an agent running a thread specifically for artifacts in that project", "it must be manually called by the user", "it may spawn up to 2 subagents", and on its limits "lock yourself to just looking at artifacts updating them suggesting new ones suggesting compiling them together and asking to clean out old ones". The trial showed most "waiting on you" rows were wrong because they were copied from earlier readings, and that a page section the owner cannot act on is "no good".
- **Decision:** `skills/artifact-keeper/` (with `disable-model-invocation: true`, so only the user starts it; it never starts or schedules itself). It works on one project's artifacts and shared files only, with at most 2 helper agents. It reads every status live before showing it, keeps one status board (waiting list, finish line, stale meter, artifact verdicts), makes every board section link to the place to act, asks with each item named before any removal, treats the user's uploads as the user's, and ends every reply with a short linked list of the project's artifacts with a flag only on ageing ones. `board_data.py` builds the board's data for projects on GitHub; `references/board-data.md` holds the fields and the stale meter's formula. The skill is updated as the trial thread learns.
- **Reopen if:** the owner wants it to start by itself or on a schedule, or to work across projects.

## D-2026-12-22-coordinator-duties: every project's main chat runs as coordinator, loads the kit and checks its threads, and a guard holds it to that
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat); part superseded by D-2026-12-23-questions-in-full (open questions in full, no card links) and D-2026-12-23-owner-action-replies (what the coordinator posts); printing part superseded by D-2026-12-23-one-page-rules (section 5 of the page, full text in the coordinator-kit skill) and copy-ready blocks for the owner part superseded by D-2026-12-23-direct-project-handoffs
- **Source:** the owner, 2026-12-22: "Your whole purpose is to make sure the rules get followed and if they aren't, you fix it", and "The coordinator for every project should do that. That's supposed to be built into the coordinator kit ... We're just enforcing it more." That project's main chat had not loaded the coordinator kit until told to, gave threads no branch mode, passed on "waiting on you" claims that were not true, and never checked close-outs.
- **Decision:** (1) The duties load in every session with the rules (`memory/templates/coordinator.md`, rules-inject part 3, Cursor too): a claude.ai project's main chat, or any chat the owner makes coordinator, loads the coordinator-kit skill first, briefs each thread with each repo's branch mode and its own question letter, tells running threads when a mode changes, checks each thread report (Mode line, close-out marks, a true "waiting on you", copy-ready handoffs, card links, plugin-problem blocks) before passing it on, sends a miss back to the thread and turns a repeated miss into a WS enforcement fix, and keeps threads moving. Threads skip the block. (2) `hooks/coordinator-guard.py` enforces the parts a hook can see. The main chat and its threads share the same environment (checked 2026-12-22: both have CLAUDE_CODE_CHILD_SESSION=1 and CLAUDE_CODE_PROJECTS_SESSION=1), so the session is marked as the coordinator by its first start_thread or ask_decision call (tools only the main chat has) or by loading the kit. In a marked session it holds start_thread, ask_decision and post_message until the kit skill has been called (again after a compaction), holds a written thread brief with no branch mode or question letter, and holds a message to the owner that says something waits on him without a link, or lists an open question without a link to its card. A hold must never leave the owner with silence: the kit is asked for at most twice between compactions (a failed Skill call counts, a missing skill file holds nothing), the brief and reply holds happen once and the same call sent again goes through, a thread started with no brief text (straight on the owner's message) is only reminded until a message to the thread carries the mode and letter, "not waiting on you" lines pass, and a question whose card was just posted or rides on the same message needs no link. Each wake of a marked session gets a one-line reminder to check thread reports and thread states. (3) The coordinator-kit skill gains a claude.ai project section: how to brief, the report check with the GitHub reads behind each item, and what to do with misses and quiet threads.
- **Not covered by a hook:** whether a thread's report itself is complete (the main chat's incoming messages are not a stable format to parse), and mode-change messages to running threads. Those stay kit duties; the thread-side guards (Mode line, handoffs in ask-guard; close-out checks) catch them at the source.
- **Reopen if:** the main chat gets its own marker in the environment (then mark it at session start), or the guard holds a real coordinator message often enough to be noise.

## D-2026-12-22-closeout-check: every pull request is checked for its close-out, before and after the merge
- **Status:** accepted, 2026-12-22 (the owner in the HB and WS Plugins project chat: "make sure finished threads are running a PR close out after each merge or after each PR is created. Is that being enforced?" and "That also needs to be enforced as a rule"); "the `no-state-change` label skips the rewrite and archive marks" part superseded by D-2026-12-22-closeout-label-limits
- **Source:** a check of the 38 PRs merged on 2026-12-22 (HB 149-172, WS 216-229). Every one rewrote the trunk `STATE.md` (the `state-fresh` gate blocks otherwise), but only 23 had every close-out mark: HB 10 of 24, WS 13 of 14. 13 never archived their own branch state file (11 never made one, 1 archived a different file) and 2 had no `State:` line. Nothing checked those marks: the pr-closeout hook only reminds, after the PR opens, and nothing at all ran after a merge. GitHub branches were clean, but only because agents remembered.
- **Decision:** close-out becomes a check, not a reminder.
  - `skills/git-checker/hooks/pr-closeout-check.py` checks one PR for its marks: a `State:` line in the body; the trunk `STATE.md` rewritten when code changed; a trunk `STATE.md` the PR changes passes the state format (the `state_lint.py` rules without `--strict`, carried in the check because a repo's CI has no plugin scripts; a test compares the two so they cannot drift. The rule audit found the gap: the commit hook checks only the branch's own state file, so a 46-line trunk file with finished-item tags went through); this branch's own state file archived (`archives/STATE-<branch slug>-<date>.md` added, none left at the top); and, for a merged PR, its branch gone from GitHub (or reused with new commits, or kept: main, master, dev, develop, development, trunk, staging, production, release/*, hotfix/*, the integration branch, `keep_branches`). It prints one line per mark and `close-out: complete` or `close-out: missing <marks>`. The `no-state-change` label skips the rewrite and archive marks, never the `State:` line or the format of a `STATE.md` the PR does change. Bot PRs are skipped.
  - CI: the `pr-closeout` workflow (job `closeout`) runs it on every PR into the trunk, again when the PR body is edited. It is a state-init template like `state-fresh` (`template_drift.py`, `new_repo.py`), so every repo set up with the plugin gets it on its next refresh.
  - Turn level: `pr-ci-guard` already holds a session's turn while a check on its PR fails and refuses the merge, so a missing mark now stops the agent before the merge. Its Stop scan also holds the turn when a PR the session opened has merged but its branch is still on GitHub with nothing new (up to 3 times per problem, like the other guard problems).
  - After the merge: the pr-closeout reminder hook also fires after a merge that worked (`gh api` PUT to the merge endpoint, `gh pr merge`, the GitHub MCP merge tool) and tells the agent to delete the branch (on the owner's PC through Remote Desktop Commander when GitHub refuses a cloud session), do any after-merge step the repo or project rules name, and run the check. A report that claims a merge quotes the check's last line.
- **Reopen if:** the check blocks a PR that truly closed out (a state folder or branch naming it does not know), or the owner wants a small-PR exception other than the label.

## D-2026-12-22-guard-init-hooks-path: making a plain folder a repo needs the owner's yes, and the commit checks cannot be switched off
- **Status:** accepted, 2026-12-22 (rule audit thread, HB and WS Plugins project; the owner asked for every rule to be enforced or dropped, and the main chat asked for the cheap ones to be built)
- **Source:** the audit fed the git guard the commands the written rules forbid. It stopped force pushes, hook skips and commits on main, but let through `git init` in a plain folder ("never git init a plain folder" was text only) and `git config core.hooksPath <elsewhere>` or `--unset`, which turns every commit check off in one line.
- **Decision:** `git-safety-guard` (both versions) denies a `git config` call that sets core.hooksPath to anything but a hook folder (a path ending in `hooks/git` or `.githooks`) or removes it, in the old and the new (`git config set/unset`) spelling; reading it is fine. `git init` in a folder that is not a repo yet returns an ask, so it runs only on the owner's yes (Claude Code and Cursor's shell event both stop and ask). Left alone: a folder under the temp folder or inside a `_scratch` folder, a folder that already has `.git`, and a folder the guard cannot tell (a variable).
- **Rejected:** a hard deny on `git init` (state-init allows it when the owner asks); guarding `git clone` (the new-repo path uses it).
- **Reopen if:** the ask fires on throwaway test repos often enough to be waved through, or a repo keeps its hooks in a folder with another name.

## D-2026-12-22-leftover-files-step: a commit that adds a backup copy or a handoff note is refused
- **Status:** accepted, 2026-12-22 (rule audit thread, HB and WS Plugins project)
- **Source:** "no backups, no .bak files" (D-2026-12-08-no-backups) and "no HANDOFF files" (state protocol) had nothing behind them: the file guard only knew model files, archives, env files and size, and the state checks only knew `STATE-*.md`.
- **Decision:** the hook pack's `pre-commit` runs `leftover_files_step` in every repo, migrated or not. It refuses a commit that adds, copies or renames in `*.bak`, `*.bak.*`, `*.backup`, `*.orig`, `*~`, `name - Copy.ext`, a `HANDOFF` / `HANDOFF*.md` / `HANDOFF*.txt` file or anything under a `handoffs/` folder, and names each file. Files already in a repo are left alone. An exception is one path per line in `.guard-allow`, on the owner's yes. The WS repo's GitHub tests run the same step, the file guard and the pinned gitleaks on every PR (job `guard`, the same job HB has), so a session with no commit checks cannot skip them.
- **Rejected:** blocking folders named `backup` (a real feature name in some repos); a GitHub check in every repo's template (the template is mid-change in another PR; the commit check already runs on the PCs and in cloud clones).
- **Reopen if:** a repo needs such a file often enough that `.guard-allow` grows, or leftovers still reach a PR from a session without the hook pack.

## D-2026-12-23-keeper-guard: the artifact keeper's replies always end with the artifact list, and it is reminded to log each lesson
- **Status:** accepted, 2026-12-23; part superseded by D-2026-12-23-keeper-changed-only (the reply list is now only what changed)
- **Context:** The artifact-keeper skill (D-2026-12-22-artifact-keeper) says every reply ends with the project's artifact list and every correction goes back into the skill in the same pass. The owner asked for hooks so the keeper keeps updating itself ("build hooks and rules for yourself so that you constantly update yourself as the template so it's a self-development loop"). Both habits were only words, and the list missed a page another thread had made.
- **Decision:** `hooks/keeper-guard.py` marks a session as a keeper when the Skill tool is called for artifact-keeper or its slash command is typed, and touches no other session. In a keeper session a reply with no artifact list at its end is held once (sent again unchanged, it goes through), and each wake adds one line asking for the lesson to be logged in the same pass. The skill now says to build the list from a live lookup, and its board helper reads decisions from each repo's log.
- **Why not hold replies until a lesson is logged:** a hook cannot tell whether a message held a lesson, and a hold must never leave the user with silence.

## D-2026-12-23-decision-back-links: an older decision now says which later one replaced it, and a check keeps it that way
- **Status:** accepted, 2026-12-23 (the owner asked for the cleanup skills to run on this repo; no rule changes, only cross-links)
- **Source:** WS repo cleanup thread, 2026-12-23 (repo-cleanup and iterative-cleaning).
- **Context:** 23 entries had parts replaced by later decisions, but only the newer entry said so (on its Supersedes line). An agent reading only the older entry, for example the 2026-11-23 command-line catalog install, would follow a rule that no longer holds.
- **Decision:**
  - Each older entry's Status line now names the later entry that replaced it, in full (`superseded by <id>`) or in part (`part superseded by <id>`, with a few words on which part). No entry was removed or reworded otherwise.
  - New rule in `CONTRIBUTING.md`: a PR that adds a `Supersedes:` line also adds the back-link to the older entry. `scripts/test_decision_links.py` fails when one is missing. A `Supersedes:` line that starts with `none` names nothing replaced.
  - Same cleanup: the plugin layout and update detail moved from `AGENTS.md` to `CONTRIBUTING.md` ("Plugin layout and updates", word for word); `CONTRIBUTING.md` now says agents merge their own PRs once every check passes (it still said "owner's yes"); the README no longer tells a repo to commit a project-scope plugin copy (against D-2026-12-18-one-plugin-channel); finished or dropped `BACKLOG.md` lines moved to `archives/BACKLOG-20261223.md` with what was checked (D-2026-12-09-deep-clean).
- **Rejected:** moving replaced entries out of the log now (a records move needs the owner's yes; it is a BACKLOG option); rewriting old entries (the log is append-only).
- **Reopen if:** the back-link check flags a reference that is not a replacement.

## D-2026-12-22-closeout-label-limits: the no-change label waives the branch notes only for a pull request that changed nothing, and never after the merge
- **Status:** accepted, 2026-12-22 (the owner, same evening: close-out "needs to be enforced as a rule"; the coordinator found the gap within an hour of D-2026-12-22-closeout-check landing); part superseded by D-2026-12-23-state-fresh-no-label (the state-fresh workflow no longer skips on the label)
- **Source:** the `no-state-change` label was put on HB PRs 174 and 177 after they had merged (GitHub's event log: merged 00:04 and 00:22 UTC, labelled 01:18 UTC, taken off again 20 seconds later on the coordinator's word). Both had rewritten the trunk `STATE.md` and neither had filed its branch notes, yet both flipped to `close-out: complete`. The check's own fix text offered the label ("Truly nothing to record: label no-state-change"), and so did the `state-fresh` failure message. An escape an agent can apply to itself, even after the fact, is not enforcement.
- **Decision:**
  - In `pr-closeout-check.py` the label now waives one mark only, the archived branch state file, and only when the PR really changed no state: it is ignored when the PR changes code (the same code rule as `state-fresh`), when it changes any state file (the trunk `STATE.md`, a `STATE-<slug>.md`, an archived one), and, for a merged PR, when GitHub's event log shows the label was last put on after the merge or does not show when. An ignored label prints a `NOTE` line with the reason (a notice in CI) and the PR is checked as if it had no label.
  - When the label does count, the last line says so: `close-out: complete (waived: no state change)`. The coordinator kit passes that on as a waiver, not as a plain pass.
  - A code PR therefore always needs the trunk `STATE.md` rewrite and its own archived state file. The `state-fresh` workflow still skips on the label (D-2026-12-12-state-fresh-gate is unchanged), but the close-out check does not, so the label no longer gets a code PR through.
  - Wording: the check's fix text, the `state-fresh` failure message, the pr-closeout skill, the gate docs and the state protocol rule no longer offer the label as a way out; they say what it is limited to and "never add it to turn a check green".
  - Tests: one per case in `scripts/test_pr_closeout_check.py` (counts on a docs-only PR; ignored with code, with the trunk state, with a branch state file; put on before the merge, after it, or with no record; an open PR).
- **Supersedes:** the sentence "The `no-state-change` label skips the rewrite and archive marks" in D-2026-12-22-closeout-check: the label now waives the archive mark only, and only on a PR that changes no code and no state file, put on before the merge.
- **Reopen if:** a repo needs code PRs that record nothing (then give that repo a narrower code rule in `.state-check-paths`, not the label back), or agents start labelling docs-only PRs that do carry decisions.

## D-2026-12-22-dead-pieces-out: three pieces that did nothing are taken out or quieted, and one old GitHub rule is left alone on purpose
- **Status:** accepted, 2026-12-22 (the owner, on the rule audit's removal list: "There's no good reason to keep them, so you need to decide this kind of thing on your own ... things that hold it up and prevent efficiency or cleanliness have to be addressed")
- **Source:** the 2026-12-22 rule audit (every hook, check and written rule in this repo and the CAD plugin, tested for whether anything enforces it). Four pieces were found doing nothing useful.
- **Decision:**
  - **Taken out: the manual "check upstream" button on GitHub** (`.github/workflows/check-upstream.yml`). It only wrapped `workstation/check-upstream.ps1` and had never been run (0 runs). The PC script, its test and `skills/wizard/UPSTREAM.md` stay; the registry entry lists the script alone.
  - **Taken out: the drift banner at session start** (`hooks/drift-banner.ps1`, its test and its `hooks/hooks.json` entry). It only repeated the result of a check that runs after a by-hand cache prune, and showed nothing unless that had run in the last 8 days, so it had nothing to show on either PC. The drift check itself stays (`workstation/health/drift-check.ps1`, `drift-lib.ps1`): the Health check shortcut already runs the same six checks live every time and prints the saved result's age. One fewer process starts with every session.
  - **Repaired, not removed: the state comment on pull requests** (`skills/git-checker/hooks/state-check.sh`, shipped to every repo). Its job is still wanted: it is the only check that says "code changed and nothing was recorded" or "an after-merge step is not written down". The fault was noise: it passed on the registry check's background `NOTE` lines, so the CAD plugin got one identical comment on every pull request and on every later edit of it. It now passes on `WARN` lines only, so a comment means something to act on. Its two fix texts no longer offer the `no-state-change` label, which is never right on a pull request that changes code (D-2026-12-22-closeout-label-limits). The template fingerprint moves, so each repo gets the new copy through the normal automatic refresh.
  - **Left alone: the CAD plugin repo's old, switched-off GitHub rule "protect main"**. It is off and does nothing, it is the only copy (GitHub settings are not in git), the owner switched it off himself, and his answer on GitHub blocking was "only in certain repos" with neither plugin repo named. Deleting an only copy needs his named yes, and nothing is gained by asking.
- **Rejected:** removing the state comment workflow from the template (it would drop the two warnings nothing else gives, and every repo with a copy would need a delete); folding the drift checks into the doctor skill (the Health check already shows them; a second home would be a duplicate); keeping the banner and running the drift check on a schedule (the owner removed scheduled maintenance in D-2026-12-07-prune-caches-manual).
- **Supersedes:** the session banner part of D-2026-12-03-drift-checks. The six checks, the saved result and the log are unchanged.
- **Reopen if:** PC drift goes unnoticed for weeks because nobody opens the Health check (then print one line from the session-start state print, not a separate banner), or upstream skill merges become regular work (then give the button back).

## D-2026-12-22-merge-when-green: a turn cannot end quietly while the session's own pull request is green and unmerged, or opened and unwatched
- **Status:** accepted, 2026-12-22 (the owner: "If not blocked, always merge when green. Subscribe to PR, fix any ci errors, and delete merged branch or keep open depending on branch mode"); the known limit below is closed by D-2026-12-22-guard-own-record
- **Source:** the rule audit checked those four duties against what stops an agent. Fixing a failed check and cleaning up the merged branch already held a turn open. Merging a green pull request and watching it were words only: an agent could open a pull request, see it go green and end its turn, and nobody was woken.
- **Decision:** `hooks/pr-ci-guard.py`, end-of-turn scan, for pull requests this session opened itself:
  - **Green and still open:** every check finished and passed on the current base, GitHub itself shows the merge as clean (no required review or check outstanding), and the repo's saved profile lets the agent merge (trust rung 3). The turn is held once per pushed commit with "merge it now, then finish the close-out". Never held: a draft, the shared pull request of an integration-mode repo, a repo with no checks, a repo with no clone under the session's folder, a repo whose profile keeps merges for the owner (rung 1 or 2) or has no profile.
  - **Opened and not watched:** the pull request is open and the session's record shows no call that watches it (a subscription or a scheduled check-in that names it, or the desktop app's monitor). Held once per pull request with the three ways to start watching.
  - Both are asked once and then dropped, with no later notice, because a reason outside GitHub can be real (a merge order between threads, a check on the owner's PC still to run, the owner said wait). The agent then says so in its reply. Failed checks, conflicts, a moved base and a leftover branch keep their three tries.
  - **A queued workflow counts as unfinished, for the merge guard too.** A workflow that has not started has no checks on the pull request yet, so GitHub shows the merge as clean and every visible check as passed while the tests have not run. Seen live on this change's own pull request: 7 checks green, merge state clean, the test workflow still waiting. The guard now reads the workflow runs of the commit and treats any unfinished one as a running check (and as stuck after the same wait), so neither the new hold nor a merge call goes ahead early.
  - No GitHub setting changes. The owner wants GitHub-side blocking only in certain repos and named neither plugin repo.
  - **Known limit, found the same night:** a claude.ai project session (main chat or thread) keeps no chat record on disk (D-2026-12-22-project-session-guard), and both holds find "pull requests this session opened" in that record. So they work in the desktop app and the command line, and stay silent in project threads. The same is true of the leftover-branch hold from D-2026-12-22-closeout-check. The queued-workflow fix works everywhere, because a merge call is read directly. Follow-up in `BACKLOG.md`: the guard keeps its own note of the pull requests and watch calls it sees.
- **Tests:** `scripts/test_pr_ci_guard.py`, class `MergeWhenGreen` (held once; quiet for rung 1 and 2, no profile, a blocked or unstable merge state, a draft, running checks, no checks, the integration pull request, a pull request the session did not open; asked again after a new push goes green; which watch calls count and which do not; a queued workflow is not green), and `MergeMode` (a merge is refused while a workflow is still queued).
- **Rejected:** merging from the hook itself (a hook that writes to GitHub is a second actor; the agent owns the merge and the close-out that follows); holding three times like a failed check (the agent may be right to wait); asking for the watch call in Cursor (no session record there; the scheduled check-in rule covers it).
- **Supersedes:** none; widens D-2026-12-08-pr-ci-guard and gives D-2026-12-16-pr-watch and D-2026-12-18-merge-without-asking a check.
- **Reopen if:** the green hold fires where a person must merge (then read that repo's rule from its profile), or agents answer the watch hold with words instead of a watch call.

## D-2026-12-23-keeper-reads-every-layout: the artifact keeper's board reads other repos' backlog and decision layouts, and says when it could not
- **Context:** Three reports from other projects (custom-pdm, ST185, PDU/PDM). The board helper read 55 of 168 backlog lines and 0 decisions in one repo and 0 of both in another, because their files are laid out differently (a date before `[BKLG]`, numbered table rows, `[closed <date>]` lines, a decision log in a sub-folder, ADR and bold-title entries). A true "waiting on you" row was dropped without reading the thread's newest message, this project's board said 0 open questions while 3 cards were open, and the artifact listing tool showed 3 of 17 pages.
- **Decision:** `skills/artifact-keeper/board_data.py` reads all of those layouts, takes a repo's decision log from `curated.json` or the repo's AGENTS.md, skips branches named in `active_branches`, and reports a file it could not read under `summary.read_problems` instead of showing zero. The skill now says: count open questions from every thread's cards; a waiting row leaves only after the newest message or card shows it is cleared; compare the artifact listing with the saved page links.
- **Limit:** matching a closing line to its open line is a best effort on shared words; a closing line that fits nothing closes nothing.

## D-2026-12-23-questions-in-full: every reply ends with every open question written out in full, and each question carries a line of context
- **Status:** accepted, 2026-12-23 (the owner's plugin-problem report from the Spark Robotic Projects main chat, parts 1 and 2); part superseded by D-2026-12-23-questions-open-elsewhere (a question another chat asked needs no card; a thread lists those too); part superseded by D-2026-12-26-cards-once-text-repeats (a question on a card goes out once and is not repeated in later replies; only text-only questions are listed every time)
- **Source:** the owner, 2026-12-22: he "has asked many times that every reply end with every open question written out in full. It keeps being dropped because the rules say the opposite." The question-card rule told agents to list each open question as one line "on the card", with no choices, and the coordinator guard asked for a card link in place of the question.
- **Decision:**
  - Every reply to the owner ends with every open question in full: ID and title, one line of context (what it is and why it matters, plain words), every lettered choice and the ⭐ pick, every reply until it is answered. Never "on the card", a link or "see above" in its place: the card is extra, not a replacement. With none open: `Open questions: none`. The coordinator lists every open question of the project (its own and its threads'); a thread or a single chat lists its own.
  - Every question carries one line of context. No question about how an app that already runs works, and none about who can see or do what, until the agent has looked in its code and in the app itself; the `Checked:` line names the files and screens read. Any `Checked:` line names what was read, not just "docs".
  - ask-guard holds a reply (before it is sent, and once after a finished reply outside project chats) that lists an open question pointing to a card, a link or an earlier message, with no lettered choices, or with fewer than 9 words of title and context before its choices; at most twice in a row. It holds a `Checked:` line that names nothing read, and on an app or access question one that names no code file and no screen. A question that went out once in a text needs no new `Checked:` line when it is listed again, and the card ask waits while a card is open (the other questions are listed in full meanwhile). The coordinator guard no longer asks for card links.
  - Changed together: the question rule, the question-card rule, the coordinator rules, the coordinator kit, the concise skill and the artifact keeper skill.
- **Supersedes:** the "The reply still lists open questions ... one line per open question ... on the card, with no choices" bullet of D-2026-12-21-question-cards; the "open questions linked to their cards" checks of D-2026-12-22-coordinator-duties.
- **Rejected:** keeping the card link as an option (the owner reads the reply, not the card); a context check by meaning (a hook cannot judge it; a word count catches the bare "A1 Colour: a) b)" lines that were the problem).
- **Reopen if:** the 9-word floor holds real questions that are clear, or replies grow too long because many questions stay open (then answer or close them, not shorten them).

## D-2026-12-23-owner-action-replies: replies hold only what the owner must act on, and the coordinator posts only when something is done or needs him
- **Status:** accepted, 2026-12-23 (the owner's plugin-problem report, part 3)
- **Source:** the owner, 2026-12-22: replies carried lists of running and waiting threads and several posts in a row with nothing for him to do.
- **Decision:**
  - A reply leads with the result in a line or two (Done). Then only what the owner must answer, do, merge or delete: Open questions (in full), For you (things to do that are not questions), Merge now, then the Mode line. No still-working or waiting sections: no lists of running, queued or waiting work or threads, no Next or In progress lists. A project summary only when the owner asks, as a short bulleted list at the end.
  - The coordinator posts only when a milestone or phase is done or something needs the owner, never several posts with nothing for him; it asks a quiet thread for status itself instead of posting it.
  - ask-guard, in a set-up repo, holds once per session a reply with a section about work still running or waiting (a heading such as Next, In progress, Still working, Running, Waiting on), and once per session a reply of 60 words or more with no `Open questions` line.
  - Changed together: the plain-reporting rule, the coordinator rules and kit, the concise skill's reply shape, and the paste texts.
- **Supersedes:** the end-of-turn section list (Done, Found, Next, Blockers, Open questions) in D-2026-12-22-reply-shape-checks; the coordinator kit's "what is next, blockers" report.
- **Rejected:** keeping Next and Blockers sections (they report work the owner cannot act on; a blocker that needs him is a question or a For-you item).
- **Reopen if:** the owner misses knowing what is still running (then a summary on request is the place, not every reply).

## D-2026-12-23-merge-now-list: the merge list shows only pull requests the owner should merge right now
- **Status:** accepted, 2026-12-23 (the owner's plugin-problem report, part 4); live-read part superseded by D-2026-12-25-merge-list-read-live (a hook does the read)
- **Source:** the owner, 2026-12-22: the merge list told agents to list PRs that were not ready, with a note, and "the owner clicks every PR link by habit".
- **Decision:** the list holds only PRs that only the owner can merge and that are ready now (every check passed on the current base, no conflict, not a draft), read live on GitHub first, as a bulleted list of links in merge order at the very end of the reply, just above the Mode line, under `🔀 Merge now`: `- [<repo> #<n>](<url>) <what it does>`. A PR that must stay open, is not ready, or that the agent merges itself is never linked or numbered. ask-guard holds a reply that says a PR waits on the owner's merge with no `Merge now` section (the old `Waiting for your merge` heading still counts) and a merge section line that calls its PR not ready (checks failing or running, conflicts, draft, keep open).
- **Supersedes:** in D-2026-12-20-merge-list, the place (right under the open questions), the line shape (`Merge 1:` with live state) and listing not-ready PRs with a note.
- **Rejected:** keeping not-ready PRs with a warning (the owner clicks the link anyway).
- **Reopen if:** a ready PR gets held because its plain description uses a not-ready word.

## D-2026-12-23-repo-not-artifacts: project information lives in the repo; artifacts are copies the owner may delete
- **Status:** accepted, 2026-12-23 (the owner's plugin-problem report, part 6); open-questions file part superseded by D-2026-12-23-open-questions-file (a repo may name its own file)
- **Source:** the owner, 2026-12-22: open questions, decisions and checklists were kept only in artifacts and cards, so no other agent could repeat them.
- **Decision:**
  - Nothing a project relies on may live only in an artifact, a card or a chat. Open questions go in the repo's `BACKLOG.md` under `## Open questions`, in full (ID, context, choices, ⭐, date), in the agent's next commit, and the entry is deleted once answered (the answer goes to its home: DECISIONS, rules, STATE). Decisions go in DECISIONS; checklists and to-dos in `BACKLOG.md` and STATE. Artifacts are copies built from the repo; the owner may delete any of them at any time.
  - ask-guard holds a question card once per ID when the session works in set-up repos (the repo holding its folder, or clones one level below) and none of their `BACKLOG.md` files holds the ID yet. Sent again, it goes out (the entry may be on another branch).
  - Rule text in the shared memory block, the question rule and the artifact keeper skill.
- **Rejected:** a new open-questions file in every repo (BACKLOG.md already holds "open or waiting items", and a new template file would make every repo refresh); the STATE file (30 lines, `[NEXT]` only).
- **Reopen if:** the BACKLOG entries go stale after answers (then a close-out check for answered IDs).

## D-2026-12-23-agent-cleanup: agents decide the clean-up of their own leftovers, check first and name them afterwards
- **Status:** accepted, 2026-12-23 (the owner)
- **Source:** the owner, 2026-12-22 22:11 ET, answering clean-up cards: "These go without saying. There's no good reason to keep them, so you need to decide this kind of thing on your own. You know this is a forward moving, ever improving project. So things that hold it up and prevent efficiency or cleanliness have to be addressed."
- **Decision:** a leftover an agent made (scratch and temp files, its own old branches, worktrees, artifacts, state or project files) that nothing uses and that can be rebuilt or is already filed elsewhere is deleted without a question: the agent checks first (nothing reads it, it is not the only copy), deletes it, then names each item in plain words in its reply. Still asked first: anything the owner made or uploaded, an only copy, or a file whose use is unclear. In the shared memory block, the shared projects guide, the concise skill and the paste texts.
- **Supersedes:** "deletes, moves and archiving need the owner's yes" in D-2026-12-08-no-backups, for the agents' own leftovers; D-2026-12-22-name-deletes's ask-first for those leftovers (they are named after the delete); widens D-2026-12-09-agent-cleanup-scope to leftovers inside the repo and the project.
- **Rejected:** a card per clean-up (the owner: "these go without saying").
- **Reopen if:** an agent deletes something the owner made, an only copy, or a file still in use.

## D-2026-12-22-guard-own-record: the end-of-turn holds for a session's own pull request also work in claude.ai project threads
- **Status:** accepted, 2026-12-22 (closes the known limit of D-2026-12-22-merge-when-green, found the same night)
- **Problem:** three end-of-turn holds look only at pull requests "this session opened": a merged pull request whose branch was left on GitHub (D-2026-12-22-closeout-check), a green one left unmerged, and one opened and not watched (D-2026-12-22-merge-when-green). The guard found those pull requests, and the watch calls, in the session's chat record on disk. A claude.ai project session (main chat or thread) keeps no such record (checked in a project thread: 2 lines, no tool calls), so all three stayed silent on the surface where most of this project's pull requests are opened. A thread could merge, leave the branch and end its turn with nothing said.
- **Decision:** in a project session (`CLAUDE_CODE_PROJECTS_SESSION=1`) `hooks/pr-ci-guard.py` no longer needs the chat record:
  - **Which pull requests are the session's own:** a project session works in its own fresh clones, so the pull request of each checked-out branch is its own. The green-and-unmerged hold and the unwatched hold now apply to it, with the same limits as before (asked once, trust rung 3 for the merge hold, never the shared integration pull request).
  - **Merged and branch left behind:** when the checked-out branch has no open pull request, the guard looks up its newest closed one. If that merged and the branch is still on GitHub at the merged commit, the turn is held like any leftover branch. A branch that got new commits after the merge (reused for the next pull request), a kept branch and the integration branch never count.
  - **Watch calls:** the guard keeps its own per-session note. The merge hook now also runs before the watch tools (a subscription, the desktop monitor, a scheduled check-in) and writes down which pull request numbers each call names. It never blocks or slows such a call beyond that note. The stop scan reads the note before it reads the chat record.
  - Outside a project session nothing changes: a missing or unreadable chat record still means "do not ask", so the guard never asks on a guess.
- **Known limits:** the note lives in the container's temp folder, so a restarted container forgets it and the unwatched hold may ask once more (answer: subscribe again, which is safe to repeat). A scheduled check-in counts as watching when its text names the pull request number, the same test the chat record gets.
- **Tests:** `scripts/test_pr_ci_guard.py`, class `ProjectSession` (the green pull request of the checked-out branch is held once, and not outside a project session; unwatched until a watch call for that number is noted, another number does not count, the desktop monitor counts; a merged branch left behind is held, a deleted one and a closed-unmerged one are not; a watch note never blocks the call), and `Wiring` (the merge hook also matches the watch tools and not an unrelated tool).
- **Rejected:** treating every open pull request of the repo as the session's own (other threads' pull requests are theirs to merge); writing the note from the hook that runs after a pull request is opened (it would miss a pull request opened before a restart, and the checked-out branch already names it); asking in Cursor (no project sessions there).
- **Supersedes:** none; completes D-2026-12-22-merge-when-green and D-2026-12-22-closeout-check for project sessions, the same way D-2026-12-22-project-session-guard did for the reply guard.
- **Reopen if:** project sessions start to keep a chat record with tool calls (then read it and drop the note), or a project session is given a clone that other sessions also push to.

## D-2026-12-23-one-page-rules: the start-of-session rules are one short page; each rule's full text lives in a skill
- **Status:** accepted, 2026-12-23 (the owner's plugin-problem report, part 5)
- **Source:** the owner, 2026-12-22: "the session-start rules are several pages, are injected again after each compaction, and contradict the owner's newer words. Agents drift from them." End state: "one short page of rules in priority order, the owner's reply rules first, with the long text moved to skills that load only when needed. Every rule that matters is enforced by a hook, not by more text." Check before: the three printed parts were about 27,000 characters on about 120 long lines.
- **Decision:**
  - `memory/templates/rules-page.md` (marker `rules-page:v1`) is the only rule text printed at session start and after each compaction, in Claude Code (rules-inject, once; `-Part 2` and `-Part 3` from an older hooks.json print nothing) and Cursor (the same page). About 7,200 characters on 38 lines, under 9,500 (tests), in five sections, most important first: every reply to the owner; questions; pull requests and git; state, notes and files; coordinator only. A line a hook or check enforces ends in [held]; a line a hook does for the agent, [auto]; the rest are judgment calls (plain words, cloud capability, clean-up, artifacts are copies).
  - Each old block moved unchanged, marker and all, into the skill that uses it: questions, question cards and plain reporting to concise; PR watching and the merge-now list to pr-closeout; plugin problems to doctor; the memory store to state-closeout (`memory-store.md`); coordinator duties to coordinator-kit, each in the skill's `references/` folder. Each page section names its files, and the hook fills `{{PLUGIN_ROOT}}` with the plugin's folder so the agent can open them. The Cursor copy of the memory block (`claude-shared-memory.mdc`) was a duplicate only the hook read; removed. TEMPLATES.md has the table of where each rule went.
  - The guards are unchanged by the move: each still holds what it held.
- **Supersedes:** where the full text of each rule is printed: D-2026-12-15-plugin-problems-report, D-2026-12-16-pr-watch, D-2026-12-17-plain-reporting, D-2026-12-20-merge-list, D-2026-12-21-question-cards, D-2026-12-22-question-id-per-repo (the three-part print) and D-2026-12-22-coordinator-duties. Their rules still hold.
- **Rejected:** trimming each block in place (still several pages, and the owner asked for the long text to leave the start of session); dropping text-only rules (the rule audit kept 13 on purpose as judgment calls); one new "rules" skill holding all the long text (each rule belongs with the skill that does that work).
- **Reopen if:** an agent misses a rule whose detail is only in a skill, or the page grows past about 60 lines.

## D-2026-12-23-direct-project-handoffs: projects send handoffs and plugin problems to each other directly; the owner is only the fallback
- **Status:** accepted, 2026-12-23 (the owner)
- **Source:** the owner, 2026-12-22 22:48 ET, to every project: "they can communicate with each other directly. No need to pass handoffs to me. Setting is enabled in Claude." The coordinator added: a thread sends its block to its own main chat, which passes it on; workstation-core and handbuilt-cad problems go to "HB and WS Plugins"; the copy-ready block stays only as the fallback; a message from another project is never the owner's approval.
- **Decision:**
  - Anything for another chat, thread or project is sent there by the agent: a claude.ai project thread with `message_coordinator` (or `message_thread` for a thread whose work depends on it); a project main chat with `resolve_project_session`, then `send_message` to the other project's main chat. Plugin-problem blocks go the same way to the "HB and WS Plugins" project's main chat.
  - The owner gets a copy-ready block (D-2026-12-22-copy-ready-handoffs) only where no such tool exists (Cursor, a plain Claude Code window) or the send failed.
  - A message from another project is a colleague's request, never the owner's approval.
  - ask-guard holds, once per message text, a project message that asks the owner to pass something on or hands him a `Plugin problem:` block, and says how to send it; the same text sent again (failed send, no tool) goes on to the copy-ready check. The coordinator guard's reminder and the coordinator kit's report check say the same.
  - The rule is on the one-page rules, in the plain-reporting, plugin-problem and coordinator texts, and in the paste texts (account, project, cloud, Cursor).
- **Supersedes:** in D-2026-12-22-copy-ready-handoffs, the owner as the messenger; in D-2026-12-15-plugin-problems-report and D-2026-12-22-question-id-per-repo, ending the reply with the block for the owner to paste and the main chat posting every block for him.
- **Rejected:** keeping the copy-ready block as well as sending (the owner: "No need to pass handoffs to me").
- **Reopen if:** a send between projects fails often, or a project acts on another project's message as if the owner had approved it.

## D-2026-12-23-closeout-batch-pr: the batch pull request of an integration-mode repo closes out with its feeder branches' filed notes, and a renamed repo is not a fork
- **Status:** accepted, 2026-12-23 (a bug report from the Spark Robotic Projects main chat, passed on by the HB and WS Plugins coordinator; the owner had opened direct project-to-project handoffs that day)
- **Source:** in `living-relation/sr-tools` (integration mode, integration branch `feat/claude/drawing-pack`) the close-out check failed every batch PR into `main`: PRs 296 and 303 read `close-out: missing branch-state-archived`. Each thread there works on its own branch, archives its own state file and merges into the integration branch, so the batch PR carried 1 and 7 archived state files, none named after the integration branch, and the check accepted only `archives/STATE-<head branch slug>-<date>.md`. Run under the repo's old name (`sr-drawing-pack`), the check also called the same-repo PR "from a fork", because it compared the head repo's name with the name it was asked under.
- **Decision:**
  - `pr-closeout-check.py`: a PR is the batch PR when the repo profile says `branch_mode: integration`, its head branch is the profile's `integration_branch`, and the head lives in the base repo. Its `branch-state-archived` mark then also passes with any branch state file archived in the PR (the feeder branches' files); the line says how many. The integration branch's own archived file still counts, a batch that archives none still fails, and a `STATE-*.md` left at the top still fails.
  - The profile is read from the PR's base branch (the trunk's saved mode wins, D-2026-12-22-live-branch-mode): `git show <base>:repo-profile.json` in CI, the GitHub contents API with `--repo`. When the base has no mode yet (the first batch of a repo that just chose one), the PR's own copy is used.
  - A fork is told by repo id (`head.repo.id` against `base.repo.id`), by name only when a payload has no ids. The same change in `hooks/pr-ci-guard.py` (the merged-branch-left-behind hold) and `hooks/branch-sweep.py` (which merged PRs belong to this repo), which had the same name compare and went quiet on a renamed repo whose clone still carried the old remote name. With `--repo` under an old name the check keeps asking GitHub under that name (a cloud session may only be allowed the name it was given) and prints a NOTE with the new one.
  - Every other PR is checked as before: a feeder PR into the integration branch, a PR from another branch into the trunk and any PR in a short-lived repo still need their own archived state file.
- **Tests:** `scripts/test_pr_closeout_check.py` (class `BatchPr` for CI mode: feeder files, the branch's own file, nothing archived, a file left at the top, another branch, a fork's branch of the same name, a short-lived repo, the trunk's mode against an older branch copy, the first batch; `RepoMode`: the merged batch, no batch rule outside integration mode, the PR's own profile, a renamed repo, a fork by id), `scripts/test_pr_ci_guard.py` and `scripts/test_branch_sweep.py` (renamed repo and fork). Re-run on the two real PRs: both `close-out: complete`.
- **Rejected:** asking integration-mode repos to add a state file named after the integration branch to every batch (the feeders' files already hold the notes; it would be a second copy); accepting any archived state file on every PR (a short-lived PR that archives someone else's file has not closed out its own); calling GitHub under the new repo name once it is known (a cloud session's access may be tied to the old name).
- **Supersedes:** none; widens the `branch-state-archived` mark of D-2026-12-22-closeout-check for one kind of PR.
- **Reopen if:** a repo runs several integration branches, or batches should also prove that every feeder branch merged since the last batch filed its notes.

## D-2026-12-23-guard-own-prs-only: a session is stopped only for pull requests it opened or pushed to, and a draft is not stopped for a moved base
- **Status:** accepted, 2026-12-23
- **Source:** a problem report from the Spark Robotic Projects main chat, 2026-12-23, passed on by this project's main chat. A session started in the projects root folder on the work PC, which never touched two repos, was told at the end of a turn that it owned their pull requests and should push fixes: a draft marked "do not merge" in one repo and another project's pull request in a second. Nothing was changed on either.
- **Problem:** D-2026-12-08-pr-ci-guard matched "the session's own pull request" by the checked-out branch, and D-2026-12-16-pr-watch widened the scan to every repo below a projects root and every worktree. In a projects root those folders hold the clones and worktrees of every other session and project, so a checked-out branch says nothing about who works on it. The same was true inside one repo: another session's worktree counted as this session's.
- **Decision:** `hooks/pr-ci-guard.py`, end-of-turn scan:
  - **Opened or pushed to.** A pull request the session opened still counts everywhere (read from its record, as before). The pull request of a checked-out branch counts only when the session's record shows its own push to that branch: a push whose output or command names the branch, a push that names no branch while the session sits in that one repo on that branch, or a GitHub push tool call for it. Below a folder of many repos the push must also be placed in that repo: by the address its output prints, or by the folder the command ran in or names. Two repos with a branch of the same name are therefore told apart.
  - **Cloud containers own their clones.** A cloud session (the web app or a claude.ai project session) works in fresh clones made for it, so every checked-out branch there still counts. This keeps D-2026-12-22-guard-own-record as it is.
  - **No record to read.** With no session record (Cursor, a missing or unreadable file) the guard cannot tell, so it counts only the branch the session itself sits on, in the one repo it sits in. Other worktrees, and every repo below a folder of many repos, are left alone: the guard never asks on a guess.
  - **The shared pull request of an integration-mode repo** follows the same test: it counts for a session that pushed any branch to that repo, not for every session that can see the folder.
  - **A repo the session never pushed to costs no GitHub lookup**, so the scan of a projects root with dozens of repos is also faster.
  - **A draft, or a pull request marked do not merge** (in its title or a label: do not merge, DNM, WIP), cannot merge as it stands, so a base that moved is not yet a problem to fix and no longer stops the turn. Its failed checks and conflicts still do, the green-and-unmerged hold never asks to merge it, and a merge call is still judged in full.
- **Known limits:** below a folder of many repos, a push that prints nothing and names neither branch nor folder is not seen, so that pull request counts only if the session opened it. A session that only reads or reviews a pull request is never stopped for it. A push made in an earlier chat does not carry over to a new one.
- **Tests:** `scripts/test_pr_ci_guard.py`, class `OwnPrsOnly` (a folder of repos the session never touched is quiet and makes no GitHub lookup, with and without a record; a push shown by its output counts; the same branch name in another repo does not; a push placed by its folder; a fetch and a stash are not pushes; the GitHub push tool; a one-repo session that pushed nothing is quiet; a bare push counts for the branch it sits on; other worktrees are not its own; a cloud container owns its clones; a pull request it opened still counts; the shared integration pull request) and class `ParkedPr` (a moved base does not stop a draft or a marked pull request; failed checks and conflicts still do; a merge call is judged in full; a marked green pull request is never asked to merge). Run against the guard as it was, 13 of these 18 fail.
- **Rejected:** counting any repo whose folder the session named or read (reading is not owning); telling ownership from the clone's own push history (it cannot tell two sessions that share a clone apart); dropping the scan of a projects root altogether (a session that pushes to a pull request another chat opened would then never be held for it); skipping drafts completely (a failed check on a draft is still its author's to fix).
- **Supersedes:** the "matched by the checked-out branch" part of D-2026-12-08-pr-ci-guard and the "every worktree's branch is checked" part of D-2026-12-16-pr-watch, for sessions outside a cloud container.
- **Reopen if:** agents push in ways the record does not show (then add that way), or a pull request is left red because the chat that pushed to it ended and no later chat owns it (then a wake-up from GitHub, not a wider blame, is the fix).

## D-2026-12-23-open-questions-file: a repo may keep its open questions in its own file, and the question check reads that file
- **Status:** accepted, 2026-12-23 (a problem report from the ST185 Link ECU Config main chat, passed on by this project's main chat; the owner opened direct project-to-project reports on 2026-12-22)
- **Source:** in `st185-link-ecu-config` the ask-guard hook held question card O5 and said to write it under `## Open questions` in BACKLOG.md. That repo's own rules keep open questions only in `docs/NEEDS-DAN.md` (its decisions R119 and A96 a, its AGENTS.md role-table row "Open questions for Dan", its `.claude/rules/questions.md`), and O5 was already there in full, so the hook asked for a second copy the repo forbids. Reproduced in the cloud with a stand-in repo laid out the same way.
- **Decision:**
  - A repo's open-questions file is `BACKLOG.md` under `## Open questions` unless the repo names its own: the `open_questions` key in `repo-profile.json` (a path, or a list of paths, from the repo root), else the backticked (or linked, or plain) paths on the `AGENTS.md` role-table row whose role mentions open questions. A named path that does not exist, or that points outside the repo, is skipped; with none left the default holds.
  - The ask-guard record check (D-2026-12-23-repo-not-artifacts) looks for a card's ID in that file, and in `BACKLOG.md` too, so a question recorded in either place passes. Its message names the file it checked and where the name came from, and says how a repo names its own.
  - The rules page, the question-cards and plain-reporting texts, the coordinator kit, the state-init role table (a new optional row), the hooks README and the paste texts (project, cloud, Cursor) say the same.
- **Tests:** `scripts/test_ask_guard.py` (a card passes when its ID is in the file the AGENTS.md row or the profile key names and not in BACKLOG.md; an unrecorded ID is held with that file named; the profile key wins over the row; a missing or outside path falls back to BACKLOG.md; the rule texts name the key).
- **Rejected:** dropping the check for repos with their own question file (the owner wants every open question in the repo); requiring a `repo-profile.json` key only (ST185 already names the file in its role table, so it needs no change).
- **Supersedes:** in D-2026-12-23-repo-not-artifacts, "open questions go in the repo's `BACKLOG.md` under `## Open questions`" for repos that name their own file.
- **Reopen if:** a repo keeps open questions in a form the check cannot find by ID (an issue tracker, a table without IDs), or a role-table row names a file that is not where its questions live.

## D-2026-12-23-cursor-cloud-loads-from-github: a Cursor chat without the plugin reads it from GitHub
- **Status:** accepted, 2026-12-23; part superseded by D-2026-12-26-owner-texts-one-home (the agent loads the page whenever it can't see it, not only when the skill list is empty)
- **Source:** the owner, 2026-12-23: a new Cursor chat had the pasted User Rules but opened with "workstation-core isn't in this session's skill list".
- **Context:** the only Cursor copy is `~/.cursor/plugins/local/workstation-core` on each PC. Cursor's docs (plugins and customize-cursor pages, checked 2026-12-23): the editor, `cursor-agent` and self-hosted workers load that folder (workers without its hooks); a hosted cloud machine, which is what the web and phone apps start, loads only plugins installed for the account or team. The account-level install was removed 2026-12-18 because the editor loaded it as a second, older copy, so cloud chats have had no plugin since. User Rules did reach that chat. The chat in the Source line turned out to run on a worker on a PC, a different cause (D-2026-12-23-cursor-worker-plugins); the owner then said "set up both", so this entry covers the cloud chats.
- **Decision:** the Cursor User Rules text tells the agent what to do when the plugin is not in its skill list: read the PC copy if this machine has it, else clone this public repo into the temp folder, else read the raw files; then follow the one-page rules and the concise skill, and open other skills from there. Read-only. It says in one line where it loaded from. INSTALL.md lists which Cursor chats load what.
- **Limits:** the agent does this, not Cursor: the skills are not in the `/` menu there and no plugin hook runs (hosted machines run only a repo's own `.cursor/hooks.json`).
- **Tests:** `scripts/test_install_catalog.py` (the addresses match this repo and every file the text names exists).
- **Rejected:** installing the plugin on the Cursor account again (the editor loads both copies, and that one went stale before); Cursor's skill sync from `~/.cursor/skills` (a second copy on the PC); copying the skills into every repo's `.cursor/skills`; an install script per cloud environment (one per repo to keep up).
- **Reopen if:** Cursor loads local plugins on its cloud machines, lets an account plugin be off in the editor, or replaces an account copy with the local one of the same name in the editor too (workers already do).

## D-2026-12-23-cursor-worker-plugins: chats on a Cursor worker load the plugins
- **Status:** accepted, 2026-12-23
- **Source:** the owner, 2026-12-23: "All my Cursor chats run connected to a remote worker on a local machine, or directly on a machine" and "But set up both", after a new chat had no workstation-core skills.
- **Context:** the worker behind that chat was started one minute before it on Cursor CLI 2026.10.22. Cursor's docs (self-hosted pool page, "Home folder config", checked 2026-12-23): a worker loads `~/.cursor/plugins/local` from CLI 2026.11.19 on, and a running worker never updates itself. The plugin copy on that PC was fine. Workers run no plugin hooks, so chats there also never refresh the copy.
- **Decision:** Start Cursor worker reads the CLI version first and runs `agent update` when it is older than 2026.11.19; Health check warns when a running worker is older and says to Stop and Start it. It never stops or restarts a worker: the owner does. Claude Code's session start also refreshes this PC's Cursor copy, so a PC used only through workers stays current.
- **Tests:** `workstation/cursor-worker/tests/test-cursor-worker.ps1` and `scripts/test_cursor_copy_refresh.py` (class FromClaudeCode).
- **Rejected:** updating at every Start (slow, and a working version is enough); restarting a running worker (it would cut open chats).
- **Reopen if:** Cursor updates workers by itself, runs local plugin hooks on workers, or raises the version it needs.

## D-2026-12-23-shortcut-owner: another program's setup shortcut no longer stops Workstation setup
- **Status:** accepted, 2026-12-23 (a problem report from the owner, 2026-12-23)
- **Source:** `install.ps1 -WhatIf` on a PC with another plugin's setup shortcut on the Desktop reported it as a CONFLICT, and a CONFLICT stops a real install. Preflight picked shortcuts by script file name only, and `pc-setup.ps1` (in the list since D-2026-12-18-no-clone-setup) is a name other products use too.
- **Decision:** `preflight.ps1`, shortcuts section. A shortcut that has none of our shortcut names, and does not run this toolkit or a legacy script, counts only when its script sits in a Workstation toolkit: the script's folder, or one of the two folders above it, holds `toolkit.psd1` or a toolkit marker file (`health\workstation-common.ps1`, or a legacy common script, so a toolkit folder copied without its package still counts).
  - In a toolkit: CONFLICT, as before.
  - Not in one: ignored, and not counted as one of our shortcuts.
  - The script and its toolkit are both gone, so nobody can tell whose it was: WARN, which does not stop an install (it was a CONFLICT). A dead shortcut cannot run a second toolkit.
  - Our own names, old names, legacy folders and legacy scripts are judged as before.
- **Known limits:** the scheduled-task and sign-in checks still go by script name alone. No product is known to start a `pc-setup.ps1` that way.
- **Tests:** `workstation/health/tests/test-preflight-shortcuts.ps1` (a temp user home with its own Desktop; runs preflight in Windows PowerShell 5.1 and pwsh when both are there; `.lnk` files need Windows, so Linux skips it).
- **Rejected:** a list of other products' names (every new plugin would need a line here); always passing `-AcceptConflicts` (hides real conflicts); renaming the script or the other product's shortcut (installed shortcuts already point at the old name).
- **Supersedes:** none.
- **Reopen if:** another product ships a `toolkit.psd1` next to a script with one of our names.

## D-2026-12-23-auto-pc-setup: a PC whose Workstation setup is behind updates itself, with no question
- **Status:** accepted, 2026-12-23 (the owner in the HB and WS Plugins project chat); "no question" superseded by D-2026-12-24-auto-update-switch, then by D-2026-12-24-one-update-question (one yes/no question)
- **Source:** the owner, 2026-12-23, when asked whether to run a behind setup: "i thought we made that automatic?", then "it should be automatic on every PC itls installed on". Only the repo files were automatic (D-2026-12-22-auto-template-refresh); the PC setup notice still told the agent to ask and to do a dry run.
- **Decision:**
  - When the session-start notice says PC setup is behind, the agent tells the user in one line, runs `install.ps1 -Unattended` in the background and reports the result in one line. No question, no dry run. It holds on every PC where setup ran before; no PC is named anywhere.
  - Same parts as last time (saved in the PC setup stamp). A stamp with no parts comes from a version that always set up everything, so it means all parts.
  - `-Unattended` never waits for a person: no menu, no Plugins page, no editor or clipboard, no "Press Enter", no admin window. The Cursor copy is still made. A changed text to paste is left to the paste notice, which still asks.
  - On a PC that runs from a clone it updates that clone first, only when it is a clean `main`, with `git pull --ff-only`. Otherwise it leaves the clone alone and says why (exit 5).
  - One run at a time: a second session that starts it stops at once.
  - An older plugin copy never rolls a PC back. `SETUP-ID-HISTORY` lists every setup id in order; an id that is not in a copy's list was set by a newer version, so the notice, the doctor and `-Unattended` leave that PC alone. Two Claude profiles that sync at different times would otherwise undo each other's setup at every session start.
  - Still asked: a first setup, a change of parts, and a preflight CONFLICT (exit 2, nothing changed).
- **Known limits:** the notice runs in Claude Code only, so a PC where only Cursor is used updates at its next Claude Code session. A PC set up from a test branch whose id never reached `main` counts as newer and stays quiet until someone runs setup there.
- **Tests:** `scripts/test_install_unattended.py` (current, newer, second run, clean clone, clone on a branch, clone with changes, saved parts, a full run in a temp home, no prompt when the Cursor rules text changed), `scripts/test_markers.py` (notice text, unknown parts, newer PC, history ends with the current id).
- **Rejected:** the session-start check running the installer by itself (nobody would see a CONFLICT or a failure); comparing dates (synced plugin files all carry the same made-up date); asking once per version (the owner wants no question).
- **Supersedes:** in D-2026-12-14-two-markers, "ask the user, then run a dry run first" for PC setup; in D-2026-12-18-no-clone-setup, the same for the behind notice.
- **Reopen if:** an automatic re-run breaks a PC, or the owner wants to be asked again.

## D-2026-12-23-window-cleanup: tests close the windows, tabs and terminals they opened
- **Status:** accepted, 2026-12-23; part superseded by D-2026-12-23-test-browser-chrome; part superseded by D-2026-12-24-window-owner-certain
- **Source:** the owner, 2026-12-23: "any session performing tests of any kind on the desktop or in a browser MUST close it's windows, tabs, and terminals when finished, if they aren't still needed", with a screenshot of a taskbar full of globe icons.
- **Context (looked at on that PC, nothing closed):** 18 app windows of one local drawing editor, 2 of them already showing only `127.0.0.1`. Each was opened with `msedge --app=http://127.0.0.1:<port>`. All belong to the one Edge process the owner browses with, because a running browser takes over a new window. The test servers were gone. So stopping the server does not close the window, ending the process that started it does nothing, and ending Edge would close the owner's own pages. The windows carry no trace of which session opened them.
- **Decision:** `hooks/window-cleanup.py`, on in Claude Code and Cursor. A window is closed only on proof: its process carries the session's mark (`CLAUDE_CODE_SESSION_ID`, inherited by every child), or its page comes from a local address served by a process with that mark. Only that window is closed, never a shared program. The turn is held once with the list; a window the owner still needs is kept with a reason; unanswered, the proven ones are closed. Unproven ones are listed and need `--sure`. A dead session's leftovers go at the next session start.
- **Tests on a PC through a remote tool:** a hook in a cloud session cannot see the PC's desktop. It sees the command, so a test or window-opening command must go through the helper's `run`, which closes what it opened by itself and has a time limit, all in the same remote call.
- **Not covered:** a tab a program adds to a browser window that was already open, when the command text does not show it; Cursor sessions get no mark, so there every window is "not proven" unless `run` was used; windows opened from Fusion or another app that a session on another machine drives; a terminal that Windows Terminal hosts is listed as "not proven".
- **Tests:** `scripts/test_window_cleanup.py`; on Windows CI it opens real Edge windows, the owner's and a test's in one Edge process, and checks that only the test's closes.
- **Rejected:** closing by title or program name (the owner uses the same editor and browser); closing every local page with no server behind it (it may hold the owner's unsaved work); a scheduled sweep (cannot tell whose a window is); a written rule alone.
- **Supersedes:** none.
- **Reopen if:** Cursor gives its commands a session mark, or browsers stop giving a page's address to accessibility tools.

## D-2026-12-23-test-browser-chrome: tests use Chrome, never Edge, and one window for every try
- **Status:** accepted, 2026-12-23
- **Source:** the owner, 2026-12-23, in another of his projects, passed on by its main chat: "Never use Edge. Use chrome. That's what everyone else uses too." He also objected that every test try opens a new window.
- **Context:** the clean-up helper itself started Edge first and Chrome only when Edge was missing, always with a new window, and its handoff text named Edge.
- **Decision:** the helper opens pages in Chrome only, with a throwaway profile. One profile per run, so the first page opens the window and later pages are tabs in it; `open <address> --run <name>` adds one, and `run <name> --again` is the next try and keeps the window. `--hidden` loads pages headless. Chrome missing: it says so, opens nothing and never falls back. A command that starts Edge is refused, headless too, unless the owner asked for a test in Edge (`# owner asked for edge`, `run --edge`).
- **Clean-up still knows Edge:** a program can open the default browser or Edge by itself. Such a window is closed as before, and the agent is told to change how that program opens its page.
- **A name in use is refused without `--again`,** so one session never takes over another's run by accident.
- **Not covered:** a program that opens its own app window on every start still opens a new one each try; start it without its window and use `open`.
- **Tests:** `scripts/test_window_cleanup.py`; on Windows CI the close tests run with real Chrome and real Edge, and three tries stay in one Chrome window.
- **Rejected:** Edge as a fallback (the owner does not want it at all); reloading one tab through Chrome's debug port (more to break, and tabs close with the window).
- **Supersedes:** in D-2026-12-23-window-cleanup, only which browser the helper starts.
- **Reopen if:** the owner wants another test browser, or a PC cannot have Chrome.

## D-2026-12-23-status-board-everywhere: every project that uses the plugin gets one status board from the template, without asking
- **Status:** accepted, 2026-12-23 (the owner: "every project must get a status board if it doesn't have one ... it must be enforced"); part superseded by D-2026-12-23-board-plain-and-optional-parts (a plain page now gets the plain version); part superseded by D-2026-12-23-board-only-in-artifacts
- **Context:** The status board page lived only in the files of the project it was first built in. The owner asked for the template to ship in the plugin, for every project using the plugin to get a board made from it automatically, for a project's older status page of another kind to be replaced by it, and for boards to follow the template when it changes.
- **Decision:**
  - The page ships in the artifact-keeper skill (`assets/board-page.html`). Its version is the hash of the file, so nothing is hand-numbered.
  - `hooks/status-board.py` runs at every session start in a folder that uses the plugin. With no board on record, or one made from an older template, it gives the session the exact steps; at the end of the turn it holds once while the board is still owed. `render`, `record` and `check` are run by the session.
  - One board per project: the record lives in the project's shared files where there are any, and the first session asked claims the job for two hours. Elsewhere it is the `status_board` entry of the repo's `repo-profile.json`.
  - An older status page is replaced by publishing the board over its link as a new version, with one plain line to the owner saying what was replaced. Nothing is deleted. A plain page (one that does not load saved data files) is left alone and the board gets a new link, until a plain-page version of the template ships.
  - Making and remaking the board is the one thing the artifact keeper does unasked; the rest of the skill stays manual (D-2026-12-22-artifact-keeper).
- **Known limits:** a hook cannot publish a page. A session with no page tool (Cursor, a plain terminal) records why and the next session that can publish does it. The hook remakes the page when the template changes; refreshing the board's numbers stays the keeper's job.
- **Rejected:** a hand-kept version number (it gets forgotten); one board per repo (a project can hold several repos); deleting the older status page (it cannot be undone).
- **Supersedes:** part of D-2026-12-22-artifact-keeper (manual start only: the board itself is now made unasked).
- **Reopen if:** pages can be published without a session, or projects need to opt out.

## D-2026-12-23-board-plain-and-optional-parts: the status board template also renders as a plain page, and has optional parts
- **Status:** accepted, 2026-12-23 (asked for by another project's main chat through the coordinator; the owner's rule that an older status page is replaced by the template stands behind it); part superseded by D-2026-12-23-board-live-read-et-phone (a plain page can read the project's files when it opens)
- **Context:** D-2026-12-23-status-board-everywhere left plain pages alone, because the template needed a data board's page features. One project keeps its status page as a plain page at a link its owner uses, and needs a table of apps by phase, questions with their choices, and a finish line by phase.
- **Decision:**
  - `status-board.py render --plain --data <folder>` writes one self-contained page with the data built in and small stand-ins for the data board's page features, from the same template file. It is published over a plain page's link as a new version and recorded with `--plain`; when the template changes, the session is told to remake it the same way. Checked in a headless browser and by publishing over a throwaway plain page.
  - Optional parts that show only when their data exists: the apps-by-phase table (`phases` file; `--phases top` puts it at the very top), `context` and `choices` on question rows, `phase` and `when` on finish rows.
  - The board record in a project's shared files is now `status-board/ws-board-record.json`, marked as the hook's own, and the hook writes no other file there. The first version used `status-board/board.json`, a name one project already used for its own data, and added an entry to that file. A record under the old name is carried over once; from a project's own file only that added entry is taken out again.
  - `record --hold "<why>"` keeps the hook quiet for 7 days for a project that is moving its own status page over on purpose; then it asks again.
- **Known limits:** a plain page shows the data as of its last render; it has to be rendered and published again at each refresh.
- **Supersedes:** part of D-2026-12-23-status-board-everywhere (a plain page is no longer left alone; the record's file name).
- **Reopen if:** plain pages gain a way to load saved data files.

## D-2026-12-23-board-live-read-et-phone: the plain status board reads the project's files when opened, shows Eastern Time and fits a phone
- **Status:** accepted, 2026-12-23 (from another project's review of its own board, passed on by the coordinator; Eastern Time is the owner's standing rule)
- **Context:** The plain page had its data built in, so every refresh needed a new publish and a page shared by mistake showed project data. Times showed in UTC, tables did not fit a phone, an empty artifact list showed only its headings, and the plain page's colors were a guess that differed from a picture the owner gave that project.
- **Decision:**
  - `status-board.py render --plain --live <folder inside the project's shared files>` writes a page with no data built in. It reads the data files each time it opens, as the person looking at it (the artifact declares the `files` capability with the project's id), shows when the data was last updated, and has a "Read again" button. This is the way to use wherever the project has shared files; `--plain --data` stays for places without them.
  - Every time shown on the board is Eastern Time. The data files keep UTC stamps.
  - Under 700 px wide each table row stacks with the column name beside each value, and thread links are the normal link.
  - An empty list says so in one line.
  - The plain page's light and dark colors are the values that project matched to the owner's picture. A data board takes its colors from its host and is not changed here.
- **Known limits:** the live page shows nothing to someone who cannot open the project's files, by design. Checked in a headless browser with a stand-in for the file reader, not yet on a published page.
- **Supersedes:** part of D-2026-12-23-board-plain-and-optional-parts (its known limit that a plain page must be published again at each refresh).
- **Reopen if:** the owner picks a different look for the plain page.

## D-2026-12-23-context-guard-python-first: the 80% context check runs in Python first, PowerShell only without it
- **Status:** accepted, 2026-12-23 (a failure our own checks kept hitting; no owner choice involved)
- **Context:** the check has 15 s. Its large-transcript test failed now and then on GitHub's Windows machine (14.3 s and 16.8 s against a 10 s limit). Reading the transcript takes under 0.1 s. The time is PowerShell's own start when its files are not in memory. Measured on GitHub's Windows machine with the disk cache emptied before each run: PowerShell alone 4 to 10 s, the whole check 4 to 29 s, so a session on a slow PC lost its handoff reminder. The Python version alone takes about 1 s.
- **Decision:** `hooks/run-ps.sh` runs `hook_fallback.py context-guard` first when `find_python` finds a usable Python, on every system, and `context-guard.ps1` only when there is none. The whole check now takes 2 to 8 s from an empty disk cache and 0.6 s otherwise. The Python version also reads the numbers the statusline saved, as the PowerShell one does. The statusline mode stays PowerShell.
- **Test:** the 10 s limit stays. It now times the command the plugin really runs. The PowerShell script on its own is timed after one PowerShell start, so its number is the script's work and not the cold start.
- **Rejected:** a longer limit (the session waits as long); rewriting the PowerShell script without its slow commands (tried: it saves about 1 s of 5).
- **Known limits:** a PC with no Python still pays PowerShell's cold start. The other PowerShell checks do too; none of them has gone past its limit in our runs.
- **Supersedes:** part of D-2026-12-12-state-fresh-gate (the Python version ran only where PowerShell is missing).
- **Reopen if:** another PowerShell check runs past its limit.

## D-2026-12-23-questions-open-elsewhere: a reply may repeat a question another chat of the project already asked
- **Status:** accepted, 2026-12-23 (a problem report from another project's main chat; it applies the owner's rule in D-2026-12-23-questions-in-full: every open question of the project, in full, in every reply)
- **Context:** a thread that listed another thread's open question was held and told to make a card for it, which would be a second card for the same question. The hold also told it to list the question as "on the card", which the rule forbids. Every cloud session runs on its own machine, so the guard knew only its own session's cards.
- **Decision:**
  - A question goes through with no card and no `Checked:` line when its ID and two key words match one that is open elsewhere: a card another session of the project noted, a row in a status board's `open_items.json` kept in the shared project files, or an entry in the open-questions file on another fetched branch of the repo.
  - The guard notes each card it lets through in `status-board/ws-open-cards.json` in the shared project files, and takes it out at `close_decision`, at that chat's next card, or after 14 days. It writes no other file there.
  - An entry only on the session's own branch does not count: it may be a new question that still needs its card.
  - What the guard cannot see (a card made before this version, a branch not fetched, a board whose data lives only in its page) is held once. The hold says never to make a second card and to send the same text again, which goes through. In a project session that no longer switches the card check off for the rest of the session.
  - No hold text says "on the card" any more.
- **Known limits:** a hook cannot read another thread's cards or a board page's own data directly. A tap on a card tells the guard nothing, so a noted card can outlive its answer until that chat's next card; the key-word match keeps it from hiding a new question with the same ID. Two sessions writing the note at the same moment can lose one entry, which costs one hold.
- **Rejected:** dropping the card check for listed questions (new questions would go out with no card); going by the question letter (the guard does not know which letter a thread was given).
- **Supersedes:** part of D-2026-12-21-question-cards and D-2026-12-23-questions-in-full.
- **Reopen if:** hooks can read a project's cards, or the noted cards hide a new question.

## D-2026-12-23-drift-shared-repo: the template check finds copies kept in a shared repo's state folder
- **Status:** accepted, 2026-12-23 (a problem report from another project's main chat, confirmed here with a made-up repo)
- **Context:** in a shared repo that keeps its state and its copied checks in a module folder, the template check looked only at the root. It said "0 behind, 18 missing" while one copy there was an older version.
- **Decision:** `template_drift.py` finds the state folder the way the state tools do (env `WORKSTATION_STATE_DIR`, then git config `workstation.stateDir`), or takes it as `--state-dir`. It looks in `<state folder>/ci/`, then at the usual paths under the state folder, then at the usual paths from the root. In such a repo the templates it does not keep are counted as "not kept in this shared repo" and not listed as missing. The health check uses the same search. A normal repo reads as before.
- **Rejected:** a list of copy paths in `repo-profile.json` (one more thing to keep up to date; the folder is already known).
- **Reopen if:** a shared repo keeps its copies somewhere else.

## D-2026-12-23-state-fresh-no-label: no label skips the check that the trunk's state file was rewritten
- **Status:** accepted, 2026-12-23 (a problem report from another project's main chat; it finishes the owner's D-2026-12-22-closeout-label-limits)
- **Context:** the check's message said the `no-state-change` label is no way round it, but its workflow still skipped on that label. D-2026-12-22-closeout-label-limits limits the label to PRs that change no code, and those pass this check without any label.
- **Decision:** `state-fresh.yml` has no label condition any more, and the script, the gate docs and the workflow say the same. A code PR always needs the trunk `STATE.md` rewritten.
- **Supersedes:** part of D-2026-12-12-state-fresh-gate and D-2026-12-22-closeout-label-limits (both kept the skip).
- **Reopen if:** a repo needs code PRs that record nothing (then give it a narrower code rule in `.state-check-paths`).

## D-2026-12-23-no-window-jobs: background jobs never open a terminal window on Windows
- **Status:** accepted, 2026-12-23 (a problem report from another project's main chat: 231 terminal windows opened on the work PC in four minutes)
- **Context:** the background branch clean-up was started with no console at all (Windows' "detached" start). Windows then gives every console program such a job runs its own new window, and there it stayed open: one for each git and gh command, in every repo. The plugin update and the Cursor copy refresh were started the same way. Their own commands were marked to open no window, but a program one of those starts was not.
- **Decision:**
  - A background job is started with one hidden console, which everything under it shares, and never detached.
  - Every command the job runs is also marked to open no window, so a run by hand from a program without a console is quiet too.
  - `scripts/test_no_console_windows.py` reads every background hook for both rules. On Windows it starts the real jobs and looks for a visible terminal window, and starts one the old way to prove that it can see the fault.
- **Known limits:** a program that asks for its own window by itself still gets one.
- **Rejected:** marking only each command (one missed command, or one that git itself starts, brings the windows back); running the clean-up less often (fewer windows, same fault).
- **Reopen if:** a background job needs a window.

## D-2026-12-23-tapped-card-is-answered: a tapped answer on a question card counts as the answer
- **Status:** accepted, 2026-12-23 (a bug report from this project's main chat: the owner tapped answers on two cards, and each time the next card was still held once)
- **Context:** a project chat keeps no transcript on its machine, so the one-card-at-a-time check went by its own note of the last card, and only a call that closes a card cleared that note. A tap closes the card without such a call.
- **Decision:**
  - The guard notes the message id a card gets when it is posted. When the owner's tap arrives as the chat's next prompt, it takes that card out of the open ones, and out of the project's shared list of open cards.
  - The tap is matched by the card's message id, which stands in a note outside the message itself. A card posted before this version has no noted id; it is matched by its question ID.
  - Only the prompt counts. The same words in a tool result, in a message from another chat or in a typed message change nothing.
- **Known limits:** an answer the owner types in words still needs the call that closes the card.
- **Rejected:** counting any later message that says "chose" (another chat's report says that too).
- **Reopen if:** a tap reaches the chat in another shape.

## D-2026-12-23-questions-in-scope: the owner gets questions only about the project's own repos
- **Status:** accepted, 2026-12-23 (the owner, in another project's chat: "never ask about projects that are not in this repo. spark robotic stuff is out of scope here. figure out what triggered that rule break")
- **Context:** a helper thread suggested refreshing a page that belongs to other work, and that project's main chat turned the suggestion into a question for the owner. No rule said which work a question may be about.
- **Decision:**
  - Before a question goes to the owner, the agent checks that it is about the work in the project's attached repos, or the project's own goal when it has no repo. If it isn't, the question is dropped.
  - An optional suggestion from a thread, a keeper or a tool does not become a question by itself.
  - A handoff or a message to another project that the owner asked about stays in scope.
  - The coordinator checks the same on every thread report. It is in the one-page rules, the question rules and the coordinator duties.
- **Known limits:** a rule only. No hook checks it: a question rarely names its repo, and a hook cannot tell which page or part belongs to which project, so a check would hold good questions or miss the bad ones.
- **Rejected:** holding a question that names another project (it would hold questions about handoffs the owner asked for).
- **Reopen if:** an out-of-scope question reaches the owner again.

## D-2026-12-23-keeper-changed-only: an artifact keeper's reply names only the artifacts that changed, thread links are plain, and every item passes a scope test
- **Status:** accepted, 2026-12-23 (the owner: card J2 "b) Only changes, everywhere"; his link test on Windows; "never ask about projects that are not in this repo")
- **Context:** On 2026-12-22 the owner asked the keeper thread of one project for the full artifact list at the end of every reply. The skill and its guard hook carried that to every project. In another project the owner found a keeper reply too long and could not see what he had to do. His rule of 2026-12-23 is that a reply holds only the result and what he must act on.
- **Decision:**
  - A keeper's reply names only the artifacts that changed in that pass (made, updated, replaced, deleted, newly ageing), after the result and what the owner must do. Nothing changed: no list. This holds in every project, the first keeper thread too.
  - The full list lives on the status board's artifact section, kept right from a live lookup on every pass. It is shown in a reply only when the owner asks.
  - The keeper guard no longer holds a reply with no list. It holds once a reply that ends with more than 3 listed artifacts; sent again unchanged it goes through.
  - Thread links on the board are the thread's normal web address, one link. The `claude://` links added in D-2026-12-23-status-board-everywhere's template failed on the owner's PC ("can't be opened here"); the normal link opens the thread in the desktop app.
  - Scope test: an item belongs to a project only if it is about the work in the project's attached repos (with no repo: the project's stated goal). A similar name, a shared topic or a saved link file in the shared files is not proof. It runs before any verdict; an item that fails is left off the inventory, board, suggestions and questions and is not touched. Cause: in another project a page about a different project was listed as stale because its link file sat in the shared files, and the owner was asked about it.
  - The status-board hook stays quiet in a plain PC folder that only holds repos (no `repo-profile.json` of its own and no shared project files). It used to take the first repo there as "this project", so a session of one project was told to record its board in another project's repo (reported by another project).
  - The board template's versions are listed in order in `skills/artifact-keeper/assets/board-page-history.txt` (a test fails when the template changes without a new line). The hook calls a board "behind" only when its recorded version is a listed older one. A version it does not know was made by a newer copy of the plugin and is left alone: a session on an older copy was being told to remake, and so roll back, a newer board.
  - The board helper also reads untagged dated backlog lines (`- <date> (who): item`) and `## ADR-n: title (<date>, who)` decisions, and reports a read problem when a decision log's newest entries are in a layout it did not read. One repo showed 0 backlog lines and weeks-old decisions with no warning.
- **Supersedes:** the owner's 2026-12-22 request for the full list in every reply, and the list half of D-2026-12-23-keeper-guard.
- **Reopen if:** the owner misses the full list in replies.

## D-2026-12-23-decision-archive: replaced and finished decisions move out of the decision log into the archive
- **Status:** accepted, 2026-12-23 (the owner, card P2 a: "Yes, move them")
- **Source:** the BACKLOG line of 2026-12-23: every session is told to read this log, and it held 157 entries, about 304 KB, on the day of the move.
- **Decision:**
  - An entry moves, word for word, to `archives/DECISIONS-<date>.md` only when it is fully replaced by later entries or only records finished one-off work. The owner's yes covers those two kinds and nothing else. An entry with any part still in force, or where that is unclear, stays.
  - The short list (D-2026-12-23-short-decision-list) names each moved entry and the archive file that holds it.
  - First move: 6 entries (3 replaced, 3 finished), about 8 KB. The other 151 stay. Looked at and kept: D-2026-11-24-install-runs-catalog (its Status said superseded, but its setup guide, paste helper and "no npm, no local MCP" parts are still how things work; the Status line now says which part was replaced), D-2026-11-23-claude-code-catalog (the Health check still uses that copy as its fallback) and D-2026-12-22-template-refresh-ask (the "quiet until the next version" switch still exists).
  - The question guard already searches `archives/`, and gives an archived decision the same weight as one here. `scripts/test_decision_links.py` now reads both places: a replaced entry must name its replacement wherever it sits, no id may be in both, and every decision id written in this repo's files must lead to an entry.
- **Rejected:** moving partly replaced entries, or cutting them down (they still hold rules, and the log is append-only); a shorter copy of each moved entry here (two texts drift).
- **Supersedes:** none; does what D-2026-12-23-decision-back-links left for the owner's yes.
- **Reopen if:** a moved entry turns out to hold a rule that is still needed (move it back, word for word).

## D-2026-12-23-short-decision-list: sessions in this repo start from a short decision list and open the full entry when they need it
- **Status:** accepted, 2026-12-23 (the coordinator's pick on question V1, not the owner's own answer; the owner can change it)
- **Source:** V1, asked after the archive move: 6 of 157 entries could move, so this log is still about 300 KB, which no session can read in one go. The coordinator took V1 a because it fits the owner's yes on P2, deletes nothing and is easy to undo.
- **Decision:**
  - `SHORT-DECISION-LIST.md` has one line per decision: id, title, and what later decisions replaced, in full or in part and which part. Archived ones are listed as history. It is about 25 KB.
  - The start-here guide (`AGENTS.md`) says: read the short list, then open, in full, each entry the work touches. The question guard still searches the full log and the archive.
  - `scripts/gen-decision-list.py` makes the list from the log, never by hand. The `code-index` check and the repo tests fail when it is out of date or a decision is missing from it.
  - This repo only. Other repos keep their own start-here guide; moving them is a separate question for the owner.
- **Rejected:** a hand-kept list (it goes stale); short summaries of each rule (a second text that drifts from the first); changing the shared session-start skill or the state-init template (that would move every repo).
- **Supersedes:** none.
- **Reopen if:** agents miss a rule because its title did not show that it applied, or the list grows past what one read can hold.

## D-2026-12-23-board-link-copy-in-repo: a copy of the board's link lives in each repo, so a session on a PC finds the board
- **Status:** accepted, 2026-12-23 (follows the owner's rule that every project has one status board, D-2026-12-23-status-board-everywhere, and D-2026-12-23-repo-not-artifacts: nothing a project relies on lives only outside the repo); part superseded by D-2026-12-23-board-mark-not-link; superseded by D-2026-12-23-board-only-in-artifacts
- **Context:** A claude.ai project keeps its board record in the project's shared files. A session on a PC (Remote Control, a desktop chat in a clone) cannot see those files. Started inside a repo, the hook read "no board on record" and asked that session to make one: a second board for a project that already had one.
- **Decision:**
  - When a record is kept in shared files, the hook also writes the board's link into each repo's `repo-profile.json` under `status_boards`, when a board is recorded and, for boards recorded earlier, at the next session start. It is committed with that repo's next commit.
  - `status_boards` is a list with one link per project, because a repo can be attached to more than one project. A project adds its own link, or puts a new link in the place of its own old one, and never touches another project's.
  - A session with no record of its own that finds a copy treats the board as in place: it never asks to make or remake it. Only a session that can read the real record decides whether the board is behind.
  - The copy is a copy. The record in the shared files stays the one that counts.
- **Consequences:** The first session of each project after this update leaves a one-line change in each repo's profile to commit. Until that is merged, a PC session in that repo can still be asked once. Tests: `scripts/test_status_board.py`.

## D-2026-12-23-short-update-line: the plugin update line is short, with no version or ID, and a new session gets none
- **Status:** accepted, 2026-12-23 (the owner's report; the wording is the agent's pick)
- **Source:** the owner, 2026-12-23, with a screenshot: "New sessions have too long of a trailer". The line read "WS updated from TEMPLATE-ID 1dc4dd28c050 (9e33d57) to TEMPLATE-ID 1dc4dd28c050 (78ee50a): sessions in this repo start from a short decision list and open the full entry when the... (+2 more)".
- **Cause:** the Claude desktop app keeps its own plugin copy in a folder named by the plugin's id, not its name. The announcer looks its version counter up by folder name, found none, and fell back to the TEMPLATE-ID plus a fingerprint. Copies synced from claude.ai showed "from 0160 to 0161". Read on the owner's PC from the session records of 2026-12-22 and 2026-12-23.
- **Decision:**
  - The line is `WS updated: <what changed>`, plus "(+N more)". It carries no version, ID or commit on any kind of install; the version label stays in the record only, to notice a change.
  - The title is cut to 70 characters, at a comma, colon or bracket where one fits, else at a word. No new entry reads "small fixes".
  - A session whose copy changes between its start and its first prompt gets no line: it is new, so nothing changed under it. A session already in use still gets one line per change. Cursor still tells it at the next chat start, because its prompt hook cannot add context.
- **Rejected:** only fixing the counter lookup (the numbers mean nothing to the owner); dropping the line (the owner asked for every update to be announced).
- **Supersedes:** the line wording in D-2026-12-19-announce-plugin-updates.
- **Reopen if:** the owner needs the version number in the chat, or the line is still too long.

## D-2026-12-23-git-checks-on-pcs: commit checks switch on by themselves on PCs too, and come back after Cursor takes them over
- **Status:** accepted, 2026-12-23 (two backlog lines, 2026-12-12 and 2026-12-23; the owner asked for the backlog to be finished)
- **Context:** nothing on a PC pointed a clone's git at the hook pack. On 2026-12-23 the workstation and handbuilt-cad clones on both PCs still used only `.githooks`, so the state lint never ran at a commit there. Separately, a Cursor worker session puts its own folder in `core.hooksPath` and leaves it there. In older versions that folder has only the two commit message hooks, so every other check stops; the newer one on DansPC (looked at 2026-12-23) has every hook and calls the folder it replaced. Cursor staff said it cannot be turned off and comes back with the next worker session (forum.cursor.com topic 178986, 2026-11-23); the README in the newer folder names a switch, `git config cursor.agentHooks false`, not tried here. The health check only reported the take-over.
- **Decision:**
  - The session-start hook that did this in the cloud also runs on a PC set up with this plugin, in Claude Code and the Cursor desktop app. There it looks at every clone in the Projects root and its `active` folder, so any session repairs all of them. Only repos that use the state template are touched.
  - On a PC the clones point at the pack in the folder setup runs from, not at a plugin copy, whose folder name changes with updates.
  - In those repos it also replaces the repo's own `.githooks` setting, a pack folder that is not there, and Cursor's folder. What ran before still runs through the pack: `.githooks` as before, and Cursor's hook through its own new setting (`workstation.toolHooksPath`), so neither pushes the other out (the owner's O3a: both working). Another tool's folder, such as husky, is left alone.
  - When Cursor's folder calls the pack back, the pack does not repeat its own steps (found on DansPC: the secret scan ran twice per commit after a repair). A commit that a chained hook makes in another repo is still checked.
  - This repo's own `setup.ps1` and `setup.sh` set the pack instead of `.githooks`. `setup.ps1` used to put `.githooks` back on every run.
- **Known limits:** with an older Cursor, commits made after a take-over and before the next session start on that PC are not checked by the pack; CI still checks them. When the plugin copy updates before the workstation clone on that PC is pulled, Cursor's co-author line stops until the pull. Clones inside WSL's own disk are not covered.
- **Rejected:** doing it in `install.ps1` (runs once; a new clone or a take-over the next day would stay unchecked); a lock on the setting or a timed job that watches it (more moving parts than a check at each session start); dropping Cursor's hook, also by its `cursor.agentHooks false` switch (the owner wants both).
- **Supersedes:** part of D-2026-12-22-cloud-git-hooks and D-2026-12-08-keep-hooks-path.
- **Reopen if:** Cursor stops taking the path over, or the owner no longer wants Cursor's co-author line (then try the switch).

## D-2026-12-23-board-mark-not-link: a repo holds a mark that the board exists, never the board's link
- **Status:** accepted, 2026-12-23 (a plugin problem reported by another project the same evening; the coordinator's brief: the link is never written into a public repo); superseded by D-2026-12-23-board-only-in-artifacts
- **Context:** D-2026-12-23-board-link-copy-in-repo wrote the board's link into each repo's `repo-profile.json`. Repos can be public (this one is), and the board is the owner's private page. Within the hour the link was on the main branch of two public repos and a session in a third was asked to commit it. The page is set to owner only, so the link opens for nobody else, but a private page's address does not belong in a public file.
- **Decision:**
  - The hook writes a mark, not the link: `{"board": <first 12 characters of the SHA-256 of the link>, "made": <date>}`. The key tells one project's board from another's and cannot be turned back into the link.
  - This holds for every repo, public or private. The hook does not look up a repo's visibility: that needs the network, can fail, and a private repo can be made public later.
  - A link the first version wrote under `status_boards` is turned into its key the next time a session that can see the project's record starts or records. Git history is left as it is.
  - A session with no record of its own that finds a mark (or a link not yet turned into one) treats the board as in place, as before.
- **Supersedes:** the "writes the board's link" part of D-2026-12-23-board-link-copy-in-repo. The list with one entry per project and the quiet PC session stay.
- **Not covered:** a project with no shared files keeps its whole record, link included, in `repo-profile.json` (`status_board`, D-2026-12-23-status-board-everywhere). That is the only record such a project has; moving it is a separate change.

## D-2026-12-23-board-only-in-artifacts: the status board lives only in the project's artifacts library; nothing about it is written into a repo
- **Status:** accepted, 2026-12-23 (the owner: "The board should not be in repo. It should only exist in project artifacts library")
- **Context:** The status-board hook kept the board's record in `repo-profile.json` for a project without shared files, and for a few hours also wrote a copy of the link, then a one-way mark, into every repo. Repos can be public and the board is the owner's private page.
- **Decision:**
  - Nothing about a board goes into any repo: no link, no mark, no record. The hook's record is the one file in the project's shared files, and the board itself is found in the project's artifacts library.
  - A session with no project shared files (a session on a PC, a plain terminal) cannot see the project's artifacts or its record. There the hook says nothing and writes nothing: no question about a board, no second board.
  - What earlier versions wrote into a repo's `repo-profile.json` (`status_board`, `status_boards`) is taken out by a session that can see the project's record. A record a repo held alone is saved in the project's record first and taken out only once that is written. An entry is left alone when the project's record names a different board, or when the repo holds a link and the project has no board on record yet.
  - A project with no shared files: the hook cannot save the link anywhere private and cannot see the library, so it writes nothing. Inside a repo that still holds an entry it tells the session: only if you can list the project's artifacts and the board is there, run `status-board.py forget` in that repo and commit it; otherwise do nothing and say nothing.
  - The facts a board shows (decisions, backlog, state, open questions) stay in the repo as before (D-2026-12-23-repo-not-artifacts). Only the board and pointers to it leave.
  - Git history is left as it is.
- **Supersedes:** D-2026-12-23-board-mark-not-link and D-2026-12-23-board-link-copy-in-repo in full; in D-2026-12-23-status-board-everywhere, the record kept in `repo-profile.json` where a project has no shared files.
- **Consequences:** A project with no shared files gets no board automation; its board, if it has one, is kept by whoever can see its artifacts. The first session of each project after this update may leave a small `repo-profile.json` change to commit.

## D-2026-12-23-trigger-test-skill-only: the skill trigger test measures only the skill choice
- **Status:** accepted, 2026-12-23 (the BACKLOG line of 2026-12-20: first real run on a PC; no owner question, a test-tool fix)
- **Context:** Each test chat could use the owner's connectors, and only writing tools were off, so a query like "file this revision" could have acted for real. With file tools the chat also spent its turns looking around the PC for "this bracket" before it picked a skill, which read as a miss.
- **Decision:**
  - A test chat gets the Skill tool and nothing else, no MCP servers or connectors, an empty folder and 2 turns. A run that fails (sign-in, usage limit) stops the test instead of counting as "did not trigger".
  - Screen with `--model haiku`. A query that misses there is checked on a larger model before a description is reworded for it: four `grill` queries missed on the small model (it asks the questions itself, without the skill) and all four start the skill on a larger one.
  - A query names its own subject. "Post the plan we just discussed" has no plan in a new chat, and asking for it is the right answer. Seven such queries (`grill`, `to-spec`) were rewritten.
- **Consequences:** Six descriptions were reworded after 17 of 126 queries missed: `doctor`, `grill`, `pc-setup`, `session-start`, `state-closeout`, `to-spec`. No skill started when it should not. handbuilt-cad's copy of the test got the same change.
- **Supersedes:** none.
- **Reopen if:** a skill that passes here is often missed in real chats, where file tools are on.

## D-2026-12-23-refused-setup-said: a refused PC setup re-run is reported, never worked around
- **Status:** accepted, 2026-12-23 (a plugin problem reported by another project; the coordinator's brief)
- **Context:** Claude Code's auto mode can refuse a setup command that a session-start notice asks for. On two PCs it refused another plugin's setup re-run in 3 of 5 tries, with only a broad reason, and the PC stayed behind for a day with nobody told. The re-run of D-2026-12-23-auto-pc-setup has the same shape (`powershell -ExecutionPolicy Bypass -File ... -Unattended`). No session had tried it yet on either PC (session logs read 2026-12-23), so a refusal here is likely, not seen.
- **Decision:** the notice and the pc-setup skill say what to do on a refusal by auto mode, a permission check or the user: it is the answer for that session. No retry, no reworded command, no other tool or script, no change to a permission or auto mode setting. The next reply says plainly what is out of date, what refused it and why, that nothing changed, and gives the same command to paste into PowerShell, which works on every PC (the "Workstation setup" shortcut stops on a PC that runs from a clone).
- **Tests:** `scripts/test_markers.py` (notice text).
- **Rejected:** building a way for setup to run without that check, which is the owner's choice to make.
- **Supersedes:** none; adds to D-2026-12-23-auto-pc-setup.
- **Reopen if:** the owner allows the re-run in auto mode, or picks another way for setup to update itself.

## D-2026-12-23-sot-check-per-commit: a commit is held up only by the source-of-truth files it changes itself
- **Status:** accepted, 2026-12-23 (a plugin problem reported by another project the same evening; the coordinator left the design to the thread)
- **Context:** the commit hook ran the checks of every source changed since the trunk. One source change therefore re-ran its checks on every later commit of the branch, and in an integration repo on every branch cut from the integration branch. In the reported repo those checks passed the fixed limit of 600 seconds, so a commit with one new, unrelated file was refused. Shown with real commits in test repos in both branch modes.
- **Decision:**
  - The hook runs `sot_guard.py check --staged`: only entries whose source or generated file is in the commit. Edits that are not in the commit do not count.
  - A generated file may still follow its source in a later commit of the same branch; the entry's checks then run. "The same branch" starts at the integration branch in integration mode, so a source changed on the integration branch does not excuse a hand edit on a branch cut from it. On the integration branch itself, and in short-lived mode, it starts at the trunk.
  - A merge commit is checked only for files that differ from every side; the rest was checked where it was made.
  - `check` without `--staged` is unchanged and is the full check for CI.
  - An entry can set `timeout` in seconds for its checks; the default stays 600.
  - With older state tools (a `workstation.stateTools` setting) the hook runs the full check, as before.
- **Known limits:** a bad source that got in without the hook is no longer stopped by the next commit; CI has to catch it. This plugin ships no CI workflow for it, because the checks need the repo's own setup: each repo runs them in its own CI. A copy of the plugin older than this one calls a registry with `timeout` invalid and blocks commits until it is updated.
- **Rejected:** only comparing with the integration branch (short-lived branches and the integration branch itself would keep the problem); a longer limit alone (every commit would still wait); warning instead of blocking on a timeout (a source could then go in unchecked).
- **Supersedes:** none.
- **Reopen if:** bad source values reach a trunk because a repo's CI does not run the checks (then ship a CI workflow).

## D-2026-12-23-utf8-output: on Windows an answer from GitHub is no longer lost, and a lost answer never counts as "missing"
- **Status:** accepted, 2026-12-23 (a plugin problem found on the close-out of PR 269; no owner question, a bug fix)
- **Context:** On Windows the close-out check said a finished PR had no archived state file. GitHub's answer held a letter that Windows' default text setting (cp1252) can't read, so Python dropped the whole answer while the exit code still said 0, and the check took "nothing" for "no such file". About 20 more calls in the hooks and scripts read git or gh the same way.
- **Decision:**
  - A script that reads another program's output as text names the encoding: `text=True, encoding="utf-8", errors="replace"`. `scripts/test_subprocess_encoding.py` finds a call that does not, on any OS. Two calls are left alone: Windows' own `where` does not write UTF-8, and `retire-cli-copy.py` is a PC setup file, so changing it would re-run setup on every PC for this alone (BACKLOG 2026-12-23).
  - The close-out check also prints in UTF-8, so a letter in a State line can't stop it halfway (CI on a plain Windows machine showed this; the work PC's own Python setting had hidden it).
  - The close-out check treats empty output from gh, or a diff it could not read, as "could not read" (`close-out: not checked`, exit 2), never as a missing mark.
- **Consequences:** A repo with its own copy of the close-out or registry check needs the new copy (`template_drift.py` lists it). handbuilt-cad got it in its own PR.
- **Supersedes:** none.
- **Reopen if:** a program these scripts call does not write UTF-8.

## D-2026-12-23-one-update-line: a reply carries at most one plugin update line, however many updates came in
- **Status:** accepted, 2026-12-23 (the coordinator, from the owner's 2026-12-23 complaint that the trailer is too long; the method is the agent's pick)
- **Source:** a thread's reply on 2026-12-23 ended with seven update lines. Each was short (D-2026-12-23-short-update-line), but a chat collected one per update until its next reply.
- **Cause:** D-2026-12-22-plain-update-line already merges lines not sent yet, but it looks in the transcript for what was sent. A claude.ai project thread keeps no transcript on disk, and "no transcript" was read as "already sent", so nothing was ever merged there.
- **Decision:**
  - A line stays unseen until something shows it was sent. With a transcript: an assistant message carries it, as before. In a project thread: the same hook also runs after each message to the owner, and a message that carries a `WS updated:` line clears it.
  - While a line is unseen, the next one covers everything since, the newest change plus "(+N more)", and tells the agent to leave out every earlier one: one line per reply at most.
  - Cursor keeps one record for all chats and only speaks at a chat's start, so nothing is carried over there.
- **Rejected:** wording alone ("send only one"), because the "(+N more)" count would leave out the earlier updates; blocking a reply that carries two lines (not needed once they are merged).
- **Supersedes:** none; it fills the project-thread gap named above.
- **Reopen if:** a reply still carries two WS updated lines.

## D-2026-12-24-auto-update-switch: automatic updates have an on/off switch per repo, off by default
- **Status:** superseded by D-2026-12-24-one-update-question, 2026-12-24 (no switch); before that its PC setup half superseded by D-2026-12-24-pc-update-switch
- **Source:** the owner, 2026-12-24, asked how the PC setup should update itself: "I want it to be fully automatic but the automatic update can be switchable by the user after it's installed in a repo so they can determine whether or not they want project to update itself regularly or not. So by default it should probably be off but every time and the first time the plug-in gets installed the agent needs to ask the user what their preference is and remind them that it is possible to toggle the automatic update."
- **Context:** Claude Code's auto mode refused another plugin's setup re-run in 3 of 5 tries, with no person asking for it in that chat (D-2026-12-23-refused-setup-said). The documented way to allow a routine action is a plain sentence under `autoMode.allow` in the user's own settings (code.claude.com/docs/en/auto-mode-config). Claude Code ignores such an entry in a repo's settings.
- **Decision:**
  - The choice is `auto_update` (`on` or `off`) in `repo-profile.json`, set by `scripts/auto_update.py on|off`. It covers the repo files and the PC setup. The plugin copies themselves (claude.ai sync, the Cursor copy) still update as before.
  - Asked at every install: state-init, new-repo and pc-setup, and once by the session-start notice in a repo that has a profile but no choice. The question says it can be switched any time and how. No answer counts as off.
  - Off: one line says what is behind, how to update once and how to switch on. On: no question; repo files still go through the repo's own PR and checks.
  - On, on a PC with the Workstation setup, adds one sentence to `autoMode.allow` in each Claude Code profile of that user; off takes exactly that out. A choice that arrives with a git pull allows nothing on a PC, so the user switches it on once per PC. If auto mode refuses the switch itself, the user pastes the command; no way round it.
  - The PC setup belongs to the PC: it updates when a session opens in any repo that is on, and a repo that is off never starts it, because an update serves every repo and one yes is enough.
- **Known limits:** `uninstall.ps1` does not take the sentence out; `auto_update.py remove` does (INSTALL.md says so). Changing `uninstall.ps1` would make every PC's setup read as behind for this alone (BACKLOG 2026-12-24).
- **Tests:** `scripts/test_auto_update.py`, `scripts/test_markers.py`.
- **Rejected:** updating from the session-start hook or a Windows task (it would run where auto mode can't see it); one switch for the whole PC (the owner asked for one per repo).
- **Supersedes:** "no question" in D-2026-12-22-auto-template-refresh and D-2026-12-23-auto-pc-setup.
- **Reopen if:** auto mode still refuses the re-run with the sentence in place, or the owner wants another default.

## D-2026-12-24-pc-update-switch: the PC setup has its own update switch, one per PC, and a repo's switch covers only that repo's files
- **Status:** superseded by D-2026-12-24-one-update-question, 2026-12-24 (no switch)
- **Source:** the owner, 2026-12-24, on the automatic updates question as another project asked it: "Every repo can't update the pc at the same time".
- **Context:** the PC is shared. Under D-2026-12-24-auto-update-switch any repo that was on re-ran the setup for all, a repo that was off still got a changed PC, and every repo asked about the PC again.
- **Decision:**
  - This repo: `scripts/auto_update.py on|off`, saved as before in `repo-profile.json`. It covers the files workstation-core put there, nothing on the PC. The question does not mention the PC.
  - This PC: `scripts/auto_update.py on|off --pc`, saved in `auto-update.json` next to the PC setup stamp, off by default. Only this switch adds the `autoMode.allow` sentence to Claude's settings and takes it out.
  - The PC question is asked once per PC: the first session that is told to ask holds it, and other sessions stay quiet for a week, so an unanswered question can come back once but not in every repo. Never on a computer without the Workstation setup, so never in a cloud session. Also after every setup done with the user.
  - Kept from before: an On given on a PC that has the sentence stays On for the PC; only Off answers there stay Off; an On from a computer without the setup, or one that came with a git pull, says nothing about the PC.
  - Two sessions that both find the setup behind: checked, already safe. `install.ps1 -Unattended` holds a lock, a second run stops at once, and a later one stops when the PC is current (D-2026-12-23-auto-pc-setup).
- **Known limits:** a setup a person starts by hand takes no lock, so it could overlap an automatic one. Locking it changes a PC setup file and would make every PC read as behind for this alone (BACKLOG 2026-12-24).
- **Tests:** `scripts/test_auto_update.py`, `scripts/test_markers.py`, `scripts/test_install_unattended.py`.
- **Rejected:** one switch for both (the owner's objection); asking about the PC in every repo until answered.
- **Supersedes:** the PC setup half of D-2026-12-24-auto-update-switch.
- **Reopen if:** the PC question shows up twice while it is open, or the owner wants one switch again.

## D-2026-12-24-no-plugin-overlap: workstation and the CAD plugin share nothing and hold no copy of each other
- **Status:** accepted, 2026-12-24 (the owner in the HB and WS Plugins project)
- **Source:** the owner, 2026-12-24: "There should be no overlap ever. That would cause drift. And neither one should contain any pieces of the other one. Because that would cause double updating and all kinds of problematic loops"; and "any repo that uses hand built CAD will also include workstation because I install workstation in every project that I work on. However I do not install hand-built CAD on every project. So hand built CAD does not need to contain any workstation contents".
- **Context:** both plugins were installed with the real command-line tool into a throwaway repo, in both orders, and every hook was run. One script ran twice, at five points of each session: the closer of leftover test windows. The CAD plugin's own repo also held 18 word-for-word copies of this plugin's files, and this repo carried the CAD plugin's app lock rule and its name in its reply and handoff rules.
- **Decision:**
  - General habits (test windows, state files, close-out checks, question and reply rules) live here only. CAD rules, tools and locks live in the CAD plugin only. Neither keeps a fallback copy for a repo without the other.
  - Parts each plugin needs to install, update and test itself (its update line, its update switch, its Cursor refresh, its own secret scan) stay in both. Each acts on its own plugin only and keeps its own files, so nothing is done twice.
  - What this plugin ships does not name the CAD plugin. "HB and WS Plugins" stays: it is the project that takes this plugin's problems, not a piece of the other plugin. A problem with another plugin goes where that plugin says.
  - The app lock paragraph leaves the two paste texts; the CAD plugin says it at the start of each session.
  - A test fails when a CAD piece or name gets in. It reads this repo only.
- **Tests:** `scripts/test_no_cad_pieces.py`.
- **Rejected:** one shared package that both plugins use (a third thing to keep up to date, and the owner always has this plugin where the CAD plugin is).
- **Supersedes:** D-2026-12-09-templates-fit-every-repo, only for a plugin's own repo.
- **Reopen if:** the CAD plugin is often used where this plugin is not.

## D-2026-12-24-repo-keeps-no-shared-files: a repo can say that it keeps none of the shared workstation files
- **Status:** accepted, 2026-12-24 (agent's shape for the owner's rule in D-2026-12-24-no-plugin-overlap)
- **Context:** a repo that must hold no copies would still be told at each session start that they are missing or behind, and be asked whether they may update themselves.
- **Decision:** `"shared_files": "off"` in `repo-profile.json`, set with `python scripts/repo_profile.py shared-files --repo <dir> --off`. Then nothing is copied in, compared, called missing or behind, or asked about; the doctor shows one OK line. Absent means on. The repo's own state files, branch mode, clean-up and autopilot settings work as before, the session hooks still give the rules, and the close-out check is run by hand before the merge because the repo has no copy of it.
- **Tests:** `scripts/test_repo_profile.py`, `scripts/test_template_drift.py`, `scripts/test_markers.py`.
- **Rejected:** a list of repo names in this plugin (it would name other repos); saving "not until the next version" each time (it asks again at the next change).
- **Supersedes:** none
- **Reopen if:** a repo wants some of the shared files and not others.

## D-2026-12-24-physical-thread-not-handoff: a screw thread or a cut-out window is not a project thread or an app window in the reply checks
- **Status:** accepted, 2026-12-24 (plugin-problem report from the Spark Robotic Projects main chat; a bug fix inside D-2026-12-23-direct-project-handoffs and D-2026-12-22-copy-ready-handoffs, no new rule)
- **Source:** the report: a normal reply that handed nothing over was held as a handoff. Its line: "Fix in the model: start the thread at the face and run it 9 mm deep, in a hole drilled 11 mm deep. Only moving the 6 mm thread up isn't enough".
- **Context:** the handoff checks look for a passing verb (start, give, send ...) followed by a target word (chat, thread, project, window ...). "Start the thread" on a part matched.
- **Decision:**
  - A match that ends on `thread` or `window` does not count when its line has size or machining words (M6, 9 mm, tapped, hole, pitch, drilled, panel, radius ...) and no chat words (chat, project, coordinator, new thread, other thread, thread for ..., a thread link). `hooks/ask-guard.py`: `physical_line`, `relay_ask`.
  - A verb that speaks to someone (tell, ask, remind, let, paste, forward, relay, post) always counts, whatever else the line says: nobody tells a screw thread anything.
  - The same test keeps a heading such as `Thread: M6 x 1.0, 9 mm deep` out of the "work still running" section check.
- **Known limits:** a real handoff worded with a plain verb, size words and no chat word ("give the thread the 6 mm drawing") passes unheld. Other target words with a second meaning (project as a verb, cursor, agent) are not covered: no report of one yet.
- **Tests:** `scripts/test_ask_guard.py` (the report's text and five more part lines pass; five real handoffs with size words are still held).

## D-2026-12-24-one-update-question: one yes/no question when a PC setup or a repo's files are out of date, no switch
- **Status:** accepted, 2026-12-24 (the owner in the HB and WS Plugins project chat); part superseded by D-2026-12-27-repo-files-update-themselves (the question about a repo's files; the PC setup question stays)
- **Source:** the owner, 2026-12-24: "no more switch. I just have to get asked in a pop-up that I can click yes or no and that's it"; on the PC setup question: "Is it possible to give it a timeout so that if it sits for longer than 10 minutes it automatically accepts and installs?" and "I know there's a setting to do that for all prompts but I only want it for this one prompt".
- **Context:** turning the switch on added a sentence to Claude's own permission settings. Claude on the owner's PC declined that twice, by its own judgment, even with his yes, so "just say turn it on" did not work.
- **Decision:**
  - PC setup behind: one session per PC asks "The Workstation setup on this PC is out of date. Update it now?" on a card. Yes: Claude re-runs it with the same parts. No: not asked again until the next version. A repo's files get the same question; a yes goes through that repo's pull request and checks.
  - One session asks per version (`scripts/update_ask.py`). If nobody answers for a day, another session may ask.
  - No answer in 10 minutes counts as yes, for the PC setup question only. The card must say so, and it works only where the session can wake itself while the card is open: today a claude.ai project thread.
  - Nothing adds to Claude's settings any more. A refusal is still the answer (D-2026-12-23-refused-setup-said); the command to paste is given only if the owner asks for it.
  - Leftovers: a saved choice counts for nothing. The next setup deletes it, a repo's goes with its next refresh, and `uninstall.ps1` takes the settings sentence out where it was added.
- **Checked:** Claude Code's docs (tools-reference, AskUserQuestion; scheduled-tasks). A question card there times out only through `askUserQuestionTimeout`, which covers every question, and scheduled prompts wait while a card is open. So there the card waits.
- **Tried for real, 2026-12-24:** card on DansPC's setup, no tap for 10 minutes, card closed, setup run by a Claude session there with the same parts. Neither that session nor auto mode refused. One accepted run, not a promise for every session.
- **Asking goes out the first time:** `hooks/ask-guard.py` held that card three times (it took this entry for an answer, then wanted the question in BACKLOG.md). A card that asks only "... is out of date. Update it now?" now skips those two checks (`update_card`); the card shape and one-open-card checks stay.
- **Tests:** `scripts/test_update_ask.py`, `scripts/test_markers.py`, `scripts/test_ask_guard.py`.
- **Rejected:** a Windows pop-up with a countdown (the owner answers from his phone); changing the timeout setting for all questions (his words above); keeping the switch as an option.
- **Supersedes:** D-2026-12-24-auto-update-switch, D-2026-12-24-pc-update-switch; "no question" in D-2026-12-22-auto-template-refresh and D-2026-12-23-auto-pc-setup.
- **Reopen if:** Claude Code gets a time limit for one question, or Claude is refused the setup after a yes.

## D-2026-12-24-window-owner-certain: a session closes a window only when it is certain that it opened it
- **Status:** accepted, 2026-12-24
- **Source:** a report from another project's main chat, passed on by the coordinator (not the owner's words). It asked for: two sessions on one PC never claim or close each other's windows; when unsure, the window stays; a session's own windows still get cleaned up.
- **Context (read on the work PC, nothing closed):** a session restarted Fusion after a crash. Child processes inherit the session's mark, so that Fusion passed it on to everything opened from it later. An hour on, another session's editor with unsaved work and its test Chrome came out of that Fusion, and the clean-up told the first session it had opened both and would close them at the next stop. The local ports it remembered had the same fault. Their first guess (a window is tied to whichever session has a command running) was not it: such a window was already "not proven".
- **Decision:**
  - The mark alone is no proof. The window's parent processes must also lead back to this session's own Claude Code program without passing a shared program (Fusion, a browser, Office, an editor) or an app the session keeps open for the owner.
  - Often the shell that started a program has ended and the parents lead nowhere. Then it is the session's only when the first process of that chain started while one of its commands ran, and no shared program carried its mark by then, still open or not.
  - A page counts only through a server that runs right now and passes the same test. Remembered ports are gone. Another session's test browser that shows this session's server is not this session's.
  - The same conversation open in two programs has one mark: each program keeps its own notes, and the mark must name the program too (`CLAUDE_PID`).
  - Unsaved work (the title says so, or a dialog blocks the window) is never closed by itself. A session can close its own such window only by naming it; an unproven one stays even with `--sure`. Closing by itself never ends a program that ignores the request.
  - What the older version had noted as proven is no longer.
- **Cost, accepted:** while a Fusion restarted by a session is up, that session's own test windows whose shell has ended are only listed, not closed by themselves. Tests started through `run` are not affected.
- **Not covered:** two people or sessions working in one app that a session started and did not mark as kept; a `run` still closes everything it opened, unsaved test data too, because it was asked to.
- **Tests:** `scripts/test_window_cleanup.py`: two sessions at once, the reported case, a shell that ended, a second program with the same conversation, unsaved titles; on Windows CI the reported case with real programs.
- **Rejected:** proof only when the parents lead all the way back (most leftovers have a shell that ended, so they would never be cleaned up); taking the mark out of Fusion at start (the hook does not start it, and Fusion can be started in many ways); going by the time a window appeared (that is the guess this replaces).
- **Supersedes:** in D-2026-12-23-window-cleanup, what counts as proof and the closing of unanswered windows with unsaved work.
- **Reopen if:** Claude Code gives each command its own mark.

## D-2026-12-24-split-decision-log: a repo can keep a short decision log and open its archive one entry at a time
- **Status:** accepted, 2026-12-24
- **Source:** a request from the Spark Robotic Projects main chat, passed on by the coordinator (not the owner's words). The owner approved the split for that project's own repo; its log would be about 83 KB plus an archive of about 450 KB that still binds.
- **Context:** the start-here table could already say "open only the entry you change", but session-start read every named document in full, its clean-up check called a second decisions file a duplicate, and repo-cleanup would have merged it back. This repo's own short list (D-2026-12-23-short-decision-list) had the same gap.
- **Decision:**
  - The "Read when" column of the role table decides, for this repo's layout and for a log with an archive: a decisions row for `every session` is read in full; one that speaks of entries, and not of every session, is opened by entry. No setting, no file format of its own. An unclear row is read in full.
  - An entry in a by-entry file binds like any other. It is opened before what it covers is changed, not only when the rule itself is edited.
  - Nothing goes unmentioned: each such entry needs a line starting with its ID in the file read in full. The session-start scan names any without one, and the session reads those too. If no decisions file is marked for every session, all are read in full.
  - The parts are one role. Session-start does not call them duplicates; repo-cleanup keeps each part where it is, word for word; state-init keeps a repo's own "Read when" wording. New decisions go in the log, never the archive.
  - The archive row is optional and stands in state-init's role table, not in the new-repo template: a new repo has no archive.
  - The question guard looks at decision files before other documents, so its size limit cannot cut the archive off in a repo with many documents.
- **Known limits:** the scan knows IDs that begin with D- or ADR- and a number or date, at the start of a heading or list item. An archive without them gets "not checked, look by hand". It checks that a line exists, not that the line says the rule well.
- **Tests:** `scripts/test_session_scan.py`, `scripts/test_ask_guard.py`.
- **Rejected:** a setting in the repo profile (a second place that could disagree with the table); "only when it changes that rule" as the wording (work can break a rule without editing it).
- **Supersedes:** none; widens D-2026-12-23-short-decision-list to any repo that chooses it.
- **Reopen if:** a session misses a rule that stood only in an archive.

## D-2026-12-24-open-question-not-an-answer: a question that is only listed as open never counts as its own answer
- **Status:** accepted, 2026-12-24
- **Source:** a problem report from another project's main chat, passed on by the coordinator (not the owner's words). A card was held until its question was in BACKLOG.md; once it was there, the same card was held again, because that new entry "may already answer it". Reproduced on main (4807b0c) with both card tools, `AskUserQuestion` and written questions.
- **Decision:**
  - The search for answers in `hooks/ask-guard.py` leaves out every "Open questions" section, in any doc it reads. In the repo's own open-questions file (D-2026-12-23-open-questions-file) with no such heading, it leaves out each entry that starts with a question ID.
  - Still an answer: an entry that carries one ("Answered 2026-12-24: b", "A1 b (2026-12-24): ..."), anything under an "Answered" or "Done" heading, other notes in the same file, and every answer in another doc or in the owner's messages. How well those match does not change.
  - A line already shown to the session does not hold the card again when text is added above it (its line number was part of its mark).
- **Tests:** `scripts/test_ask_guard.py` (four ways a repo keeps its open questions, with each card tool and written questions; an answer in DECISIONS, in the owner's message and in the same file still holds).
- **Rejected:** leaving out only the entry with the same ID (the same question listed under another ID, or in an old state file, is no answer either).
- **Cost, accepted:** the guard no longer points out that a question is already open under another ID; the check for questions open elsewhere (D-2026-12-23-questions-open-elsewhere) goes by ID.
- **Supersedes:** in D-2026-12-18-read-before-asking, that any matching section of the repo docs is a possible answer.
- **Reopen if:** a repo lists its open questions without IDs and without an "Open questions" heading.

## D-2026-12-24-one-hold-per-question: the question check holds a question once, and only for lines about it
- **Status:** accepted, 2026-12-24
- **Source:** a second report from the same project's main chat, passed on by the coordinator (not the owner's words): a card with a correct `Checked:` line was held seven times, each time for other, unrelated lines (part prices, plugin updates, fuse ratings).
- **Found, each reproduced in a test:** the words of the `Checked:` line were searched too, so a new wording found new lines. The required "Other (type your answer)" choice and the text under each choice were searched too; their words are on nearly every card. A long section counted when it held the words anywhere, spread over 30 lines. A shown line was remembered by its line number, and by a name that changed when the session opened a second repo.
- **Decision (`hooks/ask-guard.py`):**
  - Searched: the question, its title and its choices. Not the `Checked:` line, the Other choice or the text under a choice.
  - A line counts only when at least half the weight of those words stands within 40 counted words, its heading included. Of equal matches the newest dated one comes first. A long line is quoted around the match.
  - A shown line is remembered by its document and decision ID, else by its text.
  - A question is held for such lines once. After that a `Checked:` line that names what was read lets it through. The exception: a line this session was never shown, covering at least 65 percent or from the owner's own messages, holds it once more.
- **Measured** on this repo's and handbuilt-cad's documents: 12 made-up card questions that neither repo answers were held 5 of 24 times before, 0 of 24 now. For 11 questions they do answer, the right entry was among the lines shown for 4 before, 10 now.
- **Tests:** `scripts/test_ask_guard.py`.
- **Rejected:** letting any question with a `Checked:` line through unsearched (the line is easy to write without looking); only raising the match level (it drops real answers and keeps the noise from shared words).
- **Cost, accepted:** a weak match first found after the hold is not shown. A decision edited after the session saw it does not hold again.
- **Supersedes:** in D-2026-12-18-read-before-asking, how a possible answer is matched and remembered.
- **Reopen if:** an answered question gets through, or a card is held twice for lines that are not about it.

## D-2026-12-25-merge-list-read-live: a pull request given to the owner to merge is read on GitHub before the reply goes out
- **Status:** accepted, 2026-12-25; part superseded by D-2026-12-25-passed-on-pr-read (a live read passed on by a session that can see the repo counts too)
- **Source:** the owner, 2026-12-24, in another of his projects: "You keep repeating that PR but it's been merged already you aren't checking like you supposed to". And 2026-12-25: "This pr merge repetition was supposed to be addressed in WS earlier. Was it?" (both passed on by the coordinator). It was not: the rule asked for a live read, but `ask-guard` read only the words of the reply. Tried on real pull requests: a merged one and one with a conflict both passed.
- **Decision:**
  - Before a reply goes out, the hook reads each pull request linked under `Merge now`, or in a line that asks the owner to merge it. Merged, closed, a draft, marked do not merge, in conflict, a failed or unfinished check, or a base that moved on since the checks ran: held every time, until the link is out.
  - A chat that can't read the repo: the link passes only when `list_prs`, called in the same turn, shows it open with passed checks. The hook takes that from the tool's own answer; what the chat writes counts for nothing. The next message clears it, ten minutes at most.
  - Neither works (no access, an outage, no full link): the link comes out, and one plain line says so. A reply without the link is never held, so an outage can't block it. All reads of a reply together get 9 seconds.
  - "Repeat until merged" is gone from the rule texts: the list is built anew for each reply from a live read.
- **Not enforced:** whether only the owner can merge it, and the merge order. A conflict or a moved base when only `list_prs` could be read. Links elsewhere in a reply, edited messages, messages to other chats, and claude.ai chats without hooks. In the Claude Code and Cursor apps the finished reply was already seen, so one correction is asked for.
- **Tests:** `scripts/test_ask_guard.py` (merged, closed, draft, conflict, failed, running, not started, moved base, open, unreadable, a GitHub that hangs, `list_prs` in three answer shapes, a chat that only says it looked).
- **Rejected:** a note in the project's shared files by a thread that can see the repo (any chat could write that file, and `list_prs` gives the same state); letting an unreadable link through after two holds (that is how the old link kept coming back); trying the other GitHub sign-ins on the machine (a hook should not pick an account).
- **Supersedes:** in D-2026-12-20-merge-list, how the list is repeated (still in every reply, as the owner asked, but only what a fresh read shows open and ready); in D-2026-12-23-merge-now-list, a live read that nothing checked.
- **Reopen if:** a merged or closed pull request still reaches the owner in a merge list, or a ready one is held.

## D-2026-12-25-sweep-reused-by-mode: in a short-lived repo a merged branch is cleaned up even when several pull requests came from it
- **Status:** accepted, 2026-12-25
- **Source:** the owner, 2026-12-12: "if using the short lived mode, branches delete after merge. If using the integration mode, they don't so the branch gets reused." And 2026-12-22: "delete merged branch or keep open depending on branch mode ... There's no good reason to keep them, so you need to decide this kind of thing on your own." The coordinator asked for this fix, 2026-12-25.
- **Context:** a project thread keeps one branch name for its whole life, so its second pull request made the sweep take the branch for a long-lived one and ask the owner. Four such branches were waiting in two repos. The rule came from a repo with no saved mode.
- **Decision:**
  - The trunk on GitHub saves mode `short-lived`: a branch with two or more merged pull requests is deleted when its last commit is a merged pull request's head and is inside the base. Not inside the base (a squash merge): still listed for the owner.
  - Integration mode or no saved mode: as before, never deleted, listed for the owner.
  - Mode and kept branches are read from the trunk, so an older working copy can't bring back an old mode or miss a kept branch.
  - Just before a GitHub delete the branch is read again; a push in between leaves it alone.
  - Unchanged: kept branches, no open pull request, only the owners' accounts, nothing pushed after the merge, more than `sweep_trigger` waiting.
- **Tests:** `scripts/test_branch_sweep.py` (reused branch in each mode, every safeguard on a reused branch, an old working copy both ways, a push between plan and delete).
- **Rejected:** a new branch name for each pull request of a thread (the thread's branch is set from outside); trusting a squash merge for reused names (earlier commits can't be proved to be in the base).
- **Supersedes:** D-2026-12-18-sweep-reused-branches for repos saved as short-lived; the rest stands.
- **Reopen if:** the sweep deletes a reused branch that held work.

## D-2026-12-25-passed-on-pr-read: a chat that can't see a repo may link a PR that another session just read as ready
- **Status:** accepted, 2026-12-25
- **Source:** plugin problem from the Spark Robotic Projects main chat, 2026-12-25, confirmed in the code: a PC session had read a pull request live (open, checks passed, no conflict), but the thread had to send the owner the message without the link. It was in the one repo where only he can merge. GitHub refuses that repo to their cloud chats, `list_prs` doesn't list it, and a main chat has no `list_prs` at all.
- **Decision:**
  - `ask-guard.py read-pr <PR link>`, run by a session that can see the repo, reads the PR the same way as the reply check and prints one line: `PR-READ <repo>#<n> ready|not-ready|merged|closed <time> <stamp>`. No access or an outage: no line.
  - The chat that gets the line takes it with `read-pr "<line>"`; the prompt hook also takes it from an incoming message. The reply check then counts it for ten minutes from the read. The stamp fails when a word, the number or the time was changed.
  - The newest read of a PR counts. GitHub itself wins when it can be read, and any "merged", "closed" or "not ready" wins over a "ready".
  - `list_threads` shows only open, merged or closed, no checks (seen in a real answer, 2026-12-25). So the check uses it to rule a PR out, never to let one in.
- **Limits, said plainly:** a merge or a push within the ten minutes is not seen. The plugin is public, so the stamp stops a typed, edited or old line, not a chat that sets out to forge one.
- **Tests:** `scripts/test_ask_guard.py` (taken both ways, every "no" state in both orders, an edited, typed, re-dated and old line, no access, `list_threads` in its real shape).
- **Rejected:** a secret key on each machine (one more thing to set up per PC and cloud, for a chat that only has to be kept from guessing); counting what another chat writes in words (that is a claim); letting `list_threads` "open" pass (a failing PR would reach the owner).
- **Supersedes:** in D-2026-12-25-merge-list-read-live, that only `list_prs` counts where the repo can't be read.
- **Reopen if:** a merged or closed PR reaches the owner through a passed-on read, or a ready one is still held.

## D-2026-12-25-sweep-keeps-ignored-files: the branch sweep keeps a work folder that holds local files git ignores
- **Status:** accepted, 2026-12-25
- **Source:** plugin problem from the Spark Robotic Projects main chat, 2026-12-25, found by reading the code; no loss was seen there. Confirmed here in a throwaway repo: a merged, idle work folder (git worktree) with an ignored `.env`, a local config and a notes file was removed with all three. `git worktree remove` refuses for changed and untracked files, but not for ignored ones.
- **Decision:**
  - Before removing a work folder the sweep asks git for its ignored files. Any that exist nowhere else: the folder stays, and it is listed for the owner with the names.
  - Not counted: names a tool makes again (`REBUILDABLE` in `hooks/branch-sweep.py`: `node_modules`, virtual environments, caches, `build`, `dist` and the like), empty files, and a file with an identical copy at the same place in the main folder (a copied `.env`). `out`, `bin` and logs do count, because those names can hold an owner's own output. A tool name counts as rebuildable only where git tracks nothing in that folder.
  - git can't answer, a file can't be read, or an ignored folder holds more than 500 files to look at: the folder stays.
  - Untracked files count even where git is set to hide them (`status.showUntrackedFiles`).
- **Read-only sessions:** a hook can't tell at session start. Tried with Claude Code 2.1.358 in plan mode: the SessionStart input has no permission mode (the prompt hook's does), and a session that was only told in words to read carries no mark at all. So the sweep still runs then; it is a background job of the PC, not of the session.
- **Tests:** `scripts/test_branch_sweep.py` (ignored file, config and folder; rebuildable and empty; same, changed and extra copy; a tracked `build` folder; a large folder; hidden untracked files).
- **Rejected:** keeping every folder with any ignored file (each has caches, so none would ever go); moving the sweep to the prompt hook to see plan mode (runs on every prompt, and still misses a session told in words to only read).
- **Reopen if:** a removed folder held a file someone needed, or the list fills with files nobody needs.

## D-2026-12-26-owner-texts-one-home: the owner's pasted texts hold no working rules; the rules live once, in the plugin
- **Status:** accepted, 2026-12-26
- **Source:** the owner, 2026-12-26, in another project: "I've repeated myself a lot of times so we need to go through and make sure that the rules aren't so long that I keep repeating and so we might have duplicate rules in these long rule lists and we should probably convert a lot of them into hooks or scripts rather than just words".
- **Context:** a project thread started with the same rules four times: account text, project text, cloud text and the one-page rules. When the owner changed one, the other copies kept the old words until he pasted again. The copies were there for places with no hooks. Checked 2026-12-26: hooks and the page do load in cloud sessions, project threads and project main chats; a plain claude.ai chat loads skills but ignores hooks (claude.com/docs/plugins/platform-support); Cursor's command line and workers run no hooks, and Cursor's cloud has no plugin.
- **Decision:**
  - The five texts say who the owner is and how to talk, and where the rules are: use the plugin; can't see its page in this chat, read the concise skill's copy; no such skill, read that file on GitHub; all fail, say so and ask before a delete, an overwrite or a send.
  - `scripts/gen-rules-copy.py` writes that copy, because in a plain chat only a skill's own folder can be counted on. The concise skill points to it too.
  - Rules that stood only in the texts moved to the page: don't agree with wrong claims, try every way and run commands yourself, one step at a time with each command in its own code block, scope drift, leave the owner's workers alone. "Turn today into a real date" went to the memory store rules.
  - The Cursor text loads the page whenever it isn't in the chat. Before, a worker that had the skills but no hooks never got it.
  - The cloud script takes the newest PowerShell, as the owner's live copy already did, and now really falls back to 7.5.4 when the lookup is refused.
  - `archives/PASTE-TEXTS-20261226.md` lists every dropped line and where it lives now.
- **Tests:** `scripts/test_paste_texts.py` (size of each text, no rule of the page in a text, the way to the page, the copy up to date), `scripts/test_install_catalog.py`.
- **Limits:** in a plain chat the agent has to open the file; nothing can hold it to that. An owner's private lines are added to the pasted copy only, so a repo text and its pasted copy can differ by those lines.
- **Rejected:** keeping a short form of each rule in the texts (a second home again); only a link to GitHub (a plain chat may not be able to open it).
- **Supersedes:** in D-2026-12-17-paste-texts-name-the-plugin, the rule lines in the project, cloud and Cursor texts; in D-2026-12-18-paste-texts-name-plugin, the four-line block; in D-2026-12-23-cursor-cloud-loads-from-github, loading only when the skill list lacks the plugin.
- **Reopen if:** a plain chat keeps missing rules, or claude.ai chats start to run hooks.

## D-2026-12-26-new-rules-name-their-test: a new decision names what checks it, and a rule is written once
- **Status:** accepted, 2026-12-26
- **Source:** the owner, 2026-12-26: "We need to find a way to make that enforced". Another project's repo has such a check: 57 of its decisions had no test, and three rules the owner had given more than once were being broken unnoticed. Here 151 of 180 entries name none.
- **Decision:** three marks in the PR close-out check, so a repo that has it gets them with its next refresh and needs no new workflow file. They look only at what a PR adds.
  - `decision-test`: a new entry has `- **Tests:**` naming a file or check that exists in the repo, or `- **No test:** <why none can hold it>`. New = its id is in no decisions file on the base, nor in the commit before the check came to the repo (so a long-lived branch's older entries pass).
  - `rule-once`: a rule added to `AGENTS.md` or `.claude/rules/` may not be there already, word for word. One that is only close gets a note: "the same for DXF files" is close and right.
  - `rule-length`: 200 lines (Claude Code's own advice for such files) or 16,000 characters. A file already past it may still change and take a pointer line (400 characters), not grow.
  - No label waives them. `--rules origin/main` runs them before a push.
- **Tests:** `scripts/test_pr_closeout_check.py` (class RuleMarks).
- **Limits:** a check can see that a test is named, not that it tests the decision, nor that a "No test" reason is a good one. The same rule in other words is only a note, or missed. Decisions kept outside a `DECISIONS*.md` file are not read. With `--repo` (a PR read from GitHub) the three marks are not shown.
- **Rejected:** asking old entries for a test (151 here, blocks every repo); failing on close wording (holds up right rules); a warning only (the state check's warnings were passed over); a separate workflow (one login can't push workflow files, and each repo would need it added by hand).
- **Reopen if:** agents write empty "No test" reasons, or right rules are held as doubles.

## D-2026-12-26-cards-once-text-repeats: a question card goes out once and the next waits in line; only text-only questions are repeated
- **Status:** accepted, 2026-12-26; part superseded by D-2027-01-01-every-question-on-a-card (any number of cards may be open at once and every open question gets one; each card still goes out once); part superseded by D-2027-01-01-no-card-means-listed (a question with no card is listed in every reply even before it was asked, and the hook adds it; the `Still open` line is gone)
- **Source:** the owner, three times on 2026-12-26 in the HB and WS Plugins project chat. 17:47 ET: "You're asking too many questions at once. Do I need to repeat myself". 20:25 ET: "you're jumping ahead again and I need you to stop doing that". 22:07 ET: "you've asked too many cards in a row without my answering earlier ones. You need to queue them instead of just spitting them out any time". 22:11 ET, making it exact: "My rule about repeating questions was when they're included only in chat in a list in the actual chat response that's where the list should be repeated. If you're using cards you don't repeat the cards".
- **Context:** D-2026-12-23-questions-in-full asked for every open question in full in every reply, carded or not, and the guards held a reply without the list. The main chat posted the same card three times in an hour with no answer in between, and threads posted their own cards beside it. The one-card check held a second card only once, then let it through.
- **Decision:**
  - A question asked as text only (the surface has no card tool) is listed in full in every reply until answered, as before.
  - A question on a card goes out once: the card, and the question written out in the reply that asks it. Neither is repeated while it is open. Later replies leave it out or name it in one short line (`Still open: A1 <title>`); it is shown again only when the owner asks. (The main chat's reading of "you don't repeat the cards": the text is not repeated either.)
  - One card is open at a time in the whole project. Every other question waits in the repo's open-questions file, most blocking first, and is not mentioned to the owner until its turn. The next goes out only after the last is answered or withdrawn.
  - In a claude.ai project the main chat keeps that queue. A thread sends its questions to the main chat and posts no card or question to the owner by itself. A question that stops all work and that only the owner can clear may jump the queue, but never onto an open card: that one is withdrawn first. (The main chat's reading of "queue them".)
  - ask-guard: a second card while one is open is held every time, not once; `close_decision` clears the open card, so one answered in words has a way out. In a project session the open card posted again is held, once the guard saw it go out. A reply that asks a new question while a card is open, or several new ones at once, is held (twice in a row at most). A reply that writes a carded question out a second time is held once per text. A project thread's card is held once per question with the steps to send it to the main chat; the "out of date. Update it now?" card is left alone. A carded question may be left out of a reply or named without choices; a `Still open` line counts for the end-of-turn check.
  - Changed together: the one-page rules, the question-card rule, the question rule, plain reporting, the concise skill, the coordinator rules and kit, the artifact keeper skill, the shared agent guide and the coordinator guard's reminder.
- **Supersedes:** the "every open question in full in every reply, even when it is on a card" part of D-2026-12-23-questions-in-full; the "other open questions wait in the reply's question list" and "in each chat" parts of D-2026-12-22-one-card-at-a-time.
- **Tests:** `scripts/test_ask_guard.py` (test_the_open_card_is_not_posted_again, test_a_project_thread_sends_its_question_to_the_main_chat, test_card_is_recorded_and_the_full_question_passes, test_text_only_questions_are_listed_again_in_every_reply).
- **Limits:** a hook sees only its own chat's cards, so "one card in the whole project" rests on threads sending their questions to the main chat; the shared note of other chats' cards goes stale and is not used to hold. "Not mentioned" and "most blocking first" are rules only. Outside project sessions (cards answered at once) the repeat and queue checks do not run on a finished reply. The owner's own pasted texts and each project's instructions may still carry the older wording until he pastes the new lines.
- **Reopen if:** the owner wants carded questions listed in replies again, or threads to ask him directly.

## D-2026-12-27-concise-mode-holds: concise mode stays on and is checked on every reply, wherever the owner turned it on
- **Status:** accepted, 2026-12-27
- **Source:** the owner, 2026-12-26 23:07 ET in the HB and WS Plugins project: "please continue to persist using concise mode always remind yourself to turn it on if you forget keep it on all the time"; 23:08 ET: "concise mode begins to fail on other threads also and all my projects ... find a way to make it actually work every time without me having to remind the agent"; and: "But only if it's turned on".
- **Context:** the mode was skill text, read once at the start of a session. Replies grew as the session did: of 12 real posts from that project, 4 ran 149 to 222 words where the good ones ran 15 to 97. The older reply checks hold a miss once per session, which is how it came back. Checked in a project thread: session-start hooks run there, a post to the owner is a tool call a hook sees before it goes out, and the owner's `CLAUDE.md` is on disk in cloud sessions.
- **Decision:** `hooks/concise-guard.py`.
  - It acts only where the mode is on: the session (the concise skill was called, or the owner's words), then a saved standing answer (a claude.ai project's shared files, so each thread starts on; else this PC), then the owner's own instruction line. "Concise off" wins until he turns it on again.
  - While on: one reminder line with every message from the owner and at every session start, also after a compaction.
  - A post to the owner is held before it goes out when it runs over 120 words, or 200 when his last message asked for detail, an explanation, a summary or a table; over 15 bullets; three or more code names; or a second progress post since his last message. A question block is never counted, and cards are not matched.
  - A reply is held twice in a row at most, then goes through; the next long one is held again.
  - Plain text in Claude Code is shown before a hook sees it: a long one is noted and named in the next reminder, not answered with a second reply.
  - The concise skill says a standing answer starts a chat with the mode on.
- **Tests:** `scripts/test_concise_guard.py`.
- **Limits:** Cursor gets only the reminder at chat start. A plain claude.ai chat runs no hooks. Words are counted, not judged: a wordy 90-word reply passes. Whether the prompt hook sees every kind of project wake was not proven live; where it sees none, detail is never assumed and the progress-post check stays off.
- **Rejected:** more rule text (it is what wore off); on everywhere by default (the owner: only if it's turned on); holding once per session (it then returns); a second reply to correct a long plain-text one (more to read, not less); folding it into ask-guard (another open PR rewrites that file).
- **Reopen if:** the limits hold back answers the owner wanted, or replies stay long where the mode is on.

## D-2026-12-27-repo-files-update-themselves: a repo's copied files update without a question; the PC setup still asks
- **Status:** accepted, 2026-12-27
- **Source:** the owner in the Spark Robotic Projects chat, passed on 2026-12-27 with his Allow: "All the updates are supposed to be automatic. Why haven't they been updating here". A copy in one of his repos had fallen about 20 versions behind. His first answer on this question, 2026-12-22, was the same: "It should just do it automatically".
- **Context:** since D-2026-12-24-one-update-question a session had to ask before it updated a repo's files. That entry came from his words about the setup on his PC; the coordinator read his newer words as covering a repo's files and not the PC setup.
- **Decision:**
  - A repo's workstation files are behind: one session per version updates them through that repo's own pull request and checks, with no question. It looks for an open pull request that already does it first. In a claude.ai project a thread with another task tells the main chat, which starts it.
  - A file that was changed in the repo is never overwritten (D-2026-12-22-refresh-keeps-hand-edits). It stays, and the pull request and the report name it.
  - `scripts/update_ask.py not-now --repo` stays, for when the owner says by himself to skip a version. A repo that keeps no shared files is still left alone.
  - ask-guard holds a card that asks whether to update a repo's copied files, every time, and says to do it.
  - The question about this PC's setup, its 10 minutes and its no do not change.
- **Supersedes:** the part of D-2026-12-24-one-update-question about a repo's files.
- **Tests:** `scripts/test_update_ask.py` (test_a_repos_files_are_updated_without_a_question), `scripts/test_ask_guard.py` (test_a_card_about_updating_a_repos_files_is_held_every_time), `scripts/test_template_drift.py` (a changed file is kept).
- **Limits:** a repo updates only when a session opens in it. A cloud session can't see that another one has the job; the open pull request check covers that.
- **Rejected:** a scheduled job that updates every repo (no session in the repo to run its checks or fix what fails).
- **Reopen if:** an update breaks a repo's own files, or two sessions open the same update twice.

## D-2026-12-27-new-work-names-its-goal-line: new work for a thread names the finish-list line it serves, or it is parked
- **Status:** accepted, 2026-12-27
- **Source:** the owner, 2026-12-26 in another project (quoted to this project by its main chat). 23:42 ET: "Focus on the goals on the to-do list and see if there's any old stuff you can get off of the list so we stop drifting farther away from the goal". 23:48 ET: "There's a scope drift rule that wasn't being followed? Send that to WS project so it gets fixed it needs to not happen again".
- **Context:** the drift rule was one sentence in the one-page rules with nothing holding it, and the coordinator kit leaned on a `spec-drift` plugin that cloud sessions do not have. That project's goal was one chain, live. At 15:22 ET the owner asked for wrong fasteners to be fixed; the main chat then said yes, step by step, to material edits in 30 files, two assembly files, plate pictures, a strength question and a crash test. Each step followed from the last, so none looked like drift. The owner stopped it at 23:41 ET.
- **Decision:**
  - A project's goal and finish list live in `GOAL.md` at the repo root: `Goal: <one line>`, then `## Finish list` with lines `- F1: <what must be true>`, ticked when done. A project with no repo keeps `status-board/goal.md` in its shared files. Written from the owner's words; only he changes the goal.
  - The coordinator guard holds a thread brief, and a message to a thread that gives a go-ahead or adds work, until it has `Serves: <open finish-list ID>`, `Serves: parked` or `Serves: owner's ask <his words, when>`. Twice in a row at most, then it goes through with a note. The hold prints the goal and the open lines and says: what serves no line becomes one dated BACKLOG line, and the owner is not asked.
  - Never held: a call with one of the owner's own messages attached, a thread started straight on his message, a message with no go-ahead words, a project with no finish list yet (the wake reminder asks for one).
  - On the first wake and every tenth, the main chat is shown the goal and finish list and asked which running threads serve no line.
  - A main chat with no checkout: any session that has the clone copies the trunk's `GOAL.md` into the shared files (`status-board/goal-<repo>.md`) when the trunk's is newer; the guard reads whichever is newer.
  - The kit no longer names `spec-drift`; its job is this file and this check.
- **Tests:** `scripts/test_coordinator_guard.py` (test_replay_of_the_drift_stops_at_the_first_material_change and the tests after it).
- **Limits:** the guard reads words, not meaning: a main chat can write a wrong `Serves:` line, and a go-ahead worded unlike the listed phrases passes. It cannot see what a thread does by itself inside its brief, nor drift in a chat with no threads. Nothing checks that the finish list matches what the owner said. The other ideas sent with the report (a question to the owner names the line it unblocks) are not built: they would add words to his cards.
- **Rejected:** a `Serves:` line on every message to a thread (noise on ordinary replies); holding until the line is there with no way through (a guard must never dead-end a session); keeping the list in STATE.md (rewritten by every merge, 30 lines); asking the owner to confirm each hold (more questions for him).
- **Reopen if:** main chats write `Serves:` lines that are not true, or right go-aheads are held often.

## D-2026-12-27-main-chat-reads-the-repo-first: a project's main chat runs session-start after every start and compaction, and the repo is the home of what it learns
- **Status:** accepted, 2026-12-27
- **Source:** the owner, 2026-12-26 23:52 ET in another project (quoted to this project by its main chat): "Workstation rules literally fucking says that shit supposed to be written to the repo what are you doing. When is the last time session start was run".
- **Context:** that main chat had never run session-start, also not after a compaction, and nothing noticed; this project's main chat had not either since its last restart. Goals, finish lists, the question queue, the merge order and the owner's answers sat in project memory and project files, not in the repo. The start reminder named the coordinator kit only. A main chat often has no repo checkout, so the skill had nothing to read there, and no file could say when it last ran. That main chat also asked the owner whether things he had asked for should wait.
- **Decision:**
  - The coordinator guard's start hold asks for session-start as well as the kit, with the same limit (twice, then calls go through), and again after each compaction. The wake reminder names it until it has run.
  - Each call of session-start, in any session, is noted (when, main chat or not, which repos) in `status-board/ws-session-starts.json` in the project's shared files, or the temp folder where there are none. The session scan prints the last ones.
  - session-start has a step for a main chat with no checkout: read through GitHub, else have one repo thread send the state back; whatever sits only in memory, project files or the chat is written into the repo by a thread that session.
  - A tapped card's wake reminds the main chat to have the answer written into the repo that turn.
  - A card that asks the owner whether something should wait is held once.
- **Tests:** `scripts/test_coordinator_guard.py` (test_main_chat_that_never_ran_session_start_is_held and the tests after it).
- **Limits:** the guard sees that the skill was called, not that its steps were done. It cannot see a decision saved only in memory; that part is a reminder and a duty. The run note is a log outside the repo (session-start changes no repo file), and it is lost with the shared files. An answer given in words, not on a card, gets no reminder. The state check still allows only its six pointer names and a one-letter question counter (BACKLOG).
- **Rejected:** a `Last_Session_Start` line in STATE.md (session-start is read-only, and every merge rewrites the file); holding replies until a thread's note arrives (the owner would wait on a thread); holding every card with the word "later" more than once.
- **Reopen if:** main chats call the skill and skip its steps, or answers keep landing only in memory.

## D-2026-12-27-one-line-decisions-are-read: the close-out check reads a decision kept as one list line
- **Status:** accepted, 2026-12-27
- **Source:** a plugin problem from another project's chat, 2026-12-27, checked here: its repo keeps decisions as one list line each (`- YYYY-MM-DD ADR-YYYY-MM-DD-slug (...)`), and the `decision-test` mark of D-2026-12-26-new-rules-name-their-test printed "new decisions: none" for a PR that added four. handbuilt-cad's file (249 dated lines with no ID) read as 0 entries too.
- **Decision:**
  - An entry is a heading with a decision ID, as before, or one list line at the margin that starts with a date or a decision ID. Its ID is that ID, else the date and its first six words. Its body runs to the next list line at the margin or the next heading, so indented `- **Tests:**` lines under it count.
  - A list-line entry may name its test in the line itself: `Test:`, `Tests:` or `Check:` followed by a file or check of the repo, or `No test:` and why.
  - `ADR-YYYY-MM-DD-slug` is read as one whole ID (it was cut to `ADR-YYYY`, so two such headings counted as one decision).
  - A changed decisions file that holds IDs but no entry the check can read gets a NOTE instead of silence.
  - List lines under a heading entry stay part of that entry.
- **Tests:** `scripts/test_pr_closeout_check.py` (test_one_line_decision_with_an_id_is_read, test_one_line_decision_forms_that_pass, test_dated_line_with_no_id_is_read_and_held, test_two_dated_adr_headings_are_two_decisions, test_ids_with_no_readable_entry_get_a_note).
- **Limits:** a dated line with no ID is known by its date and first words, so rewording the start of an old line makes it count as new. A decisions table or other shape still only gets the NOTE. A repo gets this with its next refresh of the copied files.
- **Reopen if:** old lines get held after small edits, or another repo keeps decisions in a shape that is still not read.

## D-2027-01-01-every-question-on-a-card: every open question gets its own card, and many cards may be open at once
- **Status:** accepted, 2027-01-01
- **Source:** the owner, 2027-01-01 ET, in the HB and WS Plugins project chat. 23:10, right after a list of the open questions: "And for these here, make them all cards". 23:11: "You have to make cards for all".
- **Context:** the guard held every card while another was open (D-2026-12-26-cards-once-text-repeats), so the main chat could post one and was stopped on the next.
- **Decision:**
  - Every open question goes on its own card right away. Any number may be open at once; none waits for another's answer. One `AskUserQuestion` call may hold several questions, one entry each.
  - A card still goes out once and is not posted again while it is open. A project's threads still send their questions to the main chat, which posts the cards.
  - ask-guard no longer holds a card, or a reply with a new question, because another card is open. It notes every open card, clears each by its own tap or `close_decision`, and holds only the same card posted again.
- **Supersedes:** D-2026-12-22-one-card-at-a-time; the "one card is open at a time in the whole project", "every other question waits" and "withdrawn first" parts of D-2026-12-26-cards-once-text-repeats.
- **Tests:** `scripts/test_ask_guard.py` (test_many_cards_may_be_open_at_once, test_each_card_is_cleared_by_its_own_answer, test_the_open_card_is_not_posted_again, test_several_questions_in_one_card_call_pass), `scripts/test_coordinator_guard.py` (test_reminder_asks_for_a_card_for_every_question).
- **Limits:** the hook cannot post a card; it asks for one when a reply writes a question out as text, and the coordinator reminder names the rule on every wake.
- **Rejected:** a cap on open cards (he said all); cards straight from threads (he asked for questions in the main chat).
- **Reopen if:** the owner asks for fewer cards at a time.

## D-2027-01-01-no-card-means-listed: a question on a card is not listed; one with no card is in every reply, and the plugin puts it there
- **Status:** accepted, 2027-01-01
- **Source:** the owner, 2027-01-01 ET, in the HB and WS Plugins project chat. 23:03: "Fully restate ALL open questions EVERY response". 23:09: "The open questions rule isn't being applied every response as i require from WS plugins. Make it automatic". 23:11, settling it: "If you're using a card, you don't need to list them. If you don't use a card, you must list them."
- **Context:** the rule was text, and a hold that only looked at questions the reply itself named. A reply that left questions out passed, and questions waiting in a repo's file were to stay unmentioned.
- **Decision:**
  - A question on an open card is left out of replies. Every other open question is in every reply in full: asked before as text, or only written in a repo's open-questions file.
  - In a claude.ai project, main chat and threads, cloud sessions included, ask-guard adds the missing ones to the message before it goes out. Nothing is held for it and no second message is needed.
  - In Claude Code and Cursor a reply is on screen before a hook sees it. There the hook gives the list with each message (Claude Code), and holds a finished reply that lacks a question once, with the list to send.
  - The list comes from the open-questions files of the project's repos. It is kept in the project's shared files, so a main chat with no clone has it, and is a copy: the repo stays the home.
  - A question leaves the list when its card is answered, the owner writes its ID and a letter, a reply says `A1 answered`, or it leaves the file. IDs may have two digits there (a repo's list ran past U9).
  - Concise mode does not count the open questions section, whatever its shape.
- **Supersedes:** the "`Still open` line" and "not mentioned to the owner until its turn" parts of D-2026-12-26-cards-once-text-repeats.
- **Tests:** `scripts/test_ask_guard.py` (test_missing_questions_are_added_to_the_reply, test_a_question_on_a_card_is_not_added, test_an_answered_question_leaves_the_list, test_a_main_chat_with_no_clone_has_the_list, test_trunk_and_branch_changes_count, test_plain_text_replies_get_the_list, test_where_the_list_goes), `scripts/test_concise_guard.py` (test_a_long_list_of_open_questions_is_not_counted).
- **Limits:** a card answered outside any session that runs the guard counts as open for up to 14 days, so its question is not listed meanwhile. An entry with no lettered choices is not listed. Cursor gets no list with each message, only the hold at the end.
- **Rejected:** holding a reply until the agent adds the list (slower, and it can be given up on); listing carded questions too (his 23:11 words).
- **Reopen if:** the app stops taking changed message text from a hook, or answered questions keep coming back.

## D-2027-01-01-no-other-without-a-box: a card with no typing box has no Other choice
- **Status:** accepted, 2027-01-01
- **Source:** the owner, 2027-01-01 23:32 ET, answering C2: "if you don't provide an input box in "other", you'll NEVER get an answer until i send another response. That's on you." Same message, on two drawing questions: "Show me. Always."
- **Context:** project cards (`request_decision`, `ask_decision`) have no box to type in, yet the guard asked for a last `Other (type your answer)` choice. A tap on it came back with no words.
- **Decision:**
  - Such a card has no `Other` choice, and its question ends with `Or type your own answer in the chat.` ask-guard holds one with `Other` every time, and one without the line once per session. The fixed yes or no update cards need no line.
  - `AskUserQuestion` keeps its own "Other" box.
  - His short answers in the chat count, also with no space ("U6a. U13a or where it fits").
  - A question about how something looks comes with its picture above the card.
- **Supersedes:** the `Other (type your answer)` part of D-2026-12-21-question-cards.
- **Tests:** `scripts/test_ask_guard.py` (test_no_other_choice_where_there_is_no_typing_box, test_the_owners_short_picks_are_read). The picture line has no test: a hook can't tell which questions are about looks.
- **Rejected:** keep `Other` and ask for his words after the tap (he still has to answer twice); a home-made form with a text box as the card (not tried: it is no decision card, so nothing records the answer or closes it).
- **Reopen if:** the project card tool gets a typing box.
