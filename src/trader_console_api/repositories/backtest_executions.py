"""Scoped persistence for durable Console backtest execution commands."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from psycopg.types.json import Jsonb

from ..contracts import BacktestDefinition, BacktestExecutionRecord
from ..named_experiment_contracts import NamedExperiment
from .backtest_executions_schema import CATALOG_SQL, COLUMNS
from ..candidate_execution_contracts import BacktestExecutionStorageUnavailable
from .database import ConsoleDatabase
from .resources import _row_dicts


class BacktestExecutionNotFound(RuntimeError):
    """The requested execution command is absent from the configured scope."""


from ..candidate_execution_contracts import BacktestExecutionConflict


class BacktestExecutionDefinitionNotFound(RuntimeError):
    """The definition revision selected for execution is absent."""


def _stored(cursor: Any, rows: list[Any]) -> list[BacktestExecutionRecord]:
    try:
        records = _row_dicts(cursor, rows)
        for record in records:
            record["execution_id"] = str(record["execution_id"])
            record["definition_id"] = str(record["definition_id"])
        return [BacktestExecutionRecord.model_validate(row) for row in records]
    except ValidationError as exc:
        raise BacktestExecutionStorageUnavailable(
            "Stored backtest execution format is incompatible"
        ) from exc


class BacktestExecutionSession:
    """One transaction bound to a server-owned scope."""

    def __init__(self, connection: Any, scope_id: str) -> None:
        """Bind trusted scope identity to command SQL."""
        self._connection = connection
        self._scope_id = scope_id

    async def require_storage(self) -> None:
        """Refuse absent or incompatible storage without creating relations."""
        cursor = await self._connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise BacktestExecutionStorageUnavailable(
                "Install Console backtest execution storage explicitly"
            )

    async def authorize_experiment(self, experiment_id: UUID, owner: str | None) -> None:
        """Hide absent, foreign-owner and cross-scope named experiments."""
        from .named_experiments import NamedExperimentSession
        from ..named_experiment_contracts import NamedExperimentNotFound
        from ..named_experiment_contracts import NamedExperimentStorageUnavailable
        if owner is None:
            raise NamedExperimentNotFound("Named experiment not found")
        session = NamedExperimentSession(self._connection, self._scope_id, owner)
        try:
            await session.require_storage()
        except NamedExperimentStorageUnavailable as exc:
            raise BacktestExecutionStorageUnavailable(str(exc)) from exc
        if await session.get(experiment_id) is None:
            raise NamedExperimentNotFound("Named experiment not found")

    async def submit(
        self,
        definition_id: UUID,
        *,
        idempotency_key: str,
        experiment_id: UUID | None = None,
        owner: str | None = None,
        definition_revision: int | None = None,
        source_execution_id: UUID | None = None,
    ) -> BacktestExecutionRecord:
        """Replay exact intent before resolving latest revision; fresh keys deliberately rerun."""
        if experiment_id is not None:
            await self.authorize_experiment(experiment_id, owner)
        existing = await self._by_key(idempotency_key)
        if existing is not None:
            if existing.experiment_id is not None:
                await self.authorize_experiment(existing.experiment_id, owner)
            return self._replay(existing, definition_id, experiment_id, definition_revision, source_execution_id)
        if source_execution_id is not None:
            source = await self.get(source_execution_id)
            if source is None or source.experiment_id is None or experiment_id is None:
                raise BacktestExecutionNotFound("An owner-authorized named source execution is required")
            await self.authorize_experiment(source.experiment_id, owner)
        cursor = await self._connection.execute(
            "SELECT definition_id, revision, fingerprint, definition "
            "FROM console_app.backtest_definitions "
            "WHERE scope_id = %s AND definition_id = %s AND (%s::integer IS NULL OR revision = %s) "
            "ORDER BY revision DESC LIMIT 1",
            [self._scope_id, definition_id, definition_revision, definition_revision],
        )
        definition_rows = await cursor.fetchall()
        if not definition_rows:
            raise BacktestExecutionDefinitionNotFound("Backtest definition not found")
        _definition_uuid, revision, fingerprint, payload = definition_rows[0]
        if experiment_id is not None:
            from .saved_data_scopes import SavedDataScopeSession
            saved_session = SavedDataScopeSession(self._connection, self._scope_id)
            await saved_session.require_storage()
            saved_scope_id = BacktestDefinition.model_validate(payload).data_scope.saved_scope_id
            saved_scope = await saved_session.get(saved_scope_id)
            if saved_scope is None or saved_scope.created_by != owner:
                raise BacktestExecutionDefinitionNotFound("An owner-authorized saved data scope is required")
        cursor = await self._connection.execute(
            "INSERT INTO console_app.backtest_executions "
            "(scope_id, execution_id, definition_id, definition_revision, definition_fingerprint, "
            "idempotency_key, experiment_id, source_execution_id, status, attempt, processed_cycles, warning_summary) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'queued', 0, 0, %s) "
            "ON CONFLICT (scope_id, idempotency_key) DO NOTHING RETURNING *",
            [self._scope_id, uuid4(), definition_id, revision, fingerprint,
             idempotency_key, experiment_id, source_execution_id, Jsonb([])],
        )
        rows = await cursor.fetchall()
        if rows:
            return _stored(cursor, rows)[0]
        existing = await self._by_key(idempotency_key)
        if existing is None:
            raise BacktestExecutionNotFound("Execution command was not available after submit")
        if existing.experiment_id is not None:
            await self.authorize_experiment(existing.experiment_id, owner)
        return self._replay(existing, definition_id, experiment_id, definition_revision, source_execution_id)

    async def _by_key(self, key: str) -> BacktestExecutionRecord | None:
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.backtest_executions WHERE scope_id = %s AND idempotency_key = %s",
            [self._scope_id, key],
        )
        rows = _stored(cursor, await cursor.fetchall())
        return rows[0] if rows else None

    @staticmethod
    def _replay(existing: BacktestExecutionRecord, definition_id: UUID,
                experiment_id: UUID | None, definition_revision: int | None,
                source_execution_id: UUID | None) -> BacktestExecutionRecord:
        if (existing.definition_id != str(definition_id) or existing.experiment_id != experiment_id
                or existing.source_execution_id != source_execution_id
                or definition_revision is not None and existing.definition_revision != definition_revision):
            raise BacktestExecutionConflict("Execution key is already bound to a different definition, revision, experiment or source")
        return existing

    async def claim_next(
        self,
        *,
        worker_id: str,
        lease_seconds: int,
        max_attempts: int,
    ) -> BacktestExecutionRecord | None:
        """Reconcile ambiguous leases, then claim one bounded-retry command."""
        await self._connection.execute(
            "UPDATE console_app.backtest_executions SET status = 'reconciliation_required', "
            "terminal_error_code = 'worker_lease_expired', "
            "terminal_error_message = 'A worker lease expired after a producer run was reserved', "
            "finished_at = transaction_timestamp(), lease_expires_at = NULL "
            "WHERE scope_id = %s AND status = 'running' AND lease_expires_at < transaction_timestamp() "
            "AND run_id IS NOT NULL",
            [self._scope_id],
        )
        await self._connection.execute(
            "UPDATE console_app.backtest_executions SET status = 'reconciliation_required', "
            "terminal_error_code = 'lease_retry_exhausted', "
            "terminal_error_message = 'Worker lease retries were exhausted before a run was reserved', "
            "finished_at = transaction_timestamp(), lease_expires_at = NULL "
            "WHERE scope_id = %s AND status = 'running' AND lease_expires_at < transaction_timestamp() "
            "AND run_id IS NULL AND attempt >= %s",
            [self._scope_id, max_attempts],
        )
        cursor = await self._connection.execute(
            "WITH candidate AS ("
            "SELECT execution_id FROM console_app.backtest_executions "
            "WHERE scope_id = %s AND (status = 'queued' OR "
            "(status = 'running' AND lease_expires_at < transaction_timestamp() AND run_id IS NULL AND attempt < %s)) "
            "ORDER BY created_at, execution_id LIMIT 1 FOR UPDATE SKIP LOCKED"
            ") UPDATE console_app.backtest_executions AS command "
            "SET status = 'running', worker_id = %s, attempt = command.attempt + 1, "
            "started_at = COALESCE(command.started_at, transaction_timestamp()), "
            "heartbeat_at = transaction_timestamp(), "
            "lease_expires_at = clock_timestamp() + (%s * interval '1 second') "
            "FROM candidate WHERE command.scope_id = %s AND command.execution_id = candidate.execution_id "
            "RETURNING command.*",
            [self._scope_id, max_attempts, worker_id, lease_seconds, self._scope_id],
        )
        rows = _stored(cursor, await cursor.fetchall())
        return rows[0] if rows else None

    async def load_experiment(self, experiment_id: UUID) -> NamedExperiment:
        """Load worker publication metadata using the command's retained scope membership."""
        from .named_experiments import _stored
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.named_experiments WHERE scope_id = %s AND experiment_id = %s",
            [self._scope_id, experiment_id],
        )
        rows = _stored(cursor, await cursor.fetchall())
        if not rows:
            raise BacktestExecutionNotFound("Retained named experiment is unavailable")
        return rows[0]

    async def load_definition(
        self,
        definition_id: UUID,
        revision: int,
    ) -> BacktestDefinition | None:
        """Load the exact immutable definition revision selected by a command."""
        cursor = await self._connection.execute(
            "SELECT definition FROM console_app.backtest_definitions "
            "WHERE scope_id = %s AND definition_id = %s AND revision = %s",
            [self._scope_id, definition_id, revision],
        )
        rows = await cursor.fetchall()
        if not rows:
            return None
        value = rows[0][0]
        return BacktestDefinition.model_validate(value)

    async def reserve_run_id(
        self,
        execution_id: UUID,
        *,
        worker_id: str,
        attempt: int,
        run_id: str,
    ) -> bool:
        """Persist the deterministic producer run identity while the lease is held."""
        cursor = await self._connection.execute(
            "UPDATE console_app.backtest_executions SET run_id = %s "
            "WHERE scope_id = %s AND execution_id = %s AND status = 'running' AND worker_id = %s "
            "AND attempt = %s AND lease_expires_at > clock_timestamp() "
            "AND run_id IS NULL RETURNING execution_id",
            [run_id, self._scope_id, execution_id, worker_id, attempt],
        )
        return bool(await cursor.fetchall())

    async def heartbeat(
        self,
        execution_id: UUID,
        *,
        worker_id: str,
        attempt: int,
        processed_cycles: int,
        total_cycles: int | None,
        last_decision_at: datetime | None,
        lease_seconds: int,
    ) -> bool:
        """Extend a worker lease and persist coarse replay progress."""
        cursor = await self._connection.execute(
            "UPDATE console_app.backtest_executions SET processed_cycles = %s, total_cycles = %s, "
            "last_decision_at = %s, heartbeat_at = transaction_timestamp(), "
            "lease_expires_at = clock_timestamp() + (%s * interval '1 second') "
            "WHERE scope_id = %s AND execution_id = %s AND status = 'running' AND worker_id = %s "
            "AND attempt = %s AND lease_expires_at > clock_timestamp() "
            "RETURNING execution_id",
            [processed_cycles, total_cycles, last_decision_at, lease_seconds, self._scope_id, execution_id, worker_id, attempt],
        )
        return bool(await cursor.fetchall())

    async def finish(
        self,
        execution_id: UUID,
        *,
        worker_id: str,
        attempt: int,
        status: str,
        run_id: str | None,
        processed_cycles: int,
        total_cycles: int | None,
        warning_summary: list[str],
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> bool:
        """Record one terminal outcome only while the worker still owns the lease."""
        cursor = await self._connection.execute(
            "UPDATE console_app.backtest_executions SET status = %s, run_id = COALESCE(%s, run_id), "
            "processed_cycles = %s, total_cycles = %s, warning_summary = %s, "
            "terminal_error_code = %s, terminal_error_message = %s, finished_at = transaction_timestamp(), "
            "heartbeat_at = transaction_timestamp(), lease_expires_at = NULL "
            "WHERE scope_id = %s AND execution_id = %s AND status = 'running' AND worker_id = %s "
            "AND attempt = %s AND lease_expires_at > clock_timestamp() "
            "RETURNING execution_id",
            [
                status, run_id, processed_cycles, total_cycles, Jsonb(warning_summary),
                error_code, error_message, self._scope_id, execution_id, worker_id, attempt,
            ],
        )
        return bool(await cursor.fetchall())

    async def reconcile_completed(
        self,
        execution_id: UUID,
        *,
        verified_run_id: str,
        processed_cycles: int,
        total_cycles: int | None,
        warning_summary: list[str],
    ) -> bool:
        """Close an ambiguous command only after an external canonical run check.

        The caller must first read the configured event store and verify this exact
        run ID has committed completion evidence. The SQL fence then prevents a
        different run, owner scope, or already-resolved command from being changed.
        No producer work is replayed and no lease is required after ambiguity.
        """
        if not verified_run_id.strip() or processed_cycles < 0 or (total_cycles is not None and total_cycles < 0):
            raise ValueError("Verified run identity and non-negative progress are required")
        cursor = await self._connection.execute(
            "UPDATE console_app.backtest_executions SET status='completed', run_id=%s, "
            "processed_cycles=%s, total_cycles=%s, warning_summary=%s, "
            "terminal_error_code=NULL, terminal_error_message=NULL, "
            "finished_at=transaction_timestamp(), heartbeat_at=transaction_timestamp(), lease_expires_at=NULL "
            "WHERE scope_id=%s AND execution_id=%s AND status='reconciliation_required' AND run_id=%s "
            "RETURNING execution_id",
            [verified_run_id, processed_cycles, total_cycles, Jsonb(warning_summary),
             self._scope_id, execution_id, verified_run_id],
        )
        return bool(await cursor.fetchall())

    async def get(self, execution_id: UUID) -> BacktestExecutionRecord | None:
        """Load one execution command inside the configured scope."""
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.backtest_executions "
            "WHERE scope_id = %s AND execution_id = %s",
            [self._scope_id, execution_id],
        )
        rows = _stored(cursor, await cursor.fetchall())
        return rows[0] if rows else None

    async def list(self, limit: int, offset: int, *, owner: str | None = None, experiment_id: UUID | None = None) -> tuple[list[BacktestExecutionRecord], int]:
        """Return bounded command history for the configured scope."""
        predicate = (
            "scope_id = %s AND (experiment_id IS NULL OR experiment_id IN "
            "(SELECT experiment_id FROM console_app.named_experiments WHERE scope_id = %s AND owner = %s)) "
            "AND (%s::uuid IS NULL OR experiment_id = %s)"
        )
        parameters = [self._scope_id, self._scope_id, owner, experiment_id, experiment_id]
        cursor = await self._connection.execute(
            "SELECT count(*) FROM console_app.backtest_executions WHERE " + predicate, parameters,
        )
        total = int((await cursor.fetchone())[0])
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.backtest_executions WHERE " + predicate +
            " ORDER BY created_at DESC, execution_id LIMIT %s OFFSET %s", [*parameters, limit, offset],
        )
        return _stored(cursor, await cursor.fetchall()), total


class BacktestExecutionRepository:
    """Keep command persistence separate from producer evidence writes."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind commands to the configured process scope."""
        self._database = database
        self._scope_id = scope_id

    @asynccontextmanager
    async def session(self, *, write: bool = False) -> AsyncIterator[BacktestExecutionSession]:
        """Yield one read or command transaction."""
        transaction = self._database.command_transaction if write else self._database.transaction
        async with transaction() as connection:
            yield BacktestExecutionSession(connection, self._scope_id)


__all__ = [
    "BacktestExecutionDefinitionNotFound",
    "BacktestExecutionNotFound",
    "BacktestExecutionRepository",
    "BacktestExecutionSession",
]
