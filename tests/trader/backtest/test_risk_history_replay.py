"""Actual replay history, optional evidence and transaction-boundary contracts.

Subject: Run-local event-driven risk state through immediate and pending execution.
Level: Real runner integration with temporary SQL storage plus adapter failure tests.
Collaborators: Cycle, internal/pending brokers, history owner and DuckDB store.
Guarantees: No SQL history fallback; logging flags cannot change risk knowledge.
Non-goals: Paper recovery, reservations, full-scale performance or scientific strategy quality.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import open_capture
from tests.trader.cycle.test_risk_history import NOW, _history
from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.cycle import state as cycle_state
from trader.cycle.risk_history import RiskHistoryEventStore
from trader.event_store import NoOpEventStore
from trader.risk.history import HistoryRequirement
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager


class _EveryDecision(ExecutionHarness):
    strategy_id = "history-probe"

    def generate_orders(self, **kwargs):
        return [{"symbol": "SPY", "side": "buy", "qty": 1, "order_type": "market"}]


class _AfterFirstFill(NoOpRiskManager):
    def __init__(self):
        self.views = []

    def history_requirements(self):
        return (HistoryRequirement(count=10),)

    def validate(self, orders, context):
        self.views.append(context.history)
        assert all(row.run_id == context.run_id for row in (*context.history.active, *context.history.terminal))
        return [] if any(row.filled_qty for row in context.history.terminal) else list(orders)


def _run(store, manager, *, logged=True, policy=None, scope="per_symbol"):
    data = open_capture()
    strategy = _EveryDecision()
    if scope == "universe_snapshot":
        class Universe(_EveryDecision):
            decision_scope = "universe_snapshot"
        strategy = Universe()
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    if not logged:
        config = replace(config, log_order_events=False, log_fill_events=False)
    return BacktestRunner(config, BacktestSpec(data.start + timedelta(minutes=1), data.end, "1Min"),
                          strategy=strategy, risk_manager=manager, event_store=store, data_snapshot=data,
                          execution_policy=policy, initial_cash=1000, run_id="history-run").run()


@pytest.mark.parametrize("scope", ["per_symbol", "universe_snapshot"])
@pytest.mark.parametrize("logged", [False, True])
def test_actual_risk_history_survives_disabled_logging_and_has_no_sql_fallback(tmp_path, monkeypatch, scope, logged):
    """Both decision scopes see the first fill and reject subsequent buys without querying history."""
    def forbidden(*args, **kwargs):
        raise AssertionError("Backtest queried SQL risk history")
    monkeypatch.setattr(cycle_state, "_load_latest_order_events", forbidden, raising=False)
    store = DuckDBEventStore(str(tmp_path / "history.duckdb"))
    manager = _AfterFirstFill()
    try:
        result = _run(store, manager, logged=logged, scope=scope)
        assert result.positions[0].qty == 1
        assert not manager.views[0].terminal
        assert any(row.status == "filled" and row.filled_qty == 1 for row in manager.views[1].terminal)
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == int(logged)
    finally:
        store.close()


def test_delayed_fills_are_visible_before_the_next_risk_decision(tmp_path, monkeypatch):
    """Recorded-open completion updates the same owner used by subsequent cycle risk."""
    monkeypatch.setattr(cycle_state, "_load_latest_order_events", lambda *_: pytest.fail("history SQL"), raising=False)
    store = DuckDBEventStore(str(tmp_path / "delayed.duckdb"))
    manager = _AfterFirstFill()
    try:
        result = _run(store, manager, policy=RecordedOpenPolicy("full_minute_delay"))
        assert result.positions[0].qty == 1
        assert any(row.status == "filled" and row.filled_qty == 1 for row in manager.views[1].terminal)
    finally:
        store.close()


def _order(status="submitted", event_id="order-1"):
    return {"run_id": "run", "client_order_id": "client", "symbol": "A", "side": "buy", "qty": 10,
            "status": status, "order_event_id": event_id, "created_at": NOW}


def test_partial_fills_and_latest_duplicate_fill_are_applied_once():
    """The observer retains cumulative partial quantity and ignores an exact latest-fill replay."""
    history = _history(HistoryRequirement(count=1))
    store = RiskHistoryEventStore(NoOpEventStore(), history, strategy_id="strategy", effective_at=NOW)
    store.record_event("order_events", _order("partially_filled"))
    fill = {"run_id": "run", "client_order_id": "client", "fill_event_id": "fill-1", "fill_qty": 4}
    store.record_event("fill_events", fill)
    store.record_event("fill_events", fill)
    assert history.latest("client").filled_qty == 4
    assert history.version == 2
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        store.record_event("fill_events", {**fill, "fill_qty": 5})
    store.record_event("order_events", _order("canceled", "order-2"))
    assert history.view(decision_ts=NOW).terminal[0].filled_qty == 4


def test_nested_publication_failure_restores_the_previous_history():
    """Outer basket failure rolls back all in-memory legs as well as inner transaction progress."""
    history = _history(HistoryRequirement(count=1))
    store = RiskHistoryEventStore(NoOpEventStore(), history, strategy_id="strategy", effective_at=NOW)
    store.record_event("order_events", _order())
    before = history.view(decision_ts=NOW)
    with pytest.raises(RuntimeError, match="publication"):
        with store.transaction():
            with store.transaction():
                store.record_event("order_events", _order("filled", "terminal"))
                store.record_event("fill_events", {"run_id": "run", "client_order_id": "client",
                                                   "fill_event_id": "fill", "fill_qty": 10})
            raise RuntimeError("publication failed")
    assert history.view(decision_ts=NOW) == before


def test_reused_database_does_not_seed_another_runs_risk_state(tmp_path):
    """A prior run's filled rows cannot prevent the next independent trial's first trade."""
    store = DuckDBEventStore(str(tmp_path / "foreign.duckdb"))
    try:
        store.record_event("order_events", {**_order("filled"), "cycle_id": "foreign-cycle", "order_type": "market"})
        manager = _AfterFirstFill()
        assert _run(store, manager).positions[0].qty == 1
        assert not manager.views[0].terminal
    finally:
        store.close()
