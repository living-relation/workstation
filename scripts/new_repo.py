#!/usr/bin/env python3
"""New-repo path: create a GitHub repo and give it the full workstation-core layout in one starter commit
(D-2026-12-19-new-repo-path).

Steps: create the GitHub repo (private or public, as the owner chose), check it is empty, build the starter set in a new
folder (templates/new-repo/ filled in with the name and description, the state rules, the CI state gates,
STATE/BACKLOG/archives, repo-profile.json with the autopilot block and template_id stamp), point git at the
hook pack, make the one starter commit on main, push main once, then leave the clone on a feature branch.
git-safety-guard allows that one commit and push because the repo has no commit yet and its remote has no
branches; everything after it goes through a branch and a pull request.

    python scripts/new_repo.py create --owner O --name N --description "One line" [--dir D] [--branch B]
           [--stores code,docs] --visibility private|public [--remote-url URL] [--no-github] [--no-push] [--no-hooks]
    python scripts/new_repo.py check --repo D     list each Full-profile role as exists / missing (exit 1 if any missing)

--visibility has no default: ask the owner private or public for every new repo, then pass the answer
(D-2026-12-20-ask-visibility). --no-github skips creating the GitHub repo (it exists already, or
--remote-url names another empty remote, as in the tests). Stdlib only, plus git and (for GitHub) gh.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
TEMPLATE = WS / "templates" / "new-repo"
GATES = WS / "skills" / "git-checker" / "hooks"
STATE_TOOLS = WS / "scripts" / "state"
HOOK_PACK = WS / "hooks" / "git"
RULE = WS / ".claude" / "rules" / "00-state-protocol.md"
POINTER = WS / "memory" / "templates" / "project-pointer-line.txt"

# Template files whose placeholders are filled as HTML/XML (the rest as plain text).
ESCAPED = {"README.md", "docs/images/hero.svg"}

# Each Full-profile role (state-init) and the paths that show it exists.
ROLES = [
    ("Router", ["AGENTS.md"]),
    ("Decisions", ["DECISIONS.md"]),
    ("Rules", [".claude/rules/00-state-protocol.md"]),
    ("Cursor rule copies", [".cursor/rules"]),
    ("SPEC", ["SPEC.md"]),
    ("Live state", ["STATE.md"]),
    ("Backlog", ["BACKLOG.md"]),
    ("Archives", ["archives"]),
    ("Glossary", ["GLOSSARY.md"]),
    ("Front page", ["README.md"]),
    ("Repo profile", ["repo-profile.json"]),
    (".gitignore with TASK.md", [".gitignore"]),
    ("State files gate", [".github/state-files-gate.sh", ".github/workflows/state-files-gate.yml"]),
    ("State fresh gate", [".github/state-fresh.sh", ".github/workflows/state-fresh.yml"]),
    ("PR close-out gate", [".github/pr-closeout-check.py", ".github/workflows/pr-closeout.yml"]),
    ("No-CLAUDE.md check", [".github/workflows/no-claude-md.yml", "scripts/check_no_claude_md.py",
                            "scripts/test_check_no_claude_md.py", ".python-version"]),
    ("Secret scan", [".github/workflows/secret-scan.yml", "scripts/fetch-gitleaks.sh", "scripts/run-gitleaks.sh",
                     ".gitleaks.toml", ".gitleaks-version"]),
]
GATE_FILES = [("state-files-gate.sh", ".github"), ("state-files-gate.yml", ".github/workflows"),
              ("state-fresh.sh", ".github"), ("state-fresh.yml", ".github/workflows"),
              ("pr-closeout-check.py", ".github"), ("pr-closeout.yml", ".github/workflows"),
              ("secret-scan.yml", ".github/workflows")]
# Copied as is from the plugin (source, path in the new repo): the no-CLAUDE.md check and the secret scan.
PLAIN_COPIES = [
    (WS / ".github" / "workflows" / "no-claude-md.yml", ".github/workflows/no-claude-md.yml"),
    (WS / "scripts" / "check_no_claude_md.py", "scripts/check_no_claude_md.py"),
    (WS / "scripts" / "test_check_no_claude_md.py", "scripts/test_check_no_claude_md.py"),
    (WS / ".python-version", ".python-version"),
    (WS / "scripts" / "fetch-gitleaks.sh", "scripts/fetch-gitleaks.sh"),
    (WS / "scripts" / "run-gitleaks.sh", "scripts/run-gitleaks.sh"),
    (WS / ".gitleaks.toml", ".gitleaks.toml"),
    (WS / ".gitleaks-version", ".gitleaks-version"),
]
NAME_OK = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class Stop(Exception):
    pass


def run(args, cwd=None, check=True, env=None):
    e = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    if env:
        e.update(env)
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=e)
    if check and r.returncode != 0:
        raise Stop("%s failed: %s" % (" ".join(str(a) for a in args[:3]), (r.stderr or r.stdout).strip()))
    return r


def py(script, *args, cwd=None):
    return run([sys.executable, str(script), *args], cwd=cwd)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


def check_roles(repo: Path):
    """[(role, status, paths)] with status exists / missing."""
    rows = []
    for role, paths in ROLES:
        ok = all((repo / p).exists() for p in paths)
        if ok and role.startswith(".gitignore"):
            ok = "TASK.md" in (repo / ".gitignore").read_text(encoding="utf-8").split()
        if ok and role == "Repo profile":
            prof = json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))
            ok = bool(prof.get("autopilot")) and bool(prof.get("template_id")) and bool(prof.get("branch_mode"))
        rows.append((role, "exists" if ok else "missing", ", ".join(paths)))
    return rows


def fill(text, values, escape):
    for k, v in values.items():
        text = text.replace("{{%s}}" % k, html.escape(v, quote=True) if escape else v)
    return text


def write_starter(repo: Path, values: dict, stores: str, mode: str, base: str, integration: str | None):
    for src in sorted(p for p in TEMPLATE.rglob("*") if p.is_file()):
        rel = src.relative_to(TEMPLATE).as_posix()
        out = ".gitignore" if rel == "dot-gitignore" else rel
        dest = repo / out
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(fill(src.read_text(encoding="utf-8"), values, rel in ESCAPED), encoding="utf-8", newline="\n")
    left = [p for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts
            and "{{" in p.read_text(encoding="utf-8", errors="replace")]
    if left:
        raise Stop("unfilled placeholders in " + ", ".join(str(p.relative_to(repo)) for p in left))
    rules = repo / ".claude" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RULE, rules / RULE.name)
    py(STATE_TOOLS / "rules_sync.py", "--repo", str(repo))
    for name, folder in GATE_FILES:
        (repo / folder).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(GATES / name, repo / folder / name)
    for src, rel in PLAIN_COPIES:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, repo / rel)
    py(STATE_TOOLS / "state_manager.py", "init", "--repo", str(repo))
    state = repo / "STATE.md"
    s = state.read_text(encoding="utf-8")
    s = s.replace("- Objective: none yet", "- Objective: " + values["DESCRIPTION"])
    s = s.replace("- [NEXT] Set the goal and first step in this file",
                  "- [NEXT] Agent: fill SPEC.md and the README feature table from the owner's requests, citing each source "
                  "(D-2026-12-19-agents-own-repo-files)")
    s = s.replace("- Latest_ADR: none", "- Latest_ADR: D-%s-start" % values["DATE"])
    state.write_text(s, encoding="utf-8", newline="\n")
    keep = repo / "archives" / ".gitkeep"
    if not keep.exists():
        keep.parent.mkdir(exist_ok=True)
        keep.write_text("", encoding="utf-8")
    prof = WS / "scripts" / "repo_profile.py"
    py(prof, "save", "--repo", str(repo), "--stores", stores)
    if mode == "integration":
        py(prof, "branch-mode", "--repo", str(repo), "--mode", "integration", "--branch", integration, "--base", base)
    else:
        py(prof, "branch-mode", "--repo", str(repo), "--mode", "short-lived", "--base", base)
    py(prof, "autopilot", "--repo", str(repo), "--default")
    py(WS / "scripts" / "markers.py", "stamp-repo", "--repo", str(repo))
    py(STATE_TOOLS / "state_lint.py", "--repo", str(repo))


def gh_login():
    r = run(["gh", "api", "user", "--jq", ".login"], check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def create_github(owner, name, description, public):
    me = gh_login()
    if not me:
        raise Stop("gh is not signed in (gh api user failed)")
    path = "user/repos" if owner.lower() == me.lower() else "orgs/%s/repos" % owner
    run(["gh", "api", "-X", "POST", path, "-f", "name=" + name, "-f", "description=" + description,
         "-F", "private=" + ("false" if public else "true"), "-F", "auto_init=false"])
    return "https://github.com/%s/%s.git" % (owner, name)


def remote_heads(url):
    r = run(["git", "ls-remote", "--heads", url], check=False)
    if r.returncode != 0:
        raise Stop("cannot read the remote %s: %s" % (url, r.stderr.strip()))
    return r.stdout.strip()


def create(a):
    if not NAME_OK.match(a.name):
        raise Stop("repo name may use letters, digits, '.', '-' and '_' only")
    if "\n" in a.description or not a.description.strip():
        raise Stop("--description must be one line")
    if a.visibility is None:
        raise Stop("ask the owner first: private or public? Then pass --visibility private|public "
                   "(no default, D-2026-12-20-ask-visibility)")
    if a.mode == "integration" and not a.integration_branch:
        a.integration_branch = "feat/" + a.name  # D-2026-12-19-default-integration
    if a.mode == "short-lived" and a.integration_branch:
        raise Stop("--integration-branch goes with --mode integration only")
    repo = Path(a.dir or a.name).resolve()
    if repo.exists() and any(repo.iterdir()):
        raise Stop("%s is not empty; for an existing repo use state-init instead" % repo)
    url = a.remote_url or "https://github.com/%s/%s.git" % (a.owner, a.name)
    if not a.no_github and not a.remote_url:
        url = create_github(a.owner, a.name, a.description, a.visibility == "public")
        print("created GitHub repo %s/%s (%s)" % (a.owner, a.name, a.visibility))
    if a.github_only:
        return 0
    if remote_heads(url):
        raise Stop("the remote already has branches; for an existing repo use state-init instead")
    repo.mkdir(parents=True, exist_ok=True)
    run(["git", "init", "-q", str(repo)])
    run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/" + a.base])
    run(["git", "-C", str(repo), "remote", "add", "origin", url])
    pointer = POINTER.read_text(encoding="utf-8").strip() if POINTER.is_file() else ""
    values = {"NAME": a.name, "DESCRIPTION": a.description.strip(), "OWNER": a.owner, "DATE": date.today().isoformat(),
              "DEFAULT_BRANCH": a.base, "PROJECT_SLUG": slug(a.name)}
    values["POINTER_LINE"] = pointer.replace("{{PROJECT_SLUG}}", values["PROJECT_SLUG"])
    write_starter(repo, values, a.stores, a.mode, a.base, a.integration_branch)
    if not a.no_hooks and HOOK_PACK.is_dir():
        run(["git", "-C", str(repo), "config", "core.hooksPath", HOOK_PACK.as_posix()])
        run(["git", "-C", str(repo), "config", "workstation.stateTools", STATE_TOOLS.as_posix()])
    run(["git", "-C", str(repo), "add", "-A"])
    run(["git", "-C", str(repo), "commit", "-q", "-m", "Start %s from the workstation-core template" % a.name])
    if not a.no_push:
        run(["git", "-C", str(repo), "push", "-q", "-u", "origin", a.base])
        print("pushed the starter commit to %s" % a.base)
    work = a.integration_branch if a.mode == "integration" else a.branch
    run(["git", "-C", str(repo), "switch", "-q", "-c", work])
    if not (repo / ("STATE-%s.md" % slug(work))).exists():
        run([sys.executable, str(STATE_TOOLS / "state_manager.py"), "new-branch", "--repo", str(repo),
             "--branch", work], check=False)
    print("repo ready at %s, on branch %s" % (repo, work))
    for role, status, paths in check_roles(repo):
        print("  %-26s %-7s %s" % (role, status, paths))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="create a new repo with the full template")
    c.add_argument("--owner", required=True, help="GitHub account or organization")
    c.add_argument("--name", required=True)
    c.add_argument("--description", required=True, help="one plain line: what it is")
    c.add_argument("--dir", help="folder for the clone (default ./<name>)")
    c.add_argument("--branch", default="start/first-work",
                   help="short-lived mode: feature branch to leave the clone on")
    c.add_argument("--base", default="main")
    c.add_argument("--stores", default="code", help="comma list: code,cad,docs,harness")
    c.add_argument("--mode", choices=["short-lived", "integration"], default="integration",
                   help="branch mode (default integration, D-2026-12-19-default-integration; short-lived only when "
                        "the owner says one agent works the repo)")
    c.add_argument("--integration-branch", help="integration mode: the long-lived branch (default feat/<name>)")
    c.add_argument("--visibility", choices=["private", "public"],
                   help="required, no default: ask the owner private or public first (D-2026-12-20-ask-visibility)")
    c.add_argument("--remote-url", help="use this empty remote instead of creating a GitHub repo")
    c.add_argument("--no-github", action="store_true", help="the GitHub repo exists already")
    c.add_argument("--github-only", action="store_true", help="only create the GitHub repo")
    c.add_argument("--no-push", action="store_true")
    c.add_argument("--no-hooks", action="store_true", help="do not point git at the hook pack")
    k = sub.add_parser("check", help="list each Full-profile role as exists or missing")
    k.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            rows = check_roles(Path(a.repo))
            for role, status, paths in rows:
                print("%-26s %-7s %s" % (role, status, paths))
            return 1 if any(s == "missing" for _, s, _ in rows) else 0
        return create(a)
    except Stop as e:
        print("new_repo: " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
