"""Durable admission evidence through real PostgreSQL.

Subject: Individual risk trace and reservation/proposal links after a fresh connection.
Level: Guarded PostgreSQL integration.
Collaborators: Production cycle, funded account and actual database transaction adapter.
Guarantees: Final quantities, manager identities and compact membership evidence survive reopen.
Non-goals: Paper recovery, broker execution, throughput or model efficacy.
"""

import json
import pytest

from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from tests.trader.cycle.test_gathered_admission import execute, order, Resize
from trader.event_store import PostgresEventStore
from trader.risk import RiskPipeline
from trader_standard.risk import NoOpRiskManager

pytestmark = pytest.mark.postgres


def test_admission_and_individual_manager_evidence_survive_reopen(action_store):
    """A fresh read sees two manager decisions per order and the shared proposal identity."""
    store, dsn = action_store
    portfolio, owner = execute(store, [order("first"), order("second")],
                               manager=RiskPipeline([Resize(), NoOpRiskManager()]))
    assert portfolio.cash_balance == 0 and owner.admitted_count == 2
    reopened = PostgresEventStore(dsn=dsn)
    try:
        rows = reopened.connection().execute("SELECT client_order_id,decision_evidence FROM order_events "
                                              "WHERE status='validated' ORDER BY client_order_id").fetchall()
        evidence = [json.loads(row[1]) if isinstance(row[1], str) else row[1] for row in rows]
        assert len(evidence) == 2
        assert evidence[0]["admission"]["proposal_id"] == evidence[1]["admission"]["proposal_id"]
        assert [item["admission"]["reserved_qty"] for item in evidence] == [3, 7]
        decisions = reopened.connection().execute("SELECT manager_position,before_qty,after_qty FROM risk_decisions "
                                                   "WHERE client_order_id='first' ORDER BY manager_position").fetchall()
        assert decisions == [(0, 7, 3), (1, 3, 3)]
    finally:
        reopened.close()
