# Shared by the state git hooks (pre-commit, post-checkout, post-merge). Sourced, never run.
# The state tools (workstation scripts/state) are found in this order:
#   $WORKSTATION_STATE_TOOLS, git config workstation.stateTools, <this folder>/../../scripts/state.
# No tools or no Python 3: the state steps are skipped (exit 0); the chained hook still runs.

find_state_tools() {
  for dir in "$WORKSTATION_STATE_TOOLS" "$(git config --get workstation.stateTools 2>/dev/null)" "$HOOK_DIR/../../scripts/state"; do
    if [ -n "$dir" ] && [ -f "$dir/state_paths.py" ]; then
      printf '%s\n' "$dir"
      return 0
    fi
  done
  return 1
}

find_python() {
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; then
      PY_EXE=$candidate
      PY_ARGS=
      return 0
    fi
  done
  if command -v py >/dev/null 2>&1 && py -3 -c 'import sys' >/dev/null 2>&1; then
    PY_EXE=py
    PY_ARGS=-3
    return 0
  fi
  return 1
}

run_py() {
  # shellcheck disable=SC2086
  "$PY_EXE" $PY_ARGS "$@"
}

state_ready() {
  STATE_TOOLS=$(find_state_tools) || return 1
  find_python || return 1
  return 0
}

session_state_file() {
  run_py -c 'import sys; sys.path.insert(0, sys.argv[1]); import state_paths as p; i = p.resolve(sys.argv[2]); print(i["state_file"] if i["state_ready"] and i["state_file"] else "")' "$STATE_TOOLS" "$1" 2>/dev/null
}

# This repo's state folder (the worktree root, or its workstation.stateDir / WORKSTATION_STATE_DIR
# subfolder). Prints nothing when it cannot be resolved.
session_state_dir() {
  run_py -c 'import sys; sys.path.insert(0, sys.argv[1]); import state_paths as p; i = p.resolve(sys.argv[2]); print(i["state_dir"] or "")' "$STATE_TOOLS" "$1" 2>/dev/null
}

git_common_hooks_dir() {
  common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) ||
    common=$(git rev-parse --git-common-dir 2>/dev/null) || return 1
  case "$common" in
    /* | [A-Za-z]:*) ;;
    *) common="$(pwd)/$common" ;;
  esac
  printf '%s\n' "$common/hooks"
}

# The folder whose hook of the same name runs after the pack's own steps:
#   git config workstation.chainHooksPath (for example .githooks), else, when core.hooksPath is unset
#   or points at this pack, the repo's own <git-common-dir>/hooks (so an existing .git/hooks setup,
#   such as the pre-commit framework, keeps running).
chain_dir() {
  chain=$(git config --get workstation.chainHooksPath 2>/dev/null)
  if [ -z "$chain" ]; then
    hooks_path=$(git config --get core.hooksPath 2>/dev/null)
    if [ -n "$hooks_path" ]; then
      case "$hooks_path" in
        /* | [A-Za-z]:*) ;;
        *) hooks_path="$(git rev-parse --show-toplevel)/$hooks_path" ;;
      esac
      [ "$(cd "$hooks_path" 2>/dev/null && pwd -P)" = "$(cd "$HOOK_DIR" && pwd -P)" ] || return 1
    fi
    chain=$(git_common_hooks_dir) || return 1
  fi
  case "$chain" in
    /* | [A-Za-z]:*) ;;
    *) chain="$(git rev-parse --show-toplevel)/$chain" ;;
  esac
  printf '%s\n' "$chain"
}

# Runs the repo's own hook of the same name from chain_dir, so this pack adds to a repo's hooks
# instead of replacing them. An executable hook runs directly (its own shebang); otherwise with sh.
# Loop guard: a chained hook that calls this pack again (for example a dispatcher that records the pack
# as its "original" hooks path) does not chain a second time for the same hook name.
chain_hook() {
  hook_name=$1
  shift
  case " ${WORKSTATION_HOOK_CHAINING:-} " in
    *" $hook_name "*) return 0 ;;
  esac
  WORKSTATION_HOOK_CHAINING="${WORKSTATION_HOOK_CHAINING:-} $hook_name"
  export WORKSTATION_HOOK_CHAINING
  chain=$(chain_dir) || return 0
  [ -f "$chain/$hook_name" ] || return 0
  if [ "$(cd "$chain" 2>/dev/null && pwd -P)" = "$(cd "$HOOK_DIR" && pwd -P)" ]; then
    return 0
  fi
  if [ -x "$chain/$hook_name" ]; then
    "$chain/$hook_name" "$@"
  else
    sh "$chain/$hook_name" "$@"
  fi
}

# The gitleaks binary for the secret scan, in this order: $WORKSTATION_GITLEAKS (a path; used by the
# tests), the repo's pinned .tools/gitleaks(.exe), the pinned copy in the workstation clone that holds
# this pack (setup puts it in <clone>/.tools), then gitleaks on PATH. Prints nothing when none is found.
find_gitleaks() {
  if [ -n "${WORKSTATION_GITLEAKS+x}" ]; then
    [ -f "$WORKSTATION_GITLEAKS" ] && [ -x "$WORKSTATION_GITLEAKS" ] && printf '%s\n' "$WORKSTATION_GITLEAKS"
    return 0
  fi
  for gl in "$1/.tools/gitleaks" "$1/.tools/gitleaks.exe" \
    "$HOOK_DIR/../../.tools/gitleaks" "$HOOK_DIR/../../.tools/gitleaks.exe"; do
    if [ -f "$gl" ] && [ -x "$gl" ]; then
      printf '%s\n' "$gl"
      return 0
    fi
  done
  command -v gitleaks 2>/dev/null || true
}

# Secret scan of the staged changes (gitleaks; the repo's .gitleaks.toml is used when it has one).
# Returns 1 when gitleaks finds a secret or fails. Never fails when gitleaks is missing: it says the
# scan was skipped. Skipped too when the repo's own chained pre-commit already runs gitleaks.
gitleaks_step() {
  root=$1
  chain=$(chain_dir 2>/dev/null) || chain=
  if [ -n "$chain" ] && [ -f "$chain/pre-commit" ] && grep -q gitleaks "$chain/pre-commit" 2>/dev/null &&
    [ "$(cd "$chain" 2>/dev/null && pwd -P)" != "$(cd "$HOOK_DIR" && pwd -P)" ]; then
    return 0
  fi
  gl=$(find_gitleaks "$root")
  if [ -z "$gl" ]; then
    echo "pre-commit: gitleaks is not installed, so the secret scan was skipped. Install it to turn the scan on (workstation setup puts the pinned copy in <workstation>/.tools)." >&2
    return 0
  fi
  if [ -f "$root/.gitleaks-version" ]; then
    want=$(tr -d ' \r\n' < "$root/.gitleaks-version")
    have=$("$gl" version 2>/dev/null | tr -d 'v\r\n ')
    [ "$have" = "$want" ] ||
      echo "pre-commit: gitleaks $have found, $want pinned in .gitleaks-version; scanning anyway." >&2
  fi
  if ! "$gl" git --pre-commit --staged --redact --no-banner -v "$root" >&2; then
    echo "pre-commit: gitleaks found a secret (or failed) in the staged changes. Remove it; never bypass with --no-verify." >&2
    return 1
  fi
  return 0
}
