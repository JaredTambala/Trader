"""Actual PostgreSQL fencing for scoped saved-backtest claims.

Subject: Exclusive claims, expiry, reservation and terminal generation checks.
Level: Guarded PostgreSQL concurrency integration.
Collaborators: Real asynchronous repository sessions and separately committed connections.
Guarantees: Stale workers cannot reserve, renew or finish; reserved work is never reclaimed.
Non-goals: Browser execution, research approvals or producer accounting.
"""
import asyncio
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb
import pytest

from trader_console_api.repositories.backtest_definitions_schema import install_backtest_definition_schema
from trader_console_api.repositories.backtest_executions_schema import install_backtest_execution_schema
from trader_console_api.repositories.backtest_executions import BacktestExecutionSession
from tests.trader_console_api.services.test_backtest_executor import _definition

pytestmark = pytest.mark.postgres


@pytest.fixture
def commands(postgres_settings):
    """Own one unique scope's rows without changing unrelated command evidence."""
    scope, definition_id = 'lease-test-'+uuid4().hex, uuid4()
    with psycopg.connect(**postgres_settings) as connection:
        install_backtest_definition_schema(connection)
        install_backtest_execution_schema(connection)
        connection.execute("INSERT INTO console_app.backtest_definitions "
            "(scope_id,definition_id,revision,fingerprint,definition) VALUES (%s,%s,1,%s,%s)",
            [scope, definition_id, 'a'*64, Jsonb(_definition().model_dump(mode='json'))])
    try:
        yield postgres_settings, scope, definition_id
    finally:
        with psycopg.connect(**postgres_settings) as connection:
            connection.execute('DELETE FROM console_app.backtest_executions WHERE scope_id=%s', [scope])
            connection.execute('DELETE FROM console_app.backtest_definitions WHERE scope_id=%s', [scope])


@asynccontextmanager
async def session(commands):
    """Open a fresh real transaction for each worker operation."""
    settings, scope, _ = commands
    async with await psycopg.AsyncConnection.connect(**settings) as connection:
        yield BacktestExecutionSession(connection, scope)


async def _submit(commands):
    async with session(commands) as store:
        first = await store.submit(definition_id=commands[2], idempotency_key='one')
        repeated = await store.submit(definition_id=commands[2], idempotency_key='one')
        assert first.execution_id == repeated.execution_id
    return UUID(first.execution_id)


def _expire(commands):
    with psycopg.connect(**commands[0]) as connection:
        connection.execute("UPDATE console_app.backtest_executions SET lease_expires_at=clock_timestamp()-interval '1 second' "
                           "WHERE scope_id=%s", [commands[1]])


async def _claim(commands):
    async with session(commands) as store:
        return await store.claim_next(worker_id='same-worker', lease_seconds=60, max_attempts=3)


async def _writes(commands, execution_id, attempt):
    async with session(commands) as store:
        reserved = await store.reserve_run_id(execution_id, worker_id='same-worker', attempt=attempt, run_id='stable-run')
    async with session(commands) as store:
        renewed = await store.heartbeat(execution_id, worker_id='same-worker', attempt=attempt,
            processed_cycles=0, total_cycles=None, last_decision_at=None, lease_seconds=60)
    async with session(commands) as store:
        finished = await store.finish(execution_id, worker_id='same-worker', attempt=attempt,
            status='completed', run_id='stable-run', processed_cycles=0, total_cycles=None, warning_summary=[])
    return reserved, renewed, finished


def test_same_worker_reclaim_fences_old_generation_and_expired_writes(commands):
    """An expired and then superseded claim cannot write even with the same worker name."""
    async def scenario():
        execution_id = await _submit(commands)
        first = await _claim(commands)
        _expire(commands)
        assert await _writes(commands, execution_id, first.attempt) == (False, False, False)
        second = await _claim(commands)
        assert second.attempt == first.attempt+1
        assert await _writes(commands, execution_id, first.attempt) == (False, False, False)
        assert await _writes(commands, execution_id, second.attempt) == (True, True, True)
        assert await _claim(commands) is None
    asyncio.run(scenario())


def test_concurrent_claims_select_one_owner_and_reserved_expiry_is_terminal(commands):
    """Two database connections claim once; a lost reserved run is reconciled without replay."""
    async def scenario():
        execution_id = await _submit(commands)
        claims = await asyncio.gather(_claim(commands), _claim(commands))
        claimed = [item for item in claims if item is not None]
        assert len(claimed) == 1
        async with session(commands) as store:
            assert await store.reserve_run_id(execution_id, worker_id='same-worker',
                                              attempt=claimed[0].attempt, run_id='stable-run')
        _expire(commands)
        assert await _claim(commands) is None
        async with session(commands) as store:
            retained = await store.get(execution_id)
        assert retained.status == 'reconciliation_required'
        assert retained.run_id == 'stable-run'
        assert await _writes(commands, execution_id, claimed[0].attempt) == (False, False, False)
    asyncio.run(scenario())


def test_worker_renews_real_lease_before_first_producer_progress(commands):
    """Actual PostgreSQL ownership survives preparation exceeding one lease and retains one terminal receipt."""
    from trader_console_api.worker import BacktestExecutionWorker, ExecutionOutcome

    class Repository:
        @asynccontextmanager
        async def session(self, *, write=False):
            async with session(commands) as store:
                yield store

    class PreparingExecutor:
        async def execute(self, definition, *, run_id, progress):
            await asyncio.sleep(1.5)
            await progress(1, 1, None)
            return ExecutionOutcome("completed", 1, 1)

    async def scenario():
        identity = await _submit(commands)
        worker = BacktestExecutionWorker(Repository(), PreparingExecutor(), worker_id="preparing-worker", lease_seconds=1)
        assert await worker.run_once()
        async with session(commands) as store:
            retained = await store.get(identity)
        assert retained.status == "completed" and retained.processed_cycles == 1
        assert retained.attempt == 1 and retained.run_id is not None
    asyncio.run(scenario())


def test_reconcile_verified_completed_run_closes_ambiguous_command_without_replay(commands):
    """A canonical run already written by the producer can close its matching ambiguous command exactly once."""
    async def scenario():
        execution_id = await _submit(commands)
        first = await _claim(commands)
        async with session(commands) as store:
            assert await store.reserve_run_id(execution_id, worker_id="same-worker", attempt=first.attempt, run_id="stable-run")
        _expire(commands)
        async with session(commands) as store:
            assert await store.claim_next(worker_id="other-worker", lease_seconds=60, max_attempts=3) is None
            reconciled = await store.reconcile_completed(execution_id, verified_run_id="stable-run",
                processed_cycles=407581, total_cycles=407581, warning_summary=["reconciled_from_canonical_run"])
            assert reconciled
            assert not await store.reconcile_completed(execution_id, verified_run_id="stable-run",
                processed_cycles=407581, total_cycles=407581, warning_summary=[])
            retained = await store.get(execution_id)
        assert retained.status == "completed" and retained.run_id == "stable-run"
        assert retained.processed_cycles == 407581
    asyncio.run(scenario())
