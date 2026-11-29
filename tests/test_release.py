"""Release checks: every version field matches and nothing that ships is empty (tools/release.py)."""
import os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = ['tools/release.py']


def run(cwd, *a):
    return subprocess.run([sys.executable, *TOOL, *a], cwd=cwd, capture_output=True, text=True)


def test_this_release_is_complete():
    r = run(ROOT, 'check')
    assert r.returncode == 0, r.stdout + r.stderr


def copy(tmp_path):
    d = tmp_path / 'yak'
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns('.git', 'node_modules', '__pycache__', '.pytest_cache'))
    return d


def test_check_catches_an_empty_sw_js(tmp_path):
    d = copy(tmp_path)
    (d / 'sw.js').write_text('')
    r = run(d, 'check')
    assert r.returncode == 1 and 'sw.js is empty' in r.stdout


def test_check_catches_a_missed_version_field(tmp_path):
    d = copy(tmp_path)
    s = (d / 'index.html').read_text(encoding='utf-8')
    s = s.replace('<meta name="version" content="', '<meta name="version" content="0.', 1)
    (d / 'index.html').write_text(s, encoding='utf-8')
    r = run(d, 'check')
    assert r.returncode == 1 and 'meta_version' in r.stdout


def test_bump_keeps_everything_in_step(tmp_path):
    d = copy(tmp_path)
    assert run(d, 'patch', "A fix, with an apostrophe's worth").returncode == 0
    assert run(d, 'check').returncode == 0
