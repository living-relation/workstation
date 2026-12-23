# git-checker: PR hook and install question

Part of the git-checker skill. Paths like `hooks/...` are inside the git-checker skill folder. Everything here is read-only unless the user said yes.

## PR hook (templates in `hooks/`, installed only on the user's yes via session-start)
Never commits, pushes or opens PRs. **Mode toggle:** `bash state-check.sh --mode comment|block` writes `.state-check-mode` at the checkout root; commit it on a branch + PR. Default `comment` (warns, always passes). `block` = exit 1 on any warning, so the PR check fails / the commit is refused. The `no-state-change` label (PR) or `[no-state]` (commit message) passes in both modes.
- `state-check.sh <base> <head> [body]`: shared logic, a **graduation check**. A `STATE*.md` change is not a home (live state lives in the repo's STATE files and is checked separately). Warns when "code" changed but no home did (DECISIONS, `.claude/rules/`, SPEC, data such as `sot/` or `data/`), when a PR body has no `State:` line (pr-closeout writes it), and when an "After merge" / "Not done here" step has no `State:` line naming where it went. "Code" = everything except `*.md`, `docs/`, `.cursor/rules/` (generated) and `VERIFIED.lock`, so drawing and BOM generator scripts count. Override per repo with `.state-check-paths` (code) and `.state-check-homes` (homes), one ERE per line. Resolves worktrees to the main repo (`git rev-parse --git-common-dir`).
- `state-check.yml`: GitHub Action for repos with CI (script copied to `.github/state-check.sh`). Comments on the PR; fails the check only in block mode; skipped by the `no-state-change` label.
- `pre-commit-hook.yaml`: local `pre-commit` entry (commit-msg stage) for repos without CI (script copied to `hooks/state-check.sh`; activate with `pre-commit install --hook-type commit-msg`). The commit message is passed in, so an "After merge" step in it is checked too. Refuses the commit only in block mode. Skip per commit with `[no-state]` in the message, never `--no-verify`.
- If `automation.yml` exists, the hook also runs `registry-check.py` (copy it next to `state-check.sh`) in the same mode.
- STATE files at the repo root are checked by `state_lint.py --repo <dir>` (state-closeout), not by this hook.
- `state-files-gate.sh` + `state-files-gate.yml` (BLOCK mode, separate from the mode toggle; decision 2026-11-22): GitHub Action for repos with CI (script copied to `.github/state-files-gate.sh`, workflow to `.github/workflows/state-files-gate.yml`). Fails a PR if any top-level `STATE-*.md` exists outside `archives/` on its head. Fix: archive the state file as the PR's last commit (`state_manager.py archive-branch`, pr-closeout step 6). state-init installs it with the Full and Toolkit profiles; no label skips it.
- `state-fresh.sh` + `state-fresh.yml` (BLOCK, D-2026-12-12-state-fresh-gate): copied to `.github/state-fresh.sh` and `.github/workflows/state-fresh.yml`. Fails a PR into the trunk that changes code (same code rule as state-check, or env `WORKSTATION_STATE_CODE`) without rewriting the trunk `STATE.md`. Fix: pr-closeout step 6. The `no-state-change` label skips it. `template_drift.py` lists both files.
- `pr-closeout-check.py` + `pr-closeout.yml` (BLOCK, D-2026-12-22-closeout-check): copied to `.github/pr-closeout-check.py` and `.github/workflows/pr-closeout.yml`. Fails a PR into the trunk with no `State:` line, a code change without the trunk `STATE.md`, a rewritten trunk `STATE.md` that breaks the state format (the same rules as `state_lint.py` without `--strict`; a test keeps the two in step), or no archived branch state file of its own; re-runs when the PR body is edited. The `no-state-change` label skips the rewrite and archive marks. Run by hand on any PR, open or merged: `python <git-checker skill folder>/hooks/pr-closeout-check.py --repo <owner>/<repo> --pr <n>` (merged PRs: also checks the branch is gone). `template_drift.py` lists both files.
- **Template drift** (`template_drift.py <repo> [--strict]`, read-only; D-2026-12-08-template-drift): lists each template copy in a repo as SAME, BEHIND (an older shipped version: safe to refresh), EDITED (matches no shipped version, so it was changed in the repo: never overwritten) or MISSING. `--apply` copies only the BEHIND ones. Copies are kept on purpose (CI and cloud sessions cannot reach the workstation clone). The shipped versions are fingerprinted in `template-history.json`; a template change runs `template_drift.py --record` (a test fails otherwise; D-2026-12-22-refresh-keeps-hand-edits).

### Install question (show every time, word for word, filling the <>)
> **No PR hook in <project>. Install one? It goes in as its own PR, which you merge.**
> **What it checks** on every PR (or every commit if the repo has no CI):
> 1. Real work changed (code, scripts, drawings; not just `.md`/`docs/`) but nothing graduated: no DECISIONS, `.claude/rules/`, SPEC or data change.
> 2. The PR body has no `State:` line, or the PR or commit mentions an "after merge" or "not done here" step with no `State:` line saying where it went.
>
> 3. If the repo has `automation.yml`: scripts, workflows and outputs match the registry (undeclared writers, orphan scripts, stale or duplicate outputs). Declared auto-writers are allowed.
>
> **COMMENT mode (default):** posts a warning on the PR (or prints it at commit). It never stops a PR or a commit.
> **BLOCK mode:** fails the PR check, or refuses the commit, until the change is graduated (run state-closeout).
> **Escapes (both modes):** add the `no-state-change` label to the PR, or put `[no-state]` in the commit message.
> **Switch later:** `bash <script path> --mode comment` or `--mode block`, then commit `.state-check-mode` on a branch + PR.
> **Turn it off / uninstall:** on a branch + PR, delete <`.github/workflows/state-check.yml` and `.github/state-check.sh`> (CI) or <run `pre-commit uninstall --hook-type commit-msg` first, then delete the `state-check` entry in `.pre-commit-config.yaml` and `hooks/state-check.sh`> (no CI), plus `.state-check-mode` and `registry-check.py` if installed. `automation.yml` can stay as documentation. Nothing else is left behind.
> **If you say no:** nothing is installed. I won't ask again this session; I'll ask again only the next time you run session-start.
>
> **Install? 1. Yes, comment mode · 2. Yes, block mode · 3. No**

On no: add `Hook: declined <date>` to the session-start note. Never re-ask in the same session.
