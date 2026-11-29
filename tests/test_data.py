"""Data safety tests: nothing gets lost when YAK saves, exports, imports or upgrades old files."""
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
