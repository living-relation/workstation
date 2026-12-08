#!/bin/sh
# Portable launcher for the Python hooks: sh run-py.sh <script.py> [args...]
# Runs the script with python3, else python, else the Windows launcher py -3 (each must start and be 3.8+,
# so the Microsoft Store python3 stub is skipped). stdin, stdout and the exit code pass through, so exit 2
# still blocks. Claude Code runs hook commands with sh -c on Linux and macOS and with Git Bash on Windows.
# With no usable Python it exits 0 with no output (a guard that cannot run must not block or loop a session).
script="$1"
[ -n "$script" ] || exit 0
shift
for py_name in python3 python; do
  if command -v "$py_name" >/dev/null 2>&1 && "$py_name" -c 'import sys; sys.exit(sys.version_info < (3, 8))' </dev/null >/dev/null 2>&1; then
    exec "$py_name" "$script" "$@"
  fi
done
if command -v py >/dev/null 2>&1 && py -3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' </dev/null >/dev/null 2>&1; then
  exec py -3 "$script" "$@"
fi
exit 0
