---
name: dryrun-apply
description: >-
  Use for installs, reorganizations, renames or folder moves on the owner’s PC: heads-up,
  dry-run, pause warning, real apply, verify, then all-clear. No backups.
---
# Dry-run, then apply

Use for workstation installs, folder merges, moves, renames, or any destructive-ish change on the owner’s PC.

**No backups** (D-2026-12-08-no-backups). Don’t copy files aside, don’t make `.bak` files or backup folders, and
don’t ask the owner whether to back something up. Git history is the safety net for repo files. The dry-run and
the owner’s yes are the safety net for everything else.

## Steps
1. **Heads-up.** Tell the bots that matter a change is coming (what and roughly when).
2. **Dry-run.** Run the installer or move plan with `-WhatIf` / equivalent (or a map listing every source and destination). Fix surprises before the real run.
3. **Owner’s yes** for any delete, move or overwrite outside git, quoting the dry-run list.
4. **Pause warning.** Broadcast that the real run is about to start so other bots don’t write the same trees.
5. **Apply.** Run the real change once.
6. **Verify.** Check the expected new state (files where they should be, counts match the dry-run list).
7. **Where the outcome goes.** Record it with state-closeout, by the tier rule: live status and the next step go in your STATE file at the repo root (`STATE.md`, or `STATE-<slug>.md` committed on a branch); a decision goes to the repo's DECISIONS. Write a memory note (`INDEX.md`) only when a new preference, rule or cross-project fact turned up, once.
8. **All-clear.** Tell the bots they can resume. If a StopSubagent(all) was used, check what other agents’ in-flight work got cancelled and restart only what’s still needed.

## Hard rules
- Destructive steps need the owner’s yes.
- Only the owner deletes projects.
- Don’t disable the owner’s cloud sync client.
- Protected destination folders (check shared memory, e.g. a permanent models home) are copy-into only: never archive, move, clean up, or delete them. Copy files in; leave the originals where they were until the owner says otherwise.
- If a destination is under a cloud-synced folder, let sync finish before verifying.
