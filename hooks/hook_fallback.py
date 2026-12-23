"""Python versions of the Stop, PreCompact and PostToolUse hooks.

hooks/run-ps.sh calls this with python3 (else python) when powershell and pwsh are both missing (Linux cloud
sessions, containers, WSL), and for context-guard on every machine with a usable Python, because PowerShell's
cold start alone can use up most of the hook's 15 s (D-2026-12-23-context-guard-python-first):

    python3 hooks/hook_fallback.py <state-lint-stop|context-guard|pr-closeout-nudge>  < hook payload JSON

Decision D-2026-12-12-state-fresh-gate: without it a cloud session ran none of these, so the STATE lint,
the 80% context handoff and the "run pr-closeout" reminder never fired there. Each mode does what the
PowerShell hook of that name does, for Claude Code only (Cursor hooks call powershell directly):
- state-lint-stop (Stop): lints this session's STATE file with scripts/state/state_lint.py; a problem
  prints to stderr and exits 2 (blocks the stop once; stop_hook_active exits 0, so it never loops).
- context-guard (Stop, PreCompact): at 80% of the compaction point (40K tokens always left), read from
  the statusline file (<session>.pct) when there is one, else the transcript's newest usage, blocks the stop once so the agent runs state-closeout. PreCompact re-arms.
  Marker files: <claude config>/compaction-backups/.state/<session>.fired, as the PowerShell hook.
- pr-closeout-nudge (PostToolUse): after a shell call that opened a pull request (`gh pr create`, or
  `gh api` POST to repos/<owner>/<repo>/pulls) and printed its URL, tells the agent to run pr-closeout; after a
  merge that worked (`gh api` PUT to .../pulls/<n>/merge, `gh pr merge`, a GitHub MCP merge), tells it to finish
  the close-out: delete the branch, run the close-out check
  (D-2026-12-22-closeout-check).
Any error prints nothing and exits 0: a hook fallback never breaks the session.
"""
import json
import os
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
PLUGIN = HOOKS.parent
THRESHOLD = 80
HEADROOM = 40000

PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
NUDGE = (
    "A pull request was just opened: {url}. Turn on CI auto-fix for it now, before anything else (the owner's standing rule: auto-fix every PR): in the desktop app call mcp__ccd_pr__bind_pr if get_status does not report this PR, then mcp__ccd_pr__set_monitor with auto_fix true; in a cloud session call subscribe_pr_activity. "
    "Then run the pr-closeout skill: live state (status, next step, "
    "PR and branch state) goes in this branch's STATE file in the repo (STATE-<branch-slug>.md, committed "
    "on this branch), later work in BACKLOG.md, decisions in DECISIONS, via state-closeout; the last commit "
    "before merge archives the state file (state_manager.py archive-branch) and rewrites the trunk STATE.md "
    "(state-fresh gate); the PR body gets a State: line. Memory notes (INDEX.md) get only preferences, rules "
    "and cross-project facts, each fact once, signed. Run the repo's gates, and report in a few lines. Skip "
    "any step that does not apply."
)
MERGED_NUDGE = (
    "Pull request {what} just merged. Finish its close-out now (pr-closeout, After the merge): delete its branch on "
    "GitHub and in every clone unless the branch mode keeps it (a cloud session gets 403 from GitHub: delete it on "
    "the owner's PC through Remote Desktop Commander); do any after-merge step your repo or project rules name. Then run the "
    "close-out check: python \"{check}\" --repo {slug} --pr {number} and put its last line (close-out: complete) "
    "in your report. The Stop check holds your turn while the merged branch is still on GitHub."
)
MERGE_API = re.compile(r"repos/([\w.-]+)/([\w.-]+)/pulls/(\d+)/merge(?![\w/-])")
MERGED_OK = re.compile(r'(?i)\\?"merged\\?"\s*:\s*true|successfully merged|merged pull request')
CONTEXT_REASON = (
    "CONTEXT PRESSURE: context is at {used}K tokens, near the compaction point. Invoke the state-closeout "
    "skill in closeout mode now: tag what this session did, graduate each item to its home, queue the rest "
    "in BACKLOG.md, and rewrite this branch's STATE file in the repo (STATE.md on trunk, "
    "STATE-<branch-slug>.md on a branch, committed on that branch; 30 lines max, one [NEXT] step). Commit "
    "finished repo work on the task branch first. Do not push to main. Do not start new project work."
)


def creates_pull_request(command, shell="any"):
    """A command in the line runs `gh pr create`/`new`, or a `gh api` POST to repos/<o>/<r>/pulls.

    The same words inside a search or a message do not count. Same rule as context/claude/pr-closeout-nudge.ps1.
    """
    if not re.search(r"(?i)\bgh\b", command):
        return False
    if str(HOOKS) not in sys.path:
        sys.path.insert(0, str(HOOKS))
    import shell_words

    for cmd in shell_words.commands(command, shell):
        if cmd.name != "gh":
            continue
        words = []
        args = iter(cmd.args)
        for word in args:
            if word in ("-R", "--repo", "--hostname"):
                next(args, None)
            elif not re.match(r"-R.|--(repo|hostname)=", word):
                words.append(word)
        if words[:1] == ["pr"] and words[1:2] in (["create"], ["new"]):
            return True
        if words[:1] == ["api"]:
            rest = " " + " ".join(words[1:])
            if re.search(r"(?i)\s/?repos/[^\s/]+/[^\s/]+/pulls(?=[\s?]|$)", rest) and re.search(
                r"(?i)(\s(-X\s*|--method[\s=]+)POST\b|\s(-[fF]\s*|--(raw-)?field[\s=]+)title=)", rest
            ):
                return True
    return False


CONTEXT_REASON_NO_REPO = (
    "CONTEXT PRESSURE: context is at {used}K tokens, near the compaction point. This chat's folder is not a git repo. If the work was in a repo, run the state-closeout skill there. If there is no repo, do not create STATE or BACKLOG files and do not commit: put lasting notes in the memory store and end with a paste-ready resume block (state-closeout handoff mode). Do not start new project work."
)


def has_repo(folder):
    """False only when the folder is known and neither it nor a parent has .git or STATE.md."""
    if not folder or not os.path.isdir(folder):
        return True
    path = Path(folder).resolve()
    return any((p / ".git").exists() or (p / "STATE.md").exists() for p in (path, *path.parents))


def read_payload(text):
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def claude_dir():
    configured = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(configured) if configured else Path.home() / ".claude"


def _settings():
    try:
        with open(claude_dir() / "settings.json", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def wired_by_hand(event, script):
    """True when ~/.claude/settings.json still wires an older copy of the script for the event."""
    hooks = _settings().get("hooks")
    if not isinstance(hooks, dict):
        return False
    for name, value in hooks.items():
        if name.lower() == event.lower() and script in json.dumps(value):
            return True
    return False


def _state_tools():
    for env_name, sub in (("WORKSTATION_STATE_TOOLS", ""), ("CLAUDE_PLUGIN_ROOT", "scripts/state")):
        value = os.environ.get(env_name)
        if value:
            folder = Path(value) / sub if sub else Path(value)
            if (folder / "state_lint.py").is_file():
                return folder
    folder = PLUGIN / "scripts" / "state"
    return folder if (folder / "state_lint.py").is_file() else None


def state_lint_stop(payload, err):
    if payload.get("stop_hook_active"):
        return 0
    cwd = payload.get("cwd") or os.getcwd()
    tools = _state_tools()
    if not cwd or not Path(cwd).is_dir() or not tools:
        return 0
    sys.path.insert(0, str(tools))
    import state_lint  # noqa: E402
    import state_paths  # noqa: E402
    info = state_paths.resolve(str(cwd))
    if not info.get("project") or not info.get("state_ready"):
        return 0
    target = Path(str(info.get("state_file") or ""))
    if not target.is_file():
        return 0
    problems = state_lint.lint_file(target)
    if not problems:
        return 0
    err.write("state-lint-stop: %s breaks STATE schema v1. Fix it before you stop (overwrite the file, keep it "
              "to 30 lines; graduate or BACKLOG anything that is not the one [NEXT] step):\n%s\n"
              % (target, "\n".join(problems)))
    return 2


def compact_at(window):
    raw = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW") or _settings().get("autoCompactWindow")
    try:
        return min(float(raw), window) if raw else window * 0.967
    except (TypeError, ValueError):
        return window * 0.967


def trigger_for(window):
    point = compact_at(window)
    return min(point * THRESHOLD / 100, point - HEADROOM)


def window_for(used):
    """200K until usage passes 200K; then a 400K compaction window (the 1M default) unless usage or a setting says more."""
    if used <= 200000:
        return 200000
    if (used > 400000 or os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
            or _settings().get("autoCompactWindow")):
        return 1000000
    return 400000


def tail_lines(path):
    """Lines from the end of a file, newest first, without reading the whole transcript."""
    with open(path, "rb") as handle:
        length = handle.seek(0, os.SEEK_END)
        size = 262144
        done = 0
        while True:
            take = min(size, length)
            handle.seek(length - take)
            lines = handle.read(take).split(b"\n")
            if take < length:
                lines = lines[1:]  # cut off
            for line in reversed(lines[:len(lines) - done]):
                yield line.decode("utf-8", errors="replace")
            done = len(lines)
            if take >= length or size >= 16 * 1024 * 1024:
                return
            size *= 4


def statusline_usage(path):
    """(used tokens, trigger) saved by the statusline mode of context-guard.ps1, or None."""
    try:
        used, trigger = path.read_text(encoding="utf-8-sig").split(",")
        return float(used), float(trigger)
    except (OSError, ValueError):
        return None


def transcript_usage(path):
    """(used tokens, trigger) from the newest assistant turn with usage, or None."""
    if not path or not Path(path).is_file():
        return None
    for line in tail_lines(path):
        if '"usage"' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        usage = message.get("usage") or entry.get("usage")
        if not isinstance(usage, dict):
            continue
        used = sum(float(usage.get(k) or 0) for k in
                   ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        if used <= 0:
            continue
        return used, trigger_for(window_for(used))
    return None


def context_guard(payload, out):
    if payload.get("conversation_id"):
        return 0
    event = payload.get("hook_event_name") or "Stop"
    if wired_by_hand(event, "context-guard.ps1"):
        return 0
    session = re.sub(r"[^A-Za-z0-9_-]", "", str(payload.get("session_id") or "unknown")) or "unknown"
    state = claude_dir() / "compaction-backups" / ".state"
    fired = state / ("%s.fired" % session)
    if event == "PreCompact":
        for name in ("%s.fired" % session, "%s.pct" % session):
            try:
                (state / name).unlink()
            except OSError:
                pass
        return 0
    if payload.get("stop_hook_active") or fired.exists():
        return 0
    found = statusline_usage(state / ("%s.pct" % session)) or transcript_usage(str(payload.get("transcript_path") or ""))
    if not found or found[0] < found[1]:
        return 0
    state.mkdir(parents=True, exist_ok=True)
    fired.touch()
    out.write(json.dumps({"decision": "block", "reason": (CONTEXT_REASON if has_repo(payload.get("cwd")) else CONTEXT_REASON_NO_REPO).format(used=int(found[0] / 1000))}) + "\n")
    return 0


def merges_pull_request(command, shell="any"):
    """(owner, repo, number) for a `gh api` PUT to .../pulls/<n>/merge, ("", "", 0) for `gh pr merge`, else None.

    Same rule as context/claude/pr-closeout-nudge.ps1; words inside a search or a message do not count.
    """
    if not re.search(r"(?i)\bgh\b", command):
        return None
    if str(HOOKS) not in sys.path:
        sys.path.insert(0, str(HOOKS))
    import shell_words

    for cmd in shell_words.commands(command, shell):
        if cmd.name != "gh":
            continue
        words = [w for w in cmd.args]
        plain = [w for i, w in enumerate(words) if w not in ("-R", "--repo") and (i == 0 or words[i - 1] not in ("-R", "--repo"))]
        if plain[:2] == ["pr", "merge"]:
            return ("", "", 0)
        if plain[:1] == ["api"]:
            rest = " " + " ".join(plain[1:])
            m = MERGE_API.search(rest)
            if m and re.search(r"(?i)\s(-X\s*|--method[\s=]+)PUT\b", rest):
                return (m.group(1), m.group(2), int(m.group(3)))
    return None


def merged_nudge(payload, out, tool, tool_input):
    """After a merge that worked: tell the agent to finish the close-out (branch delete, close-out check)."""
    if tool in ("Bash", "PowerShell"):
        kind = {"Bash": "bash", "PowerShell": "powershell"}.get(tool, "any")
        target = merges_pull_request(str(tool_input.get("command") or ""), kind)
    elif re.search(r"(?i)merge_pull_request$", tool):
        target = (str(tool_input.get("owner") or ""), str(tool_input.get("repo") or ""),
                  int(tool_input.get("pullNumber") or tool_input.get("pull_number") or 0))
    else:
        return False
    if target is None:
        return False
    response = json.dumps(payload.get("tool_response"))
    if not MERGED_OK.search(response):
        return False
    owner, repo, number = target
    url = PR_URL.search(response)
    if owner and repo and number:
        what = f"https://github.com/{owner}/{repo}/pull/{number}"
    else:
        what = url.group(0) if url else "(the one you just merged)"
        m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)", what)
        owner, repo, number = (m.group(1), m.group(2), int(m.group(3))) if m else ("<owner>", "<repo>", "<n>")
    check = PLUGIN / "skills" / "git-checker" / "hooks" / "pr-closeout-check.py"
    out.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": MERGED_NUDGE.format(
        what=what, check=check.as_posix(), slug=f"{owner}/{repo}", number=number)}}) + "\n")
    return True


def pr_closeout_nudge(payload, out):
    if wired_by_hand("PostToolUse", "pr-closeout-nudge.ps1"):
        return 0
    tool = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if merged_nudge(payload, out, tool, tool_input):
        return 0
    if tool in ("Bash", "PowerShell"):
        kind = {"Bash": "bash", "PowerShell": "powershell"}.get(tool, "any")
        if not creates_pull_request(str(tool_input.get("command") or ""), kind):
            return 0
    elif not re.search(r"(?i)create_pull_request$", tool):
        return 0
    match = PR_URL.search(json.dumps(payload.get("tool_response")))
    if not match:
        return 0
    out.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": NUDGE.format(url=match.group(0))}}) + "\n")
    return 0


MODES = {"state-lint-stop": state_lint_stop, "context-guard": context_guard, "pr-closeout-nudge": pr_closeout_nudge}


def main(argv, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr):
    if len(argv) != 2 or argv[1] not in MODES:
        return 0
    try:
        payload = read_payload(stdin.read())
        if argv[1] == "state-lint-stop":
            return state_lint_stop(payload, stderr)
        return MODES[argv[1]](payload, stdout)
    except Exception:  # a fallback hook never breaks the session
        return 0


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")  # Windows would read the payload as cp1252
    sys.exit(main(sys.argv))
