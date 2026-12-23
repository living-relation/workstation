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

# Python 3.8+ for the state steps (also used by hooks/run-py.sh, which sources this file).
# Windows can put Microsoft Store placeholders (app execution aliases in ...\Microsoft\WindowsApps)
# ahead of a real Python on PATH, and such a placeholder can hang forever (seen on Windows Server),
# which froze every commit, switch and pull. So the search goes, for each name python, py (as py -3),
# python3: every PATH folder outside WindowsApps first, then WindowsApps (a real Store Python lives
# there too), then command -v. Each try has a time limit (WORKSTATION_PY_PROBE_SECS, whole seconds,
# default 5); one that does not answer in time is stopped, named on stderr and skipped.
probe_python() {
  limit=${WORKSTATION_PY_PROBE_SECS:-5}
  case "$limit" in '' | *[!0-9]*) limit=5 ;; esac
  "$@" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' </dev/null >/dev/null 2>&1 &
  probe_pid=$!
  probe_ticks=0
  while kill -0 "$probe_pid" 2>/dev/null; do
    if [ "$probe_ticks" -ge $((limit * 10)) ]; then
      # Git Bash cannot signal the Store placeholder (AppInstallerPythonRedirector.exe): end it by its
      # Windows process id. The hook goes on either way; it never waits for the stopped try.
      probe_winpid=
      [ -r "/proc/$probe_pid/winpid" ] && probe_winpid=$(cat "/proc/$probe_pid/winpid" 2>/dev/null)
      if [ -n "$probe_winpid" ] && command -v taskkill >/dev/null 2>&1; then
        taskkill //F //T //PID "$probe_winpid" >/dev/null 2>&1
      fi
      kill -9 "$probe_pid" 2>/dev/null
      echo "git hooks: '$1' did not answer within ${limit}s (a Microsoft Store placeholder?), so it was skipped." >&2
      return 1
    fi
    if sleep 0.1 2>/dev/null; then
      probe_ticks=$((probe_ticks + 1))
    else
      sleep 1
      probe_ticks=$((probe_ticks + 10))
    fi
  done
  wait "$probe_pid"
}

# Prints the python, py or python3 program in one PATH folder, or nothing.
python_in_dir() {
  for f in "$1/$2" "$1/$2.exe"; do
    if [ -f "$f" ] && [ -x "$f" ]; then
      printf '%s\n' "$f"
      return 0
    fi
  done
  return 1
}

find_python() {
  py_tried=
  for py_pass in regular windowsapps; do
    for py_name in python py python3; do
      py_args=
      [ "$py_name" = py ] && py_args=-3
      py_old_ifs=$IFS
      IFS=:
      set -f
      for py_dir in $PATH; do
        IFS=$py_old_ifs
        set +f
        [ -n "$py_dir" ] || py_dir=.
        case "$py_dir" in
          *[Ww][Ii][Nn][Dd][Oo][Ww][Ss][Aa][Pp][Pp][Ss] | *[Ww][Ii][Nn][Dd][Oo][Ww][Ss][Aa][Pp][Pp][Ss]/)
            [ "$py_pass" = windowsapps ] || continue ;;
          *) [ "$py_pass" = regular ] || continue ;;
        esac
        py_exe=$(python_in_dir "$py_dir" "$py_name") || continue
        py_tried="$py_tried|$py_exe|"
        # shellcheck disable=SC2086
        if probe_python "$py_exe" $py_args; then
          PY_EXE=$py_exe
          PY_ARGS=$py_args
          return 0
        fi
      done
      IFS=$py_old_ifs
      set +f
    done
  done
  for py_name in python py python3; do
    py_args=
    [ "$py_name" = py ] && py_args=-3
    py_exe=$(command -v "$py_name" 2>/dev/null) || continue
    case "$py_tried" in *"|$py_exe|"*) continue ;; esac
    # shellcheck disable=SC2086
    if probe_python "$py_exe" $py_args; then
      PY_EXE=$py_exe
      PY_ARGS=$py_args
      return 0
    fi
  done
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

# Runs the hook named $2 from folder $1 with the rest as its arguments; 0 when that folder has none or is
# this pack. An executable hook runs directly (its own shebang); otherwise with sh.
run_hook_in() {
  hook_dir=$1
  hook_file=$1/$2
  shift 2
  [ -f "$hook_file" ] || return 0
  if [ "$(cd "$hook_dir" 2>/dev/null && pwd -P)" = "$(cd "$HOOK_DIR" && pwd -P)" ]; then
    return 0
  fi
  if [ -x "$hook_file" ]; then
    "$hook_file" "$@"
  else
    sh "$hook_file" "$@"
  fi
}

# Runs the repo's own hook of the same name from chain_dir, so this pack adds to a repo's hooks
# instead of replacing them; then the one from git config workstation.toolHooksPath, the hook folder of
# another tool that had taken core.hooksPath over (Cursor's dispatcher, D-2026-12-23-git-checks-on-pcs).
# Loop guard: a chained hook that calls this pack again (for example a dispatcher that records the pack
# as its "original" hooks path) does not chain a second time for the same hook name.
chain_hook() {
  hook_name=$1
  shift
  case " ${WORKSTATION_HOOK_CHAINING:-} " in
    *" $hook_name "*) return 0 ;;
  esac
  WORKSTATION_HOOK_CHAINING="${WORKSTATION_HOOK_CHAINING:-} $hook_name"
  WORKSTATION_HOOK_CHAINING_IN=$(pwd -P)
  export WORKSTATION_HOOK_CHAINING WORKSTATION_HOOK_CHAINING_IN
  chain=$(chain_dir) || chain=
  if [ -n "$chain" ]; then
    run_hook_in "$chain" "$hook_name" "$@" || return $?
  fi
  tool_hooks=$(git config --get workstation.toolHooksPath 2>/dev/null)
  # That tool holds core.hooksPath again: it called this pack and runs its own hook by itself.
  [ "$tool_hooks" = "$(git config --get core.hooksPath 2>/dev/null)" ] && tool_hooks=
  if [ -n "$tool_hooks" ] && [ "$tool_hooks" != "$chain" ]; then
    run_hook_in "$tool_hooks" "$hook_name" "$@" || return $?
  fi
  return 0
}

# True when a hook this pack chained to has called the pack again for the same hook in the same repo (Cursor's
# dispatcher does, for every hook): the pack's own steps ran already, so they are not repeated. A git command
# that a chained hook runs in another repo is still checked.
already_ran() {
  case " ${WORKSTATION_HOOK_CHAINING:-} " in
    *" $1 "*) [ "${WORKSTATION_HOOK_CHAINING_IN:-}" = "$(pwd -P)" ] ;;
    *) return 1 ;;
  esac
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

# Leftover files never go into a commit: a backup copy (D-2026-12-08-no-backups; git is the backup) or a
# HANDOFF file (the branch's STATE file is the handoff; no HANDOFF or handoffs/ files). Looks only at the
# files this commit adds, copies or renames, in every repo, migrated or not. A path listed in .guard-allow
# at the repo root (one per line) is skipped. Returns 1 and names each file (D-2026-12-22-leftover-files-step).
leftover_files_step() {
  lf_root=$1
  lf_found=0
  lf_list=$(git -C "$lf_root" -c core.quotePath=false diff --cached --name-only --diff-filter=ACR 2>/dev/null) || return 0
  [ -n "$lf_list" ] || return 0
  while IFS= read -r lf_file; do
    [ -n "$lf_file" ] || continue
    if [ -f "$lf_root/.guard-allow" ] && grep -qxF -- "$lf_file" "$lf_root/.guard-allow"; then
      continue
    fi
    lf_lc=$(printf '%s' "$lf_file" | tr 'A-Z' 'a-z')
    lf_base=${lf_lc##*/}
    lf_kind=
    case "$lf_base" in
      *.bak | *.bak.* | *.backup | *.orig | *~ | *" - copy" | *" - copy."* | *" - copy ("*)
        lf_kind="a backup copy (git is the backup)" ;;
      handoff | handoff*.md | handoff*.txt)
        lf_kind="a HANDOFF file (this branch's STATE file is the handoff)" ;;
    esac
    case "/$lf_lc" in
      */handoffs/*) lf_kind="a HANDOFF file (this branch's STATE file is the handoff)" ;;
    esac
    if [ -n "$lf_kind" ]; then
      echo "pre-commit: $lf_file is $lf_kind." >&2
      lf_found=1
    fi
  done <<LF_EOF
$lf_list
LF_EOF
  if [ "$lf_found" -eq 1 ]; then
    echo "pre-commit: take it out of the commit (git restore --staged <file>). A file that must stay is listed in .guard-allow, one path per line, on the owner's yes. Never bypass with --no-verify." >&2
    return 1
  fi
  return 0
}
