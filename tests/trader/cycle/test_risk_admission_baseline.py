"""Characterize the current cycle before choosing new admission semantics.

Subject: Current singleton risk evaluation, account visibility and order history.
Level: In-process integration and boundary characterization.
Collaborators: Real cycle, standard managers, internal broker and temporary DuckDB.
Guarantees: Concrete examples distinguish existing behavior from proposed changes.
Non-goals: Endorsing these behaviors, PostgreSQL performance or new admission policy.
These assertions must be replaced with accepted outcomes at the relevant cutover.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.cycle.factories import build_cycle_config, stock_event
from trader.broker import InternalPaperBroker
from trader.cycle import run_cycle
from trader.cycle.risk import _evaluate_cycle_order_risk
from trader.cycle.state import _load_latest_order_events
from trader.portfolio import Portfolio, Position
from trader.risk import RiskContext, RiskPipeline
from trader.strategies import Strategy
from trader_standard.risk import (
    MaxGrossExposureRiskManager,
    MaxOrdersPerRunRiskManager,
    NoOpRiskManager,
    OpenBuyOrderLimitRiskManager,
)
from trader.market_data import StaticMarketDataSource


NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _order(symbol="AAPL", *, qty=7.0, client_id="a"):
    return {"client_order_id": client_id, "symbol": symbol, "side": "buy",
            "qty": qty, "price": 100.0, "order_type": "market", "created_at": NOW}


def _context(**changes):
    return replace(RiskContext({}, (), {"AAPL": 100.0, "MSFT": 100.0}, "run", "cycle", NOW), **changes)


class _TwoBuys(Strategy):
    @property
    def strategy_id(self):
        return "cash_competition"

    @property
    def decision_scope(self):
        return "universe_snapshot"

    def generate_orders(self, **kwargs):
        return [_order(), _order("MSFT", client_id="b")]


class _RejectAll(NoOpRiskManager):
    def validate(self, orders, context):
        return []


def test_cycle_can_fill_two_700_orders_with_1000_cash(tmp_path):
    """The ordinary internal path has no implicit funded-cash admission check."""
    store = DuckDBEventStore(str(tmp_path / "cash.duckdb"))
    account = Portfolio.empty(cash_balance=1000)
    try:
        result = run_cycle(
            strategy=_TwoBuys(), risk_manager=NoOpRiskManager(), event_store=store,
            broker=InternalPaperBroker(sleep_on_fill_delay=False), portfolio=account,
            config=replace(build_cycle_config("unused"), mode="backtest", market_data_symbols=("AAPL", "MSFT")),
            decision_ts=NOW, run_type="backtest", ingest_market_data=False,
            market_data_source=StaticMarketDataSource([
                stock_event(ts=NOW), replace(stock_event(ts=NOW), symbol="MSFT"),
            ]),
        )
        assert result.status == "success"
        assert account.cash_balance == -400
        assert {s: p.qty for s, p in account.positions.items()} == {"AAPL": 7, "MSFT": 7}
    finally:
        store.close()


def test_singleton_evaluation_differs_from_batch_gross_projection():
    """Two singleton approvals can exceed the same manager's batch gross limit."""
    orders = (_order(), _order("MSFT", client_id="b"))
    manager = MaxGrossExposureRiskManager(limit_usd=1000)
    approved, rejected = manager.evaluate(orders, _context())
    assert len(approved) == len(rejected) == 1
    outcomes = [_evaluate_cycle_order_risk(order=o, context=_context(), risk_manager=manager) for o in orders]
    assert sum(len(result.approved_orders) for result in outcomes) == 2


def test_limit_named_per_run_is_actually_per_evaluation():
    """Repeated singleton evaluations each pass a limit of one without run accounting."""
    manager = MaxOrdersPerRunRiskManager(limit=1)
    assert all(manager.evaluate([_order(client_id=str(i))], _context())[0] for i in range(3))


def test_rejected_downstream_order_leaves_open_buy_reservation():
    """The open-buy manager retains a symbol even when a later manager rejects it."""
    guard = OpenBuyOrderLimitRiskManager()
    first = _evaluate_cycle_order_risk(
        order=_order(), context=_context(), risk_manager=RiskPipeline([guard, _RejectAll()]),
    )
    assert not first.approved_orders
    second = _evaluate_cycle_order_risk(order=_order(client_id="b"), context=_context(), risk_manager=guard)
    assert second.rejected_orders[0]["rejection_reason"] == "open_buy_order_pending"


def test_frozen_context_does_not_detach_mutable_account_containers():
    """A frozen RiskContext still sees mutations to the supplied positions mapping."""
    positions = {}
    context = _context(positions=positions)
    positions["AAPL"] = Position("AAPL", 7, 100)
    assert context.positions["AAPL"].qty == 7


def test_history_reader_includes_other_runs_and_future_terminal_rows(tmp_path):
    """The current latest-order read has neither run nor decision-cutoff filtering."""
    store = DuckDBEventStore(str(tmp_path / "history.duckdb"))
    try:
        order = _order()
        del order["price"]
        store.record_event("order_events", {
            **order, "order_event_id": "future", "run_id": "another-run", "cycle_id": "another-cycle",
            "status": "filled", "created_at": NOW + timedelta(days=1), "broker_order_id": None,
        })
        records = _load_latest_order_events(store)
        assert len(records) == 1
        assert records[0]["run_id"] == "another-run"
        assert records[0]["status"] == "filled"
        assert records[0]["created_at"].replace(tzinfo=UTC) > NOW
    finally:
        store.close()
