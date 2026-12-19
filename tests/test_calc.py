"""Calculation tests: the money figures YAK shows are right.

Worked example (household() in conftest.py), 3 people, clock fixed at Sun 15 Nov 2026:
  House:     Rent 1,500 (15th) · Energy 120 split (8th) · Water 30 split (23rd) · Broadband 30 split (28th) · TV 15 each (no date)
  Personal:  income 3,000 · spend 400 · Phone 30 (12th) · Car 200 (20th)

  House total  = 1500 + 120 + 30 + 30 + 15×3              = 1,725.00
  Your share   = 1500/3 + 120/3 + 30/3 + 30/3 + 15        =   575.00
  Personal     = 30 + 200                                  =   230.00
  Saving       = 3000 − 230 − 575 − 400                    = 1,795.00  (60% of income)
  If you pay every house bill: out 1,955, back from housemates 1,150, saving still 1,795.
"""
import pytest
from conftest import household

approx = lambda x: pytest.approx(x, abs=0.005)


def calc(app):
    return app.js('calc()')


def test_house_total_and_share(open_app):
    c = calc(open_app(data=household()))
    assert c['p'] == 3
    assert c['total'] == approx(1725)
    assert c['share'] == approx(575)


def test_saving_when_you_pay_all_house_bills(open_app):
    c = calc(open_app(data=household()))
    assert c['mine'] == approx(230)
    assert c['out'] == approx(1955)
    assert c['back'] == approx(1150)
    assert c['save'] == approx(1795)


def test_saving_is_the_same_whoever_pays_the_bills(open_app):
    d = household()
    d['me']['fromAcct'] = 'no'
    c = calc(open_app(data=d))
    assert c['out'] == approx(805)
    assert c['back'] == approx(0)
    assert c['save'] == approx(1795)


@pytest.mark.parametrize('people,share', [(1, 1695), (2, 855), (3, 575)])
def test_share_for_one_two_and_three_people(open_app, people, share):
    d = household()
    d['home']['people'] = people
    c = calc(open_app(data=d))
    assert c['share'] == approx(share)
    assert c['total'] == approx(1500 + 180 + 15 * people)


def test_home_shows_saving_and_rate(open_app):
    app = open_app(data=household())
    app.page.wait_for_timeout(1500)  # the figure counts up when Home opens
    t = app.text()
    assert '1,795' in t
    assert '60%' in t


def test_no_income_is_not_shown_as_a_loss(open_app):
    d = household()
    d['me']['salary'] = 0
    t = open_app(data=d).text()
    assert '−£' not in t.split('This month')[0] and '-£' not in t.split('This month')[0]


# ---------- Payments: this month's bills (Ethereal 1.2 / 1.5) ----------

def test_this_month_on_the_15th(open_app):
    """Paying everything yourself, full amounts: 8th and 12th gone, rent leaves today, Car on the 20th is next."""
    m = open_app(data=household()).js('(({tot,paid,tA,left,nx})=>({tot,paid,tA,left,next:nx&&nx.g.map(x=>x.n),day:nx&&nx.dt.getDate()}))(outSum(calc()))')
    assert m['tot'] == approx(120 + 30 + 1500 + 200 + 30 + 30)  # TV has no date, so it is not in the month's list
    assert m['paid'] == approx(150)
    assert m['tA'] == approx(1500)
    assert m['left'] == approx(260)
    assert m['next'] == ['Car'] and m['day'] == 20


def test_this_month_shows_your_share_when_bills_are_collected_separately(open_app):
    d = household()
    d['me']['fromAcct'] = 'no'
    m = open_app(data=d).js('(({tot,paid,tA,left})=>({tot,paid,tA,left}))(outSum(calc()))')
    assert m['tot'] == approx(40 + 30 + 500 + 200 + 10 + 10)
    assert m['tA'] == approx(500)
    assert m['left'] == approx(220)


def test_bill_on_the_31st_is_taken_on_the_last_day_of_a_short_month(open_app):
    d = household()
    d['home']['bills'][1]['d'] = '31st'
    o = open_app(data=d).js('outList(calc()).find(x=>x.n==="Water").day')
    assert o == 30  # November


def test_after_the_last_bill_next_payment_is_next_month(open_app):
    o = open_app(data=household(), now='2026-11-29T12:00:00').js('(m=>({done:!!m.done,d:m.nx.dt.toISOString().slice(0,10),n:m.nx.g.map(x=>x.n)}))(outSum(calc()))')
    assert o['done'] is True
    assert o['n'] == ['Energy'] and o['d'].startswith('2026-12-0')


# ---------- Payments: housemates paying in advance or in arrears (Liquid 1.1) ----------

PST = '(()=>{const c=calc();return Object.fromEntries(payMonths().map(k=>[k,payIx(k,c).map(i=>{const s=pst(k,i,c);return {n:mn(i),st:s.st,out:s.out,dt:ymdS(s.dt)}})]))})()'


def test_housemate_paying_in_arrears_is_not_overdue_until_next_month(open_app):
    """Share 575. Sam pays in the month on the 1st; Alex pays in arrears on the 1st, so November is due 1 Dec."""
    d = household(pay={'start': '2026-10', 'mates': [{'n': 'Sam', 'd': 1}, {'n': 'Alex', 'd': 1, 'w': 'arr'}],
                       'm': {'2026-10': {'due': 575, 'n': 2, 'p': [575, 575]}}})
    app = open_app(data=d)
    m = app.js(PST)
    assert list(m) == ['2026-11', '2026-10']
    sam, alex = m['2026-11']
    assert sam['st'] == 'over' and sam['dt'] == '2026-11-01'
    assert alex['st'] == 'due' and alex['dt'] == '2026-12-01' and alex['out'] == approx(575)
    o = app.js('(x=>({o:x.o,out:x.out}))(owedNow(calc()))')
    assert o['o'] == approx(575) and o['out'] == approx(1150)
    app.no_errors()


def test_housemate_paying_in_advance_shows_next_month_early(open_app):
    """Alex pays in advance on the 25th: November was due 25 Oct (paid), December is due 25 Nov. Sam has no December row yet."""
    d = household(pay={'start': '2026-10', 'mates': [{'n': 'Sam', 'd': 1}, {'n': 'Alex', 'd': 25, 'w': 'adv'}],
                       'm': {'2026-10': {'due': 575, 'n': 2, 'p': [575, 575]}, '2026-11': {'p': [0, 575]}}})
    app = open_app(data=d)
    m = app.js(PST)
    assert list(m) == ['2026-12', '2026-11', '2026-10']
    assert [x['n'] for x in m['2026-12']] == ['Alex']
    assert m['2026-12'][0]['st'] == 'due' and m['2026-12'][0]['dt'] == '2026-11-25'
    assert m['2026-11'][1]['st'] == 'paid' and m['2026-11'][1]['dt'] == '2026-10-25'
    o = app.js('(x=>({o:x.o,out:x.out}))(owedNow(calc()))')
    assert o['o'] == approx(575) and o['out'] == approx(1150)
    app.js("(S.tab='pay',PSEG='mates',render(),0)")
    assert 'December 2026' in app.text()
    app.no_errors()


def test_paid_back_shows_owed_and_overdue_separately(open_app):
    """Sam is overdue for November (575); Alex pays November in arrears, due 1 Dec (575, not overdue)."""
    d = household(pay={'start': '2026-11', 'mates': [{'n': 'Sam', 'd': 1}, {'n': 'Alex', 'd': 1, 'w': 'arr'}], 'm': {}})
    app = open_app(data=d)
    app.js("(S.tab='pay',PSEG='mates',render(),0)")
    tiles = app.page.locator('.powe .card').all_inner_texts()
    assert 'Owed to you' in tiles[0] and '£1,150.00' in tiles[0] and 'Sam, Alex' in tiles[0]
    assert 'Overdue' in tiles[1] and '£575.00' in tiles[1] and 'Sam' in tiles[1] and 'Alex' not in tiles[1]
    app.no_errors()


def test_pays_for_choice_is_saved_and_can_go_back_to_in_month(open_app):
    d = household(pay={'start': '2026-11', 'mates': [{'n': 'Sam', 'd': 1}, {'n': 'Alex', 'd': 1}], 'm': {}})
    app = open_app(data=d)
    app.js("(S.tab='pay',PSEG='mates',render(),0)")
    app.page.get_by_role('group', name='Which month Alex pays for').get_by_role('button', name='Arrears').click()
    assert app.js('S.pay.mates[1].w') == 'arr'
    assert app.js("pst('2026-11',1,calc()).st") == 'due'
    app.page.get_by_role('group', name='Which month Alex pays for').get_by_role('button', name='In month').click()
    assert app.js("'w' in S.pay.mates[1]") is False
    app.no_errors()


# ---------- Savings goal ----------

def test_goal_reached_already(open_app):
    assert open_app(data=household(fcStart=6000, goal={'a': 5000})).js('goalReach(calc())') == {'done': True}


def test_goal_date(open_app):
    """1,795 a month from nothing: 1,795 · 3,590 · 5,385, so 5,000 is reached in the 3rd month, January 2027."""
    r = open_app(data=household(goal={'a': 5000})).js('goalReach(calc())')
    assert r['n'] == 3 and r['when'] == 'January 2027'


def test_goal_counts_forecast_one_offs(open_app):
    r = open_app(data=household(goal={'a': 5000}, fc={'2026-12': [{'n': 'Holiday', 'a': 1000}]})).js('goalReach(calc())')
    assert r['n'] == 4


def test_goal_never_reached_without_saving(open_app):
    d = household(goal={'a': 5000})
    d['me']['spend'] = 2195  # saving exactly 0
    r = open_app(data=d).js('goalReach(calc())')
    assert r == {'never': True}


# ---------- Monthly snapshots ----------

def test_this_months_snapshot_matches_the_figures(open_app):
    s = open_app(data=household()).js('S.snap["2026-11"]')
    assert s['i'] == approx(3000)
    assert s['h'] == approx(575)
    assert s['b'] == approx(230)
    assert s['s'] == approx(400)
    assert s['v'] == approx(1795)


def test_missed_months_are_filled_in(open_app):
    """Not opened since September: October is copied from September and marked as filled in."""
    snap = {'2026-09': {'i': 3000, 'h': 575, 'b': 230, 's': 400, 'v': 1795, 'd': 0, 'hb': [], 'pb': [], 'fd': []}}
    s = open_app(data=household(snap=snap)).js('S.snap')
    assert set(s) >= {'2026-09', '2026-10', '2026-11'}
    assert s['2026-10'].get('f') == 1
