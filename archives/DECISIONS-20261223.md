# Decisions moved out of DECISIONS.md on 2026-12-23

History only: each entry here is fully replaced or records finished one-off work (D-2026-12-23-decision-archive). Copied
word for word, oldest first. The rules in force are in `DECISIONS.md`.

## D-2026-11-23-retire-skill-zips: Skill zip tooling retired
- **Status:** accepted, 2026-11-23 (Dan)
- **Source:** Dan, Grok Bot chat (Cursor Project leftovers: retire zips yes; 2026-11-23 ET).
- **Context:** skills reach Claude and Cursor through the workstation-core plugin. The committed `skills/<name>.zip` files, pack scripts, and pack-skill-zips CI bot were leftover install packaging.
- **Decision:** remove `scripts/pack-skill-zips.*`, the pack-skill-zips workflow, committed `skills/*.zip`, and the git-hook exception that allowed those zips. Skills are not installed by zip upload.
- **Rejected:** keeping the packer as an optional local tool.
- **Reopen if:** a consumer still needs a committed skill zip and cannot use the plugin.

## D-2026-11-24-fusion-desktop-lock: a separate per-PC lock for local Fusion Desktop
- **Status:** accepted, 2026-11-24 (Dan); Fusion MCP parts superseded by D-2026-11-24-no-fusion-mcp
- **Source:** Dan's Grok Bot message t1393u (2026-11-24 ET): "I need a fusion lock back. Fusion compute doesn't give same functionality so agents still want fusion desktop. It can be a separate lock file from harness design."
- **Context:** #108 retired the Fusion lock when Fusion work moved to Autodesk's official MCP servers. Fusion Compute MCP (headless cloud) cannot do everything, so agents still drive local Fusion Desktop (its built-in MCP at `127.0.0.1:27182`, scripts in the app, or the UI), and two agents must not drive it at once.
- **Decision:**
  - `workstation/app-lock/app-lock.ps1 -Name fusion-desktop` is a second lock, with its own file `%LOCALAPPDATA%\Workstation\fusion-desktop.lock`, log `fusion-desktop-lock.log` and mutex. Holding it never blocks the harness.design lock, and the reverse.
  - Same commands as harness.design: acquire before use, check in at least every 10 min, release when done, never delete the lock file by hand. Rule: `instructions/projects-AGENTS.md` section 5.
  - `check` clears a stale (15+ min) lock only when `Fusion360.exe` is not running; otherwise it says ask the owner.
  - Fusion Compute and Fusion Data MCP need no lock.
- **Rejected:** reusing the harness.design lock file; restoring the old AutodeskFusionMCP fork and its port 8765 open-document probe, junctions, the hourly add-in pull, and any scheduled task, startup task or background keeper.
- **Supersedes:** the "Agents may use Fusion in parallel" part of #108 (Retire the Fusion lock), for Fusion Desktop only.
- **Reopen if:** Fusion Compute MCP covers what agents need from Fusion Desktop, or Fusion Desktop gets a safe multi-agent mode.

## D-2026-12-02-plugin-update-after-merge: whoever merges a plugin repo PR updates the installed plugins
- **Status:** superseded 2026-12-08 by D-2026-12-08-plugin-auto-update (accepted 2026-12-02, the user)
- **Source:** the user, Claude Code chat on DansPC, 2026-12-02 ET: after a merge to a Claude Code plugin repo, update the installed plugins on both computers.
- **Context:** Claude Code installs workstation-core (and handbuilt-cad) from the repo catalogs (D-2026-11-23-claude-code-catalog). Those copies do not refresh by themselves, so a merged change did not reach Claude Code until someone ran the update by hand, and the second PC was easy to forget.
- **Decision:**
  - In any plugin repo (one with `.claude-plugin/marketplace.json`), whoever merges a PR, after the local `git pull --ff-only`, runs the update-plugins skill (or `claude plugin marketplace update <catalog>`, then `claude plugin update <plugin>@<catalog>` for each installed plugin from it) on the PC they are on, then restarts Claude Code.
  - Every other PC with the plugins installed gets a `[BKLG]` "update plugins" line on the PR branch before the merge (or in the PR body when the PR is already merged), since an agent cannot reach that PC.
  - Stated in `AGENTS.md`, pr-closeout step 2, and as a printed reminder in the state pack's `post-merge` hook (never blocks, never runs the update itself).
- **Rejected:** a hook that runs `claude plugin update` by itself (a git hook may run in WSL or a cloud session with no Claude Code, and a restart is still needed); a separate after-merge skill (pr-closeout already owns after-merge steps).
- **Supersedes:** none.
- **Reopen if:** Claude Code refreshes catalog plugins by itself after a merge.

## D-2026-12-08-agent-cleanup-after-merge: agents delete their own leftovers after a merge without asking
- **Status:** superseded by D-2026-12-09-agent-cleanup-scope; was accepted, 2026-12-08 (the user, answer A4 a in the plugin boundary cleanup)
- **Source:** the user, Claude project "Plugin Analysis and Fixing", 2026-12-08 ET.
- **Context:** handbuilt-cad had "agents delete their own leftovers without asking" (2026-11-06) while its toolkit-patch-handoff skill and this repo's repo-cleanup said wait for a yes, and this repo had no after-merge cleanup rule. The rule is universal, so it lives here.
- **Decision:** after its PR merges, an agent deletes what it made for that PR without asking: the merged local branch, its worktree folder, scratch clones and temp files (pr-closeout step 7). Anything it did not make still goes through repo-cleanup's per-item question.
- **Rejected:** always asking first.
- **Reopen if:** an agent deletes something it did not make.

## D-2026-12-18-context-folder: the 80% context hooks live in `context/`
- **Status:** accepted, 2026-12-18 (the owner's W2 a from the 2026-12-09 deep clean, run as R2 a).
- **Context:** the hooks that start state-closeout near the context limit lived in `handoff/`, a name the state rules retire ("no HANDOFF or handoffs files"). D-2026-12-09-deep-clean kept the name and queued the rename in BACKLOG.
- **Decision:** the folder is now `context/` (`context/claude/`, `context/cursor/`, tests under `context/claude/tests/`). Plugin manifests (`hooks/hooks.json`, `hooks/cursor-hooks.json`), tests, `automation.yml`, `CODE-INDEX.md`, READMEs and the pr-closeout skill point there. File names stay (`handoff-at-80.py` and its `~\.cursor\hooks\state\handoff-at-80\` state folder on each PC), so no PC needs a migration step: installed copies pick up the new path with the next plugin update. Older decision entries keep the old path as history.
- **Rejected:** renaming the files and the per-PC state folder too (each PC's `disarmed` flag would be lost for no gain).
- **Reopen if:** the Cursor hook is retired or rebuilt.

## D-2026-12-23-retire-handoff-forwarder: the old handoff skill name is gone; state-closeout's handoff mode does that job
- **Status:** accepted, 2026-12-23 (the owner answered R1 "yes" in the HB and WS Plugins project: retire the old handoff skill and delete the named leftovers)
- **Source:** WS repo cleanup thread, 2026-12-23; BACKLOG line of 2026-12-20 ("Retire the `agent-handoff-pack` forwarding skill once no outside prompt calls it").
- **Context:** `agent-handoff-pack` only forwarded to `state-closeout` handoff mode. No hook, rule, template or script in this repo called it (checked 2026-12-20 and again 2026-12-23), and no paste text or saved prompt on either PC named it (checked 2026-12-23). It still showed up in every session's skill list.
- **Decision:**
  - The `skills/agent-handoff-pack/` folder (forwarding SKILL.md and its evals) is removed. A prompt that still says "agent-handoff-pack" gets `state-closeout handoff`, which the skill list already describes.
  - `scripts/check_cursor_plugin.py` keeps its skip list, now empty, so every skill needs its Cursor command wrapper.
  - `CONTRIBUTING.md` and `docs/index.html` no longer list it; the web page's row now names `state-closeout handoff`.
  - `install.ps1` and `preflight.ps1` still name it in two comments and one report text. They are part of the setup fingerprint, so editing them makes every PC re-run setup: they change with the next real setup change (BACKLOG line).
- **Supersedes:** D-2026-12-11-cursor-commands (only its "except agent-handoff-pack" exception).
- **Rejected:** keeping the forwarder longer (nothing calls it, and the owner asked for leftovers to go without being asked); editing the setup files now for a comment.
- **Reopen if:** an outside prompt turns up that still calls the old name and cannot be changed.
