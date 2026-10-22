"""Retained research semantics and accepted admission corrections.

Subject: Explicit unconstrained research and pure manager context responsibilities.
Level: In-process integration and boundary characterization.
Collaborators: Real cycle, standard managers, internal broker and temporary DuckDB.
Guarantees: Prior unconstrained economics survive; managers rely on host commitments, not private mutable slots.
Non-goals: Funded replay qualification, PostgreSQL performance or strategy efficacy.
Full production gathered admission is qualified in test_gathered_admission.py.
"""

from dataclasses import replace
from datetime import UTC, datetime

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.cycle.factories import build_cycle_config, stock_event
from trader.broker import InternalPaperBroker
from trader.cycle import run_cycle
from trader.cycle.risk import _evaluate_cycle_order_risk
from trader.portfolio import Portfolio, Position
from trader.risk import RiskContext, RiskPipeline
from tests.support.runtime_harness import ExecutionHarness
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


class _TwoBuys(ExecutionHarness):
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
    """Independent empty contexts lack shared commitments; the production host must supply them."""
    orders = (_order(), _order("MSFT", client_id="b"))
    manager = MaxGrossExposureRiskManager(limit_usd=1000)
    approved, rejected = manager.evaluate(orders, _context())
    assert len(approved) == len(rejected) == 1
    outcomes = [_evaluate_cycle_order_risk(order=o, context=_context(), risk_manager=manager) for o in orders]
    assert sum(len(result.approved_orders) for result in outcomes) == 2


def test_pure_run_limit_relies_on_explicit_host_admission_count():
    """Independent zero-count contexts cannot imply prior admissions; the host supplies that count."""
    manager = MaxOrdersPerRunRiskManager(limit=1)
    assert all(manager.evaluate([_order(client_id=str(i))], _context())[0] for i in range(3))


def test_downstream_rejection_leaves_no_private_reservation():
    """Accepted correction: downstream rejection cannot retain a private buy slot."""
    guard = OpenBuyOrderLimitRiskManager()
    first = _evaluate_cycle_order_risk(
        order=_order(), context=_context(), risk_manager=RiskPipeline([guard, _RejectAll()]),
    )
    assert not first.approved_orders
    second = _evaluate_cycle_order_risk(order=_order(client_id="b"), context=_context(), risk_manager=guard)
    assert len(second.approved_orders) == 1
    assert not second.rejected_orders


def test_risk_context_detaches_mutable_account_containers():
    """The accepted immutable-view cutover hides later host position mutations."""
    positions = {}
    context = _context(positions=positions)
    positions["AAPL"] = Position("AAPL", 7, 100)
    assert "AAPL" not in context.positions
