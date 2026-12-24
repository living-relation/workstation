#!/usr/bin/env python3
"""Measure whether each skill triggers on its evals/trigger_queries.json (manual; needs a signed-in Claude Code CLI).

For every query it runs `claude -p "<query>"` N times (default 3) with this repo loaded as a plugin
(`--plugin-dir`), reads the run's events (`--output-format stream-json --verbose`; plain `json` output
holds only the final answer, not the tool calls), and counts a run as triggered when it calls the Skill
tool for that skill. A query passes when its trigger rate is at least the threshold (default 0.5) for
should_trigger true, and below it for should_trigger false.

Each query sits in a fixed split, train (about 70%) or validation (about 30%), picked from a hash of
its text, so the split never changes between runs. Tune descriptions on train; judge on validation.

Each run is a new chat, so a query must carry its own subject: "post the plan we just discussed" has no plan
to post there, and the right answer is to ask for it, not to start a skill.

Not run in CI: it costs model calls and needs a sign-in. Runs only read: the child runs get the Skill tool and
nothing else, no MCP servers or connectors (--strict-mcp-config), start in an empty folder and stop after
2 turns. With connectors a query like "wrap up this PR" could act for real; with file tools a run spends its
turns looking around the PC before it picks a skill, which reads as a miss. On the CLI's default model a run
costs far more than on a small one: screen with --model haiku first. If this plugin is also installed (claude.ai sync), the
child run may load two copies; either copy's Skill call counts.

Exit 0 when every query passes, 1 when any fails, 2 on a usage or setup error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ONLY_TOOLS = "Skill"  # an allow list: a run can pick a skill, and nothing else


def split_of(query: str) -> str:
    """Stable train/validation split from the query text (about 70/30)."""
    n = int(hashlib.sha256(query.encode("utf-8")).hexdigest(), 16) % 10
    return "train" if n < 7 else "validation"


def skill_called(stream: str, skill: str) -> bool:
    """True when the stream-json events show a Skill tool call for this skill (plain or plugin:name)."""
    for line in stream.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        for item in content if isinstance(content, list) else []:
            if not isinstance(item, dict) or item.get("type") != "tool_use" or item.get("name") != "Skill":
                continue
            args = item.get("input") or {}
            called = str(args.get("skill") or args.get("command") or "").lstrip("/")
            if called == skill or called.endswith(":" + skill):
                return True
    return False


def load_queries(skill_dir: Path) -> list[dict]:
    data = json.loads((skill_dir / "evals" / "trigger_queries.json").read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{skill_dir.name}: trigger_queries.json must be a list")
    return data


def run_once(claude: str, query: str, plugin_dir: Path, model: str | None, timeout: int) -> str:
    cmd = [claude, "-p", query, "--output-format", "stream-json", "--verbose",
           "--plugin-dir", str(plugin_dir), "--no-session-persistence",
           "--max-turns", "2", "--strict-mcp-config", "--tools", ONLY_TOOLS]
    if model:
        cmd += ["--model", model]
    try:
        with tempfile.TemporaryDirectory(prefix="trigger-eval-", ignore_cleanup_errors=True) as empty:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout, stdin=subprocess.DEVNULL, cwd=empty)
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        return out.decode("utf-8", "replace") if isinstance(out, bytes) else out
    problem = run_error(proc.stdout or "")
    if problem:
        raise ValueError(f"claude run failed: {problem}")
    return proc.stdout or ""


def run_error(stream: str) -> str:
    """Why the run failed (sign-in, usage limit), or "". Such a run is not a "did not trigger"; the turn cap is fine."""
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result" and event.get("is_error"):
            if event.get("subtype") != "error_max_turns":
                return str(event.get("result") or event.get("subtype"))[:300]
    return ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=__doc__.split("\n\n", 1)[1])
    parser.add_argument("skills", nargs="*", help="skill names (default: every skill with evals/trigger_queries.json)")
    parser.add_argument("--runs", type=int, default=3, help="runs per query (default 3)")
    parser.add_argument("--threshold", type=float, default=0.5, help="trigger rate that counts as triggered (default 0.5)")
    parser.add_argument("--split", choices=("all", "train", "validation"), default="all", help="which queries to run")
    parser.add_argument("--plugin-dir", default=str(ROOT), help="plugin folder to load (default: this repo)")
    parser.add_argument("--claude", default="claude", help="Claude Code CLI to run (default: claude on PATH)")
    parser.add_argument("--model", help="model for the child runs (default: the CLI's)")
    parser.add_argument("--timeout", type=int, default=180, help="seconds per run (default 180)")
    parser.add_argument("--list", action="store_true", help="only list the queries with their split; run nothing")
    args = parser.parse_args(argv)
    if args.runs < 1 or not 0 < args.threshold <= 1:
        parser.error("--runs must be 1 or more and --threshold between 0 and 1")

    plugin_dir = Path(args.plugin_dir).resolve()
    names = args.skills or sorted(p.parent.parent.name for p in plugin_dir.glob("skills/*/evals/trigger_queries.json"))
    if not names:
        print("skill_trigger_eval: no skill has evals/trigger_queries.json", file=sys.stderr)
        return 2
    claude = shutil.which(args.claude) or (args.claude if Path(args.claude).is_file() else None)
    if not args.list and not claude:
        print(f"skill_trigger_eval: {args.claude} not found; install and sign in to Claude Code first", file=sys.stderr)
        return 2

    failed = 0
    for name in names:
        skill_dir = plugin_dir / "skills" / name
        try:
            queries = load_queries(skill_dir)
        except (OSError, ValueError) as e:
            print(f"skill_trigger_eval: {e}", file=sys.stderr)
            return 2
        picked = [qq for qq in queries if args.split == "all" or split_of(qq["query"]) == args.split]
        print(f"== {name}: {len(picked)} queries, {args.runs} run(s) each, threshold {args.threshold}")
        passed = 0
        for item in picked:
            query, want = item["query"], bool(item["should_trigger"])
            split = split_of(query)
            if args.list:
                print(f"  [{split:10}] want={'yes' if want else 'no ':3}  {query}")
                continue
            try:
                hits = sum(skill_called(run_once(claude, query, plugin_dir, args.model, args.timeout), name)
                           for _ in range(args.runs))
            except ValueError as e:
                print(f"skill_trigger_eval: {e}", file=sys.stderr)
                return 2
            rate = hits / args.runs
            ok = (rate >= args.threshold) == want
            passed += ok
            print(f"  {'PASS' if ok else 'FAIL'} [{split:10}] rate {rate:.2f} want={'yes' if want else 'no '}  {query}")
        if not args.list:
            print(f"  {name}: {passed}/{len(picked)} passed")
            failed += len(picked) - passed
    if args.list:
        return 0
    print(f"skill_trigger_eval: {'all passed' if not failed else f'{failed} query(s) failed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
