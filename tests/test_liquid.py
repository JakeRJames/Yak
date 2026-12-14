"""Liquid screens: main bill payer figures, Free till payday, Ask, More, Timeline, swipe-delete with Undo.

The worked example is household() on Sunday 15 Nov 2026 (conftest NOW). Three people, the house bills come out of Jake's account:
  Leaving this month (full bills): Energy 120 (8th, paid), Phone 30 (12th, paid), Rent 1500 (15th, today),
  Car 200 (20th), Water 30 (23rd), Broadband 30 (28th) = 1910. TV (each, 3 x 15) has no date, so it is not counted.
  Still to come after today: Car 200 + Water 30 + Broadband 30 = 260 leaving the account.
  Jake's share of that: Car 200 + Water 10 + Broadband 10 = 220, so he is covering 40 for his housemates.
  His share of the whole month: 40 + 30 + 500 + 200 + 10 + 10 = 790.
  Each housemate owes the individual share: rent 500 + energy 40 + water 10 + broadband 10 + TV 15 = 575, so 1150 is owed.
  Free till payday: 400 spend over 30 days = 13.33 a day, 15 days to the 30th = 200.00.
"""
from conftest import household


def pay_text(app):
    app.js('tab("pay")')
    app.page.wait_for_timeout(150)
    return app.text()


def test_main_bill_payer_card(open_app):
    app = open_app(data=household())
    t = pay_text(app)
    for want in ['Leaving account', '£260.00', 'of £1,910.00', 'Your share', '£220.00', 'of £790.00',
                 'Owed to you', '£1,150.00', 'Covering for housemates', '£40.00', 'Leaving today', 'Rent']:
        assert want in t, want
    assert 'TV\nNo date · tap to add' in t and '£45.00' in t  # undated bills listed, not counted
    app.no_errors()


def test_full_and_my_share(open_app):
    app = open_app(data=household())
    pay_text(app)
    full = app.js('[...document.querySelectorAll(".bl .bf")].map(b=>b.textContent).join("|")')
    assert 'Water' in full and '£30.00' in full and 'yours £10.00' in full
    app.js('(PMINE=true,render())')
    mine = app.js('[...document.querySelectorAll(".bl .bf")].map(b=>b.textContent).join("|")')
    assert 'of £30.00' in mine and 'of £1,500.00' in mine
    app.no_errors()


def test_bills_collected_separately_keeps_payments(open_app):
    """Decision 5: the Payments tab stays, shows your share of each bill, one figure, and no Paid back."""
    app = open_app(data=household(me={**household()['me'], 'fromAcct': 'no'}))
    assert 'pay' in app.js('bnItems().map(b=>b[0])')
    t = pay_text(app)
    assert 'Paid back' not in t and 'Leaving account' not in t
    assert '£220.00' in t  # Car 200 + Water 10 + Broadband 10 still to come
    app.no_errors()


def test_marking_a_housemate_paid_still_works(open_app):
    """Regression: the payday setter once shared the name paySet and broke Paid back."""
    app = open_app(data=household())
    app.js('(tab("pay"),pseg("mates"))')
    app.js('payTick("2026-11",0)')
    assert app.js('S.pay.m["2026-11"].p[0]') == 575
    assert app.js('payDay()') == 0
    app.js('pdSet(19)')
    assert app.js('S.me.payday') == 19
    app.no_errors()


def test_free_till_payday_and_its_explanation(open_app):
    app = open_app(data=household())
    assert app.js('freeInfo().free') == 200
    app.js('freeSheet()')
    app.page.wait_for_timeout(400)
    assert 'does not see your bank balance' in app.page.inner_text('#sheet')
    app.no_errors()


def test_ask_answers_on_the_device(open_app):
    app = open_app(data=household())
    a = app.js('askAnswer("How is free till payday worked out?")')
    assert a['h'] == 'How it is worked out' and '£200.00' in a['b']
    assert app.js('askAnswer("Can I afford £50?").h') == 'Yes, comfortably'
    assert app.js('askAnswer("Can I afford £500?").h') == 'Not quite'
    assert 'Car' in app.js('askAnswer("Next bill?").b') or 'Rent' in app.js('askAnswer("Next bill?").b')
    assert app.js('askAnswer("Who owes me?").h') == 'Owed to you £1,150.00'
    app.js('(askOpen(),askSend("What do I save?"))')
    assert 'a month' in app.page.inner_text('#askp')
    app.no_errors()


def test_more_page_and_timeline_keys(open_app):
    app = open_app(data=household())
    app.js('tab("more")')
    assert 'Timeline' in app.text() and 'Take the tour' in app.text()
    for old in ['fc', 'hist']:  # old keys open the two halves of Timeline
        app.js('tab(arg)', old)
        assert 'Next 12 months' in app.text() and 'Past' in app.text()
    app.no_errors()


def test_delete_a_bill_and_undo(open_app):
    app = open_app(data=household(tab='home'))
    app.js('billDelAt("home",1)')
    assert app.js('S.home.bills.map(b=>b.n).join()') == 'Energy,Broadband,TV'
    app.page.click('#toast button')
    assert app.js('S.home.bills.map(b=>b.n).join()') == 'Energy,Water,Broadband,TV'
    app.no_errors()


def test_bill_sheet_saves_as_you_type(open_app):
    app = open_app(data=household(tab='home'))
    app.js('billSheet("home",0)')
    app.page.fill('#bs-a', '150')
    app.page.wait_for_timeout(500)
    app.js('sheetClose()')
    assert app.js('S.home.bills[0].a') == 150
    assert app.js('JSON.parse(localStorage.getItem("budgit.v1")).home.bills[0].a') == 150
    app.no_errors()


def test_housemate_does_not_see_the_household_total(open_app):
    """Decision 4."""
    app = open_app(path='/demo/', data=None, meta=None, extra={'budgit.v1': None, 'budgit.meta': None})
    app.page.click('#tourb')
    app.page.click('#tourut button[data-u="hm"]')
    app.page.wait_for_timeout(150)
    app.page.click('#tourl button:text-is("House (read only)")')
    app.page.wait_for_timeout(400)
    t = app.text()
    assert 'read only' in t.lower() and 'household total' not in t.lower()
    app.no_errors()


def test_parity_figures_live_showed_are_still_shown(open_app):
    """Regression against Ethereal 1.6.0: figures the old screens showed that the redesign must keep."""
    app = open_app(data=household(me={**household()['me'], 'fromAcct': 'no'}))
    app.js('tab("home")')
    assert '£1,725.00 household total' in app.text()  # the manager still sees the household total
    app.js('tab("me")')
    t = app.text()
    assert 'Total bills out of your account' in t and '£805.00' in t  # 575 share + 230 personal
    assert 'Income minus bills' in t and '£2,195.00' in t
    app.js('tab("pay")')
    t = app.text()
    assert 'TV\nNo date' in t and '£15.00' in t  # housemate: listed, not tappable
    app.no_errors()
