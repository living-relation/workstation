#!/bin/sh
# Portable launcher for the Python hooks: sh run-py.sh <script.py> [args...]
# Finds Python 3.8+ with find_python from git/state-hook-lib.sh (python, py -3, python3; PATH folders
# outside Microsoft\WindowsApps first, so a Store placeholder ahead of a real Python is skipped; each try
# has a time limit, so a placeholder that hangs cannot freeze the session). stdin, stdout and the exit
# code pass through, so exit 2 still blocks. Claude Code runs hook commands with sh -c on Linux and macOS
# and with Git Bash on Windows. With no usable Python it exits 0 with no output (a guard that cannot run
# must not block or loop a session).
script="$1"
[ -n "$script" ] || exit 0
shift
# $0 may be a Windows path with backslashes (C:\...\hooks\run-py.sh) when Python starts sh directly.
case "$0" in */* | *\\*) here=${0%[/\\]*} ;; *) here=. ;; esac
lib="$here/git/state-hook-lib.sh"
[ -f "$lib" ] || exit 0
. "$lib"
find_python || exit 0
# shellcheck disable=SC2086
exec "$PY_EXE" $PY_ARGS "$script" "$@"
