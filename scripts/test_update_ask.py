"""scripts/update_ask.py (D-2026-12-24-one-update-question, D-2026-12-27-repo-files-update-themselves): one session per PC asks once per version about
the PC setup, one updates a repo's files without asking, a no holds until the next one, and what the old on/off switch left behind counts for nothing and can still be taken out."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import markers  # noqa: E402
import update_ask  # noqa: E402

TOOL, CHECK = ROOT / 'scripts' / 'update_ask.py', ROOT / 'hooks' / 'markers-check.py'
SENTENCE = update_ask.TAG + ' the user of this computer turned these on.'
MINE = {'model': 'opus', 'permissions': {'allow': ['Bash(ls)']}, 'autoMode': {'environment': ['$defaults', 'Mine: é']}}


class Pc:
    """A throwaway PC: its own home, two Claude profiles and a Workstation setup that is behind."""

    def __init__(self, tmp):
        self.tmp, self.home, self.folder = tmp, tmp / 'home', tmp / 'local' / 'Workstation'
        for d in ('.claude', '.claude-personal/plugins'):
            (self.home / d).mkdir(parents=True)
        self.settings = self.home / '.claude' / 'settings.json'
        self.settings.write_text(json.dumps(MINE, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        self.folder.mkdir(parents=True)
        self.stamp(markers.setup_history()[0])
        (self.folder / 'workstation.json').write_text('{}')
        (self.folder / 'paste-ack.json').write_text(json.dumps({'snooze_until': '2999-01-01T00:00:00Z'}))
        drop = ('CLAUDE_CONFIG_DIR', 'WORKSTATION_MARKERS', 'WORKSTATION_STATE_DIR')
        self.env = {k: v for k, v in os.environ.items() if k not in drop}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), LOCALAPPDATA=str(tmp / 'local'))

    def stamp(self, setup_id):
        (self.folder / 'setup-id.json').write_text(json.dumps({'setup_id': setup_id, 'pieces': ['memory']}))

    def run(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, encoding='utf-8',
                              env=self.env, timeout=60)

    def start(self, session='s1', cwd=None):
        """(the user's screen, what the agent reads) at session start."""
        p = subprocess.run([sys.executable, str(CHECK)], input=json.dumps({'cwd': str(cwd or self.tmp), 'session_id': session}),
                           capture_output=True, text=True, encoding='utf-8', env=self.env, timeout=60)
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        return out.get('systemMessage', ''), out.get('hookSpecificOutput', {}).get('additionalContext', '')


@pytest.fixture
def pc(tmp_path):
    return Pc(tmp_path)


ASK = 'The Workstation setup on this PC is out of date. Update it now?'


def test_the_question(pc):
    shown, text = pc.start()
    for words in (ASK, 'a) \u2b50 Yes', 'b) No', 'with the same parts as last time', 'nothing for the user to paste', 'not-now', '-Unattended',
                  'Do not retry it, reword it'):
        assert words in text, words
    assert 'Claude will ask you once' in shown and 'automatic' not in (shown + text).lower()
    limit = text[text.index('Time limit'):text.index('Never change Claude Code')]
    for words in ('for this question only', 'you can wake yourself up', '"No answer in 10 minutes = Yes, it installs."', 'close the card',
                  'a question without an answer is not a yes'):
        assert words in limit, words


def test_one_session_per_pc_asks(pc):
    assert ASK in pc.start('s1')[1]
    assert pc.start('s2') == ('', ''), 'another session stays quiet'
    assert ASK in pc.start('s1')[1], 'the same session after a resume'
    note = pc.folder / 'update-asked-pc.json'
    os.utime(note, (1, 1))
    assert ASK in pc.start('s3')[1] and pc.start('s1') == ('', ''), 'nobody answered for a day: another session asks'


def test_a_no_holds_until_the_next_version(pc):
    pc.start('s1')
    p = pc.run('not-now')
    assert p.returncode == 0 and 'next version' in p.stdout, p.stderr
    os.utime(pc.folder / 'update-asked-pc.json', (1, 1))
    assert pc.start('s1') == pc.start('s2') == ('', '')
    (pc.folder / 'update-asked-pc.json').write_text(json.dumps({'version': '0' * 12, 'answer': 'no'}))
    assert ASK in pc.start('s2')[1], 'a no to an older version does not cover this one'
    pc.stamp(markers.setup_id())
    assert pc.start('s2') == ('', ''), 'current: nothing to ask'


def test_a_half_written_note_does_not_ask_twice(pc):
    note = pc.folder / 'update-asked-pc.json'
    note.write_text('')
    assert pc.start('s1') == ('', '')
    os.utime(note, (1, 1))
    assert ASK in pc.start('s1')[1]


@pytest.mark.parametrize('old', [{'pc': 'on', 'repos': {'x': 'on'}, 'settings': {}}, {'pc': 'off'}, {'repos': {'x': 'off'}}, 'broken'])
def test_a_choice_of_the_old_switch_counts_for_nothing(pc, old):
    (pc.folder / 'auto-update.json').write_text(json.dumps(old) if isinstance(old, dict) else '{')
    (pc.folder / 'auto-update-asked.txt').write_text('s9')
    assert ASK in pc.start('s1')[1]


PROFILE = {'version': 1, 'stores': ['code'], 'branch_mode': 'short-lived', 'template_id': '0' * 12}
DO_REPO = 'Update them yourself, without asking the user'


def repo(pc, name='work', **extra):
    r = pc.tmp / name
    subprocess.run(['git', 'init', '-q', str(r)], check=True)
    subprocess.run(['git', '-C', str(r), 'remote', 'add', 'origin', 'https://user:tok@github.com/Me/%s.git' % name], check=True)
    (r / 'repo-profile.json').write_text(json.dumps({**PROFILE, **extra}))
    return r


def test_a_repos_files_are_updated_without_a_question(pc):
    pc.stamp(markers.setup_id())
    r = repo(pc, auto_update='on')
    shown, text = pc.start('s1', r)
    for words in (DO_REPO, 'open pull requests first', 'tell the main chat', 'changed in this repo is never overwritten', 'name it in the pull'):
        assert words in text, words
    for words in ('Update them now?', 'Ask the user', '10 minutes', ASK):
        assert words not in text, words
    assert 'ask' not in shown and 'stay as they are' in shown
    assert pc.start('s2', r) == ('', ''), 'another session has the job'
    assert DO_REPO in pc.start('s2', repo(pc, 'other'))[1], 'each repo has its own'
    assert pc.start('s3', repo(pc, 'none', shared_files='off')) == ('', ''), 'a repo that keeps no shared files'
    assert pc.start('s3', ROOT) == ('', ''), "the plugin's own repo"


def test_no_to_a_repo_is_kept_in_the_repo(pc):
    pc.stamp(markers.setup_id())
    r = repo(pc, auto_update='on')
    assert pc.run('not-now', '--repo', r).returncode == 0
    want, f = markers.committed(ROOT, 'TEMPLATE-ID'), r / 'repo-profile.json'
    assert json.loads(f.read_text()) == {**PROFILE, 'template_refresh_deferred': want}, 'the old choice goes, the rest stays'
    assert pc.start('s1', r) == ('', '')
    git = ['git', '-C', str(r), '-c', 'user.name=t', '-c', 'user.email=t@example.com']
    for args in (['add', '.'], ['commit', '-q', '-m', 'no'], ['update-ref', 'refs/remotes/origin/main', 'HEAD']):
        subprocess.run(git + args, check=True)
    f.write_text(json.dumps(PROFILE))
    for note in pc.folder.glob('update-asked-*'):
        note.unlink()
    assert pc.start('s1', r) == ('', ''), 'an older branch reads the trunk'
    f.write_text('{"x"')
    assert pc.run('not-now', '--repo', r).returncode == 2 and f.read_text() == '{"x"'
    assert pc.run('not-now', '--repo', pc.tmp).returncode == 2, 'not a repo'


def switched_on(pc):
    """A PC as the old switch left it: the sentence in two profiles, and the record of where."""
    before = pc.settings.read_bytes()
    d = json.loads(before)
    d['autoMode']['allow'] = ['$defaults', SENTENCE]
    pc.settings.write_text(json.dumps(d, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    other = pc.home / '.claude-personal' / 'settings.json'
    other.write_text(json.dumps({'autoMode': {'allow': ['Deploys are fine', SENTENCE]}}))
    (pc.folder / 'auto-update.json').write_text(json.dumps({'pc': 'on', 'repos': {}, 'settings': {str(pc.settings): 'allow', str(other): 'line'}}))
    return before, other


def test_uninstall_takes_the_old_sentence_out(pc):
    before, other = switched_on(pc)
    pc.start('s1')
    changed = pc.settings.read_bytes()
    p = pc.run('remove', '--preview')
    assert p.returncode == 0 and p.stdout.count('old automatic-update sentence') == 2 and pc.settings.read_bytes() == changed
    assert pc.run('remove').returncode == 0
    assert pc.settings.read_bytes() == before, "the user's own settings are as they were"
    assert json.loads(other.read_text())['autoMode']['allow'] == ['Deploys are fine']
    assert sorted(f.name for f in pc.folder.iterdir()) == ['paste-ack.json', 'setup-id.json', 'workstation.json']


def test_uninstall_finds_the_sentence_without_the_record_and_leaves_broken_settings_alone(pc):
    before, other = switched_on(pc)
    (pc.folder / 'auto-update.json').unlink()
    pc.settings.write_text('{"model": ')
    p = pc.run('remove')
    assert p.returncode == 3 and 'by hand' in p.stderr and pc.settings.read_text() == '{"model": '
    assert SENTENCE not in other.read_text()


@pytest.mark.skipif(os.name == 'nt', reason='links need rights on Windows')
def test_a_linked_settings_file_stays_a_link(pc):
    switched_on(pc)
    real = pc.tmp / 'dotfiles.json'
    pc.settings.replace(real)
    pc.settings.symlink_to(real)
    pc.run('remove')
    assert pc.settings.is_symlink() and update_ask.TAG not in real.read_text(encoding='utf-8')


@pytest.mark.skipif(not shutil.which('pwsh') and os.name != 'nt', reason='needs PowerShell')
@pytest.mark.parametrize('settings, stays', [({}, False), ({'C:\\Users\\me\\.claude\\settings.json': 'line'}, True)])
def test_setup_removes_the_old_choice(pc, settings, stays):
    """Setup drops the saved choice, but keeps the record of a settings file the old switch changed (uninstall needs it)."""
    text = (ROOT / 'install.ps1').read_text(encoding='utf-8').replace('\r\n', '\n')
    step = text[text.index("  foreach ($old in @('auto-update-asked.txt'"):]
    step = step[:step.index('\n  }\n') + 5]
    (pc.folder / 'auto-update.json').write_text(json.dumps({'pc': 'on', 'repos': {'x': 'on'}, 'settings': settings}))
    (pc.folder / 'auto-update-asked.txt').write_text('s')
    head = "$ErrorActionPreference = 'Stop'\n$StateDir = '%s'\nfunction Invoke-Change($d, [scriptblock]$b) { & $b }\n" % pc.folder
    p = subprocess.run([shutil.which('pwsh') or 'powershell', '-NoProfile', '-Command', head + step], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=pc.env, timeout=120)
    assert p.returncode == 0, p.stderr
    assert not (pc.folder / 'auto-update-asked.txt').exists() and (pc.folder / 'auto-update.json').exists() == stays
