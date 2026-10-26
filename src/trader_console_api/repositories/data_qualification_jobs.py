"""Scope/owner admission, short progress reads and fenced qualification completion."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import ValidationError

from ..data_qualification_contracts import (
    DataQualificationJob, DataQualificationJobsResponse, DataQualificationRequest, DataQualificationResponse,
)
from .data_qualification_jobs_schema import CATALOG_SQL, COLUMNS
from .data_qualifications import DataQualificationConflict, DataQualificationNotFound, qualification_request_digest
from .data_qualifications_schema import DataQualificationStorageUnavailable
from .database import ConsoleDatabase


@dataclass(frozen=True)
class ClaimedDataQualification:
    """Validated command inputs and private ownership token for a worker attempt."""

    job: DataQualificationJob
    request: DataQualificationRequest
    worker_id: str


def _job(cursor: Any, row: Any) -> DataQualificationJob:
    fields = dict(zip((column.name for column in cursor.description), row, strict=True))
    try:
        return DataQualificationJob.model_validate({key: fields[key] for key in DataQualificationJob.model_fields
                                                   if key in fields})
    except ValidationError as exc:
        raise DataQualificationStorageUnavailable("Stored qualification command format is incompatible") from exc



def _completed(receipt: DataQualificationResponse, *, scope_id: str, owner: str,
               identity: UUID | None = None) -> DataQualificationJob:
    if receipt.scope_id != scope_id or receipt.owner != owner or (identity is not None and receipt.qualification_id != identity):
        raise DataQualificationStorageUnavailable("Retained qualification receipt authority is inconsistent")
    return DataQualificationJob(qualification_id=receipt.qualification_id, scope_id=receipt.scope_id,
        owner=receipt.owner, status="completed", phase="completed", attempt=0,
        created_at=receipt.created_at, finished_at=receipt.created_at, result=receipt)


class DataQualificationJobSession:
    """One short command transaction; all public reads enforce exact owner and scope."""

    def __init__(self, connection: Any, scope_id: str) -> None:
        self.connection, self.scope_id = connection, scope_id

    async def require_storage(self) -> None:
        """Reject absent/incompatible command storage before admitting work."""
        cursor = await self.connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise DataQualificationStorageUnavailable("Install Console data qualification storage explicitly")

    async def _find(self, owner: str, column: str, value: Any) -> DataQualificationJob | None:
        cursor = await self.connection.execute(
            f"SELECT * FROM console_app.data_qualification_jobs WHERE scope_id=%s AND owner=%s AND {column}=%s",
            [self.scope_id, owner, value])
        row = await cursor.fetchone()
        return _job(cursor, row) if row else None

    async def admit(self, request: DataQualificationRequest, owner: str) -> DataQualificationJob:
        """Retain normalized intent once; exact retries recover current progress or receipt."""
        await self.connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,396))",
                                      [self.scope_id + ":" + owner])
        digest = qualification_request_digest(request)
        cursor = await self.connection.execute(
            "SELECT request_digest,payload FROM console_app.data_qualifications "
            "WHERE scope_id=%s AND owner=%s AND idempotency_key=%s",
            [self.scope_id, owner, request.idempotency_key])
        retained = await cursor.fetchone()
        if retained:
            if retained[0] != digest:
                raise DataQualificationConflict("Idempotency key is bound to a different selection or policy")
            existing = await self._find(owner, "idempotency_key", request.idempotency_key)
            return (existing or _completed(DataQualificationResponse.model_validate(retained[1]), scope_id=self.scope_id, owner=owner)).model_copy(
                update={"idempotent_replay": True})
        cursor = await self.connection.execute(
            "SELECT request_digest FROM console_app.data_qualification_jobs "
            "WHERE scope_id=%s AND owner=%s AND idempotency_key=%s",
            [self.scope_id, owner, request.idempotency_key])
        prior = await cursor.fetchone()
        if prior:
            if prior[0] != digest:
                raise DataQualificationConflict("Idempotency key is bound to a different selection or policy")
            existing = await self._find(owner, "idempotency_key", request.idempotency_key)
            assert existing is not None
            return existing.model_copy(update={"idempotent_replay": True})
        cursor = await self.connection.execute(
            "INSERT INTO console_app.data_qualification_jobs "
            "(scope_id,owner,qualification_id,idempotency_key,request_digest,request) VALUES(%s,%s,%s,%s,%s,%s) RETURNING *",
            [self.scope_id, owner, uuid4(), request.idempotency_key, digest, Jsonb(request.model_dump(mode="json"))])
        return _job(cursor, await cursor.fetchone())

    async def get(self, identity: UUID, owner: str) -> DataQualificationJob:
        """Read persisted progress without fetching or hashing source observations."""
        job = await self._find(owner, "qualification_id", identity)
        if job:
            return job
        cursor = await self.connection.execute(
            "SELECT payload FROM console_app.data_qualifications WHERE scope_id=%s AND owner=%s AND qualification_id=%s",
            [self.scope_id, owner, identity])
        row = await cursor.fetchone()
        if row:
            return _completed(DataQualificationResponse.model_validate(row[0]), scope_id=self.scope_id, owner=owner, identity=identity)
        raise DataQualificationNotFound("Qualification not found for this owner and Console scope")

    async def list(self, owner: str, *, limit: int, offset: int) -> DataQualificationJobsResponse:
        """Return bounded persisted commands newest first for recovery after navigation."""
        cursor = await self.connection.execute(
            "SELECT count(*) FROM console_app.data_qualification_jobs WHERE scope_id=%s AND owner=%s",
            [self.scope_id, owner])
        total = (await cursor.fetchone())[0]
        cursor = await self.connection.execute(
            "SELECT * FROM console_app.data_qualification_jobs WHERE scope_id=%s AND owner=%s "
            "ORDER BY created_at DESC,qualification_id LIMIT %s OFFSET %s", [self.scope_id, owner, limit, offset])
        return DataQualificationJobsResponse(items=tuple(_job(cursor, row) for row in await cursor.fetchall()),
                                             total=total, limit=limit, offset=offset)

    async def claim(self, worker_id: str, lease_seconds: int, max_attempts: int) -> ClaimedDataQualification | None:
        """Reclaim expired atomic attempts, bounded by the configured retry count."""
        await self.connection.execute(
            "UPDATE console_app.data_qualification_jobs SET status='failed',phase='failed',"
            "finished_at=clock_timestamp(),lease_expires_at=NULL,error=%s "
            "WHERE scope_id=%s AND status='running' AND lease_expires_at<clock_timestamp() AND attempt>=%s",
            [Jsonb({"code":"qualification_attempts_exhausted", "message":"Worker attempts exhausted; submit a new request key.",
                    "retryable":False}), self.scope_id, max_attempts])
        cursor = await self.connection.execute(
            "WITH candidate AS (SELECT owner,qualification_id FROM console_app.data_qualification_jobs "
            "WHERE scope_id=%s AND (status='queued' OR (status='running' AND lease_expires_at<clock_timestamp())) "
            "AND attempt<%s ORDER BY created_at,qualification_id FOR UPDATE SKIP LOCKED LIMIT 1) "
            "UPDATE console_app.data_qualification_jobs j SET status='running',phase='reading_source',worker_id=%s,"
            "attempt=j.attempt+1,started_at=COALESCE(j.started_at,clock_timestamp()),heartbeat_at=clock_timestamp(),"
            "lease_expires_at=clock_timestamp()+(%s*interval '1 second'),error=NULL "
            "FROM candidate c WHERE j.scope_id=%s AND j.owner=c.owner AND j.qualification_id=c.qualification_id RETURNING j.*",
            [self.scope_id, max_attempts, worker_id, lease_seconds, self.scope_id])
        row = await cursor.fetchone()
        if row is None:
            return None
        fields = dict(zip((column.name for column in cursor.description), row, strict=True))
        request = DataQualificationRequest.model_validate(fields["request"])
        if qualification_request_digest(request) != fields["request_digest"]:
            raise DataQualificationStorageUnavailable("Stored qualification request digest is inconsistent")
        return ClaimedDataQualification(_job(cursor, row), request, worker_id)

    async def heartbeat(self, claim: ClaimedDataQualification, lease_seconds: int, phase: str) -> bool:
        """Renew only the current attempt; obsolete workers cannot revive an expired lease."""
        cursor = await self.connection.execute(
            "UPDATE console_app.data_qualification_jobs SET phase=%s,heartbeat_at=clock_timestamp(),"
            "lease_expires_at=clock_timestamp()+(%s*interval '1 second') "
            "WHERE scope_id=%s AND owner=%s AND qualification_id=%s AND worker_id=%s AND attempt=%s "
            "AND status='running' AND lease_expires_at>clock_timestamp() RETURNING qualification_id",
            [phase, lease_seconds, self.scope_id, claim.job.owner, claim.job.qualification_id, claim.worker_id, claim.job.attempt])
        return await cursor.fetchone() is not None

    async def fence(self, claim: ClaimedDataQualification) -> None:
        """Lock current ownership for the entire final artifact/scope/receipt transaction."""
        cursor = await self.connection.execute(
            "SELECT qualification_id FROM console_app.data_qualification_jobs "
            "WHERE scope_id=%s AND owner=%s AND qualification_id=%s AND worker_id=%s AND attempt=%s "
            "AND status='running' AND lease_expires_at>clock_timestamp() FOR UPDATE",
            [self.scope_id, claim.job.owner, claim.job.qualification_id, claim.worker_id, claim.job.attempt])
        if await cursor.fetchone() is None:
            raise DataQualificationConflict("Qualification worker lease was lost before retention")

    async def complete(self, claim: ClaimedDataQualification, result: DataQualificationResponse) -> None:
        """Publish completion in the same fenced transaction as the canonical receipt."""
        await self.connection.execute(
            "UPDATE console_app.data_qualification_jobs SET status='completed',phase='completed',result=%s,"
            "finished_at=clock_timestamp(),lease_expires_at=NULL WHERE scope_id=%s AND owner=%s AND qualification_id=%s",
            [Jsonb(result.model_dump(mode="json")), self.scope_id, claim.job.owner, claim.job.qualification_id])

    async def fail(self, claim: ClaimedDataQualification, message: str) -> None:
        """Retain an actionable failure only while the attempt still owns its lease."""
        await self.connection.execute(
            "UPDATE console_app.data_qualification_jobs SET status='failed',phase='failed',error=%s,"
            "finished_at=clock_timestamp(),lease_expires_at=NULL WHERE scope_id=%s AND owner=%s AND qualification_id=%s "
            "AND worker_id=%s AND attempt=%s AND status='running' AND lease_expires_at>clock_timestamp()",
            [Jsonb({"code":"data_qualification_failed","message":message,"retryable":False}), self.scope_id,
             claim.job.owner, claim.job.qualification_id, claim.worker_id, claim.job.attempt])


class DataQualificationJobRepository:
    """Short pool-backed command transactions, independent from source computation."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        self.database, self.scope_id = database, scope_id

    @asynccontextmanager
    async def session(self) -> AsyncIterator[DataQualificationJobSession]:
        """Commit one admission/lease/progress transition, rolling back on failure."""
        async with self.database.command_transaction() as connection:
            session = DataQualificationJobSession(connection, self.scope_id)
            await session.require_storage()
            yield session
