"""Read an exact, bounded candidate dependency snapshot in one SQL transaction."""

from collections.abc import Mapping, Sequence
from typing import Any

from trader_research.foundation import ResearchArtifactNotFound, ResearchArtifactRecord
from trader_research.foundation.artifacts import UnavailableResearchArtifactStore
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE, HypothesisBriefHandoff

from .database import ConsoleDatabase
from .resources import _row_dicts


class StrategyCandidateNotFound(RuntimeError):
    """The exact candidate is absent; no replacement is inferred."""


class StrategyCandidateIncompatible(RuntimeError):
    """Required candidate evidence is absent, altered or incompatible."""


class StrategyCandidateAuthorityError(RuntimeError):
    """The authenticated human does not own the candidate's exact brief."""


class CandidateSnapshot(UnavailableResearchArtifactStore):
    """A read-only bridge from an async SQL snapshot to canonical research readers."""

    def __init__(self, records: dict[tuple[str, str], ResearchArtifactRecord]) -> None:
        """Bind already-loaded records; every write remains prohibited."""
        super().__init__("Candidate reads cannot write research artifacts")
        self.records = records

    def load_artifact_record(self, artifact_type: str, artifact_id: str) -> ResearchArtifactRecord:
        """Resolve the exact captured identity without additional database reads."""
        try:
            return self.records[(artifact_type, artifact_id)]
        except KeyError as exc:
            raise ResearchArtifactNotFound(f"Missing candidate evidence: {artifact_type}/{artifact_id}") from exc

    def load_artifact(self, artifact_type: str, artifact_id: str) -> Mapping[str, Any]:
        """Return a captured payload to the canonical, side-effect-free validator."""
        return self.load_artifact_record(artifact_type, artifact_id).payload

    def list_artifacts(self, *, artifact_type: str | None = None,
                       artifact_ids: Sequence[str] | None = None) -> tuple[ResearchArtifactRecord, ...]:
        """Let canonical catalogue readers inspect only this bounded captured selection."""
        return tuple(item for item in self.records.values()
                     if (artifact_type is None or item.artifact_type == artifact_type)
                     and (artifact_ids is None or item.artifact_id in artifact_ids))


class StrategyCandidateRepository:
    """Resolve a candidate in the process-owned database without changing evidence."""

    def __init__(self, database: ConsoleDatabase) -> None:
        """Bind the server-owned database and enforced transaction policy."""
        self._database = database

    async def get(self, candidate_id: str, principal_id: str) -> CandidateSnapshot:
        """Read exact lineage after checking brief ownership, within a repeatable snapshot."""
        async with self._database.transaction(repeatable_read=True) as connection:
            return await load_candidate_snapshot(connection, candidate_id, principal_id)

    async def implementations(self, kind: str, limit: int, offset: int) -> tuple[CandidateSnapshot, tuple[str, ...], int]:
        """Read a bounded version page and only those versions' admission reports."""
        async with self._database.transaction(repeatable_read=True) as connection:
            cursor = await connection.execute(
                "SELECT count(*) FROM research_artifacts WHERE artifact_type = 'implementation_version' AND payload->>'implementation_kind' = %s", [kind],
            )
            total = int((await cursor.fetchone())[0])
            cursor = await connection.execute(
                "SELECT artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, status, schema_version, source_hash, metadata, payload, created_at, updated_at FROM research_artifacts WHERE artifact_type = 'implementation_version' "
                "AND payload->>'implementation_kind' = %s ORDER BY artifact_id LIMIT %s OFFSET %s", [kind, limit, offset],
            )
            versions = [ResearchArtifactRecord(**row) for row in _row_dicts(cursor, await cursor.fetchall())]
            ids = tuple(item.artifact_id for item in versions)
            cursor = await connection.execute(
                "SELECT artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, status, schema_version, source_hash, metadata, payload, created_at, updated_at FROM research_artifacts WHERE artifact_type = 'implementation_validation_report' "
                "AND payload->>'implementation_version_id' = ANY(%s) ORDER BY artifact_id LIMIT 501", [list(ids)],
            )
            reports = [ResearchArtifactRecord(**row) for row in _row_dicts(cursor, await cursor.fetchall())]
            if len(reports) > 500:
                raise StrategyCandidateIncompatible("Admission history exceeds the bounded discovery snapshot")
            records = {(item.artifact_type, item.artifact_id): item for item in (*versions, *reports)}
            return CandidateSnapshot(records), ids, total


async def load_candidate_snapshot(connection: Any, candidate_id: str, principal_id: str) -> CandidateSnapshot:
    """Load exact owner-authorized lineage on the caller's existing transaction.

    The caller must enforce a repeatable read snapshot and its command authority.
    This resolver performs only parameterized reads and never opens another pool.
    """
    records: dict[tuple[str, str], ResearchArtifactRecord] = {}

    async def load(kind: str, identity: str) -> ResearchArtifactRecord:
        if (kind, identity) in records:
            return records[(kind, identity)]
        if len(records) >= 104 or not identity or "/" in identity:
            raise StrategyCandidateIncompatible("Candidate references exceed the exact bounded read contract")
        cursor = await connection.execute(
            "SELECT artifact_type, artifact_id, domain_owner, producer_tool, requested_by, actor, "
            "status, schema_version, source_hash, metadata, payload, created_at, updated_at "
            "FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s",
            [kind, identity],
        )
        rows = _row_dicts(cursor, await cursor.fetchall())
        if not rows:
            error = StrategyCandidateNotFound if not records else StrategyCandidateIncompatible
            raise error(f"Missing candidate evidence: {kind}/{identity}")
        record = ResearchArtifactRecord(**rows[0])
        if not isinstance(record.payload, Mapping):
            raise StrategyCandidateIncompatible("Candidate evidence payload must be an object")
        if record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[kind]:
            raise StrategyCandidateIncompatible("Candidate evidence has an incompatible domain owner")
        identity_field = {
            "strategy_candidate_handoff": "candidate_id", "implementation_version": "implementation_version_id",
            "implementation_validation_report": "validation_id", "strategy_specification": "strategy_specification_id",
            "strategy_specification_validation_report": "validation_id", "risk_stack_specification": "risk_stack_specification_id",
            "risk_stack_specification_validation_report": "validation_id",
        }.get(kind)
        if record.payload.get("artifact_type") != kind or (identity_field and record.payload.get(identity_field) != identity):
            raise StrategyCandidateIncompatible("Candidate evidence payload identity differs from its canonical record")
        if record.status != record.payload.get("status"):
            raise StrategyCandidateIncompatible("Candidate evidence status differs from its canonical record")
        if "source_hash" in record.payload and record.source_hash != record.payload["source_hash"]:
            raise StrategyCandidateIncompatible("Candidate evidence source hash differs from its canonical record")
        records[(kind, identity)] = record
        return record

    candidate = await load("strategy_candidate_handoff", candidate_id)
    try:
        handoff = HypothesisBriefHandoff.from_dict(candidate.payload["brief_ref"])
        brief = await load("hypothesis_card", handoff.brief_ref.artifact_id)
        if brief.requested_by != principal_id or brief.payload.get("requested_by") != principal_id:
            raise StrategyCandidateAuthorityError("Candidate inspection requires the hypothesis brief owner")
        for reference in candidate.payload["data_refs"]:
            if reference["artifact_type"] not in {"dataset_manifest", "data_quality_report"}:
                raise StrategyCandidateIncompatible("Candidate Data reference type is incompatible")
            await load(reference["artifact_type"], reference["artifact_id"])
        for role, spec_kind in (("strategy", "strategy_specification"), ("risk", "risk_stack_specification")):
            report = await load(f"{spec_kind}_validation_report", str(candidate.payload[f"{role}_validation_ref"]))
            specification = await load(spec_kind, str(report.payload[f"{spec_kind}_id"]))
            entries = [specification.payload] if role == "strategy" else specification.payload["risk_managers"]
            if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
                raise StrategyCandidateIncompatible("Candidate risk stack must have 1 to 32 entries")
            for entry in entries:
                validation = await load("implementation_validation_report", str(entry["implementation_validation_id"]))
                await load("implementation_version", str(validation.payload["implementation_version_id"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise StrategyCandidateIncompatible("Candidate dependency references are malformed") from exc
    return CandidateSnapshot(records)
