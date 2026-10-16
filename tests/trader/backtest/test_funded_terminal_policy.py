"""Funded return denominators and predeclared terminal exits through real replay.

Subject: Initial capital, terminal costs, missing exits and already-flat behavior.
Level: Numerical accounting and transactional integration.
Collaborators: Actual runner, recorded-open broker and SQL-backed evidence store.
Guarantees: Entry fees remain in returns, exact end opens price exits, no double
liquidation costs, and failed terminal publication cannot commit partial accounts.
Non-goals: Short borrow, venue liquidity or session-aligned performance statistics.
"""

from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.backtest import (BacktestAssumptions, BacktestRunner, BacktestSpec, FeeAssumptions,
                            RecordedOpenPolicy, TerminalPositionPolicy)
from trader.config import build_config
from trader.portfolio import Portfolio
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture


class BuyAndClose(BuyOnce):
    """Close the same strategy position before the scheduled terminal boundary."""

    def generate_orders_for_symbol_with_recent_bar_reader(self, symbol, **kwargs):
        """Buy once, then request a delayed close on the next completed decision."""
        orders = super().generate_orders_for_symbol_with_recent_bar_reader(symbol, **kwargs)
        if len(self.observations) == 2:
            return [{"symbol":symbol,"side":"sell","qty":1,"order_type":"market"}]
        return orders


def run_funded_case(store, *, policy=None, missing=False, strategy=None, max_runs=None):
    """A flat-price account has two independent $2 costs and no market profit."""
    snapshot = open_capture()
    rows = tuple(replace(row,open=100,high=100,low=100,close=100,
        volume=0 if missing and row.ts == snapshot.end else row.volume) for row in snapshot.bars)
    snapshot = replace(snapshot,bars=rows)
    config = build_config({"market_data":{"asset_class":"stocks","symbols":["SPY"]}})
    return BacktestRunner(config,BacktestSpec(snapshot.start+timedelta(minutes=1),snapshot.end,"1Min",max_runs=max_runs),
        strategy=strategy or BuyOnce(),risk_manager=NoOpRiskManager(),event_store=store,data_snapshot=snapshot,
        execution_policy=RecordedOpenPolicy("full_minute_delay"),initial_cash=1000,
        terminal_position_policy=policy or TerminalPositionPolicy("liquidate_at_end_open","fail"),
        assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=2))).run()


def test_entry_and_exit_costs_use_pretrade_funded_denominator(tmp_path):
    """1000 initial capital minus two $2 fees gives 996 and exactly -0.4% return."""
    store = DuckDBEventStore(str(tmp_path/'funded.duckdb'))
    try:
        result = run_funded_case(store)
        assert result.equity_curve[0].equity == 1000
        assert result.equity_curve[-1].equity == 996
        assert result.strategy_performance.total_return == pytest.approx(-.004)
        assert Portfolio.from_event_store(store).positions == {}
        assert store.connection().execute("SELECT COUNT(*), SUM(fee_amount) FROM fill_events").fetchone() == (2,4)
        rows = store.connection().execute("SELECT kind,evidence FROM backtest_account_boundaries ORDER BY kind").fetchall()
        assert json.loads(rows[0][1])["initial_nav"] == 1000
        assert json.loads(rows[1][1])["outcome"] == "liquidated"
        assert result.review_scope.terminal_position_policy["mode"] == "liquidate_at_end_open"
    finally:
        store.close()


def test_scheduled_intraday_exit_is_not_charged_twice(tmp_path):
    """A strategy already flat before termination pays no synthetic extra liquidation fee."""
    store = DuckDBEventStore(str(tmp_path/'flat.duckdb'))
    try:
        result = run_funded_case(store,strategy=BuyAndClose())
        assert result.equity_curve[-1].equity == 996
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 2
        terminal = json.loads(store.connection().execute("SELECT evidence FROM backtest_account_boundaries WHERE kind='terminal'").fetchone()[0])
        assert terminal["outcome"] == "already_flat"
    finally:
        store.close()


@pytest.mark.parametrize('missing_policy',['fail','retain_all'])
def test_missing_exit_never_uses_carried_or_next_price(tmp_path,missing_policy):
    """A zero-activity end open follows the declared failure/retention policy, without a fill."""
    store = DuckDBEventStore(str(tmp_path/'missing.duckdb'))
    try:
        if missing_policy == 'fail':
            with pytest.raises(ValueError,match='Missing eligible terminal exits'):
                run_funded_case(store,missing=True)
            assert store.connection().execute("SELECT status FROM runs").fetchone()[0] == 'failed'
        else:
            result = run_funded_case(store,missing=True,policy=TerminalPositionPolicy('liquidate_at_end_open','retain_all'))
            assert result.equity_curve[-1].equity == 998
            terminal = json.loads(store.connection().execute("SELECT evidence FROM backtest_account_boundaries WHERE kind='terminal'").fetchone()[0])
            assert terminal['outcome'] == 'retained_missing_exit'
        assert Portfolio.from_event_store(store).positions['SPY'].qty == 1
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0] == 1
    finally:
        store.close()


def test_early_cutoff_does_not_execute_future_terminal_policy(tmp_path):
    """A bounded debug run records the unapplied scheduled exit instead of fabricating it early."""
    store = DuckDBEventStore(str(tmp_path/'cutoff.duckdb'))
    try:
        result = run_funded_case(store,max_runs=2)
        assert result.equity_curve[-1].equity == 998
        terminal = json.loads(store.connection().execute("SELECT evidence FROM backtest_account_boundaries WHERE kind='terminal'").fetchone()[0])
        assert terminal['outcome'] == 'truncated_policy_not_applied'
        assert Portfolio.from_event_store(store).positions['SPY'].qty == 1
    finally:
        store.close()


def test_terminal_boundary_failure_rolls_back_closing_fill(tmp_path):
    """Failure after a terminal fill leaves only the entry fill and pre-exit account snapshot."""
    store = DuckDBEventStore(str(tmp_path/'rollback.duckdb'))
    original = store.record_event
    def fail_terminal(event_type,payload):
        if event_type == 'backtest_account_boundaries' and payload['kind'] == 'terminal':
            raise RuntimeError('injected terminal publication failure')
        return original(event_type,payload)
    store.record_event = fail_terminal
    try:
        with pytest.raises(RuntimeError,match='terminal publication'):
            run_funded_case(store)
        account = Portfolio.from_event_store(store)
        assert account.cash_balance == 898
        assert account.positions['SPY'].qty == 1
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0] == 1
    finally:
        store.close()


def test_exact_terminal_open_and_all_traded_notional_determine_costs(tmp_path):
    """Entry at 120 and exit at 140 incur 1% on each notional: final cash 1017.4."""
    store = DuckDBEventStore(str(tmp_path/'prices.duckdb'))
    snapshot = open_capture()
    config = build_config({'market_data':{'asset_class':'stocks','symbols':['SPY']}})
    try:
        result = BacktestRunner(config,BacktestSpec(snapshot.start+timedelta(minutes=1),snapshot.end,'1Min'),
            strategy=BuyOnce(),risk_manager=NoOpRiskManager(),event_store=store,data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy('full_minute_delay'),initial_cash=1000,
            terminal_position_policy=TerminalPositionPolicy('liquidate_at_end_open','fail'),
            assumptions=BacktestAssumptions(fees=FeeAssumptions(bps=100))).run()
        rows = store.connection().execute('SELECT raw_fill_price,fee_amount FROM fill_events ORDER BY fill_ts').fetchall()
        assert [row[0] for row in rows] == [120,140]
        assert [row[1] for row in rows] == pytest.approx([1.2,1.4])
        assert result.equity_curve[-1].equity == pytest.approx(1017.4)
        assert result.strategy_performance.total_return == pytest.approx(.0174)
    finally:
        store.close()


def test_optimistic_first_decision_entry_cannot_erase_its_cost(tmp_path):
    """Even same-clock entry retains the original capital observation before its fee."""
    store = DuckDBEventStore(str(tmp_path/'first-cost.duckdb'))
    snapshot = open_capture()
    snapshot = replace(snapshot,bars=tuple(replace(b,open=100,high=100,low=100,close=100) for b in snapshot.bars))
    config = build_config({'market_data':{'asset_class':'stocks','symbols':['SPY']}})
    try:
        result = BacktestRunner(config,BacktestSpec(snapshot.start+timedelta(minutes=1),snapshot.end,'1Min'),
            strategy=BuyOnce(),risk_manager=NoOpRiskManager(),event_store=store,data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy('optimistic_next_open',0),initial_cash=1000,
            terminal_position_policy=TerminalPositionPolicy('retain','fail'),
            assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=2))).run()
        assert result.equity_curve[0].ts == result.equity_curve[1].ts
        assert [p.equity for p in result.equity_curve[:2]] == [1000,998]
        assert result.strategy_performance.total_return == pytest.approx(-.002)
    finally:
        store.close()


def test_one_missing_terminal_leg_retains_every_initial_holding(tmp_path):
    """An ineligible B exit cannot silently liquidate A, and initial holdings count as funded NAV."""
    from trader.portfolio import Position
    from trader_standard.strategies import NoOpStrategy
    store = DuckDBEventStore(str(tmp_path/'all-held.duckdb'))
    original = open_capture()
    snapshot = replace(original,bars=tuple(replace(row,symbol=symbol,
        volume=0 if symbol=='B' and row.ts==original.end else row.volume)
        for symbol in ('A','B') for row in original.bars),
        source=replace(original.source,security_ids=(('A','security-A'),('B','security-B'))))
    config = build_config({'market_data':{'asset_class':'stocks','symbols':['A','B']}})
    try:
        result = BacktestRunner(config,BacktestSpec(snapshot.start+timedelta(minutes=1),snapshot.end,'1Min'),
            strategy=NoOpStrategy(),risk_manager=NoOpRiskManager(),event_store=store,data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy('full_minute_delay'),initial_cash=1000,
            initial_positions=[Position('A',1,80),Position('B',1,80)],
            terminal_position_policy=TerminalPositionPolicy('liquidate_at_end_open','retain_all')).run()
        assert result.equity_curve[0].equity == 1210
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0] == 0
        assert set(Portfolio.from_event_store(store).positions) == {'A','B'}
    finally:
        store.close()
