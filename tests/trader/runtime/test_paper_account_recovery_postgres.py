"""Paper startup account hydration against durable PostgreSQL evidence.

Subject: Bounded history, account scope, broker reconciliation and reservation baselines.
Level: PostgreSQL integration. Collaborators: Real event store/history/reservations,
read-only scripted broker responses; no credentials or broker mutation.
Guarantees: Complete account scope and declared coverage precede readiness; fills
already reflected in broker holdings are never applied twice, including restarts.
Non-goals: Steady-state submission, asynchronous paper durability or broker networking.
Cohesion rationale: These fault cases share one scoped persisted account fixture and
exercise the single atomic readiness boundary; splitting would duplicate its setup.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import StringIO
import json

import pytest

from trader.operational import operational_logging
from trader.portfolio import Portfolio
from trader.risk.history import HistoryLimits, HistoryRequirement
from trader.runtime.account_recovery import PaperRecoveryError, PaperRecoverySettings, recover_paper_account
from trader_logging import LogConfig, RuntimeLogger

pytestmark = pytest.mark.postgres
NOW = datetime(2026, 10, 18, 12, tzinfo=UTC)
SETTINGS = PaperRecoverySettings("account-a", NOW - timedelta(days=20), price_buffer_fraction=0.0, fee_bound=1)


class Broker:
    """Complete bounded read fixture that cannot submit or cancel orders."""

    def __init__(self, orders=()):
        self.orders = list(orders)
        self.closed = {}
        self.cash = 800.0
        self.positions = [{"symbol": "AAPL", "asset_class": "us_equity", "qty": 2, "avg_entry_price": 100}]
        self.account_id = "account-a"
        self.calls = 0

    def get_account(self):
        self.calls += 1
        return {"account_id": self.account_id, "cash": self.cash}

    def get_positions(self):
        return self.positions

    def list_open_orders(self, *, max_orders):
        return self.orders

    def get_order_by_id(self, broker_order_id):
        return self.closed.get(broker_order_id)


def order(client_id="active", *, status="partially_filled", qty=5, fill_qty=2, **changes):
    return {"client_order_id": client_id, "broker_order_id": "broker-" + client_id,
            "symbol": "AAPL", "asset_class": "us_equity", "side": "buy", "qty": qty,
            "status": status, "fill_qty": fill_qty, "fill_price": 100 if fill_qty else None,
            "created_at": NOW - timedelta(days=3), "order_type": "market", **changes}


def session(store, run_id, *, account="account-a"):
    snapshot = {"paper_account": {"account_id": account, "broker": "alpaca"}} if account else {}
    store.record_run_session_start(run_id=run_id, run_type="trading", started_at=NOW,
                                   strategy_id="original-strategy", config_snapshot=snapshot)


def local_order(store, value, *, run_id="old", event_id="event-old", created_at=NOW - timedelta(days=3)):
    store.record_event("order_events", {key: value[key] for key in
                       ("client_order_id", "broker_order_id", "symbol", "side", "qty", "status", "order_type")} |
                       {"run_id": run_id, "session_id": run_id, "order_event_id": event_id, "created_at": created_at})


@pytest.fixture
def prepared(postgres_event_store):
    """Supply an owned old session, new session and a recent real price bar."""
    store = postgres_event_store
    session(store, "old")
    session(store, "new")
    store.record_event("stock_bar_events", {"symbol": "AAPL", "timeframe": "1Min", "ts": NOW - timedelta(minutes=1),
                       "open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "source": "fixture"})
    return store


def recover(store, broker=None, **changes):
    return recover_paper_account(event_store=store, broker=broker or Broker(), settings=changes.pop("settings", SETTINGS),
                                 run_id=changes.pop("run_id", "new"), symbols=("AAPL",), asset_class="stocks",
                                 timeframe="1Min", requirements=changes.pop("requirements", ()), as_of=NOW,
                                 max_price_age_seconds=60, **changes)


def test_partial_fill_recovery_is_idempotent_and_preserves_actual_account(prepared):
    """Restart adopts cumulative fills once while reserving only unfilled obligations."""
    local_order(prepared, order(status="submitted", fill_qty=0))
    broker = Broker([order(), order()])
    first = recover(prepared, broker)
    second = recover(prepared, broker)
    session(prepared, "restart")
    third = recover(prepared, broker, run_id="restart")
    assert [r.reconciled_orders for r in (first, second, third)] == [1, 0, 0]
    for result in (first, second, third):
        assert result.reservations.portfolio.cash_balance == 800
        assert result.reservations.portfolio.positions["AAPL"].qty == 2
        assert result.reservations.capacity.cash_reserved == 301
        assert result.reservations.active[0].remaining_qty == 3
        assert result.history.view(decision_ts=NOW).active[0].filled_qty == 2
    assert prepared.connection().execute("SELECT COUNT(*), SUM(fill_qty) FROM fill_events").fetchone() == (1, 2.0)
    assert Portfolio.from_event_store(prepared).cash_balance == 800


def test_terminal_requirement_keeps_old_active_and_only_selected_terminals(prepared):
    """An old open obligation survives a narrow terminal count/window and strategy filter."""
    local_order(prepared, order("ancient", status="accepted", fill_qty=0), created_at=NOW - timedelta(days=30))
    for index in range(4):
        local_order(prepared, order(str(index), status="canceled", fill_qty=0), event_id=str(index),
                    created_at=NOW - timedelta(days=4-index))
    result = recover(prepared, Broker([order("ancient", status="accepted", fill_qty=0)]),
                     requirements=(HistoryRequirement(count=2, strategy_id="original-strategy"),))
    view = result.history.view(decision_ts=NOW)
    assert [r.client_order_id for r in view.active] == ["ancient"]
    assert [r.client_order_id for r in view.terminal] == ["2", "3"]
    assert view.coverage_start == SETTINGS.coverage_start


@pytest.mark.parametrize("case, reason", [
    ("foreign_account", "broker_account_mismatch"), ("foreign_order", "broker_order_account_mismatch"),
    ("foreign_symbol", "broker_orders_out_of_scope"), ("foreign_position", "broker_positions_out_of_scope"),
    ("unknown", "unresolved_local_order"), ("uncertain", "ambiguous_broker_order_state"),
    ("unscoped", "unscoped_local_order_history"), ("foreign_client", "foreign_client_order_identity"),
    ("overflow", "order_event_budget_exceeded"), ("missing_history", "required_history_coverage_missing"),
    ("stale_mark", "recovery_mark_missing_or_stale"), ("conflict", "conflicting_broker_order_duplicate"),
    ("moving", "broker_snapshot_changed_during_recovery"),
])
def test_ambiguous_baseline_blocks_without_publishing_ready_state(prepared, case, reason):
    """Scope, coverage, uncertain orders and saturated reads cannot silently establish readiness."""
    broker, kwargs = Broker([order()]), {}
    if case == "foreign_account":
        broker.account_id = "other"
    elif case == "foreign_order":
        broker.orders = [order(account_id="other")]
    elif case == "foreign_symbol":
        broker.orders = [order(symbol="MSFT")]
    elif case == "foreign_position":
        broker.positions[0]["symbol"] = "MSFT"
    elif case == "unknown":
        local_order(prepared, order("absent", status="submitted", fill_qty=0))
    elif case == "uncertain":
        broker.orders = [order(status="error")]
    elif case in {"unscoped", "foreign_client"}:
        session(prepared, "foreign", account=None if case == "unscoped" else "other")
        local_order(prepared, order(), run_id="foreign")
    elif case == "overflow":
        local_order(prepared, order("old-open", status="accepted", fill_qty=0))
        local_order(prepared, order("new-terminal", status="canceled", fill_qty=0), event_id="recent", created_at=NOW)
        kwargs["settings"] = replace(SETTINGS, max_order_events=1)
    elif case == "missing_history":
        kwargs["requirements"] = (HistoryRequirement(required_since=NOW - timedelta(days=30)),)
    elif case == "stale_mark":
        prepared.connection().execute("DELETE FROM stock_bar_events")
    elif case == "conflict":
        broker.orders.append(order(qty=6))
    elif case == "moving":
        base = broker.get_account
        def moving_account():
            result = base()
            return {**result, "cash": 700 if broker.calls > 1 else 800}
        broker.get_account = moving_account
    output = StringIO()
    logger = RuntimeLogger("test.recovery", LogConfig(format="json"), stream=output)
    with operational_logging(logger), pytest.raises(PaperRecoveryError, match=reason):
        recover(prepared, broker, **kwargs)
    events = [json.loads(line) for line in output.getvalue().splitlines()]
    assert events[-1]["event"] == "runtime.recovery.blocked"
    assert not any(event["event"] == "runtime.recovery.ready" for event in events)
    assert prepared.connection().execute("SELECT COUNT(*) FROM portfolio_snapshots").fetchone()[0] == 0


def test_confirmed_terminal_lookup_releases_without_replaying_broker_fill(prepared):
    """A proven final fill enters terminal history while broker cash remains authoritative."""
    local_order(prepared, order(status="submitted", fill_qty=0))
    broker = Broker()
    broker.closed["broker-active"] = order(status="filled", qty=2, fill_qty=2)
    # A changed quantity is not silently accepted during recovery.
    with pytest.raises(PaperRecoveryError, match="identity_mismatch"):
        recover(prepared, broker)
    broker.closed["broker-active"] = order(status="filled", fill_qty=5)
    result = recover(prepared, broker, requirements=(HistoryRequirement(count=1),))
    assert not result.reservations.active
    assert result.reservations.portfolio.cash_balance == 800
    assert result.history.view(decision_ts=NOW).terminal[0].filled_qty == 5


def test_active_capacity_cannot_evict_outstanding_orders(prepared):
    """Memory exhaustion refuses recovery rather than selecting a subset of obligations."""
    broker = Broker([order("a"), order("b")])
    with pytest.raises(ValueError, match="Active risk capacity exhausted"):
        recover(prepared, broker, settings=replace(SETTINGS, limits=HistoryLimits(active_capacity=1)))


def test_ready_diagnostics_publish_bounded_counts_and_version(prepared):
    """Readiness logs expose host version and counts without dumping account/order payloads."""
    output = StringIO()
    logger = RuntimeLogger("test.recovery", LogConfig(format="json"), stream=output)
    with operational_logging(logger):
        recover(prepared, Broker([order()]))
    row = next(json.loads(line) for line in output.getvalue().splitlines() if 'runtime.recovery.ready' in line)
    assert row["fields"]["state_version"] == 1
    assert row["fields"]["active_orders"] == 1
    summary = next(json.loads(line) for line in output.getvalue().splitlines() if 'broker_account_summary' in line)
    assert summary["fields"]["cash"] == 800
    assert summary["fields"]["configured_symbols_count"] == 1
    assert summary["fields"]["matched_positions_count"] == 1
    assert summary["fields"]["mismatched_positions_count"] == 0
    assert "account-a" not in output.getvalue()
    assert logger.failure_count == 0


def test_incomplete_bar_is_excluded_and_actual_mark_age_is_preserved(prepared):
    """A partial interval cannot fund recovery, and old completed marks keep their real clock."""
    prepared.connection().execute("UPDATE stock_bar_events SET ts=%s", (NOW - timedelta(seconds=90),))
    prepared.record_event("stock_bar_events", {"symbol": "AAPL", "timeframe": "1Min", "ts": NOW,
                         "close": 9999, "source": "fixture"})
    result = recover(prepared, Broker([order()]))
    assert result.reservations.prices["AAPL"] == 100
    assert result.reservations.marked_at == NOW - timedelta(seconds=30)


def test_history_preselection_does_not_exhaust_capacity_on_expired_terminal_rows(prepared):
    """Only final requested history consumes memory; old dense windows do not cause false overflow."""
    for index in range(4):
        local_order(prepared, order(str(index), status="canceled", fill_qty=0), event_id=str(index),
                    created_at=NOW - timedelta(days=4, seconds=index))
    result = recover(prepared, settings=replace(SETTINGS, limits=HistoryLimits(terminal_capacity=1)),
                     requirements=(HistoryRequirement(horizon=timedelta(days=1)),))
    assert result.history.retained_count == 0
    assert result.source_orders == ()


@pytest.mark.parametrize("position", [
    {"symbol": "AAPL", "asset_class": "us_equity", "qty": "nan", "avg_entry_price": 100},
    {"symbol": "AAPL", "asset_class": "us_equity", "qty": 2},
    {"asset_class": "us_equity", "qty": 2, "avg_entry_price": 100},
])
def test_malformed_broker_positions_fail_before_persistence(prepared, position):
    """Broker fields cannot silently turn into zero holdings or absent cost basis."""
    broker = Broker()
    broker.positions = [position]
    with pytest.raises(PaperRecoveryError, match="invalid_broker_position"):
        recover(prepared, broker)


def test_required_fill_history_is_checked_only_for_selected_terminal_orders(prepared):
    """An irrelevant old terminal fill is not mistaken for a required manager history gap."""
    local_order(prepared, order(status="filled", qty=5, fill_qty=5))
    assert recover(prepared).history.retained_count == 0
    with pytest.raises(PaperRecoveryError, match="required_fill_history_missing"):
        recover(prepared, requirements=(HistoryRequirement(count=1),))


def test_recovery_publish_failure_rolls_back_all_adopted_evidence(prepared, monkeypatch):
    """Failure during complete account publication cannot leave adopted orders/fills behind."""
    def fail(*args):
        raise RuntimeError("injected portfolio publication failure")
    monkeypatch.setattr("trader.runtime.account_recovery.core.persist_portfolio_snapshot", fail)
    with pytest.raises(RuntimeError, match="publication failure"):
        recover(prepared, Broker([order()]))
    assert prepared.connection().execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 0
    assert prepared.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0


def test_service_publishes_recovered_history_before_dispatch_and_stops_on_recovery_failure(prepared, monkeypatch):
    """Every service cycle receives the scoped owner, and failed reconciliation disables dispatch."""
    from trader.runtime.service import TraderService
    from trader_standard.risk import NoOpRiskManager
    from trader_standard.strategies.noop import NoOpStrategy
    from tests.trader.runtime.test_trader_service import _config

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    broker = Broker([order()])
    monkeypatch.setattr("trader.runtime.service.datetime", Clock)
    monkeypatch.setattr("trader.runtime.service.build_runtime_broker", lambda *args: broker)
    monkeypatch.setattr(TraderService, "_start_control_worker", lambda self: None)
    monkeypatch.setattr(TraderService, "_consume_operator_commands", lambda self: None)
    calls = []
    def cycle(**kwargs):
        calls.append(kwargs)
        assert service.recovered_account is not None
        assert kwargs["risk_history"] is service.recovered_account.history
        assert kwargs["portfolio"].cash_balance == 800
        assert kwargs["risk_history"].view(decision_ts=NOW).active[0].filled_qty == 2
    monkeypatch.setattr("trader.runtime.service.run_cycle", cycle)
    service = TraderService(replace(_config(), mode="once", broker_type="alpaca", market_data_symbols=("AAPL",),
                                   trader_service_order_reconciliation_interval_seconds=60),
                            strategy=NoOpStrategy(), risk_manager=NoOpRiskManager(), event_store=prepared,
                            paper_recovery=SETTINGS)
    service.run()
    assert len(calls) == 1
    service._maybe_reconcile_orders(run_id=service._run_id, force=True)
    assert service.recovered_account.reservations.version == 2
    broker.account_id = "other"
    service._maybe_reconcile_orders(run_id=service._run_id, force=True)
    assert service.recovered_account is None
    assert service._stop


def test_service_cannot_call_strategy_when_required_account_scope_is_missing(prepared, monkeypatch):
    """External paper startup requires explicit operator account/coverage configuration."""
    from trader.runtime.service import TraderService
    from trader_standard.risk import NoOpRiskManager
    from trader_standard.strategies.noop import NoOpStrategy
    from tests.trader.runtime.test_trader_service import _config

    monkeypatch.setattr("trader.runtime.service.build_runtime_broker", lambda *args: Broker())
    def forbidden(**kwargs):
        pytest.fail("A strategy ran before recovery succeeded")
    monkeypatch.setattr("trader.runtime.service.run_cycle", forbidden)
    service = TraderService(replace(_config(), mode="once", broker_type="alpaca", market_data_symbols=("AAPL",)),
                            strategy=NoOpStrategy(), risk_manager=NoOpRiskManager(), event_store=prepared)
    with pytest.raises(PaperRecoveryError, match="configuration_required"):
        service.run()
    assert service.recovered_account is None


def test_all_sources_at_latest_completed_mark_must_agree(prepared):
    """A third provider disagreement is not hidden behind an arbitrary two-row limit."""
    for source, close in (("a", 100), ("z", 150)):
        prepared.record_event("stock_bar_events", {"symbol": "AAPL", "timeframe": "1Min",
                             "ts": NOW - timedelta(minutes=1), "close": close, "source": source})
    with pytest.raises(PaperRecoveryError, match="ambiguous_recovery_mark"):
        recover(prepared)


def test_enclosing_transaction_cannot_publish_false_readiness(prepared):
    """The readiness boundary must own its final commit rather than return from a savepoint."""
    with prepared.transaction(), pytest.raises(PaperRecoveryError, match="commit_boundary"):
        recover(prepared)


def test_original_source_provenance_survives_later_recovery_updates(prepared):
    """Re-adopting a larger cumulative fill preserves original strategy/run ownership."""
    local_order(prepared, order(status="submitted", fill_qty=0))
    broker = Broker([order()])
    recover(prepared, broker)
    broker.orders = [order(fill_qty=3)]
    broker.cash = 700
    broker.positions[0]["qty"] = 3
    recover(prepared, broker)
    result = recover(prepared, broker)
    assert result.source_orders == (("active", "old"),)
    assert result.history.view(decision_ts=NOW).active[0].strategy_id == "original-strategy"


@pytest.mark.parametrize("future_table", ["order_events", "fill_events"])
def test_future_local_evidence_cannot_be_rebased_into_current_account(prepared, future_table):
    """Future lifecycle/fill facts fail readiness instead of affecting the recovered present."""
    local_order(prepared, order(status="accepted", fill_qty=0),
                created_at=NOW + timedelta(seconds=1) if future_table == "order_events" else NOW - timedelta(days=1))
    if future_table == "fill_events":
        prepared.record_event("fill_events", {"fill_event_id": "future-fill", "client_order_id": "active",
                             "run_id": "old", "session_id": "old", "fill_ts": NOW + timedelta(seconds=1),
                             "fill_qty": 2, "fill_price": 100, "fee_amount": 0})
    with pytest.raises(PaperRecoveryError, match="future_or_invalid"):
        recover(prepared, Broker([order()]))


def test_postgres_recovery_query_deadline_is_an_explicit_blocker(prepared):
    """The database cancels excessive startup work rather than allowing an unbounded query."""
    from trader.runtime.account_recovery.repository import RecoveryRepository
    reader = RecoveryRepository(prepared, replace(SETTINGS, query_timeout_ms=1))
    with pytest.raises(PaperRecoveryError, match="recovery_query_timeout"):
        reader.read("SELECT pg_sleep(0.05)")
    assert prepared.connection().execute("SELECT 1").fetchone() == (1,)


def test_targeted_terminal_lookup_rejects_future_provider_evidence(prepared):
    """An absent open order cannot bypass clock validation through its targeted lookup."""
    local_order(prepared, order(status="accepted", fill_qty=0))
    broker = Broker()
    broker.closed["broker-active"] = order(status="canceled", fill_qty=0, fill_ts=NOW + timedelta(seconds=1))
    with pytest.raises(PaperRecoveryError, match="future_or_invalid_broker_order_time"):
        recover(prepared, broker)


@pytest.mark.parametrize("method, reason", [("get_account", "broker_account_read_failed"),
    ("get_positions", "broker_positions_read_failed"), ("list_open_orders", "broker_open_order_listing_failed")])
def test_broker_read_failures_cannot_be_empty_recovery_success(prepared, method, reason):
    """Unavailable account evidence names its boundary and never publishes a partial baseline."""
    broker = Broker()
    def unavailable(**kwargs):
        raise RuntimeError("fixture unavailable")
    setattr(broker, method, unavailable)
    with pytest.raises(PaperRecoveryError, match=reason):
        recover(prepared, broker)
    assert prepared.connection().execute("SELECT COUNT(*) FROM position_snapshots").fetchone() == (0,)


def test_equivalent_broker_position_ordering_does_not_change_account_identity(prepared):
    """Provider list ordering is not an account transition when quantities and cash agree."""
    class ReorderedBroker(Broker):
        def get_positions(self):
            return self.positions if self.calls == 1 else list(reversed(self.positions))
    broker = ReorderedBroker()
    broker.positions.append({"symbol": "MSFT", "asset_class": "us_equity", "qty": 1, "avg_entry_price": 100})
    prepared.record_event("stock_bar_events", {"symbol": "MSFT", "timeframe": "1Min", "ts": NOW - timedelta(minutes=1),
                          "close": 100, "source": "fixture"})
    result = recover_paper_account(event_store=prepared, broker=broker, settings=SETTINGS, run_id="new",
        symbols=("AAPL", "MSFT"), asset_class="stocks", timeframe="1Min", requirements=(), as_of=NOW,
        max_price_age_seconds=60)
    assert set(result.reservations.portfolio.positions) == {"AAPL", "MSFT"}


def test_failed_reconciliation_stops_dispatch_and_marks_enclosing_run_failed(prepared, monkeypatch):
    """A swallowed operator recovery failure must not produce another cycle or a successful run."""
    from trader.runtime.service import TraderService
    from trader_standard.risk import NoOpRiskManager
    from trader_standard.strategies.noop import NoOpStrategy
    from tests.trader.runtime.test_trader_service import _config

    broker, calls = Broker(), []
    monkeypatch.setattr("trader.runtime.service.build_runtime_broker", lambda *args: broker)
    monkeypatch.setattr(TraderService, "_consume_operator_commands", lambda self: None)
    monkeypatch.setattr(TraderService, "_start_control_worker", lambda self: None)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    monkeypatch.setattr("trader.runtime.service.datetime", Clock)
    def cycle(**kwargs):
        calls.append(kwargs)
        broker.account_id = "other"
        service._maybe_reconcile_orders(run_id=service._run_id, force=True)
    monkeypatch.setattr("trader.runtime.service.run_cycle", cycle)
    service = TraderService(replace(_config(), mode="loop", broker_type="alpaca", market_data_symbols=("AAPL",),
                                   trader_service_order_reconciliation_interval_seconds=60),
                            strategy=NoOpStrategy(), risk_manager=NoOpRiskManager(), event_store=prepared,
                            paper_recovery=SETTINGS, cadence_seconds=0, max_iterations=2)
    service.run()
    assert len(calls) == 1
    assert service.recovered_account is None
    assert prepared.connection().execute("SELECT status FROM runs WHERE run_id=%s", (service._run_id,)).fetchone() == ("failed",)
