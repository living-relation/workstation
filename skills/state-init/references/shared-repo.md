# State init: shared repo, state in a subfolder (step 4b)

Part of the state-init skill. SKILL.md says when to read this file; its hard rules still bind.

Paths: `${CLAUDE_PLUGIN_ROOT}` is the plugin's folder (if unfilled: two levels above the state-init skill folder).

4b. **Shared repo (state in a subfolder).** When the repo's root belongs to someone else (a team repo where only one module is ours), the state files go in that module's folder, not the root: set `git config workstation.stateDir <relative path>` in each clone (or env `WORKSTATION_STATE_DIR` in cloud sessions and CI), and pass the same path to the gates (`bash .github/state-files-gate.sh HEAD <path>`, `bash .github/state-fresh.sh origin/<trunk> HEAD <path>`; env `WORKSTATION_STATE_CODE` scopes state-fresh to the module's code). Every state tool and hook then uses that folder (D-2026-12-02-state-subfolder). The scripts themselves may live in `<path>/ci/` instead of the root's `.github/` (point the workflow there); the template drift check looks in both. The root router is left alone; the module's own guide names the folder.
