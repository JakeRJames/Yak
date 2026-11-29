"""Security tests: names can't run code, shared bills stay encrypted, the passcode works."""
import json
from conftest import household

EVIL = '<img src=x onerror="window.__pwned=1">'


def test_names_with_code_in_them_show_as_plain_text_everywhere(open_app):
    d = household(name=EVIL, fc={'2026-12': [{'n': EVIL, 'a': 100}]}, goal={'a': 5000})
    d['home']['bills'][0]['n'] = EVIL
    d['me']['bills'][0]['n'] = EVIL
    app = open_app(data=d)
    for t in ['dash', 'home', 'me', 'pay', 'fc', 'hist', 'sim', 'log', 'help']:
        app.js('tab(arg)', t)
        app.page.wait_for_timeout(100)
    for sheet in ["billSheet('home',0)", "billSheet('me',0)", 'moreOpen()', 'nameSheet()', 'goalSheet()']:
        app.js(f'({sheet}, 0)')
        app.page.wait_for_timeout(150)
        app.js('(sheetClose(), 0)')
    app.page.wait_for_timeout(200)
    assert app.js('window.__pwned') is None, 'a bill name ran as code'
    assert app.page.query_selector('img[src="x"]') is None, 'a bill name was inserted as HTML'
    app.no_errors()


def test_shared_bills_round_trip_and_wrong_key_fails(open_app):
    app = open_app(data=household())
    r = app.page.evaluate('''async () => {
        const id = hexr(16), k = b64u(crypto.getRandomValues(new Uint8Array(32)));
        const other = b64u(crypto.getRandomValues(new Uint8Array(32)));
        const box = await sySeal(id, k, {home: S.home});
        const back = await syOpen(id, k, box);
        const fails = async f => { try { await f(); return false } catch (e) { return true } };
        const flip = box.slice(0, 30) + (box[30] === 'A' ? 'B' : 'A') + box.slice(31);
        return {
            same: JSON.stringify(back.home) === JSON.stringify(S.home),
            readable: box.includes('Energy') || box.includes('Broadband'),
            wrongKey: await fails(() => syOpen(id, other, box)),
            otherHousehold: await fails(() => syOpen(hexr(16), k, box)),
            tampered: await fails(() => syOpen(id, k, flip)),
        } }''')
    assert r == {'same': True, 'readable': False, 'wrongKey': True, 'otherHousehold': True, 'tampered': True}


def test_passcode_right_and_wrong(open_app):
    app = open_app(data=household())
    r = app.page.evaluate('''async () => {
        await lockSet('4821');
        return {ok: await lockCheck('4821'), wrong: await lockCheck('4812'), stored: localStorage.getItem('yak.lock')} }''')
    assert r['ok'] is True and r['wrong'] is False
    assert '4821' not in r['stored']
    assert json.loads(r['stored'])['i'] >= 100000


def test_locked_app_hides_figures(open_app):
    app = open_app(data=household())
    app.page.evaluate("async () => { await lockSet('4821') }")
    app.page.reload()
    app.page.wait_for_function('() => typeof calc === "function"')
    app.page.wait_for_timeout(300)
    assert app.js('LOCKED') is True
    assert '1,795' not in app.text()
