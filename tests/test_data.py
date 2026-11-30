"""Data safety tests: nothing gets lost when YAK saves, exports, imports or upgrades old files."""
import pytest
import json
from conftest import household

KEEP = ['home', 'me', 'fc', 'fcStart', 'goal', 'name']


def export_file(app, tmp_path):
    with app.page.expect_download() as dl:
        app.js('doExport()')
    path = tmp_path / 'yak-data.json'
    dl.value.save_as(path)
    return path


def import_file(app, path):
    app.page.set_input_files('#imp', str(path))
    app.page.wait_for_function('() => !!PEND || !!PPK || !!MSG')
    assert app.js('MSG') in (None, ''), app.js('MSG')
    app.js('applyImport()')
    app.page.wait_for_timeout(200)


def strip(d):
    """The parts of the data a person typed in (YAK adds its own update stamps to bills)."""
    o = {k: json.loads(json.dumps(d.get(k))) for k in KEEP}
    for side in ('home', 'me'):
        for b in o[side]['bills']:
            b.pop('u', None)
    return o


def test_changes_are_saved_and_survive_reopening(open_app):
    app = open_app(data=household())
    app.js('(S.home.bills[0].a=133, save(), 0)')
    app.page.reload()
    app.page.wait_for_function('() => typeof calc === "function"')
    assert app.js('S.home.bills[0].a') == 133


def test_export_then_import_gives_back_the_same_data(open_app, tmp_path):
    src = household(fcStart=2500, goal={'a': 9000}, fc={'2027-01': [{'n': 'Holiday', 'a': 800}]})
    a = open_app(data=src, mobile=False)
    before = strip(a.js('S'))
    path = export_file(a, tmp_path)
    j = json.loads(path.read_text())
    assert j['app'] == 'YAK' and j['version'] == a.js('VERSION')

    b = open_app(data=household(name='Someone else'), mobile=False)
    import_file(b, path)
    assert strip(b.js('S')) == before
    a.no_errors(); b.no_errors()


def test_old_budgit_file_imports_and_is_upgraded(open_app, tmp_path):
    """A v1 budg.it file: rent was a bill row, and there were no update stamps, log, goal or snapshots."""
    old = {'tab': 'dash', 'fc': {}, 'fcStart': 0,
           'home': {'people': 3, 'budget': 0, 'months': 0, 'bills': [
               {'n': 'Rent', 'a': 650, 'd': '15th', 't': 'each'},
               {'n': 'Water', 'a': 30, 'd': '23rd', 't': 'split'}]},
           'me': {'salary': 3000, 'spend': 400, 'bills': [{'n': 'Phone', 'a': 30}]}}
    path = tmp_path / 'budgit.json'
    path.write_text(json.dumps(old))
    app = open_app(data=household(), mobile=False)
    import_file(app, path)
    S = app.js('S')
    assert S['home']['rentTotal'] == 1950 and S['home']['rentDate'] == '15th'
    assert [b['n'] for b in S['home']['bills']] == ['Water']
    assert S['goal'] == {'a': 0} and isinstance(S['log'], list) and isinstance(S['snap'], dict)
    assert app.js('calc().share') == 660
    app.no_errors()


def test_export_wrapped_v4_file_imports(open_app, tmp_path):
    """Files from v4 onwards wrap the data: {app, version, exported, device, data}."""
    path = tmp_path / 'v4.json'
    path.write_text(json.dumps({'app': 'YAK', 'version': '4.3.0', 'exported': '2026-11-16T10:00:00Z', 'device': 'iPhone', 'data': household(name='From v4')}))
    app = open_app(data=household(), mobile=False)
    import_file(app, path)
    assert app.js('S.name') == 'From v4'


def test_not_a_yak_file_is_refused_and_nothing_changes(open_app, tmp_path):
    path = tmp_path / 'other.json'
    path.write_text(json.dumps({'hello': 'world'}))
    app = open_app(data=household(), mobile=False)
    app.page.set_input_files('#imp', str(path))
    app.page.wait_for_function('() => !!MSG')
    assert 'Import failed' in app.js('MSG')
    assert app.js('S.name') == 'Jake'


def test_import_never_switches_live_sharing_off(open_app, tmp_path):
    live = {'id': 'a' * 32, 'k': 'B' * 43, 'w': 'c' * 64, 'sig': 'x', 'at': None}
    app = open_app(data=household(sync=live), mobile=False)
    path = tmp_path / 'nosync.json'
    path.write_text(json.dumps({'app': 'YAK', 'version': '5.0.0', 'data': household()}))
    import_file(app, path)
    s = app.js('S.sync')
    assert s and s['id'] == live['id'] and s['w'] == live['w']


def test_housemate_house_bills_are_read_only(open_app):
    pack = {'app': 'YAK', 'type': 'household-pack', 'format': 1, 'from': 'Jake', 'exported': '2026-11-14T10:00:00Z',
            'home': {k: v for k, v in household()['home'].items()}}
    hh = {'pack': pack, 'imported': '2026-11-14T10:00:00Z', 'name': 'yak-household-pack.json', 'diff': []}
    d = household()
    d['home']['bills'] = []  # the housemate's own copy is replaced by the pack
    app = open_app(data=d, extra={'yak.household': json.dumps(hh)})
    assert app.js('HM()') is True
    assert [b['n'] for b in app.js('S.home.bills')] == ['Energy', 'Water', 'Broadband', 'TV']
    app.js('tab("home")')
    app.page.wait_for_timeout(150)
    taps = app.page.eval_on_selector_all('[onclick]', 'els => els.map(e => e.getAttribute("onclick"))')
    assert not [t for t in taps if "billSheet('home'" in t or 'rentSheet(' in t], 'a housemate can open a house bill to edit it'
    app.no_errors()


# ---------- Damaged files and damaged saved data (Ethereal 1.5.3) ----------

def stored(app):
    return app.js('localStorage.getItem("budgit.v1")')


def try_import(app, tmp_path, data):
    path = tmp_path / 'damaged.json'
    path.write_text(json.dumps(data))
    app.page.set_input_files('#imp', str(path))
    app.page.wait_for_function('() => !!PEND || !!MSG')
    return app.js('MSG')


def test_damaged_file_is_refused_with_the_reason_and_nothing_changes(open_app, tmp_path):
    app = open_app(data=household(), mobile=False)
    before = stored(app)
    bad = household(name='Damaged')
    bad['home']['bills'][1]['a'] = 'abc'
    msg = try_import(app, tmp_path, bad)
    assert msg.startswith('Import failed') and 'Water' in msg and 'not a number' in msg
    assert app.js('PEND') is None and stored(app) == before and app.js('S.name') == 'Jake'
    for broken in [{'home': {}, 'me': {'bills': 'x'}}, {'home': {'bills': [None]}, 'me': {}}, {'home': [], 'me': {}}, [1, 2]]:
        app.js('(MSG=null,0)')
        assert try_import(app, tmp_path, broken).startswith('Import failed'), broken
    assert stored(app) == before
    app.no_errors()


def test_numbers_saved_as_text_and_odd_values_are_tidied_on_import(open_app, tmp_path):
    d = household(tab='nope', goal='x', snap=[1])
    d['me']['salary'] = '£3,000'
    d['home']['bills'][0]['a'] = '120'
    d['home']['bills'][0]['t'] = 'weird'
    app = open_app(data=household(), mobile=False)
    assert try_import(app, tmp_path, d) in (None, '')
    app.js('applyImport()')
    S = app.js('S')
    assert S['me']['salary'] == 3000 and S['home']['bills'][0]['a'] == 120 and S['home']['bills'][0]['t'] == 'split'
    assert S['tab'] == 'dash' and S['goal'] == {'a': 0} and S['snap'] != [1]
    assert app.js('calc().save') == pytest.approx(1795)
    app.no_errors()


def test_if_applying_an_import_fails_everything_is_put_back(open_app, tmp_path):
    app = open_app(data=household(), mobile=False)
    before = stored(app)
    assert try_import(app, tmp_path, household(name='New')) in (None, '')
    app.js('(window.hhApply0=hhApply, hhApply=()=>{throw new Error("boom")}, 0)')
    app.js('applyImport()')
    assert 'nothing was changed' in app.js('MSG')
    assert stored(app) == before and app.js('S.name') == 'Jake'


@pytest.mark.parametrize('raw', ['{"home":{"bills":[{"a":"abc"}]},"me":{"bills":"x"}}', '{not json', '{"home":{"bills":[]},"me":{"bills":[{"n":"Car","a":{}}]}}'])
def test_damaged_saved_data_shows_the_recovery_screen_and_is_left_alone(open_app, raw):
    app = open_app(extra={'budgit.v1': raw})
    t = app.text()
    assert "couldn't read your saved data" in t and 'Import a backup' in t and 'Start fresh' in t
    assert 'needs a web browser' not in t
    app.page.wait_for_timeout(500)
    assert stored(app) == raw, 'the damaged data was changed before the person chose'
    app.no_errors()


def test_start_fresh_keeps_a_copy_of_the_damaged_data(open_app):
    raw = '{"home":{"bills":"x"},"me":{}}'
    app = open_app(extra={'budgit.v1': raw})
    app.page.click('button:has-text("Start fresh")')
    app.page.wait_for_load_state()
    app.page.wait_for_function('() => typeof calc === "function"')
    app.page.wait_for_timeout(300)
    assert json.loads(app.js('localStorage.getItem("yak.broken")'))['raw'] == raw
    assert "couldn't read" not in app.text() and app.js('BROKEN') is None
    app.no_errors()


def test_import_a_backup_from_the_recovery_screen(open_app, tmp_path):
    app = open_app(extra={'budgit.v1': '{not json'})
    path = tmp_path / 'backup.json'
    path.write_text(json.dumps({'app': 'YAK', 'version': '5.5.2', 'data': household(name='Restored')}))
    with app.page.expect_file_chooser() as fc:
        app.page.click('button:has-text("Import a backup")')
    fc.value.set_files(str(path))
    app.page.wait_for_function('() => !!PEND')
    app.js('applyImport()')
    assert app.js('S.name') == 'Restored'
    assert json.loads(stored(app))['name'] == 'Restored'
    assert json.loads(app.js('localStorage.getItem("yak.broken")'))['raw'] == '{not json'
    app.no_errors()


def test_recovery_screen_waits_behind_the_passcode(open_app):
    app = open_app(data=household())
    app.page.evaluate("async () => { await lockSet('4821') }")
    app.js('(localStorage.setItem("budgit.v1","{not json"),0)')
    app.page.reload()
    app.page.wait_for_function('() => typeof calc === "function"')
    app.page.wait_for_timeout(300)
    assert app.js('LOCKED') is True and 'Download the damaged data' not in app.text()
