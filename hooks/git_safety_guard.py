#!/usr/bin/env python3
"""Python twin of git-safety-guard.ps1, for sessions with no PowerShell (Linux cloud, containers, WSL).

run-ps.sh runs it for the git-safety-guard PreToolUse hook when powershell and pwsh are both missing.
Same rules as the PowerShell guard (decision D-2026-12-02-git-safety-guard):
deny --no-verify (and `git commit -n`), `-c core.hooksPath=` overrides, force pushes (--force,
--force-with-lease, --force-if-includes, -f, +refspec), commits while on main/master and pushes to main/master;
warn only on `git pull` without --ff-only, and on `git branch -D` / `git worktree remove --force`. Quoted text is ignored. Any error allows (exit 0, no output).
Stdlib only. Usage (tests): pipe a hook payload JSON on stdin.
"""
import json
import os
import re
import subprocess
import sys

SHELL_TOOLS = {'Bash', 'PowerShell', 'Shell'}
DENY_TAIL = (". Only the owner can run this, outside the agent. Rules: CONTRIBUTING.md "
             "(branch -> PR -> owner's yes; no --no-verify; no force-push).")


def remove_quoted_text(text):
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    return re.sub(r"'[^']*'", "''", text)


def command_parts(text):
    return [p.strip() for p in re.split(r'\r?\n|;|&&|\|\||\|', text) if p.strip()]


def current_branch(cwd):
    if not cwd or not os.path.isdir(cwd):
        return ''
    try:
        r = subprocess.run(['git', '-C', cwd, 'branch', '--show-current'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip() if r.returncode == 0 else ''


def find_git_safety_issue(command, branch):
    deny, warn = '', ''
    for part in command_parts(remove_quoted_text(command)):
        m = re.match(r'(?i)^(&\s*)?([^\s]*[/\\])?git(\.exe)?\s', part)
        if not m:
            continue
        git = ' ' + part[m.end():].strip() + ' '
        if re.search(r'(?i)\s-c\s+core\.hooksPath\s*=', git):
            return 'it overrides core.hooksPath, which skips the repo hooks', warn
        if re.search(r'(?i)\s--no-verify(\s|=)', git):
            return 'it uses --no-verify, which skips the repo hooks', warn
        is_commit = re.search(r'(?i)\scommit\s', git)
        is_push = re.search(r'(?i)\spush\s', git)
        is_pull = re.search(r'(?i)\spull\s', git)
        if is_commit and re.search(r'\s-[a-zA-Z]*n[a-zA-Z]*\s', git):
            return 'git commit -n skips the repo hooks (same as --no-verify)', warn
        if is_push:
            if (re.search(r'(?i)\s--force(-with-lease|-if-includes)?(\s|=)', git)
                    or re.search(r'\s-[a-zA-Z]*f[a-zA-Z]*\s', git) or re.search(r'\s\+[^\s]+', git)):
                return 'it is a force push', warn
            if re.search(r'(?i)\s(\S*:)?(refs/heads/)?(main|master)\s', git):
                return 'it pushes to main/master; open a pull request instead', warn
            if re.match(r'^(main|master)$', branch) and not re.search(r'(?i)\s(--tags|--delete|-d)\s', git):
                return 'the current branch is %s; push a feature branch and open a pull request' % branch, warn
        if is_commit and re.match(r'^(main|master)$', branch):
            return 'the current branch is %s; make a feature branch first (git switch -c <name>)' % branch, warn
        if (re.search(r'\sbranch\s(.*\s)?(-D|--delete\s+--force|--force\s+--delete)\s', git)
                or re.search(r'(?i)\sworktree\s+remove\s(.*\s)?(--force|-f)\s', git)):
            warn = ('force-deleting a branch or worktree loses unmerged work; delete only a branch or worktree you made whose PR merged, never in bulk (no /clean_gone)')
        if is_pull and not re.search(r'(?i)\s--ff-only(\s|=)', git):
            warn = ('git pull without --ff-only can create a merge commit or rewrite local work; '
                    'the workstation rule is git pull --ff-only')
    return deny, warn


def decide(payload):
    """The JSON object to print, or None to allow silently."""
    if not isinstance(payload, dict) or payload.get('tool_name') not in SHELL_TOOLS:
        return None
    cmd = str((payload.get('tool_input') or {}).get('command') or '')
    if not re.search(r'(?i)\bgit\b', cmd):
        return None
    deny, warn = find_git_safety_issue(cmd, current_branch(str(payload.get('cwd') or '')))
    if deny:
        msg = 'Blocked by git-safety-guard: ' + deny + DENY_TAIL
        return {'permission': 'deny', 'agent_message': msg,
                'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                       'permissionDecisionReason': msg}}
    if warn:
        msg = 'git-safety-guard warning: ' + warn + '.'
        return {'systemMessage': msg, 'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': msg}}
    return None


def main():
    try:
        out = decide(json.loads(sys.stdin.read() or '{}'))
    except Exception:
        return 0
    if out:
        sys.stdout.write(json.dumps(out) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
