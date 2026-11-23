"""Atomic candidate revalidation, canonical job admission and scoped execution links."""

from contextlib import nullcontext
from typing import Any

import psycopg

from trader_research.experiments.job_handoff import ExperimentJobRequest, submit_approved_experiment_job
from trader_research.foundation import ResearchArtifactRecord, json_payload_hash, parse_research_artifact_uri, stable_research_id
from trader_research.governance import ExperimentProtocolProposal, ResearchJob
from trader_research.governance.handoffs import ArtifactReportRef
from trader_research.infrastructure.postgres.job_store import PostgresResearchJobStore

from ..candidate_execution_contracts import CandidateExecutionRequest, CandidateExecutionResponse
from .candidate_authoring import CandidateAuthoringSession, StagedCandidateArtifacts
from .candidate_executions_schema import CATALOG_SQL, COLUMNS, CandidateExecutionStorageUnavailable
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .hypothesis_briefs import HypothesisBriefRepository
from .protocol_reviews import ProtocolReviewSession
from .resources import _row_dicts
from .strategy_candidates import load_candidate_snapshot


class CandidateExecutionConflict(RuntimeError):
    """Candidate, approval, execution pins or immutable request no longer match."""


class CandidateExecutionNotFound(RuntimeError):
    """The execution is absent from this authenticated scope owner."""


class _AdmissionStatements:
    """Run canonical synchronous admission over a captured row and stage its SQL.

    The outer async transaction owns isolation and commit. Canonical Research
    owns immutable-job validation and the INSERT/transition statements; this
    bridge does not implement a second lifecycle or permit updates.
    """

    def __init__(self, existing: dict[str, Any] | None) -> None:
        self.existing = existing
        self.statements: list[tuple[str, Any]] = []
        self.selected: dict[str, Any] | None = None

    def transaction(self):
        return nullcontext()

    def execute(self, query: str, parameters: Any):
        normalized = query.strip().upper()
        if normalized.startswith("SELECT") and "FROM RESEARCH_JOBS" in normalized:
            key = "idempotency_key" if "WHERE IDEMPOTENCY_KEY" in normalized else "job_id"
            self.selected = self.existing if self.existing and self.existing[key] == parameters[0] else None
        elif normalized.startswith("INSERT INTO RESEARCH_JOBS") or normalized.startswith("INSERT INTO RESEARCH_JOB_TRANSITIONS"):
            self.statements.append((query, parameters))
        else:
            raise CandidateExecutionConflict("Unsupported canonical job admission statement")
        return self

    def fetchone(self):
        return self.selected


def _reference(record: ResearchArtifactRecord) -> ArtifactReportRef:
    return ArtifactReportRef(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
                             uri=record.uri, domain_owner=record.domain_owner,
                             metadata={"payload_sha256": json_payload_hash(record.payload)})


def _response(candidate_id: str, candidate_digest: str, proposal_id: str,
              job: ResearchJob, replay: bool) -> CandidateExecutionResponse:
    values = job.to_dict()
    for field in ("operation_kind", "idempotency_key", "lease_id"):
        values.pop(field)
    return CandidateExecutionResponse.model_validate({**values, "candidate_id": candidate_id,
        "candidate_sha256": candidate_digest, "proposal_id": proposal_id, "idempotent_replay": replay})


class CandidateExecutionRepository:
    """Keep one candidate command and canonical job admission in one SQL snapshot."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind trusted scope and bounded connection pool."""
        self._database = database
        self._scope_id = scope_id

    async def _require_storage(self, connection: Any) -> None:
        cursor = await connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise CandidateExecutionStorageUnavailable("Install candidate execution bindings explicitly")

    async def submit(self, candidate_id: str, request: CandidateExecutionRequest, owner: str,
                     code_identity: str, environment_identity: str) -> CandidateExecutionResponse:
        """Revalidate the human's exact evidence and atomically queue one approved proposal."""
        try:
            async with self._database.command_transaction() as connection:
                await self._require_storage(connection)
                captured = await load_candidate_snapshot(connection, candidate_id, owner)
                snapshot = StagedCandidateArtifacts()
                snapshot.records.update(captured.records)
                candidate = snapshot.load_artifact_record("strategy_candidate_handoff", candidate_id)
                if json_payload_hash(candidate.payload) != request.candidate_sha256:
                    raise CandidateExecutionConflict("Displayed candidate digest changed")
                brief_handoff = candidate.payload["brief_ref"]
                briefs = HypothesisBriefRepository(self._database, self._scope_id)
                await briefs._require_storage(connection)
                if await briefs._load(connection, brief_handoff["brief_id"], owner, brief_handoff["revision"]) is None:
                    raise CandidateExecutionConflict("Accepted brief is unavailable to this Console scope owner")
                authoring = CandidateAuthoringSession(connection, self._database, self._scope_id)
                review = candidate.payload["catalogue_comparison"].get("human_review")
                if review is not None:
                    retained = await authoring.comparison(review["comparison_id"], owner)
                    if retained.payload_sha256 != review["payload_sha256"]:
                        raise CandidateExecutionConflict("Candidate comparison digest changed")
                    await authoring.inputs(retained.inputs, owner)
                protocols = ProtocolReviewSession(connection, self._scope_id)
                proposal_record = await protocols.artifact("experiment_protocol_proposal", request.proposal_id)
                protocol_record = await protocols.artifact("experiment_protocol", request.approved_protocol_id)
                if (json_payload_hash(proposal_record.payload) != request.proposal_sha256
                        or json_payload_hash(protocol_record.payload) != request.approved_protocol_sha256):
                    raise CandidateExecutionConflict("Displayed proposal or approval digest changed")
                proposal = ExperimentProtocolProposal.from_dict(proposal_record.payload)
                objective = await protocols.artifact("research_objective", proposal.objective_id)
                for record in (proposal_record, protocol_record, objective):
                    snapshot.records[(record.artifact_type, record.artifact_id)] = record
                for reference in (*proposal.input_refs, *((proposal.protocol.session_ref,) if proposal.protocol.session_ref else ())):
                    record = await protocols.artifact(reference.artifact_type, reference.artifact_id)
                    snapshot.records[(record.artifact_type, record.artifact_id)] = record
                await protocols.require_storage()
                decision = await protocols.decision(request.proposal_id)
                if (decision is None or decision.receipt.operator_id != owner or decision.receipt.decision != "approve"
                        or decision.receipt.protocol_id != request.approved_protocol_id
                        or decision.receipt.protocol_sha256 != request.approved_protocol_sha256
                        or decision.receipt.pins.proposal_sha256 != request.proposal_sha256):
                    raise CandidateExecutionConflict("This scope has no matching explicit human approval")
                job_id = stable_research_id("research_job", {"proposal_id": proposal.proposal_id})
                cursor = await connection.execute("SELECT * FROM research_jobs WHERE job_id=%s", [job_id])
                rows = _row_dicts(cursor, await cursor.fetchall())
                existing = rows[0] if rows else None
                if existing is not None:
                    kind, identity = parse_research_artifact_uri(existing["request_ref"])
                    previous = await protocols.artifact(kind, identity)
                    snapshot.records[(kind, identity)] = previous
                admission = _AdmissionStatements(existing)
                result = submit_approved_experiment_job(
                    candidate_ref=_reference(candidate), proposal_ref=_reference(proposal_record),
                    approved_protocol_ref=_reference(protocol_record), requested_by=owner, actor=owner,
                    code_identity=code_identity, environment_identity=environment_identity,
                    artifact_store=snapshot, job_store=PostgresResearchJobStore(admission),
                )
                if not result.ok:
                    raise CandidateExecutionConflict(str(result.errors[0]["message"]))
                job = ResearchJob.from_dict(result.data["research_job"])
                await authoring.persist(snapshot)
                for query, parameters in admission.statements:
                    await connection.execute(query, parameters)
                cursor = await connection.execute(
                    "SELECT * FROM console_app.candidate_executions WHERE job_id=%s", [job.job_id])
                bindings = _row_dicts(cursor, await cursor.fetchall())
                expected = {"scope_id": self._scope_id, "owner": owner, "candidate_id": candidate_id,
                            "candidate_sha256": request.candidate_sha256, "proposal_id": request.proposal_id,
                            "job_id": job.job_id, "request_digest": job.request_digest}
                if bindings and bindings[0] != expected:
                    raise CandidateExecutionConflict("Execution binding conflicts with this scope or candidate")
                if not bindings:
                    await connection.execute(
                        "INSERT INTO console_app.candidate_executions "
                        "(scope_id,owner,candidate_id,candidate_sha256,proposal_id,job_id,request_digest) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)", list(expected.values()))
                return _response(candidate_id, request.candidate_sha256, request.proposal_id, job, existing is not None)
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise CandidateExecutionConflict("Concurrent execution admission conflicts; reload and retry") from exc
            raise

    async def get(self, candidate_id: str, job_id: str, owner: str) -> CandidateExecutionResponse:
        """Read the existing canonical lifecycle without requeueing or hiding terminal failures."""
        async with self._database.transaction(repeatable_read=True) as connection:
            await self._require_storage(connection)
            cursor = await connection.execute(
                "SELECT * FROM console_app.candidate_executions WHERE scope_id=%s AND owner=%s AND candidate_id=%s AND job_id=%s",
                [self._scope_id, owner, candidate_id, job_id])
            bindings = _row_dicts(cursor, await cursor.fetchall())
            if not bindings:
                raise CandidateExecutionNotFound("Candidate execution not found")
            cursor = await connection.execute("SELECT * FROM research_jobs WHERE job_id=%s", [job_id])
            rows = _row_dicts(cursor, await cursor.fetchall())
            if not rows:
                raise CandidateExecutionConflict("Canonical execution job is missing")
            job = ResearchJob.from_dict(rows[0])
            binding = bindings[0]
            if job.request_digest != binding["request_digest"] or job.actor != owner or job.requested_by != owner:
                raise CandidateExecutionConflict("Canonical execution ownership or request digest changed")
            kind, identity = parse_research_artifact_uri(job.request_ref)
            record = await ProtocolReviewSession(connection, self._scope_id).artifact(kind, identity)
            request = ExperimentJobRequest.from_dict(record.payload)
            if (request.candidate_ref is None or request.candidate_ref.artifact_id != candidate_id
                    or request.candidate_ref.metadata["payload_sha256"] != binding["candidate_sha256"]
                    or json_payload_hash(record.payload) != job.request_digest
                    or request.proposal_ref.artifact_id != binding["proposal_id"]
                    or request.actor != job.actor or request.requested_by != job.requested_by
                    or request.code_identity != job.code_identity or request.environment_identity != job.environment_identity
                    or record.actor != job.actor or record.requested_by != job.requested_by
                    or record.schema_version != "1" or record.domain_owner != "Experiments"
                    or record.source_hash != job.request_digest or record.status != request.status
                    or record.producer_tool != "research_submit_approved_experiment_job"):
                raise CandidateExecutionConflict("Canonical execution candidate pin changed")
            return _response(candidate_id, binding["candidate_sha256"], binding["proposal_id"], job, False)
