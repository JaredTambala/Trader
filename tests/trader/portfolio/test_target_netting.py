"""Shared-account target netting against independent holding and cost expectations.

Subject: Stable-security aggregation, attribution and account-delta semantics.
Level: Pure domain and actual universe replay integration.
Collaborators: Maintained target adapter, canonical runtime/risk/broker and SQL store.
Guarantees: Overlapping pairs net before costs, input ordering cannot change orders,
actual holdings determine delta, and pending exposure prevents duplicate submissions.
Non-goals: Signal estimation, complete-basket admission, portfolio constraints or borrow economics.
"""

from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.backtest import BacktestAssumptions, BacktestRunner, BacktestSpec, FeeAssumptions, RecordedOpenPolicy
from trader.config import build_config
from trader.portfolio import Portfolio, Position
from trader.portfolio.targets import TargetContribution, net_rebalance_targets
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import TargetRebalanceStrategy
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import open_capture


CONTRIBUTIONS = (TargetContribution("pair-AB", "security-A", 10, "fixture:pair-AB"),
                 TargetContribution("pair-AB", "security-B", -5, "fixture:pair-AB"),
                 TargetContribution("pair-AC", "security-A", -4, "fixture:pair-AC"),
                 TargetContribution("pair-AC", "security-C", 3, "fixture:pair-AC"))
SECURITIES = {"security-A": "A", "security-B": "B", "security-C": "C"}


def run_target_case(store, *, reverse=False, delay=1, mandate=None, exposure_provider=None,
                    execution="independent_legs", transform=None, risk=None):
    """Two overlapping supplied pairs trade one funded account through normal universe decisions."""
    original = open_capture()
    rows = tuple(replace(row, symbol=symbol, open=100, high=100, low=100, close=100)
                 for symbol in SECURITIES.values() for row in original.bars)
    snapshot = replace(original, bars=rows, source=replace(original.source,
        security_ids=tuple((symbol, security) for security, symbol in SECURITIES.items())))
    if transform is not None:
        snapshot = transform(snapshot)
    contributions = tuple(reversed(CONTRIBUTIONS)) if reverse else CONTRIBUTIONS
    strategy = TargetRebalanceStrategy(provider_id="known-answer-pairs-v1", securities=SECURITIES,
                                        producer=lambda context: contributions, mandate=mandate, exposure_provider=exposure_provider)
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": list(SECURITIES.values())}})
    result = BacktestRunner(config, BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min"),
        strategy=strategy, risk_manager=risk or NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
        rebalance_execution_policy=execution,
        execution_policy=RecordedOpenPolicy("full_minute_delay", delay), initial_cash=1000,
        assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=1))).run()
    return result


@pytest.mark.parametrize("reverse", [False, True])
def test_overlapping_pairs_generate_one_exposure_and_cost_per_security(tmp_path, reverse):
    """Four pair legs become three fills, net holdings A6/B-5/C3 and exactly three dollars of cost."""
    store = DuckDBEventStore(str(tmp_path / "pairs.duckdb"))
    try:
        result = run_target_case(store, reverse=reverse)
        account = Portfolio.from_event_store(store)
        assert {symbol: position.qty for symbol, position in account.positions.items()} == {"A": 6, "B": -5, "C": 3}
        assert account.cash_balance == 597
        assert result.equity_curve[-1].equity == 997
        assert store.connection().execute("SELECT COUNT(*), SUM(fee_amount) FROM fill_events").fetchone() == (3, 3)
        plan = json.loads(store.connection().execute("SELECT plan FROM rebalance_plans ORDER BY decision_at LIMIT 1").fetchone()[0])
        a = [item for item in plan["contributions"] if item["security_id"] == "security-A"]
        assert [(item["desired_qty"], item["contributed_qty"], item["netted_qty"]) for item in a] == [(10, 6, 4), (-4, 0, -4)]
        assert {item["source_ref"] for item in a} == {"fixture:pair-AB", "fixture:pair-AC"}
    finally:
        store.close()


def test_longer_pending_delay_cannot_duplicate_target_exposure(tmp_path):
    """A new decision while the account order is pending retains targets but emits no duplicate."""
    store = DuckDBEventStore(str(tmp_path / "pending.duckdb"))
    try:
        result = run_target_case(store, delay=2)
        assert result.equity_curve[-1].equity == 997
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 3
        plans = [json.loads(row[0]) for row in store.connection().execute("SELECT plan FROM rebalance_plans ORDER BY decision_at").fetchall()]
        assert {item["blocked_reason"] for item in plans[1]["targets"]} == {"pending_account_order"}
    finally:
        store.close()


def test_offsets_order_independence_and_current_holdings_determine_the_only_delta():
    """Net absolute targets first, then subtract actual holdings once, regardless of contribution order."""
    now = open_capture().start
    first = net_rebalance_targets(decision_at=now, securities=SECURITIES, contributions=CONTRIBUTIONS,
                                  positions={"A": Position("A", 2, 100)})
    second = net_rebalance_targets(decision_at=now, securities=dict(reversed(tuple(SECURITIES.items()))),
                                   contributions=tuple(reversed(CONTRIBUTIONS)), positions={"A": Position("A", 2, 100)})
    assert first == second
    assert first.orders()[0]["qty"] == 4
    offset = net_rebalance_targets(decision_at=now, securities={"security-A": "A"}, positions={},
        contributions=(TargetContribution("x", "security-A", 10), TargetContribution("y", "security-A", -10)))
    assert offset.orders() == ()
    assert sum(item.contributed_qty for item in offset.contributions) == 0
    with pytest.raises(ValueError, match="only one target"):
        net_rebalance_targets(decision_at=now, securities=SECURITIES, contributions=(CONTRIBUTIONS[0],)*2, positions={})
    with pytest.raises(ValueError, match="outside"):
        net_rebalance_targets(decision_at=now, securities={"different": "A"}, contributions=CONTRIBUTIONS, positions={})


def test_fractional_offsets_and_omitted_targets_do_not_create_spurious_fees():
    """Use core share tolerance for floating residuals; omitted in-scope targets explicitly flatten."""
    now = open_capture().start
    fractional = net_rebalance_targets(decision_at=now, securities={"security-A": "A"}, positions={},
        contributions=tuple(TargetContribution(str(i), "security-A", qty) for i, qty in enumerate((0.1, 0.2, -0.3))))
    assert fractional.orders() == ()
    flat = net_rebalance_targets(decision_at=now, securities={"security-A": "A"}, contributions=(),
        positions={"A": Position("A", 2, 100), "OUTSIDE": Position("OUTSIDE", 5, 100)})
    assert [(order["symbol"], order["side"], order["qty"]) for order in flat.orders()] == [("A", "sell", 2)]
    with pytest.raises(ValueError, match="finite share"):
        TargetContribution("invalid", "security-A", float("nan"))
