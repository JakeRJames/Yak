"""Shared set-up for YAK's browser tests.

Every test gets a fresh browser page on a phone-sized screen, in UK time, with the clock fixed at
15 Nov 2026 12:00 so date-based figures (Payments, History, goal dates) are the same on every run.
YAK is served over a local web server, the way GitHub Pages serves it.
"""
import functools, http.server, json, os, subprocess, sys, threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = '2026-11-15T12:00:00'  # a Sunday; bills on the 8th and 12th have gone, the 15th leaves today


@pytest.fixture(scope='session')
def site(tmp_path_factory):
    """Serve the repo (index.html) and a fresh demo build (demo/index.html) on localhost."""
    demo = tmp_path_factory.mktemp('www') / 'demo'
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'build-demo.py'), str(demo)], check=True, capture_output=True)
    www = demo.parent
    for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png'):
        os.symlink(os.path.join(ROOT, f), www / f)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(www))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown()


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class App:
    """A YAK page plus helpers. errors collects any JavaScript error the page throws."""

    def __init__(self, page):
        self.page, self.errors = page, []
        page.on('pageerror', lambda e: self.errors.append(str(e)))

    def js(self, expr, arg=None):
        """Run an expression inside YAK, where its own variables (S, calc, HH ...) are in scope."""
        return self.page.evaluate(f'(arg) => ({expr})', arg)

    def text(self):
        return self.page.inner_text('body')

    def no_errors(self):
        assert not self.errors, 'YAK threw: ' + ' | '.join(self.errors)


@pytest.fixture
def open_app(site, browser):
    """open_app(data=None, meta=None, path='/', mobile=True, now=NOW, extra=None) -> App.

    data/meta are saved into YAK's storage before it starts (data is the S object, as in an export).
    """
    ctxs = []

    def go(data=None, meta=None, path='/', mobile=True, now=NOW, extra=None):
        ctx = browser.new_context(
            viewport={'width': 390, 'height': 844} if mobile else {'width': 1280, 'height': 900},
            timezone_id='Europe/London', locale='en-GB', accept_downloads=True,
            user_agent=None if not mobile else 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Mobile Safari/537.36')
        ctxs.append(ctx)
        page = ctx.new_page()
        page.clock.install(time=now)
        seed = {'budgit.v1': json.dumps(data) if data is not None else None,
                'budgit.meta': json.dumps(meta if meta is not None else {'fresh': False, 'lastOpen': now + 'Z'}),
                'yak.tour': '1'}  # the welcome tour has its own test
        seed.update(extra or {})
        page.add_init_script(
            'if(!sessionStorage.getItem("seeded")){sessionStorage.setItem("seeded","1");localStorage.clear();'
            + ''.join(f'localStorage.setItem({json.dumps(k)},{json.dumps(v)});' for k, v in seed.items() if v is not None)
            + '}delete window.showSaveFilePicker;')  # downloads go through the normal browser download in tests
        app = App(page)
        page.goto(site + path)
        page.wait_for_function('() => typeof render === "function" && document.querySelector("main,#app,body")')
        page.wait_for_timeout(300)
        return app

    yield go
    for c in ctxs:
        c.close()


def household(**over):
    """A worked-example manager household. Figures are checked by hand in test_calc.py."""
    d = {
        'tab': 'dash', 'fc': {}, 'fcStart': 0, 'goal': {'a': 0}, 'name': 'Jake',
        'home': {'people': 3, 'budget': 0, 'months': 0, 'rentTotal': 1500, 'rentDate': '15th', 'bills': [
            {'n': 'Energy', 'a': 120, 'd': '8th', 't': 'split'},
            {'n': 'Water', 'a': 30, 'd': '23rd', 't': 'split'},
            {'n': 'Broadband', 'a': 30, 'd': '28th', 't': 'split'},
            {'n': 'TV', 'a': 15, 'd': '', 't': 'each'}]},
        'me': {'salary': 3000, 'spend': 400, 'fromAcct': 'yes', 'bills': [
            {'n': 'Phone', 'a': 30, 'd': '12th'},
            {'n': 'Car', 'a': 200, 'd': '20th'}]},
        'lastChange': '2026-11-14T10:00:00.000Z', 'reviewed': '2026-11-14T10:00:00.000Z',
    }
    for k, v in over.items():
        d[k] = v
    return d
