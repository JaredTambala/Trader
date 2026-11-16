"""Durable public conversation adapter contracts.

Subject: Atomic immutable turns/receipts and recoverable attempt association.
Level: Guarded real-Postgres integration, using a separate schema per test.
Collaborators: Real psycopg transactions and two independent service connections;
no mocked SQL, model, external job execution or HTTP/MCP transport.
Guarantees: Restart reconnects, concurrent writers serialize, failed appends roll
back, owner boundaries apply and only bounded public content is retained.
Non-goals: Frozen-release qualification and execution/model behavior.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from trader_research.governance.agentic.conversation import (
    AttemptStatus,
    ConversationBusy,
    ConversationConflict,
    ConversationNotFound,
    PublicIntent,
    TurnCommand,
)
from trader_research.governance.agentic.conversation_services import ConversationService
from trader_research.infrastructure.postgres.conversation_store import (
    PostgresConversationStore,
)
from tests.cross_package.qualification.support.development_postgres import (
    assert_selected_development_connection,
)


@pytest.fixture
def conversation_database(development_postgres_settings):
    """Create only a UUID-named schema in the independently guarded test database."""
    schema = f"conversation_test_{uuid4().hex}"
    with psycopg.connect(
        **development_postgres_settings, autocommit=True
    ) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    connections = []

    def connect():
        connection = psycopg.connect(**development_postgres_settings, autocommit=True)
        connection.execute(
            sql.SQL("SET search_path TO {}").format(sql.Identifier(schema))
        )
        connections.append(connection)
        store = PostgresConversationStore(connection)
        store.ensure_schema()
        service = ConversationService(
            store,
            scope_id="scope:one",
            requested_by="human:jared",
            validate_context=lambda context: None,
        )
        return connection, store, service

    try:
        yield connect
    finally:
        for connection in connections:
            connection.close()
        with psycopg.connect(
            **development_postgres_settings, autocommit=True
        ) as connection:
            assert_selected_development_connection(connection)
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


def _command(
    key="start", revision=0, intent=PublicIntent.PROPOSE, text="Momentum and reversal"
):
    return TurnCommand(
        operation_key=key, expected_revision=revision, intent=intent, text=text
    )


@pytest.mark.postgres
def test_fresh_connection_reconnects_receipt_and_reserved_attempt(
    conversation_database,
) -> None:
    """A committed reservation survives caller loss without a second attempt."""
    connection, _, first = conversation_database()
    state, receipt = first.start(_command())
    attempt = first.reserve_attempt(
        state.conversation_id,
        turn_id=receipt.turn_id,
        writer_id="worker:one",
        expected_revision=1,
    )
    first.link_execution(
        state.conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        session_id="session:one",
        job_ids=("job:one",),
    )
    connection.close()
    _, _, restarted = conversation_database()
    recovered, replay = restarted.start(_command())
    assert replay == receipt
    assert len(recovered.turns) == 1
    assert len(recovered.attempts) == 1
    assert recovered.attempts[0].session_id == "session:one"
    assert recovered.attempts[0].job_ids == ("job:one",)
    same = restarted.reserve_attempt(
        state.conversation_id,
        turn_id=receipt.turn_id,
        writer_id="worker:one",
        expected_revision=1,
    )
    assert same == recovered.attempts[0]


@pytest.mark.postgres
def test_concurrent_same_key_submission_has_one_public_turn(
    conversation_database,
) -> None:
    """Two clients retrying the same operation observe the same durable receipt."""
    _, _, first = conversation_database()
    _, _, second = conversation_database()
    barrier = Barrier(2)

    def start(service):
        barrier.wait(timeout=5)
        return service.start(_command())

    with ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(start, first)
        right = pool.submit(start, second)
        left_state, left_receipt = left.result(timeout=10)
        right_state, right_receipt = right.result(timeout=10)
    assert left_receipt == right_receipt
    assert left_state == right_state
    assert len(first.read(left_state.conversation_id).turns) == 1


@pytest.mark.postgres
def test_concurrent_expected_revision_and_attempt_writers_are_fenced(
    conversation_database,
) -> None:
    """Only one of two conflicting mutations and one attempt writer can win."""
    _, _, first = conversation_database()
    _, _, second = conversation_database()
    state, receipt = first.start(_command())
    barrier = Barrier(2)

    def submit(service, key):
        barrier.wait(timeout=5)
        try:
            return service.submit(state.conversation_id, _command(key, 1))
        except ConversationConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(submit, first, "left")
        right = pool.submit(submit, second, "right")
        results = [left.result(timeout=10), right.result(timeout=10)]
    assert sum(item is not None for item in results) == 1
    barrier = Barrier(2)

    def reserve(service, writer):
        barrier.wait(timeout=5)
        try:
            return service.reserve_attempt(
                state.conversation_id,
                turn_id=receipt.turn_id,
                writer_id=writer,
                expected_revision=2,
            )
        except ConversationBusy:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(reserve, first, "worker:left")
        right = pool.submit(reserve, second, "worker:right")
        results = [left.result(timeout=10), right.result(timeout=10)]
    assert sum(item is not None for item in results) == 1
    assert len(first.read(state.conversation_id).attempts) == 1


@pytest.mark.postgres
def test_failed_receipt_insert_rolls_back_turn_and_revision(
    conversation_database,
) -> None:
    """Loss between ledger append and receipt commit cannot leave partial history."""
    connection, _, service = conversation_database()
    state, _ = service.start(_command())
    connection.execute(
        "ALTER TABLE research_conversation_receipts ADD CHECK (operation_key <> 'reject')"
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        service.submit(state.conversation_id, _command("reject", 1))
    assert service.read(state.conversation_id) == state
    assert (
        connection.execute(
            "SELECT count(*) FROM research_conversation_turns"
        ).fetchone()[0]
        == 1
    )
    assert (
        connection.execute(
            "SELECT count(*) FROM research_conversation_receipts"
        ).fetchone()[0]
        == 1
    )


@pytest.mark.postgres
def test_restart_with_ambiguous_outcome_blocks_new_attempt(
    conversation_database,
) -> None:
    """Recovery retains the prior writer until real execution evidence resolves it."""
    connection, _, first = conversation_database()
    state, receipt = first.start(_command())
    attempt = first.reserve_attempt(
        state.conversation_id,
        turn_id=receipt.turn_id,
        writer_id="worker:one",
        expected_revision=1,
    )
    first.resolve_attempt(
        state.conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.AMBIGUOUS,
        outcome="Outcome not yet known.",
    )
    queued = first.submit(state.conversation_id, _command("followup", 3))
    connection.close()
    _, _, restarted = conversation_database()
    with pytest.raises(ConversationBusy):
        restarted.reserve_attempt(
            state.conversation_id,
            turn_id=queued.turn_id,
            writer_id="worker:two",
            expected_revision=4,
        )
    restarted.resolve_attempt(
        state.conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.FAILED,
        outcome="Verified failed job receipt.",
    )
    followup = restarted.reserve_attempt(
        state.conversation_id,
        turn_id=queued.turn_id,
        writer_id="worker:two",
        expected_revision=5,
    )
    assert followup.attempt_id != attempt.attempt_id
    assert len(restarted.read(state.conversation_id).attempts) == 2


@pytest.mark.postgres
def test_public_rows_are_redacted_and_owned_after_restart(
    conversation_database,
) -> None:
    """Persisted rows exclude hidden text and fresh services still enforce ownership."""
    connection, _, service = conversation_database()
    state, _ = service.start(
        _command(text="Idea <analysis>private reasoning</analysis> password=hunter2")
    )
    retained = connection.execute(
        "SELECT payload::text FROM research_conversation_turns"
    ).fetchone()[0]
    assert "private reasoning" not in retained and "hunter2" not in retained
    assert "[redacted]" in retained
    _, store, _ = conversation_database()
    outsider = ConversationService(
        store,
        scope_id="scope:one",
        requested_by="human:other",
        validate_context=lambda _: None,
    )
    with pytest.raises(ConversationNotFound):
        outsider.read(state.conversation_id)
    assert [
        item.sequence for item in service.history(state.conversation_id, limit=1)
    ] == [1]
