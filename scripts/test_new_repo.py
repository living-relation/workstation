"""scripts/new_repo.py: a new repo is born with the full workstation-core layout (D-2026-12-19-new-repo-path)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "new_repo.py"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "hooks"))
import git_safety_guard as guard  # noqa: E402
import new_repo  # noqa: E402

ENV_ID = ["-c", "user.name=t", "-c", "user.email=t@example.com"]


def _new(tmp_path, *extra, desc="A demo <thing> & more", folder="demo"):
    bare = tmp_path / "remote.git"
    if not bare.exists():
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    env = dict(__import__("os").environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    r = subprocess.run([sys.executable, str(SCRIPT), "create", "--owner", "someone", "--name", "demo-repo",
                        "--description", desc, "--remote-url", bare.as_posix(), "--dir", str(tmp_path / folder),
                        "--no-hooks", *(extra or ("--visibility", "private"))], capture_output=True, text=True, env=env, timeout=120)
    return r, bare, tmp_path / folder


def test_new_repo_has_every_role_and_one_starter_commit(tmp_path):
    r, bare, repo = _new(tmp_path)
    assert r.returncode == 0, r.stderr
    assert all(s == "exists" for _, s, _ in new_repo.check_roles(repo))
    # One starter commit on main, pushed; the clone waits on a feature branch.
    log = subprocess.run(["git", "-C", str(bare), "log", "--oneline", "main"], capture_output=True, text=True).stdout
    assert len(log.splitlines()) == 1 and "Start demo-repo" in log
    branch = subprocess.run(["git", "-C", str(repo), "branch", "--show-current"], capture_output=True, text=True)
    assert branch.stdout.strip() == "feat/demo-repo"  # integration is the default (D-2026-12-19-default-integration)
    # Every placeholder filled; HTML-escaped where the file is HTML or SVG.
    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert "{{" not in readme and "A demo &lt;thing&gt; &amp; more" in readme
    assert "someone/demo-repo/actions/workflows/state-files-gate.yml/badge.svg" in readme
    for heading in ("## Quick start", "## Features", "## How to use it", "## What's inside", "## Tests",
                    "## Learn more", "SPEC.md", "DECISIONS.md", "GLOSSARY.md"):
        assert heading in readme
    assert "A demo <thing> & more" in (repo / "SPEC.md").read_text(encoding="utf-8")
    assert "&lt;thing&gt;" in (repo / "docs" / "images" / "hero.svg").read_text(encoding="utf-8")
    prof = json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))
    assert prof["autopilot"]["trust_rung"] == 3 and prof["branch_mode"] == "integration"
    assert prof["integration_branch"] == "feat/demo-repo" and prof["base_branch"] == "main"
    assert prof["template_id"] == (ROOT / "TEMPLATE-ID").read_text(encoding="utf-8").strip()
    assert "TASK.md" in (repo / ".gitignore").read_text(encoding="utf-8").split()
    lint = subprocess.run([sys.executable, str(ROOT / "scripts" / "state" / "state_lint.py"), "--repo", str(repo)])
    assert lint.returncode == 0
    drift = subprocess.run([sys.executable, str(ROOT / "skills" / "git-checker" / "template_drift.py"), str(repo)],
                           capture_output=True, text=True).stdout
    assert "BEHIND " not in drift and "EDITED " not in drift
    for name in ("secret-scan.yml", "no-claude-md.yml", "fetch-gitleaks.sh", "check_no_claude_md.py", ".gitleaks.toml"):
        assert "SAME" in next(line for line in drift.splitlines() if name in line), name
    assert ".tools/" in (repo / ".gitignore").read_text(encoding="utf-8").split()
    # The copied no-CLAUDE.md check passes in the new repo.
    assert subprocess.run([sys.executable, "scripts/check_no_claude_md.py"], cwd=repo).returncode == 0
    assert subprocess.run([sys.executable, str(SCRIPT), "check", "--repo", str(repo)]).returncode == 0
    # From here on the guard wants a branch and a pull request for main.
    subprocess.run(["git", "-C", str(repo), *ENV_ID, "switch", "-q", "main"], check=True)
    assert guard.find_git_safety_issue("git commit -m x", cwd=str(repo), shell="bash")[0]
    assert guard.find_git_safety_issue("git push origin main", cwd=str(repo), shell="bash")[0]


def test_short_lived_only_when_asked(tmp_path):
    r, _, repo = _new(tmp_path, "--mode", "short-lived", "--visibility", "private")
    assert r.returncode == 0, r.stderr
    branch = subprocess.run(["git", "-C", str(repo), "branch", "--show-current"], capture_output=True, text=True)
    assert branch.stdout.strip() == "start/first-work"
    prof = json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))
    assert prof["branch_mode"] == "short-lived" and "integration_branch" not in prof


def test_named_integration_branch_and_help(tmp_path):
    r, _, repo = _new(tmp_path, "--integration-branch", "feat/shared", "--visibility", "public")
    assert r.returncode == 0, r.stderr
    assert json.loads((repo / "repo-profile.json").read_text(encoding="utf-8"))["integration_branch"] == "feat/shared"
    help_text = subprocess.run([sys.executable, str(SCRIPT), "create", "--help"], capture_output=True, text=True).stdout
    assert "default integration" in " ".join(help_text.split())


def test_visibility_must_be_asked(tmp_path):
    # D-2026-12-20-ask-visibility: no default; without the owner's answer nothing is created.
    r, bare, repo = _new(tmp_path, "--mode", "integration")
    assert r.returncode == 2 and "private or public" in r.stderr
    assert not repo.exists()
    heads = subprocess.run(["git", "ls-remote", "--heads", str(bare)], capture_output=True, text=True).stdout
    assert heads.strip() == ""


def test_refuses_a_remote_that_has_branches(tmp_path):
    r, bare, _ = _new(tmp_path)
    assert r.returncode == 0, r.stderr
    # A second clone into a fresh folder finds main on the remote and stops.
    r2, _, _ = _new(tmp_path, folder="again")
    assert r2.returncode == 2 and "state-init" in r2.stderr


def test_refuses_a_folder_that_is_not_empty(tmp_path):
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "x.txt").write_text("x", encoding="utf-8")
    r, _, _ = _new(tmp_path)
    assert r.returncode == 2 and "not empty" in r.stderr


def test_check_lists_missing_roles(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# x\n", encoding="utf-8")
    rows = dict((role, s) for role, s, _ in new_repo.check_roles(tmp_path))
    assert rows["Router"] == "exists" and rows["SPEC"] == "missing"
    assert subprocess.run([sys.executable, str(SCRIPT), "check", "--repo", str(tmp_path)],
                          capture_output=True).returncode == 1
