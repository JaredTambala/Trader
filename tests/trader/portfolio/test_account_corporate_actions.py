"""Reconcile signed accounts through actual split/distribution replay.

Subject: Raw-price account actions, cost basis, cash liabilities and audit evidence.
Level: Pure arithmetic plus in-process execution/persistence integration.
Collaborators: Real BacktestRunner, internal broker, retained input policy and SQL events.
Guarantees: Long/short economic value reconciles independently, cash is not reinvested,
adjusted-price double counting is blocked, and repeated events do not change state.
Non-goals: Payable-date settlement, financing, taxes, or a scientific strategy result.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from trader.backtest import BacktestRunner, BacktestSpec
from trader.config import build_config
from trader.market_data.equity.corporate_actions import CorporateActionEvidence, EquityCorporateAction
from trader.portfolio import EquityAccountActions, Portfolio, Position, persist_equity_account_action
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.market_data.test_snapshots import capture


MINUTE = timedelta(minutes=1)


def action_case():
    """Supply a two-for-one split followed by a one-dollar per-new-share distribution."""
    snapshot = capture()
    effective = snapshot.start + MINUTE
    prices = (100, 49, 52)
    snapshot = replace(snapshot, bars=tuple(replace(row, open=price, high=price, low=price, close=price)
                                            for row, price in zip(snapshot.bars, prices)))
    security = snapshot.source.security_ids[0][1]
    evidence = CorporateActionEvidence("fixture", "1", effective,
        snapshot.start, snapshot.end + MINUTE, (security,), True, (
            EquityCorporateAction("split", security, "split", effective, 2, snapshot.start),
            EquityCorporateAction("dividend", security, "cash_dividend", effective, 1, snapshot.start),
        ))
    policy = EquityAccountActions.for_snapshot(snapshot, evidence, distribution_cash_timing="effective_at")
    return snapshot, policy, effective


class ExitAfterAction(ExecutionHarness):
    """Close actual signed holdings at the final recorded observation."""

    def __init__(self, exit_at):
        self.exit_at = exit_at
        self.seen = []

    @property
    def strategy_id(self):
        """Identify the independent account arithmetic consumer."""
        return "account-action-oracle"

    def generate_orders(self, *, decision_ts, portfolio, **kwargs):
        """Observe the applied split/distribution and close only at the declared time."""
        self.seen.append((decision_ts, portfolio.positions["SPY"].qty, portfolio.cash_balance))
        if decision_ts != self.exit_at:
            return []
        qty = portfolio.positions["SPY"].qty
        return [{"symbol": "SPY", "side": "sell" if qty > 0 else "buy",
                 "qty": abs(qty), "order_type": "market"}]


def run_action_case(store, *, short=False, run_id="action-oracle"):
    """Exercise normal public replay with a funded, explicitly costed opening position."""
    snapshot, policy, effective = action_case()
    strategy = ExitAfterAction(snapshot.end + MINUTE)
    config = build_config({"runtime": {"mode": "backtest"},
                          "market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    result = BacktestRunner(config, BacktestSpec(effective, snapshot.end + MINUTE, "1Min"),
                            event_store=store, strategy=strategy, risk_manager=NoOpRiskManager(),
                            initial_positions=[Position("SPY", -10 if short else 10, 100)],
                            initial_cash=3000 if short else 1000, data_snapshot=snapshot,
                            account_actions=policy, run_id=run_id).run()
    return result, strategy, policy


@pytest.mark.parametrize("short", [False, True])
def test_raw_split_distribution_and_exit_reconcile_signed_account(tmp_path, short):
    """A 2,000 account ends at 2,060 long or 1,940 short, with separately auditable income."""
    store = DuckDBEventStore(str(tmp_path / f"actions-{short}.duckdb"))
    try:
        result, strategy, policy = run_action_case(store, short=short)
        sign = -1 if short else 1
        assert result.failed_runs == 0
        assert result.total_runs == 2
        assert strategy.seen[0][1:] == (sign * 20, (3000 if short else 1000) + sign * 20)
        assert [point.equity for point in result.equity_curve] == [2000, 2000 + sign * 60]
        assert result.trades[0].fill_qty == 20
        assert result.trades[0].realized_pnl == sign * 40
        assert result.benchmark_curve == ()
        assert result.review_scope.account_action_policy == policy.to_dict()
        rows = store.connection().execute(
            "SELECT kind, qty_before, qty_after, avg_price_after, cash_delta "
            "FROM account_action_events ORDER BY CASE kind WHEN 'split' THEN 0 ELSE 1 END"
        ).fetchall()
        assert rows == [("split", sign * 10, sign * 20, 50, 0),
                        ("cash_dividend", sign * 20, sign * 20, 50, sign * 20)]
    finally:
        store.close()


def test_committed_action_retry_preserves_current_account(tmp_path):
    """A duplicate split cannot multiply shares again, even after later account activity."""
    store = DuckDBEventStore(str(tmp_path / "retry.duckdb"))
    _, policy, _ = action_case()
    portfolio = Portfolio({"SPY": Position("SPY", 10, 100)}, 1000)
    try:
        action = policy.evidence.actions[0]
        assert persist_equity_account_action(event_store=store, portfolio=portfolio,
                                              policy=policy, action=action, run_id="retry")
        portfolio.cash_balance += 7
        assert not persist_equity_account_action(event_store=store, portfolio=portfolio,
                                                  policy=policy, action=action, run_id="retry")
        assert portfolio.positions["SPY"] == Position("SPY", 20, 50)
        assert portfolio.cash_balance == 1007
        changed = replace(policy, evidence=replace(policy.evidence, source_version="correction"))
        with pytest.raises(ValueError, match="cannot be replaced"):
            persist_equity_account_action(event_store=store, portfolio=portfolio,
                                           policy=changed, action=action, run_id="retry")
    finally:
        store.close()


def test_account_policy_rejects_double_counting_unknown_actions_and_implicit_settlement():
    """Economic assumptions and effective-date knowledge must be explicit before execution."""
    snapshot, policy, _ = action_case()
    with pytest.raises(ValueError, match="raw prices"):
        EquityAccountActions.for_snapshot(replace(snapshot, source=replace(snapshot.source, adjustment="all")),
                                           policy.evidence, distribution_cash_timing="effective_at")
    with pytest.raises(ValueError, match="cash convention"):
        replace(policy, distribution_cash_timing="payable_at")
    with pytest.raises(ValueError, match="knowledge"):
        replace(policy, evidence=replace(policy.evidence, actions=(replace(policy.evidence.actions[0], known_at=None),)))
    with pytest.raises(ValueError, match="Only USD"):
        replace(policy, evidence=replace(policy.evidence, actions=(replace(policy.evidence.actions[0], kind="merger"),)))


def test_account_action_rejects_filtered_or_nonpersistent_writes(tmp_path):
    """A ledger cannot mutate cash if its matching snapshot would be filtered out."""
    from trader.event_store import FilteredEventStore, NoOpEventStore

    store = DuckDBEventStore(str(tmp_path / "filtered.duckdb"))
    _, policy, _ = action_case()
    portfolio = Portfolio({"SPY": Position("SPY", 10, 100)}, 1000)
    try:
        for unsupported in (NoOpEventStore(), FilteredEventStore(store, allowed_event_types={"account_action_events"})):
            with pytest.raises(ValueError, match="atomic admitted"):
                persist_equity_account_action(event_store=unsupported, portfolio=portfolio,
                                               policy=policy, action=policy.evidence.actions[0], run_id="unsafe")
        assert portfolio.positions["SPY"].qty == 10
        assert store.connection().execute("SELECT COUNT(*) FROM account_action_events").fetchone()[0] == 0
    finally:
        store.close()
