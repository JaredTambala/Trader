"""Durable human decisions, exact retry and authoring recovery under concurrency.

Subject: Component decision transaction/receipt boundary over the real Postgres adapter.
Level: Integration with independent connections and fresh interpreter recovery.
Collaborators: Guarded disposable database, actual Methodology and artifact persistence.
Guarantees: One CAS winner, replay after lost acknowledgement, no re-dispatch on reopen.
Non-goals: Managed worker qualification, HTTP authentication or real operator approval.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.governance.orchestration.component_decisions import ComponentDecisionConflict
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.infrastructure.postgres.component_decision_store import PostgresComponentDecisionStore
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.governance.support.component_decisions import (
    OWNER, SCOPE, authorize, command, context, decision_service, reservation_arguments,
)


pytestmark = pytest.mark.postgres


@pytest.fixture
def decision_database(development_postgres_settings):
    """Keep all writes in an isolated schema of the opt-in disposable database."""
    schema = "component_decision_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            artifacts.close()
            with psycopg.connect(dsn, autocommit=True) as scoped:
                decisions = PostgresComponentDecisionStore(scoped)
                decisions.ensure_schema()
                decisions.ensure_schema()
            yield dsn
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _context(dsn, connection):
    artifacts = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
    return context(artifacts, PostgresComponentDecisionStore(connection))


def test_lost_acknowledgement_replays_the_committed_decision(decision_database):
    """A transport failure after commit cannot create another acceptance receipt."""
    with psycopg.connect(decision_database, autocommit=True) as connection:
        ctx = _context(decision_database, connection)
        try:
            request = command(ctx, "accept_meaning", formal_report_ref=ctx["formal"])
            store = ctx["store"]

            class LostAcknowledgement:
                def mutate(self, working_id, mutation):
                    store.mutate(working_id, mutation)
                    raise ConnectionError("Synthetic response lost after committed transaction")

            losing = decision_service(LostAcknowledgement(), ctx["artifacts"],
                requested_by=OWNER, scope_id=SCOPE, actor=OWNER)
            with pytest.raises(ConnectionError, match="response lost"):
                losing.decide(ctx["working_id"], request)
            committed = ctx["human"].read(ctx["working_id"]).receipts[0]
            retried = ctx["human"].decide(ctx["working_id"], request)
            assert retried == committed
            count = connection.execute("SELECT count(*) FROM research_component_decision_receipts").fetchone()[0]
            assert count == 1
            assert connection.execute("SELECT recorded_txid > 0 FROM research_component_decision_receipts").fetchone()[0]
            with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
                connection.execute("UPDATE research_component_decision_receipts SET recorded_txid = txid_current()")
            with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
                connection.execute("DELETE FROM research_component_decision_receipts")
            store.ensure_schema()
            assert ctx["human"].decide(ctx["working_id"], request) == committed
        finally:
            ctx["artifacts"].close()


def test_independent_connections_serialize_replays_and_stale_decisions(decision_database):
    """Identical concurrent retries converge; competing new commands have one revision winner."""
    with psycopg.connect(decision_database, autocommit=True) as connection:
        ctx = _context(decision_database, connection)
        try:
            same = command(ctx, "accept_meaning", formal_report_ref=ctx["formal"])

            def write(request):
                artifacts = PostgresResearchArtifactStore(dsn=decision_database, ensure_schema=False)
                try:
                    with psycopg.connect(decision_database, autocommit=True) as independent:
                        service = decision_service(PostgresComponentDecisionStore(independent), artifacts,
                            requested_by=OWNER, scope_id=SCOPE, actor=OWNER)
                        try:
                            return service.decide(ctx["working_id"], request)
                        except ComponentDecisionConflict:
                            return None
                finally:
                    artifacts.close()

            with ThreadPoolExecutor(max_workers=4) as pool:
                replies = list(pool.map(write, [same] * 4))
            assert all(reply == replies[0] for reply in replies)
            distinct = [command(ctx, "revoke_authority", f"decision-{index}") for index in range(4)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                replies = list(pool.map(write, distinct))
            assert sum(reply is not None for reply in replies) == 1
            assert ctx["human"].read(ctx["working_id"]).revision == 2
        finally:
            ctx["artifacts"].close()


def test_new_interpreter_reopens_pending_and_terminal_attempt_without_relaunch(decision_database):
    """Restart sees exact authority, consumed attempt and uncertainty; retry is read-only."""
    with psycopg.connect(decision_database, autocommit=True) as connection:
        ctx = _context(decision_database, connection)
        try:
            authority = authorize(ctx)
            arguments = reservation_arguments(ctx, authority)
            reserved = ctx["executor"].reserve_attempt(**arguments).reservation
            request = {"dsn": decision_database, "working_id": ctx["working_id"],
                       "reservation_id": reserved.reservation_id,
                       "arguments": {key: value.to_dict() if key.endswith("_ref") else value for key, value in arguments.items()}}
        finally:
            ctx["artifacts"].close()
    code = '''import json, sys
from tests.trader_research.governance.support.component_decisions import decision_service
import psycopg
from trader_research.foundation import ArtifactReference
from trader_research.governance.orchestration.component_decisions import ComponentDecisionNotFound
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.infrastructure.postgres.component_decision_store import PostgresComponentDecisionStore
request = json.load(sys.stdin)
artifacts = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    with psycopg.connect(request["dsn"], autocommit=True) as connection:
        store = PostgresComponentDecisionStore(connection)
        service = decision_service(store, artifacts, requested_by="human:decision-test",
            scope_id="synthetic-decisions", actor="strategy_engineering")
        arguments = {key: ArtifactReference(**value) if key.endswith("_ref") else value
                     for key, value in request["arguments"].items()}
        result = service.reserve_attempt(**arguments)
        assert result.replayed and result.reservation.status == "reserved"
        assert result.reservation.reservation_id == request["reservation_id"]
        assert service.read(request["working_id"]).adoption_receipt_id is None
        other = decision_service(store, artifacts, requested_by="human:other",
            scope_id="synthetic-decisions", actor="human:other")
        try:
            other.read(request["working_id"])
            raise AssertionError("owner leak")
        except ComponentDecisionNotFound:
            pass
        service.finish_attempt(request["working_id"], request["reservation_id"],
            status="ambiguous", reason="Process restarted without worker acknowledgement")
        assert service.reserve_attempt(**arguments).reservation.status == "ambiguous"
        print("PASS: exact reservation reopened without dispatch")
finally:
    artifacts.close()
'''
    result = subprocess.run([sys.executable, "-c", code], input=json.dumps(request),
                            capture_output=True, text=True, timeout=60, check=True)
    assert result.stdout.startswith("PASS:")
    with psycopg.connect(decision_database, autocommit=True) as connection:
        state = PostgresComponentDecisionStore(connection).load(request["working_id"])
        assert state.revision == 3 and len(state.attempts) == 1
        assert state.attempts[0].status == "ambiguous"
        assert len(state.receipts) == 2
