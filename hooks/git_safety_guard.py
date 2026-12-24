#!/usr/bin/env python3
"""Python twin of git-safety-guard.ps1, for sessions with no PowerShell (Linux cloud, containers, WSL).

run-ps.sh runs it for the git-safety-guard PreToolUse hook when powershell and pwsh are both missing.
Same rules as the PowerShell guard (decision D-2026-12-02-git-safety-guard):
deny --no-verify (and `git commit -n`), `-c core.hooksPath=` overrides, force pushes (--force,
--force-with-lease, --force-if-includes, -f, +refspec), commits while on main/master and pushes to main/master
(except in a throwaway test repo under the temp folder with no remote, D-2026-12-18-throwaway-repos, and the
starter commit and first push of main in a brand-new repo whose remote has no branches yet, D-2026-12-19-new-repo-path);
deny `git config` that points core.hooksPath away from a hook folder or removes it, and ask before `git init`
in a folder that is not a repo yet (both D-2026-12-22-guard-init-hooks-path; a repo under the temp folder or a
_scratch folder is left alone); warn only on `git pull` without --ff-only, and on `git branch -D` /
`git worktree remove --force`. The command is split
into words by shell_words.py (quoted options count; messages, comments and heredoc bodies do not). Any error
allows (exit 0, no output).
Stdlib only. Usage (tests): pipe a hook payload JSON on stdin.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shell_words  # noqa: E402

SHELL_TOOLS = {'Bash', 'PowerShell', 'Shell'}
DENY_TAIL = (". Only the owner can run this, outside the agent. Rules: CONTRIBUTING.md "
             "(branch -> PR -> owner's yes; no --no-verify; no force-push).")
ASK_TAIL = ". It runs only on the owner's yes."


def current_branch(cwd):
    if not cwd or not os.path.isdir(cwd):
        return ''
    try:
        r = subprocess.run(['git', '-C', cwd, 'branch', '--show-current'], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip() if r.returncode == 0 else ''


def resolve_dir(base, path):
    """The folder a path names, or None when it cannot be known (a variable, a wildcard, `cd -`)."""
    if not path or path == '-' or re.search(r'[$`*?]', path):
        return None
    if path == '~' or re.match(r'^~[\\/]', path):
        path = os.path.expanduser('~') + path[1:]
    if os.name == 'nt':
        m = re.match(r'^/(?:mnt/)?([a-zA-Z])(/.*)?$', path)
        if m:
            path = m.group(1) + ':' + (m.group(2) or '/')
    if not os.path.isabs(path):
        if not base:
            return None
        path = os.path.join(base, path)
    return os.path.normpath(path)


def _norm(path):
    return str(path).replace('\\', '/').rstrip('/') + '/'


def under_temp(path):
    """True when path sits under the system temp folder (D-2026-12-18-throwaway-repos)."""
    if not path:
        return False
    p = _norm(os.path.realpath(path)).lower()
    temps = {tempfile.gettempdir(), os.environ.get('TEMP'), os.environ.get('TMP'), os.environ.get('TMPDIR')}
    for t in filter(None, temps):
        for cand in (_norm(os.path.abspath(t)), _norm(os.path.realpath(t))):
            if cand != '/' and p.startswith(cand.lower()):
                return True
    return False


def throwaway_repo(path):
    """A throwaway test repo: its top folder is under the temp folder and it has no remote.
    Commits and pushes on main are allowed there; force pushes and hook skips are still denied."""
    if not path or not os.path.isdir(path):
        return False
    try:
        top = subprocess.run(['git', '-C', path, 'rev-parse', '--show-toplevel'], capture_output=True, text=True,
                             encoding='utf-8', errors='replace', timeout=10)
        if top.returncode != 0 or not under_temp(top.stdout.strip()):
            return False
        rem = subprocess.run(['git', '-C', path, 'remote'], capture_output=True, text=True,
                             encoding='utf-8', errors='replace', timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return rem.returncode == 0 and not rem.stdout.strip()


def local_temp_destination(base, positional):
    """A push that stays local: no destination, or a folder under the temp folder (not a URL)."""
    if not positional:
        return True
    dest = positional[0]
    if re.search(r'://|^[^/\\:]+@[^:]+:', dest):
        return False
    full = resolve_dir(base, dest)
    return bool(full and under_temp(full))


def _git(args, timeout=10):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    return subprocess.run(['git'] + args, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          timeout=timeout, env=env)


def remote_is_empty(path, remote):
    """True only when `git ls-remote --heads <remote>` answers and lists no branch. Unknown counts as not empty."""
    try:
        r = _git(['-C', path, 'ls-remote', '--heads', remote], timeout=8)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and not r.stdout.strip()


def unborn_repo(path):
    """A git repo with no commit yet (`git rev-parse --verify HEAD` fails)."""
    if not path or not os.path.isdir(path):
        return False
    try:
        inside = _git(['-C', path, 'rev-parse', '--is-inside-work-tree'])
        if inside.returncode != 0 or inside.stdout.strip() != 'true':
            return False
        return _git(['-C', path, 'rev-parse', '--verify', '-q', 'HEAD']).returncode != 0
    except (OSError, subprocess.SubprocessError):
        return False


def new_repo_first_commit(path):
    """Starter commit of a brand-new repo (D-2026-12-19-new-repo-path): no commit yet, it has a remote, and every
    remote answers with no branches. There is nothing to open a pull request against yet."""
    if not unborn_repo(path):
        return False
    try:
        rem = _git(['-C', path, 'remote'])
    except (OSError, subprocess.SubprocessError):
        return False
    names = rem.stdout.split()
    if rem.returncode != 0 or not names:
        return False
    return all(remote_is_empty(path, r) for r in names)


def new_repo_first_push(path, positional, current):
    """First push of main into an empty remote (D-2026-12-19-new-repo-path). Only main/master (by name, or the
    current branch when it is main), and only when the destination answers with no branches."""
    dest = positional[0] if positional else ''
    specs = positional[1:]
    if not specs:
        if not MAIN.match(current or ''):
            return False
    elif not all(re.match(r'(?i)^((HEAD|@|main|master|refs/heads/(main|master)):)?(refs/heads/)?(main|master)$', p)
                 or (re.match(r'^(HEAD|@)$', p) and MAIN.match(current or '')) for p in specs):
        return False
    if not dest:
        try:
            up = _git(['-C', path, 'config', '--get', 'branch.%s.remote' % (current or 'main')])
            dest = up.stdout.strip() or 'origin'
        except (OSError, subprocess.SubprocessError):
            dest = 'origin'
    return remote_is_empty(path, dest)


HOOK_FOLDER = re.compile(r'(^|/)(hooks/git|\.githooks)$', re.IGNORECASE)
CONFIG_VALUE_OPTS = {'-f', '--file', '--blob', '--type', '--default', '--comment', '--value'}
CONFIG_READ = {'get', 'list', 'get-all', 'get-regexp', 'get-urlmatch', 'get-color', 'get-colorbool'}


def scratch_place(path):
    """A folder for throwaway work: under the temp folder, or inside a _scratch folder."""
    if not path:
        return False
    return under_temp(path) or '/_scratch/' in _norm(path).lower()


def hooks_path_change(words, git_dir):
    """Why a `git config` call is refused: it points core.hooksPath away from a hook folder, or removes it.
    Reading the value is fine, and so is a path that ends in hooks/git (the hook pack) or .githooks."""
    mode, wide, positional, k = '', False, [], 0
    while k < len(words):
        w = words[k]
        k += 1
        if w.startswith('-') and len(w) > 1:
            low = w.split('=')[0].lower()
            if low in ('--unset', '--unset-all'):
                mode = 'unset'
            elif low in ('--get', '--get-all', '--get-regexp', '--get-urlmatch', '--list', '-l', '--show-origin',
                         '--show-scope', '--name-only') and not mode:
                mode = 'read'
            elif low in ('--global', '--system'):
                wide = True
            if w in CONFIG_VALUE_OPTS:
                k += 1
            continue
        positional.append(w)
    if positional and not mode and positional[0].lower() in CONFIG_READ | {'set', 'unset'}:
        verb = positional.pop(0).lower()
        mode = 'read' if verb in CONFIG_READ else ('unset' if verb == 'unset' else '')
    if not positional or positional[0].lower() != 'core.hookspath' or mode == 'read':
        return ''
    if not wide and scratch_place(git_dir):
        return ''
    if mode == 'unset':
        return 'it removes core.hooksPath, which turns the commit checks off'
    if len(positional) < 2:
        return ''
    if HOOK_FOLDER.search(positional[1].replace('\\', '/').rstrip('/')):
        return ''
    return 'it points core.hooksPath away from the hook pack, which turns the commit checks off'


INIT_VALUE_OPTS = {'--template', '--separate-git-dir', '-b', '--initial-branch', '--object-format', '--ref-format'}


def plain_folder_init(words, git_dir, known):
    """Why a `git init` needs the owner's yes: the folder is not a repo yet and is not a throwaway place.
    known is False when the folder cannot be told (a cd or -C into a variable): then nothing is asked."""
    positional, k = [], 0
    while k < len(words):
        w = words[k]
        k += 1
        if w.startswith('-') and len(w) > 1:
            if w in INIT_VALUE_OPTS:
                k += 1
            continue
        positional.append(w)
    target = git_dir
    if positional:
        target = resolve_dir(git_dir, positional[0])
    if not known or not target:
        return ''
    if scratch_place(target) or os.path.exists(os.path.join(target, '.git')):
        return ''
    return ('git init would turn a plain folder into a repo (%s). A new repo is made with the new-repo skill; '
            'a throwaway test repo belongs under the temp folder' % target)


LONG_VALUE = {'--message', '--file', '--reuse-message', '--reedit-message', '--template', '--author', '--date',
              '--fixup', '--squash', '--trailer', '--pathspec-from-file', '--push-option', '--repo',
              '--receive-pack', '--exec'}
MAIN = re.compile(r'^(main|master)$', re.IGNORECASE)
# main/master by any spelling, or a refspec that takes every branch with it (`:` or a wildcard).
TO_MAIN = re.compile(r'^\+?(:|([^:]*:)?((refs/)?heads/)?(main|master)|([^:]*:)?(refs/heads/)?\*)$', re.IGNORECASE)


def read_options(sub, words):
    """The words after `git <sub>`: option values (a message, a push option) are never read as options."""
    o = {'no_verify': False, 'force': False, 'plus': False, 'long': set(), 'short': '', 'positional': []}
    takes = {'commit': 'mFCct', 'push': 'o', 'merge': 'mF', 'tag': 'mF'}.get(sub, '')
    attached = 'Su' if sub == 'commit' else ''
    k, done = 0, False
    while k < len(words):
        w = words[k]
        k += 1
        if done or not w.startswith('-') or len(w) < 2:
            if w.startswith('+') and len(w) > 1:
                o['plus'] = True
            o['positional'].append(w)
            continue
        if w == '--':
            done = True
            continue
        if w.startswith('--'):
            if re.match(r'(?i)^--no-veri(f|fy)?(=|$)', w):
                o['no_verify'] = True
            if re.match(r'(?i)^--force(-with-lease|-if-includes)?(=|$)', w):
                o['force'] = True
            o['long'].add(w.split('=')[0].lower())
            if w in LONG_VALUE:
                k += 1
            continue
        for j, letter in enumerate(w[1:], 1):
            if letter in takes:
                if j == len(w) - 1:
                    k += 1
                break
            if letter in attached:
                break
            o['short'] += letter
    if sub == 'push' and 'f' in o['short']:
        o['force'] = True
    return o


def find_git_safety_issue(command, branch=None, cwd='', shell='any'):
    """(deny reason, warn reason). branch is the branch of cwd when the caller knows it."""
    return find_git_safety_issues(command, branch, cwd, shell)[:2]


def find_git_safety_issues(command, branch=None, cwd='', shell='any'):
    """(deny reason, warn reason, ask reason). branch is the branch of cwd when the caller knows it."""
    deny, warn, ask = '', '', ''
    branches = {} if branch is None else {cwd: branch}
    here, switched, stack = cwd, None, []
    known = bool(cwd)
    for c in shell_words.commands(command, shell):
        if c.mark == 'push':
            stack.append((here, switched, known))
            continue
        if c.mark == 'pop':
            if stack:
                here, switched, known = stack.pop()
            continue
        words = c.args
        if c.name in ('cd', 'chdir', 'pushd', 'set-location', 'sl', 'push-location'):
            to = [w for w in words if not w.startswith('-') and w != '/d']
            new = resolve_dir(here, to[0]) if to else None
            if new and (c.sep == '&&' or os.path.isdir(new)):
                here, switched, known = new, None, True
            elif to:
                known = False
        if c.name != 'git':
            if switched and c.sep not in ('&&', '|') and not MAIN.match(switched[1]):
                switched = None
            continue
        git_dir, k, git_known = here, 0, known
        while k < len(words) and words[k].startswith('-'):
            opt = words[k]
            value = words[k + 1] if k + 1 < len(words) else ''
            if opt == '-C':
                moved = resolve_dir(git_dir, value)
                git_dir, git_known = (moved, git_known) if moved else (git_dir, False)
                k += 2
                continue
            if (opt == '-c' and re.match(r'(?i)^core\.hooksPath(=|$)', value)) or re.match(
                    r'(?i)^--config-env=core\.hooksPath=', opt):
                return 'it overrides core.hooksPath, which skips the repo hooks', warn, ask
            k += 2 if opt in ('-c', '--git-dir', '--work-tree', '--namespace', '--config-env') else 1
        if k >= len(words):
            continue
        sub, rest = words[k].lower(), words[k + 1:]
        o = read_options(sub, rest)
        if o['no_verify']:
            return 'it uses --no-verify, which skips the repo hooks', warn, ask
        if sub == 'commit' and 'n' in o['short']:
            return 'git commit -n skips the repo hooks (same as --no-verify)', warn, ask
        if sub == 'config':
            why = hooks_path_change(rest, git_dir)
            if why:
                return why, warn, ask
        if sub == 'init' and not ask:
            ask = plain_folder_init(rest, git_dir, git_known)
        current = ''
        if sub in ('commit', 'push'):
            if switched and switched[0] == git_dir:
                current = switched[1]
            else:
                if git_dir not in branches:
                    branches[git_dir] = current_branch(git_dir)
                current = branches[git_dir]
        throwaway = False
        if sub in ('commit', 'push') and throwaway_repo(git_dir):
            throwaway = sub == 'commit' or local_temp_destination(git_dir, o['positional'])
        if sub == 'push':
            if o['force'] or o['plus'] or '--mirror' in o['long']:
                return 'it is a force push', warn, ask
            if throwaway:
                pass
            elif o['long'] & {'--all', '--branches'}:
                return 'it pushes to main/master; open a pull request instead', warn, ask
            elif (any(TO_MAIN.match(p) for p in o['positional']) or MAIN.match(current)) and \
                    new_repo_first_push(git_dir, o['positional'], current):
                pass
            elif o['long'] & {'--all', '--branches'} or any(
                    TO_MAIN.match(p) for p in o['positional']):
                return 'it pushes to main/master; open a pull request instead', warn, ask
            elif MAIN.match(current) and not (o['long'] & {'--tags', '--delete'} or 'd' in o['short']):
                specs = o['positional'][1:]
                if not specs or any(re.search(r'^(HEAD|@)$|[$`]', p) for p in specs):
                    return 'the current branch is %s; push a feature branch and open a pull request' % current, warn, ask
        if sub == 'commit' and MAIN.match(current) and not throwaway and not new_repo_first_commit(git_dir):
            return 'the current branch is %s; make a feature branch first (git switch -c <name>)' % current, warn, ask
        forced = 'f' in o['short'] or '--force' in o['long']
        if (sub == 'branch' and ('D' in o['short'] or (('d' in o['short'] or '--delete' in o['long']) and forced))) or (
                sub == 'worktree' and o['positional'][:1] == ['remove'] and forced):
            warn = ('force-deleting a branch or worktree loses unmerged work; delete only a branch or worktree you made whose PR merged, never in bulk (no /clean_gone)')
        if sub == 'pull' and '--ff-only' not in o['long']:
            warn = ('git pull without --ff-only can create a merge commit or rewrite local work; '
                    'the workstation rule is git pull --ff-only')
        if sub in ('switch', 'checkout'):
            target = next((rest[j + 1] for j in range(len(rest) - 1)
                           if rest[j] in ('-c', '-C', '-b', '-B', '--create', '--force-create', '--orphan')), None)
            if not target and len(o['positional']) == 1 and (sub == 'switch' or MAIN.match(o['positional'][0])):
                target = o['positional'][0]
            if target and target != '-' and (c.sep == '&&' or MAIN.match(target)):
                switched = (git_dir, target)
        if switched and c.sep not in ('&&', '|') and not MAIN.match(switched[1]):
            switched = None
    return deny, warn, ask


def decide(payload):
    """The JSON object to print, or None to allow silently."""
    if not isinstance(payload, dict) or payload.get('tool_name') not in SHELL_TOOLS:
        return None
    cmd = str((payload.get('tool_input') or {}).get('command') or '')
    if not re.search(r'(?i)\bgit\b', cmd):
        return None
    deny, warn, ask = find_git_safety_issues(cmd, cwd=str(payload.get('cwd') or ''),
                                             shell=shell_words.shell_kind(payload.get('tool_name')))
    if deny:
        msg = 'Blocked by git-safety-guard: ' + deny + DENY_TAIL
        return {'permission': 'deny', 'agent_message': msg,
                'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                       'permissionDecisionReason': msg}}
    if ask:
        msg = 'git-safety-guard: ' + ask + ASK_TAIL
        return {'permission': 'ask', 'user_message': msg, 'agent_message': msg,
                'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'ask',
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
