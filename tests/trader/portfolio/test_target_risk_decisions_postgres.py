"""Risk-permitted holdings reopened from an isolated PostgreSQL replay.

Subject: Retained target-risk decisions and actual deferred basket execution.
Level: PostgreSQL integration through the maintained strategy and a fresh connection.
Collaborators: Guarded development database, real event store, recorded-open basket broker.
Guarantees: Requested and permitted shares, policy identity and actual fills survive reopening.
Non-goals: Paper trading recovery, historical schema migration and provider qualification.
"""

from contextlib import closing
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.event_store import PostgresEventStore
from trader.portfolio.targets import TargetRiskPolicy
from tests.trader.portfolio.test_target_risk_decisions import first_plan, run_target_risk_case


@pytest.mark.postgres
@pytest.mark.parametrize(("policy", "gross", "quantity"), [
    (TargetRiskPolicy.REJECT, 1.0, 0),
    (TargetRiskPolicy.CAP_PER_NAME, 1.0, 40),
    (TargetRiskPolicy.CAP_PER_NAME, 0.08, 0),
])
def test_fresh_connection_reopens_the_decision_used_for_recorded_open_execution(
    development_postgres_settings, policy, gross, quantity,
):
    """A separate PostgreSQL reader recovers both books and the amount actually admitted to fill."""
    schema = "target_risk_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            with closing(PostgresEventStore(dsn=dsn)) as store:
                run_target_risk_case(store, policy, gross=gross)
            with psycopg.connect(dsn) as reader:
                plan = first_plan(reader)
                assert plan.targets[0].desired_qty == 200
                assert (plan.target_risk.policy, plan.target_risk.policy_revision) == (policy.value, 1)
                if quantity:
                    assert plan.permitted_targets[0].desired_qty == 100
                else:
                    assert plan.permitted_targets is None
                assert [order["qty"] for order in plan.orders()] == ([40] if quantity else [])
                fills = reader.execute("SELECT fill_qty FROM fill_events").fetchall()
                assert fills == ([(40,)] if quantity else [])
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
