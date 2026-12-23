#!/usr/bin/env python3
"""cloud-git-hooks: SessionStart. Switches the workstation git hook pack on in each clone and puts it back when
another tool took git's hooks path over (cloud: D-2026-12-22-cloud-git-hooks; PCs and the take-over repair:
D-2026-12-23-git-checks-on-pcs). Claude Code runs it through hooks/run-py.sh, Cursor with python.

    python hooks/cloud-git-hooks.py              < SessionStart payload   (the hook)
    python hooks/cloud-git-hooks.py run <dir>    (one pass on <dir> only; for tests and by hand)

A fresh clone has no core.hooksPath, so the pack's pre-commit (state lint, source-of-truth check, secret scan)
never ran there. The hook does, every session:

  1. Where it runs: cloud sessions (CLAUDE_CODE_REMOTE is "true") and PCs set up with this plugin (the folder
     %LOCALAPPDATA%\\Workstation is there). Anywhere else it is silent.
  2. Repos: the session's repo, or, when the session folder is not a repo, every git repo one folder below it (and on
     a PC below its active/ folder). On a PC also every clone in the Projects root and its active/ folder, so a
     take-over in one repo is repaired by the next session in any repo; a clone that is already right costs one file
     read. On a PC only repos that use the state template count (STATE.md or repo-profile.json at the root, or git
     config workstation.stateDir).
  3. Which pack: in the cloud this plugin copy's hooks/git. On a PC the one setup runs from (`clone` in
     setup-id.json: the workstation clone or the package home), whose path stays the same when the plugin updates;
     this copy's only when that one is missing.
  4. core.hooksPath (the value git uses, any scope):
       - that pack: nothing;
       - empty, or another or gone copy of this plugin's pack: set to the pack;
       - in a repo that uses the state template also: the repo's own .githooks or .git/hooks, a .../hooks/git folder
         that is not there (a moved clone, or Cursor's broken join <repo>/C:/.../hooks/git), and Cursor's hook
         dispatcher (~/.cursor/agent-hooks/<id>, which a Cursor worker session leaves behind and Cursor has no
         setting for): set to the pack;
       - anything else (husky, another tool): left alone.
     Nothing that ran before is dropped: workstation.chainHooksPath gets the repo's .githooks, or the folder Cursor's
     dispatcher had saved as the original, and workstation.toolHooksPath gets the dispatcher; the pack runs both.
     The path is written last, so a run cut short never leaves the pack on without them.
  5. gitleaks, cloud only: when none is found (the repo's .tools, this copy's .tools, PATH), it downloads the version
     pinned in this copy's .gitleaks-version to ~/.local/bin/gitleaks (on PATH in cloud sessions), checked against
     the sha256 pinned in scripts/fetch-gitleaks.sh. A failed download only prints a note; the pack then skips the
     scan. On a PC setup.ps1 puts gitleaks in the clone.

Prints one line for the agent when it changed something or the download failed; silent otherwise. Never fails the
session: any error is exit 0. Off switch for the owner only: WORKSTATION_CLOUD_HOOKS=off, or
`git config workstation.cloudHooks off` in a repo (both also on a PC).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
PACK = PLUGIN_ROOT / "hooks" / "git"
PLUGIN_NAME = "workstation-core"
DISPATCHER_NOTE = ".cursor-original-hooks-path"  # Cursor's dispatcher keeps the hooks path it replaced in this file
GIT_TIMEOUT = 15
DOWNLOAD_TIMEOUT = 25


def _git(repo: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _norm(p: str | Path) -> str:
    return str(p).replace("\\", "/").rstrip("/")


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return _norm(a) == _norm(b)


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))  # Windows PowerShell 5.1 writes a BOM
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _is_dir(p: Path) -> bool:
    try:
        return p.is_dir()
    except OSError:
        return False


def pc_folder() -> Path | None:
    """%LOCALAPPDATA%\\Workstation on a PC where setup ran, else None (cloud, WSL, a PC without setup)."""
    base = os.environ.get("LOCALAPPDATA", "").strip()
    folder = Path(base) / "Workstation" if base else None
    return folder if folder and _is_dir(folder) else None


def pack_for(folder: Path | None) -> Path:
    """The pack to point clones at: on a PC the one setup runs from, else this copy's."""
    clone = str(_json(folder / "setup-id.json").get("clone") or "").strip() if folder else ""
    if clone:
        root = Path(clone)
        if (root / "hooks" / "git" / "pre-commit").is_file() and \
                _json(root / ".claude-plugin" / "plugin.json").get("name") == PLUGIN_NAME:
            return root / "hooks" / "git"
    return PACK


def is_dispatcher(value: str | Path) -> bool:
    """Cursor's agent-hooks folder, or any folder with the note its dispatcher leaves."""
    if "/.cursor/agent-hooks/" in _norm(value) + "/":
        return True
    try:
        return (Path(value) / DISPATCHER_NOTE).is_file()
    except OSError:
        return False


def is_broken_pack(value: str) -> bool:
    """A path to a hook pack that is not there: a moved clone, or Cursor's join of a repo and a full Windows path."""
    v = _norm(value)
    return v.endswith("/hooks/git") and not _is_dir(Path(v))


def is_old_plugin_pack(value: str) -> bool:
    """A hooks path that points at a copy of this plugin's pack other than the running one."""
    v = _norm(value)
    if not v.endswith("/hooks/git"):
        return False
    root = Path(v).parent.parent
    manifest = root / ".claude-plugin" / "plugin.json"
    try:  # a folder we may not read (another user's home) raises PermissionError on is_file/exists
        if manifest.is_file():
            try:
                return json.loads(manifest.read_text(encoding="utf-8")).get("name") == PLUGIN_NAME
            except (OSError, ValueError):
                return False
        gone = not Path(v).exists()
    except OSError:
        gone = False
    if root.name.split("~")[0] == PLUGIN_NAME:
        return True
    return gone and "/.claude/plugins/" in v + "/"


def uses_template(repo: Path) -> bool:
    """The repo keeps the state template: STATE.md or repo-profile.json at its root, or a state folder setting."""
    return ((repo / "STATE.md").is_file() or (repo / "repo-profile.json").is_file()
            or bool(_git(repo, "config", "--get", "workstation.stateDir")[1]))


def needs_a_look(repo: Path, pack: Path) -> bool:
    """Cheap test for the pass over all clones (no git started): False when the clone's own config already names the
    pack, or the repo does not use the state template."""
    try:
        text = (repo / ".git" / "config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    found = re.findall(r'^\s*hookspath\s*=\s*"?([^"\r\n]*?)"?\s*$', text, re.I | re.M)
    if found and _norm(found[-1].replace("\\\\", "/")).lower() == _norm(pack).lower():
        return False
    return (repo / "STATE.md").is_file() or (repo / "repo-profile.json").is_file() or "statedir" in text.lower()


def project_clones(folder: Path, pack: Path) -> list[Path]:
    """The clones in the Projects root and its active/ folder that may need a change."""
    root = os.environ.get("WORKSTATION_PROJECTS_ROOT", "").strip() or \
        str(_json(folder / "workstation.json").get("projectsRoot") or "").strip()
    out = []
    for parent in ([Path(root), Path(root) / "active"] if root else []):
        try:
            children = sorted(parent.iterdir())
        except OSError:
            continue
        out += [c for c in children if _is_dir(c / ".git") and needs_a_look(c, pack)]
    return out


def find_repos(start: Path) -> list[Path]:
    rc, top = _git(start, "rev-parse", "--show-toplevel")
    if rc == 0 and top:
        return [Path(top)]
    out = []
    try:
        children = sorted(start.iterdir())
    except OSError:
        return out
    for child in children:
        if child.is_dir() and not child.name.startswith(".") and (child / ".git").exists():
            rc, top = _git(child, "rev-parse", "--show-toplevel")
            if rc == 0 and top and _same(Path(top), child):
                out.append(child)
    return out


def original_hooks(repo: Path, dispatcher: Path) -> str:
    """The hooks folder Cursor's dispatcher replaced, when the repo still needs it: not a pack, not .git/hooks."""
    try:
        value = (dispatcher / DISPATCHER_NOTE).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if not value:
        return ""
    folder = Path(value) if os.path.isabs(value) else repo / value
    if not _is_dir(folder) or _norm(folder).endswith("/hooks/git") or is_dispatcher(folder) \
            or _same(folder, own_git_hooks(repo)):
        return ""
    return folder.as_posix()


def own_git_hooks(repo: Path) -> Path:
    rc, common = _git(repo, "rev-parse", "--git-common-dir")
    folder = Path(common) if rc == 0 and common else Path(".git")
    return (folder if folder.is_absolute() else repo / folder) / "hooks"


def wire_repo(repo: Path, pack: Path = PACK, pc: bool = False) -> str | None:
    """Points the repo's hooks path at the pack when it may. Returns a note, or None when nothing changed."""
    if _git(repo, "config", "--get", "workstation.cloudHooks")[1].lower() == "off":
        return None
    template = uses_template(repo)
    if pc and not template:
        return None
    current = _git(repo, "config", "--get", "core.hooksPath")[1]
    why, tool = "", None
    if current:
        if os.name != "nt" and re.match(r"[A-Za-z]:[\\/]", current):
            return None  # a Windows clone seen from Linux (WSL): its path is right for Windows
        cur = Path(current) if os.path.isabs(current) else repo / current
        if _same(cur, pack):
            return None
        if template and is_dispatcher(current):
            why, tool = " (Cursor had taken it over)", cur
        elif template and (_same(cur, repo / ".githooks") or _same(cur, own_git_hooks(repo))):
            why = " (was the repo's own hooks folder)"
        elif is_old_plugin_pack(str(cur)):
            why = " (was an older plugin copy)"
        elif template and is_broken_pack(str(cur)):
            why = " (was a folder that is not there)"
        else:
            return None

    # What ran before keeps running through the pack. Both keys are written before the path itself.
    chain = _git(repo, "config", "--get", "workstation.chainHooksPath")[1]
    new_chain = chain
    if chain and is_dispatcher(chain):  # chained there by hand: it has its own key now
        tool = tool or (Path(chain) if os.path.isabs(chain) else repo / chain)
        new_chain = ""
    if not new_chain:
        new_chain = ".githooks" if (repo / ".githooks").is_dir() else original_hooks(repo, tool) if tool else ""
    changes = []
    if tool and _is_dir(tool):
        changes.append(("workstation.toolHooksPath", tool.as_posix()))
    if new_chain != chain:
        changes.append(("workstation.chainHooksPath", new_chain))
    changes.append(("core.hooksPath", pack.as_posix()))
    for key, value in changes:
        args = [key, value] if value else ["--unset-all", key]
        if _git(repo, "config", "--local", *args)[0] != 0:
            return f"{repo.name}: could not set {key} (git config failed)"
    if not _same(Path(_git(repo, "config", "--get", "core.hooksPath")[1] or "."), pack):
        # A worktree with its own config file wins over the clone's.
        _git(repo, "config", "--worktree", "core.hooksPath", pack.as_posix())
    note = f"{repo.name}: hooks path set to the workstation-core hook pack{why}"
    if new_chain and new_chain != chain:
        note += f"; its {new_chain if new_chain == '.githooks' else 'earlier hooks'} run through the pack"
    if tool and _is_dir(tool):
        note += "; Cursor's own hook still runs"
    return note


def gitleaks_found(repos: list[Path]) -> bool:
    places = [PLUGIN_ROOT / ".tools"] + [r / ".tools" for r in repos]
    for d in places:
        for name in ("gitleaks", "gitleaks.exe"):
            f = d / name
            if f.is_file() and os.access(f, os.X_OK):
                return True
    return shutil.which("gitleaks") is not None


def pinned_gitleaks() -> tuple[str, str] | None:
    """(version, sha256 of the linux x64 tarball), both read from this copy; None when either is missing."""
    try:
        version = (PLUGIN_ROOT / ".gitleaks-version").read_text(encoding="utf-8").strip()
        script = (PLUGIN_ROOT / "scripts" / "fetch-gitleaks.sh").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^SHA=([0-9a-f]{64})\s+#\s*gitleaks_([0-9.]+)_linux_x64", script, re.M)
    if not version or not m or m.group(2) != version:
        return None
    return version, m.group(1)


def fetch_gitleaks(dest_dir: Path) -> str:
    """Downloads the pinned gitleaks into dest_dir. Returns '' on success, else a short reason."""
    pin = pinned_gitleaks()
    if not pin:
        return "no matching version and sha256 pin in this plugin copy"
    version, sha = pin
    url = (f"https://github.com/gitleaks/gitleaks/releases/download/v{version}/"
           f"gitleaks_{version}_linux_x64.tar.gz")
    curl = shutil.which("curl")
    if not curl:
        return "curl is missing"
    try:
        p = subprocess.run([curl, "-fsSL", "--max-time", str(DOWNLOAD_TIMEOUT), url], capture_output=True,
                           timeout=DOWNLOAD_TIMEOUT + 5)
    except (OSError, subprocess.SubprocessError) as e:
        return f"download failed ({type(e).__name__})"
    if p.returncode != 0 or not p.stdout:
        return f"download failed (curl exit {p.returncode})"
    if hashlib.sha256(p.stdout).hexdigest() != sha:
        return "download did not match the pinned sha256"
    try:
        with tarfile.open(fileobj=io.BytesIO(p.stdout), mode="r:gz") as tar:
            member = tar.getmember("gitleaks")
            data = tar.extractfile(member).read()  # type: ignore[union-attr]
        dest_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dest_dir, prefix=".gitleaks-")
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest_dir / "gitleaks")
    except (OSError, KeyError, tarfile.TarError) as e:
        return f"could not unpack ({type(e).__name__})"
    return ""


def run(start: Path, everywhere: bool = False) -> list[str]:
    cloud = os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"
    folder = None if cloud else pc_folder()
    pack = pack_for(folder)
    repos = find_repos(start)
    if folder and not (start / ".git").exists() and _is_dir(start / "active"):
        repos += [r for r in find_repos(start / "active") if r not in repos]
    if folder and everywhere:
        seen = {os.path.normcase(str(r)) for r in repos}
        repos += [r for r in project_clones(folder, pack) if os.path.normcase(str(r)) not in seen
                  and _git(r, "rev-parse", "--git-dir")[0] == 0]
    if not repos:
        return []
    notes = [n for n in (wire_repo(r, pack, pc=folder is not None) for r in repos) if n]
    if folder is None and os.environ.get("WORKSTATION_CLOUD_HOOKS_FETCH", "on").lower() != "off" \
            and not gitleaks_found(repos):
        dest = Path(os.environ.get("WORKSTATION_CLOUD_GITLEAKS_DIR") or Path.home() / ".local" / "bin")
        why = fetch_gitleaks(dest)
        if why:
            notes.append(f"gitleaks not installed ({why}): the pack skips its secret scan, and a repo .githooks "
                         "that needs gitleaks blocks commits; run scripts/fetch-gitleaks.sh in the repo")
        else:
            notes.append(f"gitleaks installed to {dest} for the secret scan")
    return notes


def session_folder(payload: dict) -> Path:
    roots = payload.get("workspace_roots")  # Cursor
    first = roots[0] if isinstance(roots, list) and roots else ""
    if os.name == "nt" and re.match(r"/[A-Za-z]:", str(first)):
        first = str(first)[1:]
    return Path(payload.get("cwd") or first or os.getcwd())


def main(argv: list[str]) -> int:
    try:
        if os.environ.get("WORKSTATION_CLOUD_HOOKS", "").lower() == "off":
            return 0
        payload: dict = {}
        cloud = os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"
        if len(argv) >= 3 and argv[1] == "run":
            notes = run(Path(argv[2]).resolve())
        else:
            if not cloud and pc_folder() is None:
                return 0
            try:
                payload = json.loads(sys.stdin.read() or "{}")
            except ValueError:
                payload = {}
            payload = payload if isinstance(payload, dict) else {}
            notes = run(session_folder(payload), everywhere=True)
        if notes:
            text = ("Cloud git hooks" if cloud else "Git hooks") + " (workstation-core): " + "; ".join(notes) + "."
            if os.environ.get("CURSOR_VERSION") or "cursor_version" in payload or "conversation_id" in payload:
                text = json.dumps({"additional_context": text})
            print(text)
    except Exception:  # noqa: BLE001 - a session-start hook must never fail the session
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
