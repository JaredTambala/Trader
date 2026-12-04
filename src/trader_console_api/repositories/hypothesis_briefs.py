"""Atomic canonical brief persistence with immutable Console owner/digest bindings.

The synchronous Research service operates on a bounded transaction snapshot.
Only its newly produced canonical record is inserted, in the same PostgreSQL
transaction as the Console binding. Canonical payload semantics stay in Research.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from trader_research.foundation import (
    SCHEMA_VERSION, ResearchArtifactNotFound, ResearchArtifactRecord, ResearchArtifactStoreError, json_payload_hash,
)
from trader_research.foundation.artifacts.store import build_artifact_record
from trader_research.governance import HypothesisBrief, persist_hypothesis_brief
from trader_research.governance.artifacts import DOMAIN_OWNER_BY_ARTIFACT_TYPE, HYPOTHESIS_CARD
from trader_research.governance.hypotheses import RESEARCH_PERSIST_HYPOTHESIS_BRIEF

from ..hypothesis_brief_contracts import HypothesisBriefResponse
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .hypothesis_briefs_schema import CATALOG_SQL, COLUMNS, HypothesisBriefStorageUnavailable
from .resources import _row_dicts


class HypothesisBriefConflict(RuntimeError):
    """A changed retry, stale revision, or immutable identity conflicts."""


class HypothesisBriefNotFound(RuntimeError):
    """The requested revision is absent from this authenticated scope owner."""


class HypothesisBriefEvidenceInvalid(RuntimeError):
    """Canonical brief identity, metadata, or pinned payload no longer matches."""


class _TransactionArtifacts:
    """Bounded synchronous store staged inside one async database transaction."""

    backend = "console_transaction_snapshot"

    def __init__(self, records: Sequence[ResearchArtifactRecord]) -> None:
        self._records = {(record.artifact_type, record.artifact_id): record for record in records}

    def runtime_summary(self) -> Mapping[str, Any]:
        return {"backend": self.backend}

    def load_artifact_record(self, artifact_type: str, artifact_id: str) -> ResearchArtifactRecord:
        try:
            return self._records[(artifact_type, artifact_id)]
        except KeyError as exc:
            raise ResearchArtifactNotFound("brief revision is not in the transaction snapshot") from exc

    def load_artifact(self, artifact_type: str, artifact_id: str) -> Mapping[str, Any]:
        return self.load_artifact_record(artifact_type, artifact_id).payload

    def save_immutable_artifact(self, record: ResearchArtifactRecord) -> ResearchArtifactRecord:
        """Refuse general immutable writes in the brief-only staging adapter."""
        raise ResearchArtifactStoreError("Only hypothesis brief revisions may be staged in this transaction")

    def save_artifact(self, **values: Any) -> ResearchArtifactRecord:
        record = build_artifact_record(**values)
        self._records[(record.artifact_type, record.artifact_id)] = record
        return record

    def list_artifacts(self, *, artifact_type: str | None = None,
                       artifact_ids: Sequence[str] | None = None) -> tuple[ResearchArtifactRecord, ...]:
        return tuple(record for record in self._records.values()
                     if (artifact_type is None or record.artifact_type == artifact_type)
                     and (artifact_ids is None or record.artifact_id in artifact_ids))

    def close(self) -> None:
        pass


def _response(brief: HypothesisBrief, records: Sequence[ResearchArtifactRecord]) -> HypothesisBriefResponse:
    result = persist_hypothesis_brief(brief=brief, artifact_store=_TransactionArtifacts(records),
                                     requested_by=brief.requested_by, actor=brief.actor)
    if not result.ok:
        raise HypothesisBriefConflict("; ".join(str(error.get("message", "Brief validation failed")) for error in result.errors))
    return HypothesisBriefResponse.model_validate(result.data)


def _validated_record(row: dict[str, Any], owner: str) -> ResearchArtifactRecord:
    """Check canonical content against the independently retained owner/digest."""
    try:
        brief = HypothesisBrief.from_dict(row["payload"])
        digest = json_payload_hash(row["payload"])
        expected_metadata = {
            "brief_id": brief.brief_id, "revision": brief.revision,
            "supersedes_id": brief.supersedes_id,
            "scope_sha256": json_payload_hash(brief.scope.to_dict()),
        }
        if (row["artifact_id"] != brief.artifact_id
                or row["bound_brief_id"] != brief.brief_id
                or row["bound_revision"] != brief.revision
                or row["bound_digest"] != digest or row["source_hash"] != digest
                or row["domain_owner"] != DOMAIN_OWNER_BY_ARTIFACT_TYPE[HYPOTHESIS_CARD]
                or row["producer_tool"] != RESEARCH_PERSIST_HYPOTHESIS_BRIEF
                or row["requested_by"] != owner or row["actor"] != owner
                or brief.requested_by != owner or brief.actor != owner
                or row["status"] != brief.status or row["metadata"] != expected_metadata):
            raise ValueError("canonical brief differs from its immutable binding")
        fields = {key: row[key] for key in (
            "artifact_type", "artifact_id", "payload", "domain_owner", "producer_tool",
            "requested_by", "actor", "status", "metadata", "source_hash", "schema_version",
            "created_at", "updated_at",
        )}
        record = ResearchArtifactRecord(**fields)
        if record.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported canonical brief schema")
        return record
    except (ValueError, KeyError, TypeError) as exc:
        raise HypothesisBriefEvidenceInvalid("Canonical hypothesis brief is missing or incompatible") from exc


class HypothesisBriefRepository:
    """Persist and reopen exact canonical revisions for one server-owned scope."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind persistence and all ownership checks to the trusted process scope."""
        self._database = database
        self._scope_id = scope_id

    async def _require_storage(self, connection: Any) -> None:
        cursor = await connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise HypothesisBriefStorageUnavailable("Install Console hypothesis brief bindings explicitly")
        cursor = await connection.execute("SELECT to_regclass('public.research_artifacts')")
        if (await cursor.fetchone())[0] is None:
            raise HypothesisBriefStorageUnavailable("Install canonical Research artifact storage explicitly")

    async def _load(self, connection: Any, brief_id: str, owner: str,
                    revision: int | None = None) -> ResearchArtifactRecord | None:
        query = (
            "SELECT artifacts.*, binding.brief_id AS bound_brief_id, "
            "binding.revision AS bound_revision, binding.payload_sha256 AS bound_digest "
            "FROM console_app.hypothesis_brief_revisions AS binding "
            "LEFT JOIN public.research_artifacts AS artifacts ON artifacts.artifact_type = 'hypothesis_card' "
            "AND artifacts.artifact_id = binding.artifact_id "
            "WHERE binding.scope_id = %s AND binding.owner = %s AND binding.brief_id = %s"
        )
        parameters: list[Any] = [self._scope_id, owner, brief_id]
        if revision is not None:
            query += " AND binding.revision = %s"
            parameters.append(revision)
        query += " ORDER BY binding.revision DESC LIMIT 1"
        cursor = await connection.execute(query, parameters)
        rows = _row_dicts(cursor, await cursor.fetchall())
        return _validated_record(rows[0], owner) if rows else None

    async def _history(self, connection: Any, record: ResearchArtifactRecord,
                       owner: str) -> list[ResearchArtifactRecord]:
        brief = HypothesisBrief.from_dict(record.payload)
        records = [record]
        if brief.revision > 1:
            prior = await self._load(connection, brief.brief_id, owner, brief.revision - 1)
            if prior is None:
                raise HypothesisBriefEvidenceInvalid("The immediately preceding brief revision is unavailable")
            records.append(prior)
        return records

    async def persist(self, brief: HypothesisBrief) -> HypothesisBriefResponse:
        """Append one canonical revision and binding, or return an identical retry.

        Ownership and revision checks share the command transaction. Concurrent
        writers receive a conflict and may retry; no existing record is updated.
        """
        try:
            async with self._database.command_transaction() as connection:
                await self._require_storage(connection)
                cursor = await connection.execute(
                    "SELECT scope_id, owner FROM console_app.hypothesis_brief_revisions "
                    "WHERE brief_id = %s ORDER BY revision DESC LIMIT 1", [brief.brief_id],
                )
                ownership = await cursor.fetchone()
                if ownership is not None and tuple(ownership) != (self._scope_id, brief.actor):
                    raise HypothesisBriefConflict("Brief identity is unavailable in this scope")
                existing = await self._load(connection, brief.brief_id, brief.actor, brief.revision)
                if existing is not None:
                    return _response(brief, await self._history(connection, existing, brief.actor))
                prior = await self._load(connection, brief.brief_id, brief.actor)
                if prior is None and brief.revision != 1:
                    raise HypothesisBriefConflict("The first brief revision must be 1")
                if prior is not None and brief.revision != int(prior.payload["revision"]) + 1:
                    raise HypothesisBriefConflict("Append exactly after the latest brief revision")
                snapshot = _TransactionArtifacts([prior] if prior is not None else [])
                result = persist_hypothesis_brief(brief=brief, artifact_store=snapshot,
                                                 requested_by=brief.actor, actor=brief.actor)
                if not result.ok:
                    raise HypothesisBriefConflict("; ".join(str(error.get("message", "Brief validation failed")) for error in result.errors))
                record = snapshot.load_artifact_record(HYPOTHESIS_CARD, brief.artifact_id)
                await connection.execute(
                    "INSERT INTO public.research_artifacts "
                    "(artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, "
                    "status, schema_version, source_hash, metadata, payload) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    [record.artifact_type, record.artifact_id, record.domain_owner, record.producer_tool,
                     record.requested_by, record.actor, record.status, record.schema_version,
                     record.source_hash, Jsonb(dict(record.metadata)), Jsonb(dict(record.payload))],
                )
                await connection.execute(
                    "INSERT INTO console_app.hypothesis_brief_revisions "
                    "(brief_id, revision, scope_id, owner, artifact_id, payload_sha256) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    [brief.brief_id, brief.revision, self._scope_id, brief.actor,
                     brief.artifact_id, json_payload_hash(record.payload)],
                )
                return HypothesisBriefResponse.model_validate(result.data)
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise HypothesisBriefConflict("Concurrent or existing brief revision conflicts; reload and retry") from exc
            raise

    async def get(self, brief_id: str, owner: str, revision: int | None = None) -> HypothesisBriefResponse:
        """Reopen a revision only after checking canonical identity and retained digest."""
        async with self._database.transaction(repeatable_read=True) as connection:
            await self._require_storage(connection)
            record = await self._load(connection, brief_id, owner, revision)
            if record is None:
                raise HypothesisBriefNotFound("Hypothesis brief revision not found")
            response = _response(HypothesisBrief.from_dict(record.payload),
                                 await self._history(connection, record, owner))
            return response.model_copy(update={"idempotent_replay": False})

    async def list(self, owner: str, limit: int, offset: int) -> tuple[list[HypothesisBriefResponse], int]:
        """Return only bounded latest revisions for the authenticated scope owner."""
        async with self._database.transaction(repeatable_read=True) as connection:
            await self._require_storage(connection)
            cursor = await connection.execute(
                "SELECT count(DISTINCT brief_id) FROM console_app.hypothesis_brief_revisions "
                "WHERE scope_id = %s AND owner = %s", [self._scope_id, owner],
            )
            total = int((await cursor.fetchone())[0])
            cursor = await connection.execute(
                "SELECT brief_id FROM console_app.hypothesis_brief_revisions "
                "WHERE scope_id = %s AND owner = %s GROUP BY brief_id "
                "ORDER BY max(created_at) DESC, brief_id LIMIT %s OFFSET %s",
                [self._scope_id, owner, limit, offset],
            )
            items = []
            for (brief_id,) in await cursor.fetchall():
                record = await self._load(connection, brief_id, owner)
                if record is None:
                    raise HypothesisBriefEvidenceInvalid("Listed brief has no canonical revision")
                response = _response(HypothesisBrief.from_dict(record.payload),
                                     await self._history(connection, record, owner))
                items.append(response.model_copy(update={"idempotent_replay": False}))
            return items, total
