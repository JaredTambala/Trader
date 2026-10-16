"""Exchange-session account returns from actual replay and independent arithmetic.

Subject: Same-clock NAV, original capital, cash rates and mark/calendar exclusions.
Level: Producer integration with real replay/account persistence and numerical oracles.
Collaborators: Raw captures, explicit calendar, financing, complete snapshots and SQL store.
Guarantees: Holidays do not create observations, early-close/zero/stale marks remain
excluded, daily returns do not bridge excluded sessions, and source/run identities bind evidence.
Non-goals: Short qualification, external cash flows, statistical inference or model performance.
"""

from dataclasses import replace
from datetime import datetime, time, timedelta

import pytest

from trader.backtest import BacktestRunner,BacktestSpec,RecordedOpenPolicy,TerminalPositionPolicy,BacktestAssumptions,FeeAssumptions
from trader.backtest.accounts import DailyAccountPolicy,publish_daily_account_series,load_daily_account_series
from trader.config import build_config
from trader.market_data.equity.sessions import NEW_YORK
from trader.portfolio import Position
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import NoOpStrategy
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.market_data.test_sessions import session_inputs
from tests.trader.portfolio.test_cash_financing import financing_policy


RECORDS=[{'date':'2023-07-05','open':'09:30','close':'16:00'},
         {'date':'2023-07-06','open':'09:30','close':'16:00'},
         {'date':'2023-07-07','open':'09:30','close':'16:00'}]


def run_daily_case(store, *, records=None, zero_day=None, missing_day=None, cash_only=False, principal=1000, rate=0, strategy=None, terminal=False, fee=0, short=False):
    """Run a sparse retained replay with known day prices and explicit account economics."""
    snapshot,calendar=session_inputs(records or RECORDS)
    days={session.session_date:i for i,session in enumerate(calendar.sessions)}
    rows=[]
    for row in snapshot.bars:
        local=row.ts.astimezone(NEW_YORK)
        if local.time() not in {time(9,30),time(9,31),time(9,32),time(12,59),time(15,28),time(15,29),time(15,30),time(15,31)}:
            continue
        if local.date().isoformat()==missing_day and local.time()==time(15,29):
            continue
        price=100+10*days[local.date()]
        rows.append(replace(row,open=price,high=price,low=price,close=price,
            volume=0 if local.date().isoformat()==zero_day and local.time()==time(15,29) else 1))
    snapshot=replace(snapshot,bars=tuple(rows),start=rows[0].ts,end=rows[-1].ts)
    start=snapshot.start+timedelta(minutes=1)
    end=snapshot.end if terminal else snapshot.end+timedelta(minutes=1)
    config=build_config({'market_data':{'asset_class':'stocks','symbols':['SPY']}})
    loan=None
    if short:
        from tests.trader.portfolio.test_short_financing import borrow_policy
        loan=borrow_policy(start,end,rate=0)
        security=snapshot.source.security_ids[0][1]
        loan=replace(loan,security_symbols=((security,'SPY'),),rates=tuple(replace(p,security_id=security) for p in loan.rates))
    result=BacktestRunner(config,BacktestSpec(start,end,'1Min'),strategy=strategy or NoOpStrategy(),risk_manager=NoOpRiskManager(),
        event_store=store,data_snapshot=snapshot,initial_cash=principal*2 if short else principal if cash_only else 0,
        initial_positions=[] if cash_only else [Position('SPY',-principal/100 if short else principal/100,80)],
        execution_policy=RecordedOpenPolicy('full_minute_delay'),
        terminal_position_policy=TerminalPositionPolicy('liquidate_at_end_open' if terminal else 'retain','fail'),
        assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=fee)),
        cash_financing=financing_policy(start,end,credit=rate,debit=rate),short_borrow_policy=loan).run()
    return result,snapshot,calendar


def publish(store,result,snapshot,calendar,*,age=timedelta(0)):
    """Use the public daily evidence producer with explicit same-clock/flow policy."""
    return publish_daily_account_series(event_store=store,run_id=result.run_id,snapshot=snapshot,calendar=calendar,
        policy=DailyAccountPolicy(time(15,30),age,'none'))


def test_daily_account_nav_and_net_returns_use_original_capital(tmp_path):
    """Ten shares at 100/110/120 produce NAV 1000/1100/1200 and adjacent returns 0/10%/9.09%."""
    store=DuckDBEventStore(str(tmp_path/'daily.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store)
        report=publish(store,result,snapshot,calendar)
        points=report['observations']
        assert [p['nav'] for p in points]==[1000,1100,1200]
        assert [p['net_return'] for p in points]==pytest.approx([0,.1,1200/1100-1])
        assert [p['return_kind'] for p in points]==['inception','daily','daily']
        assert report['terminal_stub']['cumulative_net_return']==pytest.approx(.2)
        assert load_daily_account_series(store,report['series_id'])==report
        assert publish(store,result,snapshot,calendar)==report
        assert store.connection().execute('SELECT COUNT(*) FROM daily_account_series').fetchone()[0]==1
    finally:
        store.close()


def test_holiday_and_early_close_do_not_become_regular_daily_returns(tmp_path):
    """July 4 is absent; July 3 cannot invent a 15:30 mark after its 13:00 close."""
    store=DuckDBEventStore(str(tmp_path/'calendar.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store,records=[
            {'date':'2023-07-03','open':'09:30','close':'13:00'},
            {'date':'2023-07-05','open':'09:30','close':'16:00'}])
        report=publish(store,result,snapshot,calendar)
        first,second=report['observations']
        assert [p['session_date'] for p in report['observations']]==['2023-07-03','2023-07-05']
        assert first['exclusions']==['clock_outside_session']
        assert first['nav'] is None
        assert second['nav']==1100 and second['net_return'] is None
        assert second['cumulative_net_return']==pytest.approx(.1)
    finally:
        store.close()


@pytest.mark.parametrize('kind,reason',[('zero','zero_activity_mark:SPY'),('missing','stale_mark:SPY')])
def test_excluded_mark_breaks_daily_return_adjacency(tmp_path,kind,reason):
    """A later valid NAV cannot silently turn a two-session change into one daily return."""
    store=DuckDBEventStore(str(tmp_path/'excluded.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store,**({'zero_day':'2023-07-06'} if kind=='zero' else {'missing_day':'2023-07-06'}))
        report=publish(store,result,snapshot,calendar)
        assert report['observations'][1]['exclusions']==[reason]
        assert report['observations'][2]['net_return'] is None
        if kind=='missing':
            allowed=publish(store,result,snapshot,calendar,age=timedelta(minutes=1))
            assert allowed['observations'][1]['nav']==1100
            assert allowed['observations'][1]['marks']['SPY']['age_seconds']==60
            assert allowed['series_id']!=report['series_id']
    finally:
        store.close()


def test_cash_returns_include_weekend_and_dst_elapsed_time(tmp_path):
    """Same local Friday/Monday clocks span 71 hours at spring DST; cash grows over that exact interval."""
    store=DuckDBEventStore(str(tmp_path/'cash.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store,cash_only=True,rate=.1,records=[
            {'date':'2023-03-10','open':'09:30','close':'16:00'},
            {'date':'2023-03-13','open':'09:30','close':'16:00'}])
        report=publish(store,result,snapshot,calendar)
        first,second=report['observations']
        assert datetime.fromisoformat(first['timestamp']).hour==20
        assert datetime.fromisoformat(second['timestamp']).hour==19
        assert second['net_return']==pytest.approx(1.1**(71/(365*24))-1,abs=1e-12)
        assert second['cash']==second['nav']
    finally:
        store.close()


def test_daily_reads_are_run_scoped_and_reject_changed_source(tmp_path):
    """A later run cannot replace an earlier account; a different raw capture cannot reprice it silently."""
    store=DuckDBEventStore(str(tmp_path/'scope.duckdb'))
    try:
        first,snapshot,calendar=run_daily_case(store)
        second,_,_=run_daily_case(store,principal=2000)
        assert first.run_id!=second.run_id
        assert publish(store,first,snapshot,calendar)['observations'][0]['nav']==1000
        changed=replace(snapshot,source=replace(snapshot.source,feed='changed-source'))
        with pytest.raises(ValueError,match='exact retained snapshot'):
            publish(store,first,changed,calendar)
        store.connection().execute('DELETE FROM cash_financing_policies WHERE run_id=%s',[first.run_id])
        with pytest.raises(ValueError,match='cash-rate treatment'):
            publish(store,first,snapshot,calendar)
    finally:
        store.close()


def test_daily_inception_and_terminal_stub_retain_both_trade_costs(tmp_path):
    """Daily 998 plus a separate terminal stub at 996 preserves both $2 costs from original 1000."""
    from tests.trader.backtest.test_recorded_open_execution import BuyOnce
    store=DuckDBEventStore(str(tmp_path/'costs.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store,records=RECORDS[:1],cash_only=True,
            strategy=BuyOnce(),terminal=True,fee=2)
        before=store.connection().execute('SELECT COUNT(*) FROM cash_accrual_events').fetchone()[0]
        report=publish(store,result,snapshot,calendar)
        assert report['observations'][0]['nav']==998
        assert report['observations'][0]['net_return']==pytest.approx(-.002)
        assert report['terminal_stub']['nav']==996
        assert report['terminal_stub']['net_return']==pytest.approx(996/998-1)
        assert report['terminal_stub']['cumulative_net_return']==pytest.approx(-.004)
        assert store.connection().execute('SELECT COUNT(*) FROM cash_accrual_events').fetchone()[0]==before
    finally:
        store.close()


def test_conditional_short_daily_nav_uses_reserved_account_cash_without_free_interest(tmp_path):
    """A short liability marked 1000/1100/1200 against 2000 cash yields NAV 1000/900/800."""
    store=DuckDBEventStore(str(tmp_path/'short-daily.duckdb'))
    try:
        result,snapshot,calendar=run_daily_case(store,short=True)
        report=publish(store,result,snapshot,calendar)
        assert [p['nav'] for p in report['observations']]==[1000,900,800]
        assert [p['net_return'] for p in report['observations']]==pytest.approx([0,-.1,800/900-1])
        assert report['short_borrow_policy']['classification']=='conditional_research_not_historical_deployability'
    finally:
        store.close()
