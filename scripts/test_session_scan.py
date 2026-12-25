"""Tests for skills/session-start/scripts/session_scan.py (temp git repos, fake transcripts and plans)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "session-start" / "scripts" / "session_scan.py"
sys.path.insert(0, str(SCRIPT.parent))
import session_scan  # noqa: E402

STATE = """# STATE (max 30 lines, overwrite only)
Repo: demo
Branch: {branch}
Last_Verified_SHA: none
Updated: 2026-01-02 -- test-agent

## Current Goal
- Objective: Ship the demo{extra}
- Spec_Ref: none

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Edit docs/demo.md

## Pointers
- Branch_States: generated
- Backlog: BACKLOG.md
- Latest_ADR: none
"""

ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
       "WORKSTATION_MEMORY_STORE": "", "WORKSTATION_STATE_DIR": "", "WORKSTATION_TRUNK": ""}


@pytest.fixture(autouse=True)
def git_env(monkeypatch):
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    past = "@%d +0000" % int(time.time() - 7200)  # commits two hours ago, so files written now are newer
    monkeypatch.setenv("GIT_AUTHOR_DATE", past)
    monkeypatch.setenv("GIT_COMMITTER_DATE", past)


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(tmp_path, name="demo", branch="main", extra=""):
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.hooksPath", os.devnull)
    (repo / "STATE.md").write_text(STATE.format(branch="main", extra=""), encoding="utf-8")
    (repo / "BACKLOG.md").write_text("# BACKLOG (append-only queue; newest at the bottom)\n", encoding="utf-8")
    (repo / "README.md").write_text("demo\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    if branch != "main":
        git(repo, "checkout", "-q", "-b", branch)
        slug = branch.replace("/", "-")
        (repo / ("STATE-%s.md" % slug)).write_text(STATE.format(branch=branch, extra=extra), encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "branch state")
    return repo


def scan(repo, home):
    return session_scan.scan(repo, use_gh=False, home=home, session_id="this-session")


def run_cli(*args):
    env = dict(os.environ)
    env.update(ENV)
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, env=env)


def test_clean_repo_has_no_signs(tmp_path):
    repo = make_repo(tmp_path)
    r = scan(repo, tmp_path / "home")
    assert r["state"]["state_file"].endswith("/STATE.md")
    assert r["state"]["fallback"] is False
    assert r["signs"] == []
    assert r["stop"]["lint"]["exit"] == 0
    assert r["stop"]["transcript"]["checked"] is False  # no Claude folder: "not checked", no crash
    assert r["git"]["default_branch"] == "main"
    assert r["git"]["open_prs"] == {"checked": False, "why": "skipped (--no-gh)"}


def test_merge_commit_after_state_is_not_a_sign(tmp_path):
    # A PR's last commit rewrites STATE.md; the merge commit that lands it on main comes after it.
    repo = make_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", "feat/y")
    (repo / "STATE.md").write_text((repo / "STATE.md").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "rewrite trunk state")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge feat/y", "feat/y")
    r = scan(repo, tmp_path / "home")
    assert r["stop"]["newer_than_state"]["commits_after_state"]["items"] == []
    assert r["signs"] == []


def test_branch_file_and_fallback(tmp_path):
    repo = make_repo(tmp_path, branch="feat/x")
    r = scan(repo, tmp_path / "home")
    assert r["state"]["state_file"].endswith("/STATE-feat-x.md")
    git(repo, "checkout", "-q", "-b", "other")
    r = scan(repo, tmp_path / "home")
    assert r["state"]["fallback"] is True
    assert r["state"]["state_file"].endswith("/STATE.md")
    assert "feat/x" in r["git"]["unmerged_local"]["items"]


def test_carried_two_is_flagged(tmp_path):
    repo = make_repo(tmp_path, branch="feat/y", extra=" (carried 2)")
    r = scan(repo, tmp_path / "home")
    assert r["state"]["carried"]
    assert r["branches"]["carried_2"]["total"] == 1


def test_lock_and_newer_files_are_signs(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "uv.lock").write_text("pinned\n", encoding="utf-8")  # a package lock file is not a session lock
    (repo / "job.lock").write_text("pid 4242\n", encoding="utf-8")
    old = time.time() - 3600
    os.utime(repo / "STATE.md", (old, old))
    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    r = scan(repo, tmp_path / "home")
    locks = r["stop"]["locks"]["locks"]["items"]
    assert len(locks) == 1 and locks[0].startswith("job.lock") and "pid 4242" in locks[0]
    files = r["stop"]["newer_than_state"]["files"]["items"]
    assert any("README.md" in f for f in files)
    assert any(s.startswith("a lock is still held") for s in r["signs"])
    assert any(s.startswith("outputs newer than STATE") for s in r["signs"])


def test_lock_holder_with_secret_is_not_printed(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "x.lock").write_text("token=abc123\n", encoding="utf-8")
    r = scan(repo, tmp_path / "home")
    assert "abc123" not in json.dumps(r)


def transcript(home, repo_path, entries, name="old-session"):
    folder = home / "projects" / session_scan.re.sub(r"[^A-Za-z0-9]", "-", session_scan.norm(repo_path))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + ".jsonl")
    with open(path, "w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry) + "\n")
    return path


def asst(content, model="claude-x"):
    return {"type": "assistant", "message": {"role": "assistant", "model": model, "content": content}}


def test_transcript_tool_call_is_a_sign_and_metadata_is_skipped(tmp_path):
    repo = make_repo(tmp_path)
    home = tmp_path / "home"
    transcript(home, repo.resolve(), [
        asst([{"type": "tool_use", "name": "Bash", "input": {}}]),
        {"type": "cost-state", "credential": "do-not-print"},
    ])
    r = scan(repo, home)
    assert r["stop"]["transcript"]["last_entry"] == "tool call"
    assert any("isn't a final reply" in s for s in r["signs"])
    assert "do-not-print" not in json.dumps(r)


def test_transcript_final_reply_and_own_session_skipped(tmp_path):
    repo = make_repo(tmp_path)
    home = tmp_path / "home"
    transcript(home, repo.resolve(), [asst([{"type": "text", "text": "All done."}])])
    transcript(home, repo.resolve(), [asst([{"type": "tool_use", "name": "Bash"}])], name="this-session")
    r = scan(repo, home)
    assert r["stop"]["transcript"]["last_entry"] == "final reply"
    assert r["signs"] == []


def test_usage_limit_stop_needs_synthetic_and_limit_text(tmp_path):
    repo = make_repo(tmp_path)
    home = tmp_path / "home"
    transcript(home, repo.resolve(), [asst([{"type": "text", "text": "You've hit your session limit"}],
                                           model="<synthetic>")])
    r = scan(repo, home)
    assert r["stop"]["transcript"]["usage_limit_stop"] is True
    assert any("usage-limit" in s for s in r["signs"])
    transcript(home, repo.resolve(), [asst([{"type": "text", "text": "Authentication error"}],
                                           model="<synthetic>")])
    r = scan(repo, home)
    assert r["stop"]["transcript"]["usage_limit_stop"] is False
    assert r["stop"]["transcript"]["last_entry"].startswith("synthetic")


def test_plan_naming_repo_newer_than_state(tmp_path):
    repo = make_repo(tmp_path)
    home = tmp_path / "home"
    plans = home / "plans"
    plans.mkdir(parents=True)
    (plans / "mine.md").write_text("Plan for the demo repo\n", encoding="utf-8")
    (plans / "other.md").write_text("Plan for something-else\n", encoding="utf-8")
    old = time.time() - 3600
    os.utime(repo / "STATE.md", (old, old))
    git(repo, "commit", "-q", "--allow-empty", "-m", "noop")  # STATE's commit time stays the init commit
    r = scan(repo, home)
    items = r["stop"]["plans"]["plans"]["items"]
    assert len(items) == 1 and items[0].endswith("mine.md")


def test_windows_paths_map_to_the_same_project_folder(tmp_path):
    names = session_scan.project_dir_names(["C:\\work\\a\\repo", "C:/work/a/repo", "c:/work/a/repo/"])
    assert names == {"c--work-a-repo"}
    home = tmp_path / "home"
    folder = home / "projects" / "C--work-a-repo"
    folder.mkdir(parents=True)
    (folder / "s.jsonl").write_text(json.dumps(asst([{"type": "text", "text": "ok"}])) + "\n", encoding="utf-8")
    old = time.time() - 600
    os.utime(folder / "s.jsonl", (old, old))
    r = session_scan.check_transcript(home, ["C:/work/a/repo"], None)
    assert r["checked"] and r["last_entry"] == "final reply"


@pytest.mark.skipif(sys.platform == "win32", reason="non-UTF-8 file names need a POSIX file system")
def test_non_utf8_git_output_and_transcript_bytes(tmp_path):
    repo = make_repo(tmp_path)
    old = time.time() - 3600
    os.utime(repo / "STATE.md", (old, old))
    with open(os.path.join(os.fsencode(repo), b"caf\xe9.txt"), "wb") as handle:
        handle.write(b"x")
    home = tmp_path / "home"
    path = transcript(home, repo.resolve(), [asst([{"type": "text", "text": "done"}])])
    with open(path, "ab") as handle:
        handle.write(b"\xff\xfe broken line\n")
    r = scan(repo, home)
    assert any("caf" in f for f in r["stop"]["newer_than_state"]["files"]["items"])
    assert r["stop"]["transcript"]["last_entry"] == "final reply"


def test_one_failing_check_does_not_stop_the_scan(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)

    def boom(*_args):
        raise RuntimeError("broken")

    monkeypatch.setattr(session_scan, "check_locks", boom)
    r = scan(repo, tmp_path / "home")
    assert r["stop"]["locks"] == {"checked": False, "why": "RuntimeError: broken"}
    assert r["git"]["checked"] is True


def test_plain_folder_without_git(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    r = scan(folder, tmp_path / "home")
    assert r["git"]["checked"] is False
    assert "signs" in r


def test_cli_exit_codes_json_and_caps(tmp_path):
    repo = make_repo(tmp_path)
    for i in range(12):
        (repo / ("n%02d.txt" % i)).write_text("x", encoding="utf-8")
    old = time.time() - 3600
    os.utime(repo / "STATE.md", (old, old))
    home = tmp_path / "home"
    r = run_cli("--repo", repo, "--no-gh", "--claude-home", home, "--max", "3", "--session-id", "x")
    assert r.returncode == 1
    text = r.stdout.decode("utf-8")
    assert "+9 more" in text and "Stopped early? yes" in text
    r = run_cli("--repo", repo, "--no-gh", "--claude-home", home, "--json", "--session-id", "x")
    data = json.loads(r.stdout.decode("utf-8"))
    assert data["stop"]["newer_than_state"]["files"]["total"] == 12
    assert run_cli("--repo", tmp_path / "missing").returncode == 2
    assert b"Exit codes" in run_cli("--help").stdout


def test_scan_writes_nothing(tmp_path):
    repo = make_repo(tmp_path, branch="feat/z")
    before = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--ignored"],
                            capture_output=True).stdout
    scan(repo, tmp_path / "home")
    after = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--ignored"],
                           capture_output=True).stdout
    assert before == after


def test_trunk_mode_saved_after_the_branch_started_is_reported(tmp_path):
    """A branch that started before the owner saved the mode on main works in main's mode (D-2026-12-22-live-branch-mode)."""
    repo = make_repo(tmp_path)
    (repo / "repo-profile.json").write_text(json.dumps({"version": 1}), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "profile, no mode")
    git(repo, "checkout", "-q", "-b", "feat/old")
    git(repo, "checkout", "-q", "main")
    (repo / "repo-profile.json").write_text(json.dumps({"version": 1, "branch_mode": "short-lived",
                                                         "base_branch": "main"}), encoding="utf-8")
    git(repo, "commit", "-q", "-am", "owner sets the mode")
    git(repo, "update-ref", "refs/remotes/origin/main", "main")  # what a fetch of the trunk leaves behind
    git(repo, "checkout", "-q", "feat/old")
    entry = scan(repo, tmp_path / "home")["profile"]["branch-mode"]
    assert entry["exit"] == 0 and "short-lived (live, from origin/main)" in entry["text"]
    assert "trunk" in entry["meaning"]


# ---------------------------------------------------------------- split decision log (D-2026-12-24-split-decision-log)

TABLE = "# Guide\n\n| Role | Location | Read when |\n|---|---|---|\n| Router | `AGENTS.md` | every session, first |\n"
LOG_ROW = "| Decisions (why) | `docs/DECISIONS.md` | every session (session-start), and before changing behavior |\n"
ARCHIVE_ROW = ("| Decisions archive | `docs/DECISIONS-ARCHIVE.md` (full text, still binding) | only the entries your work "
               "touches: open each before changing what it covers, never the whole file |\n")


def split_repo(tmp_path, rows, **docs):
    repo = make_repo(tmp_path)
    (repo / "docs").mkdir()
    (repo / "AGENTS.md").write_text(TABLE + rows, encoding="utf-8")
    for name, text in docs.items():
        (repo / "docs" / (name.replace("_", "-") + ".md")).write_text(text, encoding="utf-8")
    return repo


def test_split_log_reads_the_archive_by_entry(tmp_path):
    repo = split_repo(tmp_path, LOG_ROW + ARCHIVE_ROW,
                      DECISIONS="# Log\n- D-2026-01-01-paint: walls are green (full text: archive)\n"
                                "| D-012 | bolts are zinc |\n\n## D-2026-02-02-new: x\n- **Supersedes:** D-013\n",
                      DECISIONS_ARCHIVE="# Archive\n## D-2026-01-01-paint: walls\ntext\n## D-012: bolts\ntext\n"
                                        "## D-013: nuts\ntext\n")
    r = scan(repo, tmp_path / "home")
    d = r["decisions"]
    assert d["split"] and d["read_in_full"] == ["docs/DECISIONS.md"]
    assert d["by_entry"][0]["file"] == "docs/DECISIONS-ARCHIVE.md" and d["by_entry"][0]["entries"] == 3
    # D-013 is only mentioned inside another entry: no line of its own, so it must be named
    assert d["by_entry"][0]["unlisted"]["items"] == ["D-013"]
    text = session_scan.human(r)
    assert "by entry: docs/DECISIONS-ARCHIVE.md (3 entries" in text and "D-013" in text


def test_one_decisions_file_changes_nothing(tmp_path):
    repo = split_repo(tmp_path, LOG_ROW, DECISIONS="# Log\n## D-012: bolts\n")
    r = scan(repo, tmp_path / "home")
    assert r["decisions"]["split"] is False and r["decisions"]["read_in_full"] == ["docs/DECISIONS.md"]
    assert "Decisions" not in session_scan.human(r)
    bare = scan(make_repo(tmp_path, name="bare"), tmp_path / "home")  # no AGENTS.md at all
    assert "Decisions" not in session_scan.human(bare)


def test_split_log_never_leaves_every_decisions_file_unread(tmp_path):
    repo = split_repo(tmp_path, ARCHIVE_ROW, DECISIONS_ARCHIVE="# Archive\n## D-012: bolts\n")
    r = scan(repo, tmp_path / "home")
    assert r["decisions"]["read_in_full"] == ["docs/DECISIONS-ARCHIVE.md"] and r["decisions"]["by_entry"] == []
    assert "read these in full" in session_scan.human(r)


def test_split_log_says_when_it_cannot_check_or_find_the_archive(tmp_path):
    repo = split_repo(tmp_path, LOG_ROW + ARCHIVE_ROW, DECISIONS="# Log\n", DECISIONS_ARCHIVE="# Archive\n## Paint\n")
    assert "no decision IDs found" in session_scan.human(scan(repo, tmp_path / "home"))
    (repo / "docs" / "DECISIONS-ARCHIVE.md").unlink()
    assert "missing: docs/DECISIONS-ARCHIVE.md" in session_scan.human(scan(repo, tmp_path / "home"))


def test_this_repo_and_the_template_rows_are_read_as_written():
    """The wording the plugin itself ships must work: this repo's own split log, and the optional template row."""
    d = session_scan.check_decisions(ROOT, 8)
    assert d["read_in_full"] == ["SHORT-DECISION-LIST.md"]
    assert "DECISIONS.md" in [f["file"] for f in d["by_entry"]]
    assert all(f["entries"] and not f["unlisted"]["total"] for f in d["by_entry"]), d
    table = (ROOT / "skills" / "state-init" / "references" / "role-table.md").read_text(encoding="utf-8")
    rows = dict(zip(["log", "archive"], session_scan.decision_rows(table.replace("`<path>`", "`docs/X.md`"))))
    assert rows == {"log": (["docs/X.md"], False), "archive": (["docs/X.md"], True)}
