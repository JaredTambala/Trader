"""Atomic maintained admission artifacts and owner/scope-bound command receipts."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from trader_research.foundation import InMemoryResearchArtifactStore, ResearchArtifactRecord
from trader_research.infrastructure.postgres.projections import default_projection_registry

from ..implementation_admission_contracts import ImplementationAdmissionRequest, ImplementationAdmissionResponse
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .implementation_admissions_schema import CATALOG_SQL, COLUMNS, ImplementationAdmissionStorageUnavailable
from .resources import _row_dicts
from .strategy_candidates import CandidateSnapshot


class ImplementationAdmissionConflict(ValueError):
    """The inspected identity, retry request, or retained evidence has changed."""


class ImplementationAdmissionNotFound(ValueError):
    """No receipt exists for this exact authenticated owner and Console scope."""


class _ProjectionStatements:
    def __init__(self) -> None:
        self.items: list[tuple[str, Any]] = []

    def execute(self, query: str, parameters: Any) -> None:
        self.items.append((query, parameters))


async def load_implementation_snapshot(connection: Any, version_ids: Sequence[str],
                                       validation_id: str | None = None) -> CandidateSnapshot:
    """Read exact versions and a bounded canonical report history in one snapshot."""
    cursor = await connection.execute(
        "SELECT artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, status, schema_version, source_hash, metadata, payload, created_at, updated_at FROM research_artifacts WHERE "
        "(artifact_type='implementation_version' AND artifact_id=ANY(%s)) OR "
        "(artifact_type='implementation_validation_report' AND payload->>'implementation_version_id'=ANY(%s) "
        "AND (%s::text IS NULL OR artifact_id=%s)) ORDER BY artifact_type,artifact_id LIMIT 505",
        [list(version_ids), list(version_ids), validation_id, validation_id],
    )
    records = [ResearchArtifactRecord(**row) for row in _row_dicts(cursor, await cursor.fetchall())]
    if len(records) > 504:
        raise ImplementationAdmissionConflict("Implementation report history exceeds the bounded snapshot")
    return CandidateSnapshot({(record.artifact_type, record.artifact_id): record for record in records})


class ImplementationAdmissionSession:
    """One bounded SQL transaction for admission evidence and its human receipt."""

    def __init__(self, connection: Any, scope_id: str) -> None:
        self.connection, self.scope_id = connection, scope_id

    async def receipt(self, owner: str, *, identity: UUID | None = None,
                      key: str | None = None) -> tuple[str, ImplementationAdmissionResponse] | None:
        """Resolve only the requested owner's receipt; never infer another scope."""
        column, value = ("admission_id", identity) if identity is not None else ("idempotency_key", key)
        cursor = await self.connection.execute(
            f"SELECT request_digest,payload FROM console_app.implementation_admissions WHERE scope_id=%s AND owner=%s AND {column}=%s",
            [self.scope_id, owner, value],
        )
        row = await cursor.fetchone()
        return (row[0], ImplementationAdmissionResponse.model_validate(row[1])) if row else None

    async def lock(self) -> None:
        """Refuse overlapping profile publication instead of waiting on unbounded work."""
        cursor = await self.connection.execute("SELECT pg_try_advisory_xact_lock(hashtextextended('console-maintained-admission',397))")
        if not (await cursor.fetchone())[0]:
            raise ImplementationAdmissionConflict("Another admission is running; retry the same request")

    async def snapshot(self, versions: Sequence[str], validation_id: str | None = None) -> CandidateSnapshot:
        """Capture only this finite selection's exact canonical evidence."""
        return await load_implementation_snapshot(self.connection, versions, validation_id)

    async def persist_artifacts(self, store: InMemoryResearchArtifactStore) -> None:
        """Retain actual service results and typed projections without overwriting drift."""
        for record in store.list_artifacts():
            cursor = await self.connection.execute(
                "SELECT payload,domain_owner,status,source_hash,producer_tool FROM research_artifacts WHERE artifact_type=%s AND artifact_id=%s",
                [record.artifact_type, record.artifact_id],
            )
            prior = await cursor.fetchone()
            expected = (dict(record.payload), record.domain_owner, record.status, record.source_hash, record.producer_tool)
            if prior:
                if prior != expected:
                    raise ImplementationAdmissionConflict("Canonical implementation identity conflicts with retained evidence")
                continue
            await self.connection.execute(
                "INSERT INTO research_artifacts(artifact_type,artifact_id,domain_owner,producer_tool,requested_by,actor,status,"
                "schema_version,source_hash,metadata,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [record.artifact_type, record.artifact_id, record.domain_owner, record.producer_tool, record.requested_by,
                 record.actor, record.status, record.schema_version, record.source_hash, Jsonb(dict(record.metadata)), Jsonb(dict(record.payload))],
            )
            statements = _ProjectionStatements()
            default_projection_registry().write(statements, record, json_value=Jsonb)
            for query, parameters in statements.items:
                await self.connection.execute(query, parameters)

    async def retain(self, request: ImplementationAdmissionRequest, digest: str,
                     response: ImplementationAdmissionResponse) -> None:
        """Keep exact idempotency identity atomically with the real implementation artifacts."""
        await self.connection.execute(
            "INSERT INTO console_app.implementation_admissions(scope_id,owner,admission_id,idempotency_key,request_digest,payload) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            [self.scope_id, response.requested_by, response.admission_id, request.idempotency_key,
             digest, Jsonb(response.model_dump(mode="json"))],
        )


class ImplementationAdmissionRepository:
    """Bind all admission commands and reads to the process-owned bounded pool."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        self.database, self.scope_id = database, scope_id

    @asynccontextmanager
    async def session(self, *, write: bool = False) -> AsyncIterator[ImplementationAdmissionSession]:
        """Roll back receipt, base artifacts and projections together on any failure."""
        transaction = self.database.command_transaction() if write else self.database.transaction(repeatable_read=True)
        try:
            async with transaction as connection:
                cursor = await connection.execute(CATALOG_SQL)
                if dict(await cursor.fetchall()) != COLUMNS:
                    raise ImplementationAdmissionStorageUnavailable("Install maintained implementation admission storage explicitly")
                yield ImplementationAdmissionSession(connection, self.scope_id)
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise ImplementationAdmissionConflict("Concurrent admission changed evidence; retry the same request") from exc
            raise
