"""status-board: every workstation-core project gets one status board from the template, remade when the template
changes (D-2026-12-23-status-board-everywhere). No network; the board record is a temp file."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "status-board.py"


def call(args, tmp_path, payload=None, cwd=None, **env):
    tmp = tmp_path / "tmp"
    tmp.mkdir(exist_ok=True)
    full = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
    full.update({"WORKSTATION_BOARD_RECORD": str(tmp_path / "ws-board-record.json"), **env})
    if "WORKSTATION_STATUS_BOARD" not in env:
        full.pop("WORKSTATION_STATUS_BOARD", None)
    return subprocess.run([sys.executable, str(HOOK), *args], input=json.dumps(payload or {}), capture_output=True,
                          text=True, encoding="utf-8", env=full, timeout=30, cwd=str(cwd or tmp_path))


def project(tmp_path):
    repo = tmp_path / "proj" / "repo-a"
    repo.mkdir(parents=True)
    (repo / "repo-profile.json").write_text('{"version": 1}', encoding="utf-8")
    return repo.parent


def start(tmp_path, cwd, session="s1", **env):
    proc = call(["start"], tmp_path, {"session_id": session, "cwd": str(cwd)}, **env)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"] if proc.stdout.strip() else None


def stop(tmp_path, session="s1"):
    proc = call(["stop"], tmp_path, {"session_id": session})
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def test_a_project_with_no_board_is_asked_to_make_one(tmp_path):
    text = start(tmp_path, project(tmp_path))
    assert "STATUS BOARD OWED" in text and "render" in text and "record --url" in text
    assert "same link" in text and "never delete" in text  # an older status page is replaced over its own link
    assert "--plain --data" in text and "leave it exactly as it is" in text  # a plain page gets the plain version


def test_a_folder_that_does_not_use_the_plugin_is_left_alone(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert start(tmp_path, plain) is None


def test_recording_the_link_settles_it(tmp_path):
    cwd = project(tmp_path)
    start(tmp_path, cwd)
    assert call(["record", "--url", "https://claude.ai/artifact/x", "--replaced", "Old status page"], tmp_path,
                cwd=cwd).returncode == 0
    record = json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))
    assert record["url"].endswith("/x") and record["replaced"] == ["Old status page"] and "claim" not in record
    assert start(tmp_path, cwd) is None
    assert stop(tmp_path) is None
    assert call(["check"], tmp_path, cwd=cwd).returncode == 0


def test_a_changed_template_marks_the_board_behind(tmp_path):
    cwd = project(tmp_path)
    (tmp_path / "ws-board-record.json").write_text(json.dumps({"owner": "workstation-core status-board", "url": "https://claude.ai/artifact/x", "template": "3a42e8fb724a"}),
                                         encoding="utf-8")
    text = start(tmp_path, cwd)
    assert "STATUS BOARD BEHIND" in text and "https://claude.ai/artifact/x" in text
    assert call(["check"], tmp_path, cwd=cwd).returncode == 1


def test_only_one_chat_of_a_project_is_asked(tmp_path):
    cwd = project(tmp_path)
    assert start(tmp_path, cwd, session="first") is not None
    assert start(tmp_path, cwd, session="second") is None
    assert start(tmp_path, cwd, session="first") is not None  # the claimer is reminded again after a restart


def test_the_end_of_the_turn_is_held_once_while_owed(tmp_path):
    start(tmp_path, project(tmp_path))
    held = stop(tmp_path)
    assert held["decision"] == "block" and "status board" in held["reason"]
    assert stop(tmp_path) is None
    assert stop(tmp_path, session="other") is None


def test_a_session_that_cannot_publish_hands_the_job_on(tmp_path):
    cwd = project(tmp_path)
    start(tmp_path, cwd, session="cursor")
    assert call(["record", "--cannot", "no page tool here"], tmp_path, cwd=cwd).returncode == 0
    assert stop(tmp_path, session="cursor") is None
    assert start(tmp_path, cwd, session="next") is not None  # the claim was released


def test_render_fills_the_names_and_stamps_the_template_version(tmp_path):
    out = tmp_path / "work" / "index.html"
    proc = call(["render", "--project", "Demo", "--repos", "AA and BB", "--out", str(out)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    page = out.read_text(encoding="utf-8")
    assert "Demo status board" in page and "left in AA and BB." in page and "{{" not in page
    assert page.startswith('<meta name="ws-board-template" content="')


def test_off_switch_and_bad_input_stay_quiet(tmp_path):
    cwd = project(tmp_path)
    assert start(tmp_path, cwd, WORKSTATION_STATUS_BOARD="off") is None
    proc = subprocess.run([sys.executable, str(HOOK), "start"], input="not json", capture_output=True, text=True,
                          timeout=30)
    assert proc.returncode == 0 and not proc.stdout.strip()


def test_the_hook_is_wired_for_session_start_and_stop():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    for event, mode in (("SessionStart", "start"), ("Stop", "stop")):
        commands = [h["command"] for entry in hooks[event] if not entry.get("matcher") for h in entry["hooks"]]
        assert any(c.endswith(f'status-board.py" {mode}') for c in commands), event


def test_plain_render_is_one_page_with_the_data_built_in(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "summary.json").write_text(json.dumps({"rows": [{"waiting_on_you": 2}], "meta": []}), encoding="utf-8")
    (data / "phases.json").write_text(json.dumps({"rows": [{"app": "A </script> b", "phase": "1 Planned"}],
                                                  "meta": [{"updatedAt": "2026-12-23T13:58:00Z"}]}), encoding="utf-8")
    out = tmp_path / "plain" / "index.html"
    proc = call(["render", "--project", "Demo", "--repos", "AA", "--out", str(out), "--plain", "--data", str(data),
                 "--phases", "top"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    page = out.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>") and "window.BOARD_DATA" in page and "window.dash" in page
    assert '"waiting_on_you": 2' in page and 'class="kb phases-top"' in page
    assert page.count("</script>") == 2  # the helper script and the page script; data cannot close a script early
    assert call(["render", "--project", "D", "--repos", "A", "--out", str(out), "--plain"], tmp_path).returncode == 1


def test_live_plain_render_builds_no_data_in_and_reads_the_projects_files(tmp_path):
    out = tmp_path / "live" / "index.html"
    proc = call(["render", "--project", "Demo", "--repos", "AA", "--out", str(out), "--plain",
                 "--live", "/status-board/data/"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    page = out.read_text(encoding="utf-8")
    assert "window.BOARD_DATA = {};" in page and 'LIVE = "status-board/data"' in page
    assert "claude.use('files')" in page and "files capability" in proc.stdout
    both = call(["render", "--project", "D", "--repos", "A", "--out", str(out), "--plain", "--live", "x",
                 "--data", str(tmp_path)], tmp_path)
    assert both.returncode == 1


def test_a_page_with_built_in_data_carries_no_code_that_reads_files(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "summary.json").write_text('{"rows": []}', encoding="utf-8")
    out = tmp_path / "plain.html"
    assert call(["render", "--project", "Demo", "--repos", "AA", "--out", str(out), "--plain", "--data", str(data)],
                tmp_path).returncode == 0
    page = out.read_text(encoding="utf-8")
    for word in ("window.claude", "files.read", "LIVE", "loadFiles"):
        assert word not in page, word  # publishing such a page warned about files it never reads
    assert "document.addEventListener('DOMContentLoaded'" in page and "{live" not in page and "{no_data" not in page


def test_the_title_can_be_set_and_the_next_remake_keeps_it(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    title = "Where <PDU & PDM> stands"
    for i, kind in enumerate(([], ["--plain", "--data", str(data)], ["--plain", "--live", "status-board/data"])):
        out = tmp_path / f"{i}.html"
        assert call(["render", "--project", "Demo", "--repos", "AA", "--title", title, "--out", str(out), *kind],
                    tmp_path).returncode == 0
        page = out.read_text(encoding="utf-8")
        shown = "Where &lt;PDU &amp; PDM&gt; stands"
        assert f'<h1 class="kb-title">{shown}</h1>' in page and "Demo status board" not in page
        assert not kind or f"<title>{shown}</title>" in page
    cwd = project(tmp_path)
    record = tmp_path / "ws-board-record.json"
    assert call(["record", "--url", "https://claude.ai/artifact/p", "--title", title], tmp_path, cwd=cwd).returncode == 0
    entry = json.loads(record.read_text(encoding="utf-8"))
    record.write_text(json.dumps({**entry, "template": "3a42e8fb724a"}), encoding="utf-8")
    assert f'--title "{title}"' in start(tmp_path, cwd)
    assert call(["record", "--url", "https://claude.ai/artifact/p"], tmp_path, cwd=cwd).returncode == 0
    assert "title" not in json.loads(record.read_text(encoding="utf-8"))


@pytest.mark.skipif(not shutil.which("node"), reason="needs node to run the page's script")
def test_the_headline_says_one_thing_waits_and_two_things_wait(tmp_path):
    """Runs the page's own script with a stand-in for the board, and reads what it writes in the headline."""
    page = (ROOT / "skills" / "artifact-keeper" / "assets" / "board-page.html").read_text(encoding="utf-8")
    script = page.split("<script>")[1].split("</script>")[0]
    stub = ("const draws = {}, el = {textContent: ''};\n"
            "globalThis.MutationObserver = class { observe(){} };\n"
            "globalThis.matchMedia = () => ({matches: false});\n"
            "globalThis.document = {querySelectorAll: () => [], getElementById: () => null, querySelector: () => null};\n"
            "let n = 0;\n"
            "globalThis.dash = {draw: (k, f) => { if (f) draws[k] = f; }, meta: () => [], data: () => ({status: 'ok', data: [\n"
            "  {blockers: n, waiting_on_you: n, stale_score: 2, artifacts_need_action: n, left_to_finish: n}]})};\n")
    run = "for (n of [0, 1, 2]) { draws.lede(el); console.log(el.textContent); }\n"
    js = tmp_path / "page.js"
    js.write_text(stub + script + run, encoding="utf-8")
    proc = subprocess.run(["node", str(js)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert proc.stdout.splitlines() == [
        "No blockers, stale meter at 2, 0 things wait on you, 0 files or pages need tidying, 0 backlog lines left to finish.",
        "1 blocker, stale meter at 2, 1 thing waits on you, 1 file or page needs tidying, 1 backlog line left to finish.",
        "2 blockers, stale meter at 2, 2 things wait on you, 2 files or pages need tidying, 2 backlog lines left to finish.",
    ], proc.stderr


def test_the_page_shows_eastern_time_a_phone_layout_and_a_line_for_an_empty_list():
    page = (ROOT / "skills" / "artifact-keeper" / "assets" / "board-page.html").read_text(encoding="utf-8")
    assert "America/New_York" in page and " UTC'" not in page
    assert "@media (max-width:700px)" in page and "data-l" in page
    assert "Nothing needs action." in page


def test_a_plain_board_is_remade_as_a_plain_page(tmp_path):
    cwd = project(tmp_path)
    assert call(["record", "--url", "https://claude.ai/artifact/p", "--plain"], tmp_path, cwd=cwd).returncode == 0
    record = json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))
    assert record["plain"] is True
    record["template"] = "3a42e8fb724a"
    (tmp_path / "ws-board-record.json").write_text(json.dumps(record), encoding="utf-8")
    assert "render with --plain" in start(tmp_path, cwd)


def test_a_projects_own_file_under_the_old_name_is_never_written(tmp_path):
    cwd = project(tmp_path)
    theirs = tmp_path / "board.json"
    theirs.write_text(json.dumps({"rows": [{"app": "A"}], "claim": {"session": "s0", "at": 1.0}}, indent=2) + "\n",
                      encoding="utf-8")
    assert "STATUS BOARD OWED" in start(tmp_path, cwd)
    assert json.loads(theirs.read_text(encoding="utf-8")) == {"rows": [{"app": "A"}]}  # only our old entry is gone
    before = theirs.read_text(encoding="utf-8")
    call(["record", "--url", "https://claude.ai/artifact/x"], tmp_path, cwd=cwd)
    start(tmp_path, cwd, session="s2")
    assert theirs.read_text(encoding="utf-8") == before
    assert json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))["owner"].startswith("workstation")


def test_a_record_saved_under_the_old_name_is_carried_over(tmp_path):
    cwd = project(tmp_path)
    version = call(["check"], tmp_path, cwd=cwd).stdout.split("template ")[1].split()[0]
    (tmp_path / "board.json").write_text(json.dumps({"url": "https://claude.ai/artifact/x", "template": version,
                                                     "made": "2026-12-23"}), encoding="utf-8")
    assert "STATUS BOARD" not in (start(tmp_path, cwd) or "")  # no second board (only the link-copy note)
    assert not (tmp_path / "board.json").exists()
    assert json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))["url"].endswith("/x")


def test_the_hook_refuses_to_write_a_file_that_is_not_its_record(tmp_path):
    cwd = project(tmp_path)
    (tmp_path / "ws-board-record.json").write_text('{"someone": "else"}', encoding="utf-8")
    assert start(tmp_path, cwd) is None  # fails open, writes nothing
    assert (tmp_path / "ws-board-record.json").read_text(encoding="utf-8") == '{"someone": "else"}'


def test_a_hold_keeps_the_hook_quiet(tmp_path):
    cwd = project(tmp_path)
    start(tmp_path, cwd)
    assert call(["record", "--hold", "moving our own page over next week"], tmp_path, cwd=cwd).returncode == 0
    assert start(tmp_path, cwd, session="other") is None
    assert stop(tmp_path) is None


def test_without_project_shared_files_the_hook_says_and_writes_nothing(tmp_path):
    # a session on a PC cannot see the project's artifacts: no question about a board, nothing written anywhere
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    before = profile.read_text(encoding="utf-8")
    quiet = dict(WORKSTATION_BOARD_RECORD="", WORKSTATION_SHARED_FILES=str(tmp_path / "no-shared-files"))
    assert start(tmp_path, cwd, **quiet) is None
    assert start(tmp_path, cwd / "repo-a", session="s2", **quiet) is None  # inside a repo too
    assert stop(tmp_path, session="s2") is None
    assert call(["check"], tmp_path, cwd=cwd / "repo-a", **quiet).returncode == 0
    refused = call(["record", "--url", "https://claude.ai/artifact/x"], tmp_path, cwd=cwd / "repo-a", **quiet)
    assert refused.returncode == 1 and "nothing recorded" in refused.stdout
    assert profile.read_text(encoding="utf-8") == before and not (tmp_path / "no-shared-files").exists()
    shared = tmp_path / "shared"
    shared.mkdir()
    asked = start(tmp_path, cwd, session="s3", WORKSTATION_BOARD_RECORD="", WORKSTATION_SHARED_FILES=str(shared))
    assert "STATUS BOARD OWED" in asked                    # a project with shared files: the repos under it count
    assert profile.read_text(encoding="utf-8") == before   # and still nothing in the repo


def test_the_history_file_ends_with_the_current_template():
    history = (ROOT / "skills" / "artifact-keeper" / "assets" / "board-page-history.txt").read_text(encoding="utf-8")
    versions = [ln.split()[0] for ln in history.splitlines() if ln.strip() and not ln.startswith("#")]
    page = (ROOT / "skills" / "artifact-keeper" / "assets" / "board-page.html").read_bytes()
    current = __import__("hashlib").sha256(page).hexdigest()[:12]
    assert versions[-1] == current, "board-page.html changed: add its new version as the last line of the history file"
    assert len(versions) == len(set(versions))


def test_a_board_from_a_newer_plugin_copy_is_never_rolled_back(tmp_path):
    cwd = project(tmp_path)
    assert call(["record", "--url", "https://claude.ai/artifact/n"], tmp_path, cwd=cwd).returncode == 0
    record = json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))
    record["template"] = "ffffffffffff"                    # a version this copy has never heard of
    (tmp_path / "ws-board-record.json").write_text(json.dumps(record), encoding="utf-8")
    assert start(tmp_path, cwd) is None
    record["template"] = "3a42e8fb724a"                    # a listed older version: behind, remake it
    (tmp_path / "ws-board-record.json").write_text(json.dumps(record), encoding="utf-8")
    assert "STATUS BOARD BEHIND" in start(tmp_path, cwd, session="s2")


def test_recording_a_board_writes_nothing_into_a_repo(tmp_path):
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    before = profile.read_text(encoding="utf-8")
    start(tmp_path, cwd)
    assert call(["record", "--url", "https://claude.ai/artifact/x"], tmp_path, cwd=cwd).returncode == 0
    assert start(tmp_path, cwd, session="s2") is None
    assert profile.read_text(encoding="utf-8") == before


def test_what_earlier_versions_wrote_into_a_repo_is_taken_out(tmp_path):
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    assert call(["record", "--url", "https://claude.ai/artifact/x"], tmp_path, cwd=cwd).returncode == 0
    profile.write_text(json.dumps({"version": 1, "status_boards": [
        {"url": "https://claude.ai/artifact/x", "made": "2026-12-23"}, {"board": "6b3302f35d6f"}]}), encoding="utf-8")
    note = start(tmp_path, cwd)
    assert "taken out of" in note and "STATUS BOARD" not in note
    assert json.loads(profile.read_text(encoding="utf-8")) == {"version": 1}
    assert start(tmp_path, cwd, session="s2") is None  # nothing left to take out


def test_a_record_a_repo_held_alone_is_saved_in_the_projects_record_before_it_is_taken_out(tmp_path):
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    version = call(["check"], tmp_path, cwd=cwd).stdout.split("template ")[1].split()[0]
    profile.write_text(json.dumps({"version": 1, "status_board": {
        "url": "https://claude.ai/artifact/only", "template": version, "made": "2026-12-23", "plain": True}}),
        encoding="utf-8")
    note = start(tmp_path, cwd)
    assert "taken out of" in note and "STATUS BOARD" not in note  # the board is known: no second one is asked for
    record = json.loads((tmp_path / "ws-board-record.json").read_text(encoding="utf-8"))
    assert record["url"].endswith("/only") and record["plain"] is True and record["template"] == version
    assert json.loads(profile.read_text(encoding="utf-8")) == {"version": 1}


def test_a_repo_entry_is_left_alone_when_it_could_lose_or_mix_up_a_board(tmp_path):
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    # the project's record names one board, the repo's own record another: a person sorts that out
    assert call(["record", "--url", "https://claude.ai/artifact/x"], tmp_path, cwd=cwd).returncode == 0
    two = json.dumps({"version": 1, "status_board": {"url": "https://claude.ai/artifact/other"}})
    profile.write_text(two, encoding="utf-8")
    assert start(tmp_path, cwd) is None and profile.read_text(encoding="utf-8") == two
    # no board on record yet and only a copied link in the repo: kept until the board is recorded
    (tmp_path / "ws-board-record.json").unlink()
    kept = json.dumps({"version": 1, "status_boards": [{"url": "https://claude.ai/artifact/x"}]})
    profile.write_text(kept, encoding="utf-8")
    assert "STATUS BOARD OWED" in start(tmp_path, cwd, session="s2")
    assert profile.read_text(encoding="utf-8") == kept
    # the project's record is not this hook's file: the repo's only record is not taken out
    (tmp_path / "ws-board-record.json").write_text('{"someone": "else"}', encoding="utf-8")
    only = json.dumps({"version": 1, "status_board": {"url": "https://claude.ai/artifact/only"}})
    profile.write_text(only, encoding="utf-8")
    start(tmp_path, cwd, session="s3")
    assert profile.read_text(encoding="utf-8") == only


def test_this_repos_own_profile_holds_nothing_about_a_board():
    text = (ROOT / "repo-profile.json").read_text(encoding="utf-8")
    assert "status_board" not in text and "claude.ai/artifact" not in text


def test_with_no_shared_files_an_old_entry_is_only_pointed_out_and_forget_takes_it_out(tmp_path):
    cwd = project(tmp_path)
    profile = cwd / "repo-a" / "repo-profile.json"
    old = json.dumps({"version": 1, "status_board": {"url": "https://claude.ai/artifact/only"}})
    profile.write_text(old, encoding="utf-8")
    pc = dict(WORKSTATION_BOARD_RECORD="", WORKSTATION_SHARED_FILES=str(tmp_path / "no-shared-files"))
    assert start(tmp_path, cwd, **pc) is None  # a folder of repos: nothing said
    note = start(tmp_path, cwd / "repo-a", session="s2", **pc)
    assert "Only if this session can list the project's artifacts" in note and "do nothing and say nothing" in note
    assert profile.read_text(encoding="utf-8") == old  # the hook itself wrote nothing
    assert stop(tmp_path, session="s2") is None        # and the end of the turn is not held
    assert call(["forget"], tmp_path, cwd=cwd / "repo-a", **pc).returncode == 0
    assert json.loads(profile.read_text(encoding="utf-8")) == {"version": 1}
    assert start(tmp_path, cwd / "repo-a", session="s3", **pc) is None
