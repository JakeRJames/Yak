"""Diagnostics log and admin page (Ethereal 1.6).

The real admin passcode is never in the repo, so each test swaps in the hash of a test passcode.
The important checks are the privacy ones: a report never carries figures, names, invite keys or tokens.
"""
import base64, hashlib, json

from conftest import household

PW = 'test-admin-pass'
SALT = b'0123456789abcdef'
TEST_ADMIN = {'s': base64.b64encode(SALT).decode(), 'i': 1000,
              'h': base64.b64encode(hashlib.pbkdf2_hmac('sha256', PW.encode(), SALT, 1000)).decode()}


def with_test_pass(app):
    app.js('(ADMIN=arg, 0)', TEST_ADMIN)


def four_taps(app):
    app.js('tab("help")')
    app.page.wait_for_timeout(800)  # let the page settle so the taps land quickly
    for _ in range(4):
        app.page.click('summary[onclick="admTap()"]')
    app.page.wait_for_timeout(400)


def test_four_taps_ask_for_the_passcode_and_three_do_not(open_app):
    app = open_app(data=household())
    with_test_pass(app)
    app.js('tab("help")')
    for _ in range(3):
        app.page.click('summary[onclick="admTap()"]')
    app.page.wait_for_timeout(300)
    assert not app.page.is_visible('#admin')
    app.page.wait_for_timeout(1600)  # taps further apart don't count
    four_taps(app)
    assert app.page.is_visible('#admin')
    app.no_errors()


def test_wrong_passcode_is_refused_and_right_one_opens(open_app):
    app = open_app(data=household())
    with_test_pass(app)
    four_taps(app)
    app.page.fill('#admin', 'nope')
    app.page.press('#admin', 'Enter')
    app.page.wait_for_timeout(400)
    assert 'not right' in app.page.inner_text('#admerr')
    app.page.fill('#admin', PW)
    app.page.press('#admin', 'Enter')
    app.page.wait_for_timeout(500)
    sheet = app.page.inner_text('#sheet')
    assert 'Diagnostics for this device' in sheet and 'Copy report' in sheet
    assert app.js('dlGet().some(e => e.k === "admin")')
    app.no_errors()


def test_passcode_is_not_in_the_page(open_app):
    app = open_app(data=household())
    assert app.js('Object.keys(ADMIN).sort().join()') == 'h,i,n,s'


def test_uncaught_error_is_logged_with_stack_and_offers_copy_details(open_app):
    app = open_app(data=household())
    app.js('(s => (s.textContent = "throw new Error(\'Boom in test\')", document.body.appendChild(s), 0))(document.createElement("script"))')
    app.page.wait_for_timeout(300)
    log = app.js('dlGet()')
    err = [e for e in log if e['k'] == 'error']
    assert err and 'Boom in test' in err[-1]['m'] and err[-1].get('s')
    assert app.page.is_visible('#dlt') and 'Copy details' in app.page.inner_text('#dlt')


def test_report_never_carries_figures_names_or_keys(open_app):
    d = household()
    d['name'] = 'Zebedee'
    d['home']['bills'][0]['n'] = 'Secret Water Co'
    d['home']['bills'][0]['a'] = 987.65
    d['sync'] = {'id': 'a' * 32, 'k': 'K' * 43, 'w': 'W' * 40}
    app = open_app(data=d)
    # messages that try to smuggle data in
    app.js('''(dlog("error", "Unexpected token, \\"Zebedee owes 987.65\\" is not valid JSON"),
               dlog("sync", "Send failed for Secret Water Co £987.65 at https://x.dev/#join=" + "a".repeat(32) + "." + "K".repeat(43)),
               dlog("error", "The amount for Secret Water Co is not a number (\\"abc\\")."), 0)''')
    report = app.js('dlReport()')
    for bad in ('Zebedee', 'Secret Water Co', '987.65', '987', 'a' * 32, 'K' * 43, 'W' * 40, 'abc'):
        assert bad not in report, f'{bad!r} leaked into the report'
    assert 'YAK diagnostics' in report and 'Version:' in report and 'House bills: ' in report
    app.no_errors()


def test_copy_details_falls_back_to_a_text_box(open_app):
    app = open_app(data=household())
    app.js('(navigator.clipboard.writeText = () => Promise.reject(new Error("no")), 0)')
    app.js('dlCopy(null)')
    app.page.wait_for_timeout(400)
    assert 'YAK diagnostics' in app.page.input_value('#dlrt')
    app.no_errors()


def test_log_keeps_the_last_200_and_folds_repeats(open_app):
    app = open_app(data=household())
    app.js('(localStorage.removeItem(DLK), 0)')
    app.js('(dlog("sync", "Fetch failed: x"), dlog("sync", "Fetch failed: x"), dlog("sync", "Fetch failed: x"), 0)')
    log = app.js('dlGet()')
    assert len(log) == 1 and log[0]['n'] == 3
    app.js('(Array.from({length: 250}, (_, i) => dlog("t", "event " + i)), 0)')
    log = app.js('dlGet()')
    assert len(log) == 200 and log[-1]['m'] == 'event 249'


def test_damaged_data_is_logged_and_recovery_offers_copy_details(open_app):
    app = open_app(data=None, extra={'budgit.v1': '{not json'})
    assert 'Copy details' in app.text()
    assert app.js('dlGet().some(e => e.k === "data")')
    report = app.js('dlReport()')
    assert 'damaged' in report
