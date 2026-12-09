# Principles index

Work habits that concise mode turns on. Each line says when the principle applies. Read that file in full
before you apply it. Copied from pstack v0.15.51 by Lauren Tan (github.com/cursor/plugins, commit 848dd7c;
MIT, `LICENSE-pstack.txt`), with the lines that
clashed with workstation rules changed. Workstation rules, the repo's `AGENTS.md` and its DECISIONS win
over anything here.

## Core
- **laziness-protocol**: refactoring, sizing a diff, or tempted to add layers. Bias to deletion and the smallest change that works.
- **foundational-thinking**: before writing logic. Core types and data structures first; what concurrent actors share.
- **redesign-from-first-principles**: adding a new requirement to an existing design. Redesign as if it had been there from day one.
- **attack-the-premise**: two fixes that share one premise both failed. Test the premise before a third fix.
- **subtract-before-you-add**: sequencing an addition or rewrite. Remove dead weight first.
- **minimize-reader-load**: code that is hard to trace. Fewer layers, less hidden state.
- **outcome-oriented-execution**: planned rewrites and migrations. Head for the target design; skip throwaway in-between states.
- **experience-first**: product, UX or scope tradeoffs. Pick what is better for the user.
- **exhaust-the-design-space**: a new interaction or design with no precedent. Prototype 2-3 options and compare.
- **build-the-lever**: any non-trivial work. Build the script or tool that does or proves it.

## Architecture
- **model-the-domain**: stateful or branchy logic. Use a state machine, typed model or table instead of scattered ifs.
- **boundary-discipline**: validation, errors, adapters. Guard at system edges; keep the core pure.
- **type-system-discipline**: designing types or signatures. Make illegal states impossible to write.
- **make-operations-idempotent**: commands and steps that may rerun after a crash. Same end state every time.
- **migrate-callers-then-delete-legacy-apis**: a new internal API with old callers. Move them and delete the old one in one wave.
- **separate-before-serializing-shared-state**: several actors could write the same file, branch or key. Remove the sharing first.

## Verification
- **prove-it-works**: before saying done. Check the real thing, not a proxy or "it compiles".
- **fix-root-causes**: debugging. Fix where it first went wrong (see also the debug-root-cause skill).
- **sequence-verifiable-units**: multi-step work. Small units, each ending in a check. Commit each unit as you go, in order; never rebase or force-push to tidy commits.
- **test-behavior-not-implementation**: writing or keeping a test. Assert what users can observe.
- **explain-the-number**: before trusting or reporting a measured number. Find what limits it.

## Delegation
- **guard-the-context-window**: big outputs, long files, repeated reads. Keep bulk in files; keep summaries in the chat.
- **never-block-on-the-human**: tempted to ask about a reversible step. Do it and say so. Its workstation lines say what still needs the owner.

## Meta
- **encode-lessons-in-structure**: writing the same instruction a second time. Make it a check, script or rule instead.

## Merging (both branch modes)
Green CI alone is not enough to merge: re-check that the checks ran on the current base. If the base moved after
they ran, update the branch (merge the base in, never rebase) and wait for green again (D-2026-12-08-pr-ci-guard).
