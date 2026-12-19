"""Smoke tests: YAK opens, and every tab, sheet and prompt opens without an error.

The screen list comes from the demo builder (tools/build-demo.py), which already lists every screen and prompt
for each user type, so a new screen added to the demo is tested automatically.
"""
import pytest
from conftest import household

TABS = ['dash', 'home', 'me', 'pay', 'more', 'fc', 'hist', 'sim', 'log', 'help', 'privacy']


def test_fresh_install_opens(open_app):
    """A brand-new phone with nothing saved: YAK starts with its starting values and no errors."""
    app = open_app(data=None, meta={})
    assert 'YAK' in app.text()
    assert app.js('S.home.bills.length') > 0
    app.no_errors()


def test_every_tab_opens(open_app):
    app = open_app(data=household())
    for t in TABS:
        app.js('tab(arg)', t)
        app.page.wait_for_timeout(120)
        assert app.js('S.tab') == t
        assert len(app.text()) > 100, f'{t} tab came up empty'
    app.no_errors()


def test_every_tab_opens_on_desktop(open_app):
    app = open_app(data=household(), mobile=False)
    for t in TABS:
        app.js('tab(arg)', t)
        app.page.wait_for_timeout(80)
    app.no_errors()


def test_welcome_tour_runs_to_the_end(open_app):
    app = open_app(data=household(), extra={'yak.tour': None})
    app.js('tourStart()')
    for _ in range(15):
        app.page.wait_for_timeout(150)
        if not app.js('!!TR'):
            break
        app.js('tourGo(1)')
    app.no_errors()


def demo_items(app, ut):
    app.page.click('#tourb')
    app.page.click(f'#tourut button[data-u="{ut}"]')
    app.page.wait_for_timeout(150)
    names = app.page.eval_on_selector_all('#tourl button', 'bs => bs.map(b => b.textContent)')
    app.page.click('#tourb')
    return names


@pytest.mark.parametrize('ut', ['mgr', 'hm'])
def test_every_demo_screen_opens(open_app, ut):
    """Opens every screen and prompt in the demo for Manager and Housemate."""
    app = open_app(path='/demo/', data=None, meta=None, extra={'budgit.v1': None, 'budgit.meta': None})
    names = demo_items(app, ut)
    assert len(names) > 20, 'the demo screen list is missing'
    failed = []
    for i, name in enumerate(names):
        app.errors.clear()
        app.js('(typeof TR!=="undefined"&&TR&&tourEnd(),typeof sheetClose==="function"&&sheetClose(),0)')
        if app.page.is_hidden('#tourp'):
            app.page.click('#tourb')
        if ut == 'hm' and not app.page.is_visible('#tourut button.on[data-u="hm"]'):
            app.page.click('#tourut button[data-u="hm"]')
            app.page.wait_for_timeout(100)
        app.page.click(f'#tourl button[data-i="{i}"]')
        app.page.wait_for_timeout(350)
        demo_msg = app.js('typeof MSG === "string" && MSG.startsWith("Demo:") ? MSG : ""')
        if app.errors or demo_msg:
            failed.append(f'{name}: {demo_msg or " | ".join(app.errors)}')
    assert not failed, 'Screens that broke:\n  ' + '\n  '.join(failed)
