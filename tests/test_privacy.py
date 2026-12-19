"""Transparency notice (Liquid 1.2): opened from More, covers storage, export, import, sync and reminders, risks with mitigations,
and its 'On this device now' table reflects this device's real settings."""
from conftest import household


def test_more_opens_transparency_notice(open_app):
    app = open_app(data=household())
    app.js('tab("more")')
    assert 'Transparency notice' in app.text()
    app.page.click('text=Transparency notice')
    app.page.wait_for_timeout(150)
    assert app.js('S.tab') == 'privacy'
    t = app.text()
    for want in ['The short version', 'On this device now', 'Where it is stored on your device', 'Exporting your data',
                 'Importing data and household packs', 'Live sharing (the sharing service)', 'Bill reminders (notifications)',
                 'Risks and how they are reduced']:
        assert want in t, want
    app.no_errors()


def test_notice_covers_the_technical_facts(open_app):
    app = open_app(data=household(tab='privacy'))
    app.js('document.querySelectorAll(".hp details").forEach(d=>d.open=true)')
    t = app.text()
    for want in ['budgit.v1', 'yak.household', 'yak.lock', 'yak.log', 'yak-data.json', 'yak-household-pack.json',
                 'AES-256-GCM', 'PBKDF2-SHA-256', '150,000 rounds', 'SHA-256 hash', 'RFC 8291', 'yak-sync.jake-rjames.workers.dev',
                 'not encrypted', 'R1. ', 'R11. ', 'How it is reduced', 'What is left:']:
        assert want in t, want
    app.no_errors()


def test_device_status_reflects_settings(open_app):
    app = open_app(data=household(tab='privacy', sync={'id': 'a' * 32, 'k': 'b' * 43, 'w': 'c' * 64, 'sig': '', 'at': None}))
    t = app.text()
    assert 'Managing the bills' in t and 'On: this device sends the house bills' in t and 'Not exported yet' in t
    app.no_errors()


def test_back_to_more(open_app):
    app = open_app(data=household(tab='privacy'))
    app.page.click('.backl')
    assert app.js('S.tab') == 'more'
    app.no_errors()


def test_notice_gives_no_attack_hints(open_app):
    """Liquid 1.2.1: no how-to for getting round the lock, and no promise to act on requests (a social engineering route)."""
    app = open_app(data=household(tab='privacy'))
    app.js('document.querySelectorAll(".hp details").forEach(d=>d.open=true)')
    t = app.text()
    assert 'reload' not in t.lower() and 'Ask Jake' not in t
    assert 'Watch out for scams' in t
    app.no_errors()
