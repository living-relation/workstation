#!/usr/bin/env python3
"""Scan a repo and save what it stores (code, CAD, docs, harness) and its branch mode.

A clear scan is a proposal. Unclear items are questions; this script does not guess them.
Answers go in repo-profile.json. A later scan does not overwrite that file, so a rerun matches.
<workstation> is the plugin folder; this script prints its own full path in every suggestion, so a
suggestion works from any repo.

  python <workstation>/scripts/repo_profile.py scan --repo <dir>
  python <workstation>/scripts/repo_profile.py save --repo <dir> --stores code,docs
  python <workstation>/scripts/repo_profile.py branch-mode --repo <dir>        (show; exit 2 when not chosen yet)
  python <workstation>/scripts/repo_profile.py branch-mode --repo <dir> --mode integration --branch <name> --base <trunk>
  python <workstation>/scripts/repo_profile.py branch-mode --repo <dir> --mode short-lived --base <trunk>
  python <workstation>/scripts/repo_profile.py branch-mode --repo <dir> --mode no-git   (a plain folder with no git; no question)
  python <workstation>/scripts/repo_profile.py cleanup --repo <dir>            (show; exit 2 when not set up yet)
  python <workstation>/scripts/repo_profile.py cleanup --repo <dir> --default  (add the per-mode branch clean-up options)
  python <workstation>/scripts/repo_profile.py cleanup --repo <dir> --owners a,b --trigger 2
  python <workstation>/scripts/repo_profile.py shared-files --repo <dir>       (show: does this repo keep copies of the shared files?)
  python <workstation>/scripts/repo_profile.py shared-files --repo <dir> --off (it keeps none; --on goes back)
  python <workstation>/scripts/repo_profile.py autopilot --repo <dir>          (show; exit 2 when not set up yet)
  python <workstation>/scripts/repo_profile.py autopilot --repo <dir> --default   (add the shipped default block; keeps a saved one)
  python <workstation>/scripts/repo_profile.py autopilot --repo <dir> --rung 1 --test "<cmd>" [--typecheck "<cmd>"] [--ui "<cmd>"]

Autopilot (D-2026-12-14-autopilot-default): the plugin ships templates/autopilot-profile.json (trust rung 1: the
agent opens the PR, the owner merges). `--default` copies it into repo-profile.json and fills the test and type-check
commands it can read from the repo (package.json scripts, pytest). It never changes a saved rung or command.

Branch mode (D-2026-12-08-branch-modes) is the owner's answer, asked once per repo (or per module when the
state lives in a subfolder: then repo-profile.json sits in that state folder):
- integration: one long-lived integration branch, one batched PR into the base, merged with a merge commit,
  refreshed from the base after each merge, never deleted.
- short-lived: one branch and one PR per change, deleted after merge.
- no-git (D-2026-12-18-no-git-mode): a plain folder with no git. Not asked: saved as soon as the folder is seen to
  have no git. No branches, PRs, hooks or CI; state files sit at the folder root and state_lint still checks them.

Branch clean-up (D-2026-12-18-sweep-owners-trigger) follows the branch mode. `cleanup --default` (also run when a
git branch mode is saved) writes "sweep_trigger" (2: clean up once more than two merged branches are waiting) and
"branch_owners" (the accounts whose branches may be deleted: git config workstation.branchOwners plus the account
gh is signed in as). It never changes saved values. Branches opened by anyone else are never touched.
- short-lived: the branch-sweep hook and the agents delete merged branches of the owners' accounts.
- integration: the integration branch is never deleted; merged side branches and old worktrees are swept the same way.
- no-git: nothing to clean.

Shared files (D-2026-12-24-repo-keeps-no-shared-files): "shared_files": "off" means the repo keeps no copy of the files
state-init and new-repo put into repos (state checks, state rule, their workflows and scripts). Nothing copies them in, calls
them missing or behind, or asks about updating them. Absent = on. The repo's own state files, branch mode and the rest
of the profile work as before, and the session hooks still give the rules.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

STORES = ("code", "cad", "docs", "harness")
SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".tools",
}
CODE_EXT = {
    ".py", ".ps1", ".psm1", ".psd1", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs",
    ".c", ".h", ".cpp", ".cs", ".java", ".sh", ".rb", ".php", ".swift", ".kt", ".cmd",
}
DOC_EXT = {".md", ".rst", ".adoc"}
CAD_EXT = {
    ".f3d", ".f3z", ".step", ".stp", ".iges", ".igs", ".sldprt", ".sldasm", ".slddrw",
    ".fcstd", ".ipt", ".iam", ".catpart", ".catproduct",
}
CAD_DIR_NAMES = {"cad", "drawings"}
HARNESS_DIR_NAMES = {"harness", "harnesses"}
PROFILE_NAME = "repo-profile.json"
# Printed in suggestions: the full path of this script, so the command works from any repo (like doctor.py).
SELF_CMD = 'python "%s"' % Path(__file__).resolve()
BRANCH_MODES = ("integration", "short-lived", "no-git")


def in_git(root):
    """True when root is inside a git work tree."""
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


# harness.design saves a harness as <name>.harness and a part library as <name>.harnesslib.
HARNESS_EXT = (".harness", ".harnesslib", ".harness.json", ".harn")


def _is_harness_file(name):
    low = name.lower()
    return low == "harness.json" or low.endswith(HARNESS_EXT)


def scan_tree(root):
    """Return counts, unclear store names, and a short reason for each unclear store."""
    root = Path(root).resolve()
    counts = {name: 0 for name in STORES}
    weak = {"cad": [], "harness": []}
    for dirpath, dirnames, filenames in os_walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        folder = Path(dirpath).name.lower()
        cad_here = False
        harness_here = False
        real_files = []
        for filename in filenames:
            if filename.startswith("."):
                continue
            real_files.append(filename)
            suffix = Path(filename).suffix.lower()
            if suffix in CODE_EXT:
                counts["code"] += 1
            if suffix in DOC_EXT:
                counts["docs"] += 1
            if suffix in CAD_EXT:
                counts["cad"] += 1
                cad_here = True
            if _is_harness_file(filename):
                counts["harness"] += 1
                harness_here = True
        rel = str(Path(dirpath).resolve().relative_to(root))
        if rel == ".":
            rel = "."
        if folder in CAD_DIR_NAMES and real_files and not cad_here:
            weak["cad"].append(rel)
        if folder in HARNESS_DIR_NAMES and real_files and not harness_here:
            weak["harness"].append(rel)
    unclear = []
    reasons = {}
    if counts["cad"] == 0 and weak["cad"]:
        unclear.append("cad")
        reasons["cad"] = "folder named cad or drawings has files and no CAD model: %s" % ", ".join(weak["cad"])
    if counts["harness"] == 0 and weak["harness"]:
        unclear.append("harness")
        reasons["harness"] = (
            "folder named harness or harnesses has files and no harness file: %s" % ", ".join(weak["harness"])
        )
    proposed = [name for name in STORES if counts[name]]
    if not proposed and not unclear:
        unclear = list(STORES)
        reasons = {name: "nothing in the repo matched this store" for name in STORES}
    return {"counts": counts, "proposed": proposed, "unclear": unclear, "reasons": reasons}


def os_walk(root):
    import os
    return os.walk(root)


def profile_path(root):
    return Path(root).resolve() / PROFILE_NAME


def read_profile(root):
    path = profile_path(root)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    stores = data.get("stores") if isinstance(data, dict) else None
    if not isinstance(stores, list):
        return None
    return [str(item) for item in stores]


def read_raw(root):
    path = profile_path(root)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def write_profile(root, stores):
    path = profile_path(root)
    payload = read_raw(root)  # keep other answers (branch mode)
    payload["version"] = 1
    payload["stores"] = list(stores)
    _write(path, payload)
    return path


def _write(path, payload):
    order = ["version", "stores", "branch_mode", "integration_branch", "base_branch", "sweep_trigger",
             "branch_owners", "shared_files", "auto_update", "autopilot"]
    ordered = {k: payload[k] for k in order if k in payload}
    ordered.update({k: v for k, v in payload.items() if k not in ordered})
    path.write_text(json.dumps(ordered, indent=2) + "\n", encoding="utf-8")


def read_branch_mode(root):
    """(mode, integration_branch, base_branch) from the saved profile, or (None, None, None)."""
    data = read_raw(root)
    mode = data.get("branch_mode")
    if mode not in BRANCH_MODES:
        return None, None, None
    return mode, data.get("integration_branch") or None, data.get("base_branch") or None


def cmd_branch_mode(root, mode, branch, base, replace):
    saved = read_branch_mode(root)
    if mode is None:
        if saved[0] is None:
            if not in_git(root):
                print("branch mode: not chosen yet; this is a plain folder with no git: save it with "
                      "--mode no-git (no question; state-init step 1c)")
                return 2
            print("branch mode: not chosen yet; ask the owner once (state-init step 1c; integration is the "
                  "starred default, D-2026-12-19-default-integration), then save it")
            return 2
        line = "branch mode: %s" % saved[0]
        if saved[0] == "integration":
            line += " (integration branch %s)" % saved[1]
        if saved[2]:
            line += ", base %s" % saved[2]
        print(line)
        return 0
    if mode not in BRANCH_MODES:
        print("unknown mode %s (use %s)" % (mode, ", ".join(BRANCH_MODES)), file=sys.stderr)
        return 2
    if mode == "integration" and not branch:
        print("integration mode needs --branch <integration branch name>", file=sys.stderr)
        return 2
    if mode == "short-lived" and branch:
        print("short-lived mode takes no --branch", file=sys.stderr)
        return 2
    if mode == "no-git":
        if branch or base:
            print("no-git mode takes no --branch or --base", file=sys.stderr)
            return 2
        if in_git(root):
            print("this folder is in a git repo; use integration or short-lived", file=sys.stderr)
            return 2
    wanted = (mode, branch or None, base or None)
    if saved[0] is not None and saved != wanted and not replace:
        print("saved branch mode stays (%s); pass --replace to change it" % saved[0], file=sys.stderr)
        return 3
    if saved == wanted:
        print("saved branch mode already matches")
        return 0
    data = read_raw(root)
    data.setdefault("version", 1)
    for key in ("branch_mode", "integration_branch", "base_branch"):
        data.pop(key, None)
    data["branch_mode"] = mode
    if branch:
        data["integration_branch"] = branch
    if base:
        data["base_branch"] = base
    _write(profile_path(root), data)
    print("wrote %s branch mode %s" % (PROFILE_NAME, mode))
    if mode != "no-git":
        cmd_cleanup(root, argparse.Namespace(default=True, owners=None, trigger=None))
    return 0


def _run_text(cmd, cwd):
    try:
        proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def default_owners(root):
    """git config workstation.branchOwners (repo or global) plus the account gh is signed in as; lower case."""
    found = []
    for line in _run_text(["git", "config", "--get-all", "workstation.branchOwners"], root).splitlines():
        found += [x.strip().lower() for x in line.replace(";", ",").split(",") if x.strip()]
    login = _run_text(["gh", "api", "user", "--jq", ".login"], root).strip().lower()
    if login:
        found.append(login)
    return sorted(set(found))


CLEANUP_BY_MODE = {
    "short-lived": "merged branches of these accounts are deleted, local and on GitHub, by the agents and the "
                   "branch-sweep hook",
    "integration": "the integration branch is never deleted; merged side branches of these accounts and old "
                   "worktrees are swept",
}


def cmd_cleanup(root, args):
    mode = read_branch_mode(root)[0]
    data = read_raw(root)
    if mode == "no-git" or (mode is None and not in_git(root)):
        print("branch clean-up: not used (no git)")
        return 0
    has = "sweep_trigger" in data and "branch_owners" in data
    if not (args.default or args.owners is not None or args.trigger is not None):
        if not has:
            print("branch clean-up: not set up yet; run `%s cleanup --repo \"%s\" --default` on a branch "
                  "(state-init step 1c, no question)" % (SELF_CMD, root))
            return 2
        print("branch clean-up: on; starts when more than %s merged branches are waiting; owners %s" % (
            data["sweep_trigger"], ", ".join(data["branch_owners"]) or "the signed-in gh account"))
        if data.get("branch_sweep") is False:
            print("  branch-sweep hook turned off in this repo (branch_sweep false)")
        if mode in CLEANUP_BY_MODE:
            print("  %s mode: %s" % (mode, CLEANUP_BY_MODE[mode]))
        return 0
    new = dict(data)
    if args.trigger is not None:
        if args.trigger < 0:
            print("--trigger must be 0 or more", file=sys.stderr)
            return 2
        new["sweep_trigger"] = args.trigger
    new.setdefault("sweep_trigger", 2)
    if args.owners is not None:
        new["branch_owners"] = sorted({x.strip().lower() for x in args.owners.split(",") if x.strip()})
    elif "branch_owners" not in new:
        new["branch_owners"] = default_owners(root)
    if new == data:
        print("saved branch clean-up options already match")
        return 0
    new.setdefault("version", 1)
    _write(profile_path(root), new)
    print("wrote %s branch clean-up: starts when more than %s merged branches are waiting; owners %s" % (
        PROFILE_NAME, new["sweep_trigger"], ", ".join(new["branch_owners"]) or
        "none found yet (the hook uses the signed-in gh account)"))
    return 0


def parse_stores(text):
    items = [part.strip().lower() for part in text.split(",") if part.strip()]
    bad = [item for item in items if item not in STORES]
    if bad:
        raise ValueError("unknown store %s (use %s)" % (", ".join(bad), ", ".join(STORES)))
    # One copy, in the fixed order, so two saves of the same answers match byte for byte.
    return [name for name in STORES if name in set(items)]


def cmd_scan(root):
    found = scan_tree(root)
    saved = read_profile(root)
    print("repo: %s" % Path(root).resolve())
    print("proposal:")
    for name in STORES:
        mark = "yes" if name in found["proposed"] else "no"
        print("  %s: %s (%d)" % (name, mark, found["counts"][name]))
    if found["unclear"]:
        print("unclear: %s" % ", ".join(found["unclear"]))
        for name in found["unclear"]:
            print("  ask: %s — %s" % (name, found["reasons"].get(name, "unclear")))
    else:
        print("unclear: none")
    mode = read_branch_mode(root)[0]
    print("branch mode: %s" % (mode or "not chosen yet (ask once, state-init step 1c)"))
    if saved is not None:
        print("saved: %s stores %s" % (PROFILE_NAME, ", ".join(saved) or "(none)"))
        print("rerun uses the saved profile; scan does not overwrite it")
        return 0
    if found["unclear"]:
        print("no profile saved; ask only the unclear items, then save")
        return 2
    print("clear proposal: %s" % ", ".join(found["proposed"]))
    print("save it with: %s save --repo \"%s\" --stores %s" % (SELF_CMD, root, ",".join(found["proposed"])))
    return 0


def cmd_save(root, stores, replace):
    chosen = parse_stores(stores)
    saved = read_profile(root)
    if saved is not None and saved != chosen and not replace:
        print(
            "saved profile stays (%s); pass --replace to change it" % ", ".join(saved),
            file=sys.stderr,
        )
        return 3
    if saved == chosen:
        print("saved profile already matches")
        return 0
    path = write_profile(root, chosen)
    print("wrote %s stores %s" % (path.name, ", ".join(chosen) or "(none)"))
    return 0


AUTOPILOT_RUNGS = (0, 1, 2, 3)
AUTOPILOT_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "autopilot-profile.json"


def autopilot_default():
    """The shipped default autopilot block (templates/autopilot-profile.json)."""
    return json.loads(AUTOPILOT_TEMPLATE.read_text(encoding="utf-8"))


AUTOPILOT_LABELS = list(autopilot_default()["labels"])


def detect_checks(root):
    """Test and type-check commands the repo itself names. Only what is written down; never a guess."""
    root = Path(root).resolve()
    found = {}
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}
        except ValueError:
            scripts = {}
        runner = "pnpm" if (root / "pnpm-lock.yaml").is_file() else "yarn" if (root / "yarn.lock").is_file() else "npm run"
        if "test" in scripts:
            found["test"] = "%s test" % ("npm" if runner == "npm run" else runner)
        for name in ("typecheck", "type-check", "tsc", "lint"):
            if name in scripts:
                found["typecheck"] = "%s %s" % (runner, name)
                break
    if "test" not in found:
        pyproject = root / "pyproject.toml"
        text = pyproject.read_text(encoding="utf-8", errors="ignore") if pyproject.is_file() else ""
        if "[tool.pytest" in text or (root / "pytest.ini").is_file() or (root / "tests").is_dir() and any(
                (root / "tests").glob("test_*.py")):
            found["test"] = "python -m pytest -q"
    return found


def read_autopilot(root):
    """The saved autopilot block (D-2026-12-14-autopilot-skills), or None."""
    block = read_raw(root).get("autopilot")
    return block if isinstance(block, dict) else None


def shared_files_off(root):
    """True when this repo's profile says it keeps no copies of the shared files. root = the folder of its profile."""
    return str(read_raw(root).get("shared_files", "")).lower() == "off"


def cmd_shared_files(root, args):
    if args.on and args.off:
        print("choose --on or --off", file=sys.stderr)
        return 2
    if args.on or args.off:
        data = read_raw(root)
        if not data and profile_path(root).is_file():
            print("%s is not valid JSON; nothing changed" % PROFILE_NAME, file=sys.stderr)
            return 1
        data.setdefault("version", 1)
        if args.off:
            data["shared_files"] = "off"
            for key in ("template_id", "template_refresh_deferred", "auto_update"):  # they describe copies it no longer keeps
                data.pop(key, None)
        else:
            data.pop("shared_files", None)
        _write(profile_path(root), data)
    if shared_files_off(root):
        print("shared files: off; this repo keeps none, so none are copied in, reported missing or updated")
    else:
        print("shared files: on; this repo keeps copies of the shared files (state-init)")
    return 0


def cmd_autopilot(root, args):
    saved = read_autopilot(root)
    fields = {"test": args.test, "typecheck": args.typecheck, "ui": args.ui}
    given = {k: v for k, v in fields.items() if v}
    if args.rung is None and not given and not args.default:
        if saved is None:
            print("autopilot: not set up yet; run `%s autopilot --repo \"%s\" --default` on a branch (state-init step 1d)" % (SELF_CMD, root))
            return 2
        print("autopilot: trust rung %s, tracker %s, specs in %s" % (
            saved.get("trust_rung"), saved.get("tracker"), saved.get("spec_home")))
        for key in ("test", "typecheck", "ui"):
            print("  %s: %s" % (key, saved.get(key) or "none"))
        return 0
    if args.rung is not None and args.rung not in AUTOPILOT_RUNGS:
        print("rung must be one of %s" % ", ".join(str(r) for r in AUTOPILOT_RUNGS), file=sys.stderr)
        return 2
    block = dict(saved or {})
    for key, value in autopilot_default().items():
        if key not in block or (block[key] is None and value is not None):
            block[key] = value
    if args.default:
        for key, value in detect_checks(root).items():
            if not block.get(key):
                block[key] = value
    if args.rung is not None:
        block["trust_rung"] = args.rung
    block.update(given)
    if saved == block:
        print("saved autopilot block already matches")
        return 0
    data = read_raw(root)
    data.setdefault("version", 1)
    data["autopilot"] = block
    _write(profile_path(root), data)
    print("wrote %s autopilot block (trust rung %s)" % (PROFILE_NAME, block["trust_rung"]))
    for key in ("test", "typecheck", "ui"):
        print("  %s: %s" % (key, block.get(key) or "none"))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Propose and save what a repo stores.")
    parser.add_argument("command", choices=("scan", "save", "branch-mode", "autopilot", "cleanup", "shared-files"))
    parser.add_argument("--repo", default=".", help="repo root (default: the current directory)")
    parser.add_argument("--stores", help="comma list: code,cad,docs,harness")
    parser.add_argument("--replace", action="store_true", help="overwrite a saved profile")
    parser.add_argument("--mode", help="branch-mode: integration, short-lived or no-git")
    parser.add_argument("--branch", help="branch-mode integration: the integration branch name")
    parser.add_argument("--base", help="branch-mode: the base (trunk) branch PRs go into")
    parser.add_argument("--rung", type=int, help="autopilot: trust rung 0-3 (0 plan, 1 PR, 2 merge when green, 3 batch)")
    parser.add_argument("--test", help="autopilot: the repo's test command")
    parser.add_argument("--typecheck", help="autopilot: the repo's type or lint check command")
    parser.add_argument("--ui", help="autopilot: the command that drives and checks the UI or rendered output")
    parser.add_argument("--default", action="store_true",
                        help="autopilot / cleanup: add the shipped default block and what the repo names")
    parser.add_argument("--owners", help="cleanup: comma list of GitHub accounts whose merged branches may be deleted")
    parser.add_argument("--trigger", type=int,
                        help="cleanup: delete merged branches once more than this many are waiting (default 2)")
    parser.add_argument("--off", action="store_true", help="shared-files: this repo keeps no copies of the shared files")
    parser.add_argument("--on", action="store_true", help="shared-files: this repo keeps copies again")
    args = parser.parse_args(argv)
    root = Path(args.repo)
    if not root.is_dir():
        print("not a directory: %s" % root, file=sys.stderr)
        return 2
    if args.command == "scan":
        return cmd_scan(root)
    if args.command == "autopilot":
        return cmd_autopilot(root, args)
    if args.command == "cleanup":
        return cmd_cleanup(root, args)
    if args.command == "shared-files":
        return cmd_shared_files(root, args)
    if args.command == "branch-mode":
        return cmd_branch_mode(root, args.mode, args.branch, args.base, args.replace)
    if not args.stores and args.stores != "":
        print("save needs --stores", file=sys.stderr)
        return 2
    try:
        return cmd_save(root, args.stores or "", args.replace)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
