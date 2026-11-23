"""Canonical authoring services on the existing asynchronous Console pool.

Subject: Borrowed connection bridge, atomic receipts and cancellation drain.
Level: Real PostgreSQL integration with actual domain services and async pool.
Collaborators: Guarded disposable schema, canonical artifact/decision/conversation stores.
Guarantees: Commit before acknowledgement, outer rollback, no abandoned DB work,
    borrowed-close ownership and explicit missing-schema failure.
Non-goals: Model execution, generated-source qualification or deployment authentication.
"""

import asyncio
from contextlib import asynccontextmanager
from threading import Event
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository, ResearchAuthoringStorageUnavailable
from trader_research.foundation import ArtifactReference
from trader_research.governance import ComponentDecisionCommand
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
)
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.methodology.component_fixtures import definition_payload

pytestmark = pytest.mark.postgres
OWNER = "human:console-authoring-test"
SCOPE = "console-authoring-test"


@pytest.fixture
def authoring_database(development_postgres_settings):
    """Install actual schemas only in a disposable guarded test namespace."""
    schema = "console_authoring_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            artifacts.close()
            with psycopg.connect(dsn, autocommit=True) as setup:
                PostgresComponentDecisionStore(setup).ensure_schema()
                PostgresConversationStore(setup).ensure_schema()
            yield dsn
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@asynccontextmanager
async def repository(dsn):
    """Use the normal Console transaction policy and one bounded asynchronous pool."""
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
        database = ConsoleDatabase(pool, settings)
        yield ResearchAuthoringRepository(database, SCOPE), database


def accept_actual_rule(session):
    """Persist real meaning/formal evidence and an explicit synthetic human receipt."""
    proposed = session.methods.define(definition_payload("allocation"))
    assert proposed.ok, proposed
    reference = ArtifactReference(**proposed.artifacts["definition"])
    formal = session.methods.validate(reference)
    assert formal.ok, formal
    state = session.decisions.create(reference)
    receipt = session.decisions.decide(state.working_id, ComponentDecisionCommand(
        operation_key="meaning", expected_revision=0, action="accept_meaning", definition_ref=reference,
        formal_report_ref=ArtifactReference(**formal.artifacts["formal_report"]),
        rationale="Synthetic HTTP-composition operator: exact meaning reviewed"))
    return state.working_id, receipt


def counts(dsn):
    """Inspect durable state independently of the borrowed command connection."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        return tuple(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in (
            "research_artifacts", "research_component_working", "research_component_decision_receipts"))


def test_receipt_is_committed_before_acknowledgement_and_borrowed_close_keeps_pool_alive(authoring_database):
    """Canonical inner commits are savepoints; the outer acknowledgement follows durable commit."""
    async def exercise():
        async with repository(authoring_database) as (repo, database):
            root, receipt = await repo.execute(OWNER, accept_actual_rule)
            assert counts(authoring_database) == (3, 1, 1)
            def close_borrowed_then_read(session):
                session.methods.store.close()
                return session.decisions.read(root).receipts[0]
            assert await repo.execute(OWNER, close_borrowed_then_read) == receipt
            async with database.transaction() as connection:
                assert await (await connection.execute("SELECT 7")).fetchone() == (7,)
    asyncio.run(exercise())


def test_outer_failure_rolls_back_canonical_artifacts_and_inner_decision_receipt(authoring_database):
    """Failure after the domain receipt cannot leak partial committed authoring state."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            def fail_after_receipt(session):
                accept_actual_rule(session)
                raise ValueError("Synthetic failure before outer transaction commit")
            with pytest.raises(ValueError, match="outer transaction"):
                await repo.execute(OWNER, fail_after_receipt)
            assert counts(authoring_database) == (0, 0, 0)
    asyncio.run(exercise())


def test_native_cancellation_drains_worker_then_rolls_back_before_pool_reuse(authoring_database):
    """Task cancellation cannot return a connection while its synchronous service still uses it."""
    entered, release, finished = Event(), Event(), Event()
    async def exercise():
        async with repository(authoring_database) as (repo, database):
            def wait_after_receipt(session):
                root, _ = accept_actual_rule(session)
                entered.set()
                assert release.wait(timeout=10)
                assert session.decisions.read(root).revision == 1
                finished.set()
            task = asyncio.create_task(repo.execute(OWNER, wait_after_receipt))
            try:
                assert await asyncio.to_thread(entered.wait, 10)
                task.cancel()
                await asyncio.sleep(0.03)
                assert not task.done() and not finished.is_set()
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert finished.is_set() and counts(authoring_database) == (0, 0, 0)
            async with database.transaction() as connection:
                assert await (await connection.execute("SELECT 9")).fetchone() == (9,)
    asyncio.run(exercise())


def test_absent_schema_is_reported_without_request_time_installation(authoring_database):
    """Opening the HTTP repository cannot bootstrap missing operational tables."""
    with psycopg.connect(authoring_database, autocommit=True) as connection:
        connection.execute("DROP TABLE research_conversation_receipts")
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            with pytest.raises(ResearchAuthoringStorageUnavailable, match="Install"):
                await repo.execute(OWNER, accept_actual_rule)
    asyncio.run(exercise())
    with psycopg.connect(authoring_database, autocommit=True) as connection:
        assert connection.execute("SELECT to_regclass('research_conversation_receipts')").fetchone()[0] is None
    assert counts(authoring_database) == (0, 0, 0)
