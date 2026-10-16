"""Declared cash economics through pure accrual and the real replay account.

Subject: Covered effective annual rates, cash-sign treatment and event chronology.
Level: Pure numerical oracles and in-process runner/persistence integration.
Collaborators: Actual financing policy, recorded-open broker, portfolio and SQL store.
Guarantees: Decision frequency cannot change cash growth; idle days and borrowing
are charged; fills use prior cash until execution; no rate defaults are invented.
Non-goals: Short proceeds/borrow, settlement lags, rates procurement or strategy performance.
"""

from dataclasses import replace
from datetime import timedelta
import math

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.portfolio import Portfolio, Position
from trader.portfolio.financing import CashFinancingPolicy, CashRatePoint, calculate_cash_accrual
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import NoOpStrategy
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture


def financing_policy(start, end, *, credit=0.10, debit=0.21):
    """Declare explicit engineering scenario rates, rather than implied historical market data."""
    return CashFinancingPolicy(start, end, (CashRatePoint(start, start, credit, debit, "scenario:fixed-rates-v1"),),
                               "effective_annual_actual_365", "immediate")


def test_annual_cash_growth_and_financing_are_independent_of_decision_frequency():
    """A declared effective 10% year turns 1000 into 1100; 21% debt turns -100 into -121."""
    start = open_capture().start
    end = start + timedelta(days=365)
    policy = financing_policy(start, end)
    whole = calculate_cash_accrual(policy, start=start, end=end, cash_balance=1000)
    assert whole.cash_after == pytest.approx(1100, abs=1e-10)
    cash = 1000
    for day in range(365):
        cash = calculate_cash_accrual(policy, start=start + timedelta(days=day),
            end=start + timedelta(days=day + 1), cash_balance=cash).cash_after
    assert cash == pytest.approx(whole.cash_after, abs=1e-9)
    debit = calculate_cash_accrual(policy, start=start, end=end, cash_balance=-100)
    assert (debit.cash_after, debit.amount) == pytest.approx((-121, -21))
    assert debit.kind == "financing_charge"
    midpoint = start + timedelta(days=182.5)
    changing = replace(policy, rates=(*policy.rates, CashRatePoint(midpoint, start, 0.21, 0.21, "scenario:second-rate")))
    assert calculate_cash_accrual(changing, start=start, end=end, cash_balance=1000).cash_after == pytest.approx(1000 * math.sqrt(1.1) * math.sqrt(1.21))


def test_absent_late_or_uncovered_rates_fail_and_explicit_zero_remains_evidence():
    """Rate absence cannot silently manufacture a zero-cost cash benchmark."""
    start = open_capture().start
    end = start + timedelta(days=1)
    policy = financing_policy(start, end, credit=0, debit=0)
    assert calculate_cash_accrual(policy, start=start, end=end, cash_balance=1000).amount == 0
    with pytest.raises(ValueError, match="opening boundary"):
        replace(policy, rates=())
    with pytest.raises(ValueError, match="available by effectiveness"):
        replace(policy.rates[0], available_at=start + timedelta(seconds=1))
    with pytest.raises(ValueError, match="cover"):
        calculate_cash_accrual(policy, start=start, end=end + timedelta(seconds=1), cash_balance=1000)
    with pytest.raises(ValueError, match="immediate"):
        replace(policy, settlement_convention="T+1")


def run_idle_financing_case(store, *, borrowed=False):
    """Keep a real account idle for two elapsed days with sparse observed market bars."""
    original = open_capture()
    start = original.start + timedelta(minutes=1)
    end = start + timedelta(days=2)
    rows = tuple(replace(original.bars[0], ts=at, open=100, high=100, low=100, close=100)
                 for at in (original.start, end - timedelta(minutes=1), end))
    snapshot = replace(original, bars=rows, end=end)
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    policy = financing_policy(start, end)
    result = BacktestRunner(config, BacktestSpec(start, end, "1Min"), strategy=NoOpStrategy(),
        risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
        execution_policy=RecordedOpenPolicy("full_minute_delay"), cash_financing=policy,
        initial_cash=-1000 if borrowed else 1000,
        initial_positions=[Position("SPY", 20, 100)] if borrowed else []).run()
    return result, policy


@pytest.mark.parametrize("borrowed", [False, True])
def test_idle_days_and_negative_cash_affect_real_account_nav(tmp_path, borrowed):
    """An idle account accrues across missing decision days; long holdings do not erase debt costs."""
    store = DuckDBEventStore(str(tmp_path / "idle.duckdb"))
    try:
        result, policy = run_idle_financing_case(store, borrowed=borrowed)
        principal, rate = (-1000, .21) if borrowed else (1000, .10)
        expected = principal * (1 + rate) ** (2 / 365)
        account = Portfolio.from_event_store(store)
        assert account.cash_balance == pytest.approx(expected, abs=1e-9)
        assert result.equity_curve[-1].equity == pytest.approx(expected + (2000 if borrowed else 0), abs=1e-9)
        assert sum(point.ts.hour == 0 for point in result.equity_curve) == 2
        assert store.connection().execute("SELECT SUM(amount) FROM cash_accrual_events").fetchone()[0] == pytest.approx(expected - principal, abs=1e-9)
        assert result.review_scope.cash_financing_policy == policy.to_dict()
    finally:
        store.close()


def test_delayed_trade_keeps_earning_on_cash_until_the_actual_fill(tmp_path):
    """Accrue a minute on 1000, buy at the recorded 120 open, then accrue two minutes on the remainder."""
    snapshot = open_capture()
    start, end = snapshot.start + timedelta(minutes=1), snapshot.end
    policy = financing_policy(start, end)
    store = DuckDBEventStore(str(tmp_path / "cash-change.duckdb"))
    try:
        config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
        BacktestRunner(config, BacktestSpec(start, end, "1Min"), strategy=BuyOnce(),
            risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy("full_minute_delay"), cash_financing=policy, initial_cash=1000).run()
        minute_factor = 1.1 ** (1 / (365 * 24 * 60))
        expected = (1000 * minute_factor - 120) * minute_factor**2
        assert Portfolio.from_event_store(store).cash_balance == pytest.approx(expected, abs=1e-9)
    finally:
        store.close()


def test_unqualified_short_sale_cannot_commit_under_long_only_cash_policy(tmp_path):
    """The account guard rejects a new short before its fill or snapshot can commit."""
    class SellOnce(BuyOnce):
        def generate_orders_for_symbol_with_recent_bar_reader(self, *args, **kwargs):
            """Request an unqualified short through the actual runtime risk/broker path."""
            orders = super().generate_orders_for_symbol_with_recent_bar_reader(*args, **kwargs)
            return [{**order, "side": "sell"} for order in orders]

    snapshot = open_capture()
    start = snapshot.start + timedelta(minutes=1)
    store = DuckDBEventStore(str(tmp_path / "short-blocked.duckdb"))
    try:
        config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
        with pytest.raises(ValueError, match="long-only"):
            BacktestRunner(config, BacktestSpec(start, snapshot.end, "1Min"), strategy=SellOnce(),
                risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
                execution_policy=RecordedOpenPolicy("full_minute_delay"),
                cash_financing=financing_policy(start, snapshot.end), initial_cash=1000).run()
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        assert Portfolio.from_event_store(store).positions == {}
    finally:
        store.close()


def test_distributions_enter_the_interest_base_at_their_effective_time(tmp_path):
    """Book split/distribution first, then accrue on 1020 cash without a pre-split valuation spike."""
    from tests.trader.portfolio.test_account_corporate_actions import action_case

    snapshot, actions, start = action_case()
    end = snapshot.end + timedelta(minutes=1)
    store = DuckDBEventStore(str(tmp_path / "income-base.duckdb"))
    try:
        config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
        result = BacktestRunner(config, BacktestSpec(start, end, "1Min"), strategy=NoOpStrategy(),
            risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot, account_actions=actions,
            execution_policy=RecordedOpenPolicy("full_minute_delay"), cash_financing=financing_policy(start, end),
            initial_cash=1000, initial_positions=[Position("SPY", 10, 100)]).run()
        expected_cash = 1020 * 1.1 ** ((end-start).total_seconds()/(365*86400))
        assert Portfolio.from_event_store(store).cash_balance == pytest.approx(expected_cash, abs=1e-9)
        assert result.equity_curve[-1].equity == pytest.approx(expected_cash + 20*52)
        assert max(point.equity for point in result.equity_curve) < 2100
    finally:
        store.close()
