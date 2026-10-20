"""Actual conditional stock-loan admission and funded account replay.

Subject: Borrow availability, reserved proceeds, holding fees and explicit short policy.
Level: Real strategy/risk/broker/account integration over retained raw bars.
Collaborators: Cash financing, conditional loan evidence and transactional SQL store.
Guarantees: Unavailable/uncollateralized shorts reject before fills, held short costs
reconcile and borrowed proceeds cannot fund unconstrained long purchases.
Non-goals: Historical broker access, live margin requirements or research profitability.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from trader.backtest import BacktestRunner,BacktestSpec,RecordedOpenPolicy,TerminalPositionPolicy
from trader.config import build_config
from trader.portfolio import Portfolio
from trader.strategies.base import RuntimeStrategy
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import BuyOnce,open_capture
from tests.trader.portfolio.test_cash_financing import financing_policy
from tests.trader.portfolio.test_short_financing import borrow_policy


class SellOnce(BuyOnce):
    """Request a ten-share short once via the ordinary public strategy path."""

    def generate_orders_for_symbol_with_recent_bar_reader(self,symbol,**kwargs):
        """Reuse account/history observations but invert the first request to a short."""
        orders=super().generate_orders_for_symbol_with_recent_bar_reader(symbol,**kwargs)
        return [{**order,'side':'sell','qty':10} for order in orders]


def run_short_case(store,*,available=100,ratio=1.5,terminal=False):
    """A one-day ten-share short at 100 has precisely one dollar of declared loan cost."""
    original=open_capture()
    start=original.start+timedelta(minutes=1)
    entry=start+timedelta(minutes=1)
    end=entry+timedelta(days=1)
    rows=tuple(replace(original.bars[0],ts=at,open=100,high=100,low=100,close=100) for at in
        (original.start,start,entry,end-timedelta(minutes=1),end))
    snapshot=replace(original,bars=rows,end=end)
    config=build_config({'market_data':{'asset_class':'stocks','symbols':['SPY']}})
    loan=borrow_policy(start,end,available=available,ratio=ratio)
    loan=replace(loan,security_symbols=((snapshot.source.security_ids[0][1],'SPY'),),
                 rates=tuple(replace(p,security_id=snapshot.source.security_ids[0][1]) for p in loan.rates))
    return BacktestRunner(config,BacktestSpec(start,end,'1Min'),strategy=SellOnce(),risk_manager=NoOpRiskManager(),
        event_store=store,data_snapshot=snapshot,initial_cash=1000,execution_policy=RecordedOpenPolicy('full_minute_delay'),
        terminal_position_policy=TerminalPositionPolicy('liquidate_at_end_open' if terminal else 'retain','fail'),
        cash_financing=financing_policy(start,end,credit=0,debit=0),short_borrow_policy=loan).run()


@pytest.mark.parametrize('terminal',[False,True])
def test_real_short_account_posts_one_day_cost_and_preserves_funded_return(tmp_path,terminal):
    """1000 funded NAV becomes 999 after one day, whether the remaining short is retained or closed."""
    store=DuckDBEventStore(str(tmp_path/'short.duckdb'))
    try:
        result=run_short_case(store,terminal=terminal)
        account=Portfolio.from_event_store(store)
        assert result.equity_curve[0].equity==1000
        assert result.equity_curve[-1].equity==pytest.approx(999)
        assert result.strategy_performance.total_return==pytest.approx(-.001)
        assert store.connection().execute('SELECT SUM(borrow_fee) FROM borrow_charge_events').fetchone()[0]==pytest.approx(1)
        assert account.cash_balance==pytest.approx(999 if terminal else 1999)
        assert (not account.positions) if terminal else account.positions['SPY'].qty==-10
        assert result.review_scope.short_borrow_policy['classification']=='conditional_research_not_historical_deployability'
    finally:
        store.close()


@pytest.mark.parametrize('available,ratio,reason',[(0,1.5,'borrow_unavailable:SPY'),(100,2.1,'insufficient_cash_collateral')])
def test_unavailable_or_unfunded_short_is_rejected_without_a_fill(tmp_path,available,ratio,reason):
    """An explicit loan/margin rejection leaves original funded cash and holdings unchanged."""
    store=DuckDBEventStore(str(tmp_path/'reject.duckdb'))
    try:
        result=run_short_case(store,available=available,ratio=ratio)
        assert result.equity_curve[-1].equity==1000
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
        assert store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchone()[0]==reason
    finally:
        store.close()


class SpendProceeds(RuntimeStrategy):
    """Try to spend more than the cash remaining after the declared short reserve."""

    def __init__(self):
        """Start a deterministic two-decision proposal sequence."""
        self.count=0

    @property
    def strategy_id(self):
        """Identify this buying-power oracle."""
        return 'spend-short-proceeds-oracle'

    @property
    def decision_scope(self):
        """Submit one proposed account action per aligned universe clock."""
        return 'universe_snapshot'

    def generate_orders(self,**kwargs):
        """Short 1000 notional, then request a 600 long purchase against only 500 free cash."""
        self.count+=1
        if self.count==1:
            return [{'symbol':'SPY','side':'sell','qty':10,'order_type':'market'}]
        if self.count==2:
            return [{'symbol':'QQQ','side':'buy','qty':6,'order_type':'market'}]
        return []


def test_short_proceeds_do_not_allow_an_unfunded_long_purchase(tmp_path):
    """The short fills, but buying 600 with only 500 free after reserve is explicitly rejected."""
    original=open_capture()
    snapshot=replace(original,bars=tuple(replace(row,symbol=s,open=100,high=100,low=100,close=100)
        for s in ('SPY','QQQ') for row in original.bars),source=replace(original.source,
        security_ids=(('SPY','security-SPY'),('QQQ','security-QQQ'))))
    start=snapshot.start+timedelta(minutes=1)
    store=DuckDBEventStore(str(tmp_path/'spend.duckdb'))
    try:
        BacktestRunner(build_config({'market_data':{'asset_class':'stocks','symbols':['SPY','QQQ']}}),
            BacktestSpec(start,snapshot.end,'1Min'),strategy=SpendProceeds(),risk_manager=NoOpRiskManager(),
            event_store=store,data_snapshot=snapshot,initial_cash=1000,execution_policy=RecordedOpenPolicy('full_minute_delay'),
            terminal_position_policy=TerminalPositionPolicy('retain','fail'),
            cash_financing=financing_policy(start,snapshot.end,credit=0,debit=0),
            short_borrow_policy=borrow_policy(start,snapshot.end,rate=0)).run()
        account=Portfolio.from_event_store(store)
        assert account.cash_balance==2000
        assert set(account.positions)=={'SPY'}
        assert account.positions['SPY'].qty==-10
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==1
        assert store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchone()[0]=='insufficient_cash_collateral'
    finally:
        store.close()


def test_split_share_units_and_dividend_liability_preserve_short_fee_notional(tmp_path):
    """A 2:1 split keeps loan notional consistent and the short pays twenty dollars of dividends."""
    from trader.portfolio import Position
    from trader_standard.strategies import NoOpRuntimeStrategy
    from tests.trader.portfolio.test_account_corporate_actions import action_case
    snapshot,actions,start=action_case()
    end=snapshot.end+timedelta(minutes=1)
    loan=borrow_policy(start,end)
    security=snapshot.source.security_ids[0][1]
    loan=replace(loan,security_symbols=((security,'SPY'),),rates=tuple(replace(p,security_id=security) for p in loan.rates))
    store=DuckDBEventStore(str(tmp_path/'actions.duckdb'))
    try:
        result=BacktestRunner(build_config({'market_data':{'asset_class':'stocks','symbols':['SPY']}}),
            BacktestSpec(start,end,'1Min'),strategy=NoOpRuntimeStrategy(),risk_manager=NoOpRiskManager(),event_store=store,
            data_snapshot=snapshot,account_actions=actions,initial_positions=[Position('SPY',-10,100)],initial_cash=3000,
            execution_policy=RecordedOpenPolicy('full_minute_delay'),terminal_position_policy=TerminalPositionPolicy('retain','fail'),
            cash_financing=financing_policy(start,end,credit=0,debit=0),short_borrow_policy=loan).run()
        fee=(1000+980)*.001/1440
        assert Portfolio.from_event_store(store).positions['SPY'].qty==-20
        assert store.connection().execute('SELECT SUM(borrow_fee) FROM borrow_charge_events').fetchone()[0]==pytest.approx(fee)
        assert result.equity_curve[-1].equity==pytest.approx(1940-fee)
    finally:
        store.close()
