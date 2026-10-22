"""Recovered paper service state through actual gathered cycle/risk execution.

Subject: Service/recovery/cycle handoff and bounded risk authority over repeated decisions.
Level: PostgreSQL integration. Collaborators: Real service, recovery, cycle, history,
SQL store and risk interfaces; read-only broker fixture acknowledges orders locally.
Guarantees: Scoped recovered orders reach risk without global history queries,
new lifecycle facts survive across cycles, and session admission count is not reset.
Non-goals: External broker subscription, periodic reconciliation and throughput.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from time import monotonic

import pytest
from psycopg import Cursor

from trader.cycle import run_cycle
from trader.cycle.paper_events import PaperReconciliationRequired
from trader.runtime.service import TraderService
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.trader.runtime.test_trader_service import _config
from tests.trader.runtime.test_paper_account_recovery_postgres import Broker, NOW, SETTINGS, order
from tests.trader.runtime.test_paper_account_recovery_postgres import prepared as prepared

pytestmark = pytest.mark.postgres


class EmitOrder(ExecutionHarness):
    """Produce one deterministic AAPL proposal per actual service decision."""

    strategy_id = "recovered-cycle-test"

    def generate_orders(self, **kwargs):
        """Return one new client identity supplied by the cycle's stable enrichment."""
        return [{"symbol": "AAPL", "side": "buy", "qty": 1, "order_type": "market"}]


class ObserveRisk(NoOpRiskManager):
    """Retain detached manager contexts to inspect the real host boundary."""

    def __init__(self):
        self.contexts = []

    def validate(self, orders, context):
        """Capture the immutable scoped history and final admission count."""
        self.contexts.append(context)
        return list(orders)


class AcknowledgeBroker(Broker):
    """Acknowledge locally without any network or external mutation capability."""

    def submit_orders(self, orders):
        """Return accepted responses and retain outstanding fixture orders."""
        responses = [{**item, "status": "accepted", "broker_order_id": "fixture-" + item["client_order_id"]}
                     for item in orders]
        self.orders.extend(responses)
        return responses


def test_recovered_service_runs_two_real_cycles_without_sql_risk_history(prepared, monkeypatch):
    """Fresh startup scopes all risk facts and both cycles advance one host admission counter."""
    broker, risk = AcknowledgeBroker([order()]), ObserveRisk()
    monkeypatch.setattr("trader.runtime.service.build_runtime_broker", lambda *args: broker)
    monkeypatch.setattr(TraderService, "_consume_operator_commands", lambda self: None)
    monkeypatch.setattr(TraderService, "_start_control_worker",
                        lambda self: self._control.observe(False, observed_at=monotonic()))

    class Clock(datetime):
        ticks = 0
        @classmethod
        def now(cls, tz=None):
            cls.ticks += 1
            return NOW + timedelta(microseconds=cls.ticks)

    # Every owner uses the fixture clock; otherwise these bars become stale a
    # day after authoring even though this test concerns recovered authority.
    for module in ("trader.runtime.service", "trader.cycle.core", "trader.cycle.pipeline", "trader.cycle.stream_pipeline"):
        monkeypatch.setattr(module + ".datetime", Clock)
    def forbidden(*args, **kwargs):
        pytest.fail("Scoped paper risk attempted a global order-history SQL read")
    monkeypatch.setattr("trader.cycle.state._load_latest_order_events", forbidden, raising=False)
    cycle_statements = []
    class InspectCursor(Cursor):
        def execute(self, query, params=None, **kwargs):
            statement = (query.as_string(self.connection) if hasattr(query, "as_string") else str(query)).lower().strip()
            cycle_statements.append(statement)
            if statement.startswith(("select", "with")) and "order_events" in statement:
                pytest.fail("A cycle queried durable order history after scoped startup")
            return super().execute(query, params, **kwargs)
    def inspected_cycle(**kwargs):
        connection = prepared.connection()
        factory = connection.cursor_factory
        connection.cursor_factory = InspectCursor
        try:
            return run_cycle(**kwargs)
        finally:
            connection.cursor_factory = factory
    monkeypatch.setattr("trader.runtime.service.run_cycle", inspected_cycle)
    config = replace(_config(), mode="loop", broker_type="alpaca", market_data_symbols=("AAPL",),
                     market_data_max_age_seconds=86400, strategy_id="recovered-cycle-test")
    service = TraderService(config, strategy=EmitOrder(), risk_manager=risk, event_store=prepared,
                            paper_recovery=SETTINGS, cadence_seconds=0, max_iterations=2)
    service.run()
    assert len(risk.contexts) == 2
    assert broker.calls == 2  # Two bounded recovery reads; neither cycle refreshes balances.
    assert service._paper_portfolio.cash_balance == 800
    assert service._paper_portfolio.positions["AAPL"].qty == 2
    assert [context.admitted_count for context in risk.contexts] == [0, 1]
    assert [len(context.history.active) for context in risk.contexts] == [1, 2]
    assert all(context.history.account_id == "account-a" for context in risk.contexts)
    assert all(context.account.authority == "reserved_account" for context in risk.contexts)
    assert all(context.decision_ts >= NOW for context in risk.contexts)
    assert service.admission_counter.value == 2
    assert any("insert" in statement and "order_events" in statement for statement in cycle_statements)
    assert len(service.recovered_account.history.view(
        decision_ts=service.recovered_account.history.decision_time).active) == 3
    assert prepared.connection().execute("SELECT COUNT(*) FROM run_events WHERE status='success'").fetchone()[0] == 2
    submitted = broker.orders[1]
    assert service.apply_paper_execution_update(order=submitted, response={
        "client_order_id": submitted["client_order_id"], "broker_order_id": submitted["broker_order_id"],
        "status": "filled", "raw_status": "filled", "fill_qty": 1, "fill_price": 100,
        "fill_event_id": "service-execution-1", "fill_ts": NOW + timedelta(minutes=1),
    })
    assert service._paper_portfolio.cash_balance == 700
    assert service._paper_portfolio.positions["AAPL"].qty == 3
    assert broker.calls == 2
    with pytest.raises(PaperReconciliationRequired, match="Paper execution order identity mismatch"):
        service.apply_paper_execution_update(order={**submitted, "client_order_id": "unknown"}, response={
            "client_order_id": "unknown", "broker_order_id": submitted["broker_order_id"], "status": "filled",
            "raw_status": "filled", "fill_qty": 1, "fill_price": 100,
        })
    assert service._stop
    assert service._recovery_failure
