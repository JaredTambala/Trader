"""Owner-bound ordinary notes over existing durable execution identities."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from ..contracts import BacktestExecutionRecord
from ..run_observation_contracts import RunObservation, RunObservationCreate
from .backtest_executions import BacktestExecutionSession
from .database import ConsoleDatabase
from .resources import _row_dicts
from .run_observations_schema import CATALOG_SQL, COLUMNS, RunObservationStorageUnavailable


class RunObservationNotFound(RuntimeError):
    """No owner-authorized named execution matches the requested observation target."""


class RunObservationConflict(RuntimeError):
    """The command's run identity changed or an idempotency key changed prose."""


def _stored(cursor: Any, rows: list[Any]) -> list[RunObservation]:
    """Normalize persisted prose while retaining exact execution/run identity."""
    try:
        records = _row_dicts(cursor, rows)
        for record in records:
            record.pop("fingerprint", None)
        return [RunObservation.model_validate(record) for record in records]
    except (TypeError, ValidationError) as exc:
        raise RunObservationStorageUnavailable("Stored observations have an incompatible shape") from exc


class RunObservationSession:
    """One scope/owner transaction; no producer or scientific artifact writes."""

    def __init__(self, connection: Any, scope_id: str, owner: str, *, write: bool) -> None:
        """Bind server scope, authenticated owner and row-lock policy."""
        self._connection, self._scope_id, self._owner = connection, scope_id, owner
        self._write = write

    async def require_storage(self) -> None:
        """Fail explicitly when the additive observation table has not been installed."""
        cursor = await self._connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise RunObservationStorageUnavailable("Install Console run observation storage explicitly")

    async def execution(self, *, execution_id: UUID | None, experiment_id: UUID | None,
                        run_id: str | None) -> BacktestExecutionRecord:
        """Resolve one command and authorize its real named membership in the same transaction.

        Command writes lock the execution row so a worker cannot assign another run
        between validating the displayed identity and storing the observation.
        """
        commands = BacktestExecutionSession(self._connection, self._scope_id)
        await commands.require_storage()
        predicate = "execution_id = %s" if execution_id is not None else "run_id = %s"
        cursor = await self._connection.execute(
            "SELECT execution_id FROM console_app.backtest_executions WHERE scope_id = %s AND "
            + predicate + (" FOR SHARE" if self._write else ""),
            [self._scope_id, execution_id if execution_id is not None else run_id],
        )
        rows = await cursor.fetchall()
        if len(rows) != 1:
            raise RunObservationNotFound("No owner-authorized named execution is available for observations")
        command = await commands.get(rows[0][0])
        if command is None or command.experiment_id is None or (
            experiment_id is not None and command.experiment_id != experiment_id
        ):
            raise RunObservationNotFound("No owner-authorized named execution is available for observations")
        await commands.authorize_experiment(command.experiment_id, self._owner)
        return command

    async def create(self, command: BacktestExecutionRecord, request: RunObservationCreate) -> RunObservation:
        """Append once, reject changed run identity, and replay only unchanged prose."""
        if command.run_id != request.expected_run_id:
            raise RunObservationConflict("Execution run identity changed; refresh before saving the observation")
        fingerprint = hashlib.sha256(json.dumps(request.model_dump(mode="json", exclude={"idempotency_key"}),
                                                sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        cursor = await self._connection.execute(
            "INSERT INTO console_app.run_observations "
            "(scope_id,observation_id,experiment_id,execution_id,run_id,owner,observation,next_action,idempotency_key,fingerprint) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (scope_id,owner,execution_id,idempotency_key) DO NOTHING RETURNING *",
            [self._scope_id, uuid4(), command.experiment_id, command.execution_id, command.run_id,
             self._owner, request.observation, request.next_action, request.idempotency_key, fingerprint],
        )
        rows = await cursor.fetchall()
        if rows:
            return _stored(cursor, rows)[0]
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.run_observations WHERE scope_id = %s AND owner = %s "
            "AND execution_id = %s AND idempotency_key = %s",
            [self._scope_id, self._owner, command.execution_id, request.idempotency_key],
        )
        rows = await cursor.fetchall()
        if not rows or _row_dicts(cursor, rows)[0]["fingerprint"] != fingerprint:
            raise RunObservationConflict("Observation key is already bound to different text or run identity")
        return _stored(cursor, rows)[0]

    async def list(self, execution_id: str, *, limit: int, offset: int) -> tuple[list[RunObservation], int]:
        """Read bounded newest-first notes for the authenticated command owner."""
        parameters = [self._scope_id, self._owner, execution_id]
        predicate = "scope_id = %s AND owner = %s AND execution_id = %s"
        cursor = await self._connection.execute("SELECT count(*) FROM console_app.run_observations WHERE " + predicate, parameters)
        total = int((await cursor.fetchone())[0])
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.run_observations WHERE " + predicate +
            " ORDER BY created_at DESC, observation_id DESC LIMIT %s OFFSET %s", [*parameters, limit, offset],
        )
        return _stored(cursor, await cursor.fetchall()), total


class RunObservationRepository:
    """Reuse Console transaction limits for authenticated human observations."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind the existing pooled database and server-owned scope."""
        self._database, self._scope_id = database, scope_id

    @asynccontextmanager
    async def session(self, owner: str, *, write: bool = False) -> AsyncIterator[RunObservationSession]:
        """Keep authorization, actual command identity and notes in one bounded transaction."""
        transaction = self._database.command_transaction if write else self._database.transaction
        async with transaction() as connection:
            yield RunObservationSession(connection, self._scope_id, owner, write=write)
