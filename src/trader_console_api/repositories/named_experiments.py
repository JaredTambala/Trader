"""Scoped persistence for human-owned named experiment metadata."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from ..named_experiment_contracts import NamedExperiment, NamedExperimentCreate, NamedExperimentEdit
from .database import ConsoleDatabase
from .named_experiments_schema import CATALOG_SQL, COLUMNS, NamedExperimentStorageUnavailable
from .resources import _row_dicts


class NamedExperimentNotFound(RuntimeError):
    """The experiment is absent or belongs to another owner or Console scope."""


class NamedExperimentConflict(RuntimeError):
    """An idempotency key changed intent or an edit used a stale revision."""


def _stored(cursor: Any, rows: list[Any]) -> list[NamedExperiment]:
    """Normalize stored metadata without exposing the creation request digest."""
    try:
        records = _row_dicts(cursor, rows)
        for record in records:
            record.pop("creation_fingerprint", None)
        return [NamedExperiment.model_validate(row) for row in records]
    except (TypeError, ValidationError) as exc:
        raise NamedExperimentStorageUnavailable("Stored named experiment format is incompatible") from exc


class NamedExperimentSession:
    """One transaction bound to trusted process scope and authenticated owner."""

    def __init__(self, connection: Any, scope_id: str, owner: str) -> None:
        """Bind identity outside client supplied metadata."""
        self._connection = connection
        self._scope_id = scope_id
        self._owner = owner

    async def require_storage(self) -> None:
        """Reject absent or incompatible storage without performing DDL."""
        cursor = await self._connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise NamedExperimentStorageUnavailable("Install Console named experiment storage explicitly")

    async def create(self, request: NamedExperimentCreate) -> NamedExperiment:
        """Create once; preserve original request identity across later metadata edits."""
        encoded = json.dumps(request.model_dump(mode="json", exclude={"idempotency_key"}),
                             sort_keys=True, separators=(",", ":")).encode()
        fingerprint = hashlib.sha256(encoded).hexdigest()
        cursor = await self._connection.execute(
            "INSERT INTO console_app.named_experiments "
            "(scope_id, experiment_id, owner, name, question, idempotency_key, creation_fingerprint) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (scope_id, owner, idempotency_key) DO NOTHING RETURNING *",
            [self._scope_id, uuid4(), self._owner, request.name, request.question, request.idempotency_key, fingerprint],
        )
        rows = await cursor.fetchall()
        if rows:
            return _stored(cursor, rows)[0]
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.named_experiments "
            "WHERE scope_id = %s AND owner = %s AND idempotency_key = %s",
            [self._scope_id, self._owner, request.idempotency_key],
        )
        rows = await cursor.fetchall()
        if not rows or _row_dicts(cursor, rows)[0]["creation_fingerprint"] != fingerprint:
            raise NamedExperimentConflict("Creation key is already bound to different experiment metadata")
        return _stored(cursor, rows)[0]

    async def get(self, experiment_id: UUID) -> NamedExperiment | None:
        """Return only the configured owner and scope's experiment."""
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.named_experiments WHERE scope_id = %s AND owner = %s AND experiment_id = %s",
            [self._scope_id, self._owner, experiment_id],
        )
        rows = _stored(cursor, await cursor.fetchall())
        return rows[0] if rows else None

    async def edit(self, experiment_id: UUID, request: NamedExperimentEdit) -> NamedExperiment:
        """Atomically compare revision and change only name/question and update metadata."""
        if await self.get(experiment_id) is None:
            raise NamedExperimentNotFound("Named experiment not found")
        cursor = await self._connection.execute(
            "UPDATE console_app.named_experiments SET name = %s, question = %s, revision = revision + 1, "
            "updated_at = transaction_timestamp() "
            "WHERE scope_id = %s AND owner = %s AND experiment_id = %s AND revision = %s RETURNING *",
            [request.name, request.question, self._scope_id, self._owner, experiment_id, request.expected_revision],
        )
        rows = _stored(cursor, await cursor.fetchall())
        if not rows:
            raise NamedExperimentConflict("Experiment changed; reopen its current revision before editing")
        return rows[0]

    async def list(self, limit: int, offset: int) -> tuple[list[NamedExperiment], int]:
        """Return a stable bounded page filtered before counting and pagination."""
        cursor = await self._connection.execute(
            "SELECT count(*) FROM console_app.named_experiments WHERE scope_id = %s AND owner = %s",
            [self._scope_id, self._owner],
        )
        total = int((await cursor.fetchone())[0])
        cursor = await self._connection.execute(
            "SELECT * FROM console_app.named_experiments WHERE scope_id = %s AND owner = %s "
            "ORDER BY updated_at DESC, experiment_id LIMIT %s OFFSET %s",
            [self._scope_id, self._owner, limit, offset],
        )
        return _stored(cursor, await cursor.fetchall()), total


class NamedExperimentRepository:
    """Own metadata transaction policy separately from producer experiment evidence."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind the process database and scope."""
        self._database = database
        self._scope_id = scope_id

    @asynccontextmanager
    async def session(self, owner: str, *, write: bool = False) -> AsyncIterator[NamedExperimentSession]:
        """Yield one owner-filtered read or command transaction."""
        transaction = self._database.command_transaction if write else self._database.transaction
        async with transaction() as connection:
            yield NamedExperimentSession(connection, self._scope_id, owner)


async def experiment_visibility(connection: Any, *, scope_id: str, owner: str | None,
                                expression: str) -> tuple[str, list[Any]]:
    """Build the shared producer-read filter from authoritative named ownership.

    ``expression`` is a repository-owned SQL column expression, never request text.
    Missing metadata fails closed: producer rows can outlive their ownership storage.
    The explicit execution installer installs this prerequisite without reassigning history.
    """
    cursor = await connection.execute("SELECT to_regclass('console_app.named_experiments')")
    if (await cursor.fetchone())[0] is None:
        raise NamedExperimentStorageUnavailable("Install Console named experiment storage before reading run evidence")
    return (
        f"NOT EXISTS (SELECT 1 FROM console_app.named_experiments AS protected "
        f"WHERE protected.experiment_id::text = {expression} "
        "AND (protected.scope_id IS DISTINCT FROM %s OR protected.owner IS DISTINCT FROM %s))",
        [scope_id, owner],
    )
