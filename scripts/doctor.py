#!/usr/bin/env python3
"""doctor: one read-only table of "am I current?" for the three layers (D-2026-12-14-two-markers).

    python scripts/doctor.py [--repo DIR]      (repo defaults to the current folder)

  Plugin      this copy's folder/commit, and the latest main on GitHub (skipped when offline)
  Repo files  plugin TEMPLATE-ID vs the repo's template_id, then SAME/BEHIND/EDITED/MISSING per template copy
  Autopilot   the repo-profile.json autopilot block the plugin ships (D-2026-12-14-autopilot-default)
  PC setup    plugin SETUP-ID vs %LOCALAPPDATA%\\Workstation\\setup-id.json (Windows PCs only)
  Paste texts plugin PASTE-ID.json vs %LOCALAPPDATA%\\Workstation\\paste-ack.json (same PCs; D-2026-12-17-paste-prompt)
  State       state_lint.py for the repo
  Doc paths   file names in the repo's agent docs that point at missing files (check_doc_paths.py)

Prints one line per check and ends with "Up to date" or "Fix with: ...". Changes nothing. Exit 0 either way
(this is a report); `--strict` exits 1 when anything is behind.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WS / "scripts"))
sys.path.insert(0, str(WS / "scripts" / "state"))
sys.path.insert(0, str(WS / "skills" / "git-checker"))
import auto_update  # noqa: E402
import check_doc_paths  # noqa: E402
import markers  # noqa: E402
import repo_profile  # noqa: E402
import state_paths  # noqa: E402
import template_drift as td  # noqa: E402

REMOTE = "https://github.com/living-relation/workstation"


def latest_main() -> str:
    try:
        out = subprocess.run(["git", "ls-remote", REMOTE, "refs/heads/main"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=15).stdout.split()
        return out[0] if out else ""
    except Exception:
        return ""


def plugin_copy() -> str:
    """Short commit of this copy: the .git head when it is a clone, else the cache folder name (the version)."""
    head = WS / ".git"
    if head.exists():
        try:
            return subprocess.run(["git", "-C", str(WS), "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=10).stdout.strip()
        except Exception:
            pass
    return WS.name


def run(repo: Path) -> tuple[list[tuple[str, str, str]], list[str]]:
    rows: list[tuple[str, str, str]] = []
    fixes: list[str] = []
    top_level = state_paths._git(repo, "rev-parse", "--show-toplevel")
    if top_level:
        repo = Path(top_level).resolve()  # run from a subfolder: still check the whole repo
    mine, top = plugin_copy(), latest_main()
    if not top:
        rows.append(("--", "Plugin", "copy %s; latest main not checked (offline?)" % mine[:12]))
    elif mine[:12] == top[:12] or mine in (top[:12],) or top.startswith(mine[:12]):
        rows.append(("OK", "Plugin", "copy %s is the latest main" % mine[:12]))
    elif len(mine) < 12 or not all(c in "0123456789abcdef" for c in mine[:12]):
        rows.append(("--", "Plugin", "copy %s (cache folder); latest main %s" % (mine, top[:12])))
    else:
        rows.append(("BEHIND", "Plugin", "copy %s, latest main %s" % (mine[:12], top[:12])))
        fixes.append("Plugin: updates by itself (claude.ai sync, or the plugin-autoupdate hook at the next session start on a PC); now: `claude plugin update workstation-core@workstation-plugins`, then /reload-plugins.")

    status, want, have = markers.repo_status(repo, WS)
    if repo == WS.resolve():
        status = "NO-PROFILE"  # the plugin repo is the source of the templates, not a copy of them
    if status == "NO-PROFILE":
        rows.append(("--", "Repo files", "no repo-profile.json here (state-init not run, or not a repo)"))
    elif status == "SAME":
        rows.append(("OK", "Repo files", "template_id %s matches the plugin" % have))
    else:
        rows.append(("BEHIND", "Repo files", "%s (plugin %s, repo %s)" % (
            "not stamped" if status == "UNSTAMPED" else "behind", want, have or "none")))
        fixes.append("Repo files: run the state-init refresh in this repo (branch + PR), then `python \"%s\" stamp-repo --repo .`." % (WS / "scripts" / "markers.py"))
    if status != "NO-PROFILE":
        for st, name, found in td.drift(repo):
            if st == "BEHIND":
                rows.append(("BEHIND", "  copy", "%s <- %s" % (found, name)))
            elif st == "EDITED":
                rows.append(("EDITED", "  copy", "%s: changed in this repo, the refresh keeps it (%s)" % (found, name)))
    if status != "NO-PROFILE":
        block = repo_profile.read_autopilot(markers.profile_file(repo).parent)  # the state folder's profile
        if block is None:
            rows.append(("MISSING", "Autopilot", "no autopilot block in repo-profile.json"))
            home = markers.profile_file(repo).parent
            where = "." if home == repo else home.relative_to(repo).as_posix()
            fixes.append("Autopilot: on a branch, `python \"%s\" autopilot --repo %s --default`, then PR." % (WS / "scripts" / "repo_profile.py", where))
        else:
            rows.append(("OK", "Autopilot", "trust rung %s, test: %s" % (block.get("trust_rung"), block.get("test") or "none (rung 0-1 only)")))
    local = os.environ.get("LOCALAPPDATA")
    if local and (Path(local) / "Workstation" / "workstation.json").is_file():
        stamp = json.loads((Path(local) / "Workstation" / "setup-id.json").read_text(encoding="utf-8")) \
            if (Path(local) / "Workstation" / "setup-id.json").is_file() else {}
        want_s, have_s = markers.committed(WS, markers.SETUP_FILE), str(stamp.get("setup_id", ""))
        if want_s and want_s == have_s:
            rows.append(("OK", "PC setup", "setup_id %s matches the plugin" % have_s))
        elif want_s and markers.setup_status(have_s) == "NEWER":
            rows.append(("OK", "PC setup", "setup_id %s is newer than this plugin copy (%s)" % (have_s, want_s)))
        else:
            rows.append(("BEHIND", "PC setup", "plugin %s, this PC %s" % (want_s, have_s or "none")))
            fixes.append("PC setup: re-run it with the same parts (install.ps1 -Unattended, workstation-core:pc-setup skill step 0; by itself where automatic updates are on, else on the user's word), or double-click the Workstation setup shortcut. No clone needed. Once per PC.")
    else:
        rows.append(("--", "PC setup", "not a Windows PC with a Workstation folder (cloud session, or install never run)"))
    if local and (Path(local) / "Workstation" / "workstation.json").is_file():
        st = markers.paste_status(Path(local) / "Workstation", WS)
        if not st["behind"]:
            rows.append(("OK", "Paste texts", "all %d confirmed at the current text" % len(st["texts"])))
        else:
            detail = ", ".join("%s (%s)" % (n, s.lower()) for n, _, s in st["texts"] if s != "OK")
            if st["snoozed_until"]:
                detail += "; reminder snoozed until %s" % st["snoozed_until"]
            rows.append(("BEHIND", "Paste texts", detail))
            fixes.append("Paste texts: `powershell -NoProfile -ExecutionPolicy Bypass -File \"%s\" -Only %s` opens each one "
                         "and asks after each whether it was pasted (or `-Ack <names>` if already pasted on another PC or "
                         "account). Every Claude Code project and every cloud environment needs the same text."
                         % (WS / "scripts" / "paste-instructions.ps1", ",".join(st["behind"])))
    if status != "NO-PROFILE":  # D-2026-12-24-auto-update-switch: report only
        got = auto_update.choice(repo)
        rows.append(("--", "Updates", "automatic workstation updates are %s for this repo%s%s; switch with auto_update.py on|off" % (
            "on" if got == "on" else "off", "" if got else " (not chosen yet)",
            ", but not allowed on this PC yet" if got == "on" and auto_update.has_setup() and not auto_update.allowed_here() else "")))
    am = WS / "scripts" / "automode_entries.py"
    if am.is_file():  # D-2026-12-19-automode-entries: report only; written only on the owner's yes
        r = subprocess.run([sys.executable, "-X", "utf8", str(am), "check"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30)
        if r.returncode == 0:
            rows.append(("OK", "Auto mode", "entries present in this PC's Claude settings"))
        elif r.returncode == 1:
            rows.append(("--", "Auto mode", r.stdout.strip() + " (optional; pc-setup offers them, owner's yes only)"))
    lint = WS / "scripts" / "state" / "state_lint.py"
    if lint.is_file() and state_paths.repo_migrated(state_paths.state_dir(repo)):
        r = subprocess.run([sys.executable, "-X", "utf8", str(lint), "--repo", str(repo)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=60)
        rows.append(("OK" if r.returncode == 0 else "FAIL", "State", "state_lint " + ("passes" if r.returncode == 0 else "reports problems; run it for details")))
        if r.returncode != 0:
            fixes.append("State: run `python \"%s\" --repo .` and fix what it prints." % lint)
    if status != "NO-PROFILE" or (repo / "AGENTS.md").is_file():  # D-2026-12-22-doc-paths: report only
        misses = check_doc_paths.check(repo)
        if not misses:
            rows.append(("OK", "Doc paths", "every file the agent docs name is there"))
        else:
            for doc, line, ref in misses:
                rows.append(("MISSING", "  doc path", "%s:%d names %s" % (doc, line, ref)))
            fixes.append("Doc paths: fix each name above in the doc (on a branch, PR), or list it in .doc-paths-ignore "
                         "when the doc names it on purpose.")
    return rows, fixes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    rows, fixes = run(Path(a.repo).resolve())
    for st, name, detail in rows:
        print("[%-6s] %-10s %s" % (st, name, detail))
    behind = bool(fixes) or any(r[0] in ("BEHIND", "EDITED") and r[1] == "  copy" for r in rows)
    print("\nUp to date" if not behind else "\nNot up to date. Fix with:")
    for f in fixes:
        print("  - " + f)
    return 1 if (a.strict and behind) else 0


if __name__ == "__main__":
    sys.exit(main())
