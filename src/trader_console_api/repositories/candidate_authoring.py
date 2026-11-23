"""Atomic retained candidate comparisons and canonical research artifact writes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from trader_research.foundation import ResearchArtifactRecord, json_payload_hash
from trader_research.foundation.artifacts import build_artifact_record
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.infrastructure.postgres.projections import default_projection_registry

from ..candidate_contracts import CandidateComparisonRequest, CandidateComparisonResponse
from ..data_scope_contracts import BacktestDataScopeHandoff, DataScopeEvidenceStatus
from .candidate_authoring_schema import CATALOG_SQL, COLUMNS, CandidateAuthoringStorageUnavailable
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .hypothesis_briefs import HypothesisBriefEvidenceInvalid, HypothesisBriefRepository
from .hypothesis_briefs_schema import HypothesisBriefStorageUnavailable
from .resources import _row_dicts
from .saved_data_scopes import SavedDataScopeSession
from ..data_scope_contracts import SavedDataScopeStorageUnavailable
from .strategy_candidates import (
    CandidateSnapshot, StrategyCandidateAuthorityError, StrategyCandidateIncompatible, StrategyCandidateNotFound,
)


def _data_asset_class(value: object) -> str:
    """Compare declared Data vocabulary without changing its immutable payload."""
    if value in ("stock", "stocks", "equity", "equities"):
        return "stock"
    if value == "crypto":
        return "crypto"
    raise StrategyCandidateIncompatible("Data evidence has an unsupported asset class")


class StagedCandidateArtifacts(CandidateSnapshot):
    """Canonical service write buffer committed only after complete candidate validation."""

    def __init__(self) -> None:
        """Start an empty transaction-local snapshot and separate new write set."""
        super().__init__({})
        self.pending: dict[tuple[str, str], ResearchArtifactRecord] = {}

    def save_artifact(self, **values: Any) -> ResearchArtifactRecord:
        """Stage canonical records without issuing SQL or replacing existing evidence."""
        record = build_artifact_record(**values)
        key = record.artifact_type, record.artifact_id
        if key in self.records and self.records[key].payload != record.payload:
            raise StrategyCandidateIncompatible("Canonical artifact identity conflicts with retained content")
        self.records[key] = record
        self.pending[key] = record
        return record


class CandidateAuthoringSession:
    """One exact evidence snapshot shared by comparison validation and its command."""

    def __init__(self, connection: Any, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind trusted scope and transaction; caller controls read/write policy."""
        self.connection = connection
        self.scope_id = scope_id
        self._briefs = HypothesisBriefRepository(database, scope_id)

    async def require_storage(self) -> None:
        """Reject absent/incompatible bindings without request-time installation."""
        cursor = await self.connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise CandidateAuthoringStorageUnavailable("Install candidate comparison storage explicitly")

    async def artifact(self, kind: str, identity: str) -> ResearchArtifactRecord:
        """Read and normalize one exact canonical artifact without name/time matching."""
        cursor = await self.connection.execute("SELECT artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, status, schema_version, source_hash, metadata, payload, created_at, updated_at FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s", [kind, identity])
        rows = _row_dicts(cursor, await cursor.fetchall())
        if not rows:
            raise StrategyCandidateIncompatible(f"Missing canonical {kind}: {identity}")
        record = ResearchArtifactRecord(**rows[0])
        if record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[kind] or record.schema_version != "1":
            raise StrategyCandidateIncompatible("Canonical artifact owner or schema is incompatible")
        if record.status != record.payload.get("status"):
            raise StrategyCandidateIncompatible("Canonical artifact status differs from its payload")
        return record

    async def inputs(self, request: CandidateComparisonRequest, owner: str) -> StagedCandidateArtifacts:
        """Reopen accepted owner-bound intent, current Data and every exact selected version."""
        handoff = request.brief_handoff
        await self._briefs._require_storage(self.connection)
        brief = await self._briefs._load(self.connection, handoff.brief_id, owner, handoff.revision)
        if brief is None:
            raise StrategyCandidateAuthorityError("The accepted brief is unavailable to this scope owner")
        if brief.payload.get("status") != "accepted":
            raise StrategyCandidateIncompatible("Candidate comparison requires an explicitly accepted brief")
        snapshot = StagedCandidateArtifacts()
        snapshot.records[(brief.artifact_type, brief.artifact_id)] = brief
        scopes = SavedDataScopeSession(self.connection, self.scope_id)
        await scopes.require_storage()
        saved = await scopes.get(request.data_scope.saved_scope_id)
        if saved is None:
            raise StrategyCandidateIncompatible("Selected Data scope is unavailable in this Console scope")
        canonical = BacktestDataScopeHandoff.model_validate({key: getattr(saved, key) for key in BacktestDataScopeHandoff.model_fields})
        if canonical != request.data_scope or canonical.evidence_status != DataScopeEvidenceStatus.ACTIVE:
            raise StrategyCandidateIncompatible("Selected Data scope is changed, stale or unavailable")
        evidence = await scopes.current_evidence(saved)
        if evidence is None or evidence[0] != DataScopeEvidenceStatus.ACTIVE:
            raise StrategyCandidateIncompatible("Current producer Data evidence must be complete and unambiguous")
        for kind, identity in (("dataset_manifest", saved.manifest_artifact_id), ("data_quality_report", saved.quality_artifact_id)):
            record = await self.artifact(kind, identity)
            snapshot.records[(kind, identity)] = record
            payload = record.payload
            window = payload.get("requested_window") or {}
            asset_class = _data_asset_class(payload.get("asset_class"))
            if (asset_class != saved.asset_class or tuple(sorted(payload.get("symbols") or ())) != saved.symbols
                    or payload.get("timeframe") != saved.timeframe
                    or datetime.fromisoformat(str(window.get("start"))) != saved.start
                    or datetime.fromisoformat(str(window.get("end"))) != saved.end):
                raise StrategyCandidateIncompatible("Data artifact does not match the selected scope")
        manifest = snapshot.load_artifact("dataset_manifest", saved.manifest_artifact_id)
        quality = snapshot.load_artifact_record("data_quality_report", saved.quality_artifact_id)
        if (manifest.get("source_filter") != saved.source_policy.source
                or quality.metadata.get("dataset_manifest_artifact_id") != saved.manifest_artifact_id
                or quality.payload.get("dataset_id") != manifest.get("dataset_id")):
            raise StrategyCandidateIncompatible("Data source or manifest-quality lineage differs from the selected scope")
        requirements = brief.payload["data_requirements"]
        if len(requirements) != 1:
            raise StrategyCandidateIncompatible("This candidate command requires one exact brief Data requirement")
        requirement = requirements[0]
        if (tuple(sorted(requirement["symbols"])) != saved.symbols or _data_asset_class(requirement["asset_class"]) != saved.asset_class
                or requirement["timeframe"] != saved.timeframe or requirement.get("source") != saved.source_policy.source
                or datetime.fromisoformat(requirement["start"]) != saved.start or datetime.fromisoformat(requirement["end"]) != saved.end):
            raise StrategyCandidateIncompatible("Selected Data does not match the accepted brief requirement")
        for selected in (request.strategy, *request.risk_managers):
            for kind, identity, expected in (
                ("implementation_version", selected.implementation_version_id, selected.implementation_payload_sha256),
                ("implementation_validation_report", selected.implementation_validation_id, selected.validation_payload_sha256),
            ):
                record = await self.artifact(kind, identity)
                if json_payload_hash(record.payload) != expected or record.source_hash != selected.source_hash:
                    raise StrategyCandidateIncompatible("Selected implementation or admission digest changed")
                snapshot.records[(kind, identity)] = record
        return snapshot

    async def comparison(self, identity: str, owner: str) -> CandidateComparisonResponse:
        """Load only an owner-bound immutable comparison and verify its independent digest."""
        cursor = await self.connection.execute(
            "SELECT payload, payload_sha256 FROM console_app.candidate_comparisons "
            "WHERE comparison_id = %s AND scope_id = %s AND owner = %s", [identity, self.scope_id, owner],
        )
        row = await cursor.fetchone()
        if row is None:
            raise StrategyCandidateNotFound("Candidate comparison not found for this owner")
        payload, digest = row
        result = CandidateComparisonResponse.model_validate(payload)
        if result.comparison_id != identity or result.payload_sha256 != digest or comparison_digest(result) != digest:
            raise StrategyCandidateIncompatible("Retained comparison payload or identity changed")
        return result

    async def retain(self, response: CandidateComparisonResponse, owner: str) -> None:
        """Insert one immutable comparison; exact retries preserve its original row."""
        await self.connection.execute(
            "INSERT INTO console_app.candidate_comparisons (comparison_id,scope_id,owner,payload_sha256,payload) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (comparison_id) DO NOTHING",
            [response.comparison_id, self.scope_id, owner, response.payload_sha256, Jsonb(response.model_dump(mode="json"))],
        )
        if await self.comparison(response.comparison_id, owner) != response:
            raise StrategyCandidateIncompatible("Comparison identity conflicts with retained content")

    async def persist(self, snapshot: StagedCandidateArtifacts) -> bool:
        """Insert all staged canonical records and their owner-defined projections atomically."""
        replay = True
        for record in snapshot.pending.values():
            cursor = await self.connection.execute("SELECT payload,domain_owner,status,source_hash FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s", [record.artifact_type, record.artifact_id])
            row = await cursor.fetchone()
            if row is not None:
                if tuple(row) != (dict(record.payload), record.domain_owner, record.status, record.source_hash):
                    raise StrategyCandidateIncompatible("Canonical artifact identity conflicts with persisted content")
                continue
            replay = False
            await self.connection.execute(
                "INSERT INTO research_artifacts (artifact_type,artifact_id,domain_owner,producer_tool,requested_by,actor,status,schema_version,source_hash,metadata,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [record.artifact_type, record.artifact_id, record.domain_owner, record.producer_tool, record.requested_by,
                 record.actor, record.status, record.schema_version, record.source_hash, Jsonb(dict(record.metadata)), Jsonb(dict(record.payload))],
            )
            statements = _ProjectionStatements()
            default_projection_registry().write(statements, record, json_value=Jsonb)
            for query, parameters in statements.items:
                await self.connection.execute(query, parameters)
        return replay


class _ProjectionStatements:
    """Capture canonical synchronous projection SQL for the same async transaction."""

    def __init__(self) -> None:
        self.items: list[tuple[str, Any]] = []

    def execute(self, query: str, parameters: Any) -> None:
        self.items.append((query, parameters))


def comparison_digest(response: CandidateComparisonResponse) -> str:
    """Hash retained public evidence excluding its self-referential digest field."""
    return json_payload_hash(response.model_dump(mode="json", exclude={"payload_sha256"}))


class CandidateAuthoringRepository:
    """Compose retained comparisons and artifact commands within one trusted scope."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind transaction policy and server-supplied scope."""
        self._database = database
        self._scope_id = scope_id

    @asynccontextmanager
    async def session(self, *, write: bool = False) -> AsyncIterator[CandidateAuthoringSession]:
        """Use a repeatable snapshot; every failed command rolls back all artifact writes."""
        transaction = self._database.command_transaction() if write else self._database.transaction(repeatable_read=True)
        try:
            async with transaction as connection:
                session = CandidateAuthoringSession(connection, self._database, self._scope_id)
                await session.require_storage()
                yield session
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise StrategyCandidateIncompatible("Concurrent candidate command changed evidence; reload and retry") from exc
            raise
        except (HypothesisBriefStorageUnavailable, SavedDataScopeStorageUnavailable) as exc:
            raise CandidateAuthoringStorageUnavailable(str(exc)) from exc
        except HypothesisBriefEvidenceInvalid as exc:
            raise StrategyCandidateIncompatible(str(exc)) from exc
