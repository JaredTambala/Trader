"""One transactional snapshot from owner-bound candidate evidence to a proposed protocol."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg.types.json import Jsonb

from trader_research.foundation import json_payload_hash
from ..protocol_proposal_contracts import HumanProtocolProposalRequest, HumanProtocolProposalResponse
from .candidate_authoring import CandidateAuthoringRepository, CandidateAuthoringSession
from .protocol_proposals_schema import CATALOG_SQL, COLUMNS, HumanProtocolProposalStorageUnavailable
from .protocol_reviews import ProtocolReviewConflict
from .strategy_candidates import load_candidate_snapshot, StrategyCandidateIncompatible


class HumanProtocolProposalSession:
    """Wrap an existing candidate transaction with exact request replay bindings."""

    def __init__(self, candidates: CandidateAuthoringSession) -> None:
        """Share the candidate's scope, transaction, reads and canonical staged writes."""
        self.candidates = candidates

    async def require_storage(self) -> None:
        """Fail closed until the human proposal ledger is explicitly installed."""
        cursor = await self.candidates.connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise HumanProtocolProposalStorageUnavailable("Install human protocol proposal storage explicitly")

    async def inputs(self, candidate_id: str, request: HumanProtocolProposalRequest, owner: str):
        """Reopen exact owner candidate and its scoped reviewed comparison in one snapshot."""
        candidate_snapshot = await load_candidate_snapshot(self.candidates.connection, candidate_id, owner)
        record = candidate_snapshot.load_artifact_record("strategy_candidate_handoff", candidate_id)
        if json_payload_hash(record.payload) != request.candidate_payload_sha256:
            raise ProtocolReviewConflict("Displayed candidate payload changed")
        reviewed = record.payload.get("catalogue_comparison", {}).get("human_review")
        if not isinstance(reviewed, dict):
            raise StrategyCandidateIncompatible("Human proposal requires a retained owner-reviewed candidate comparison")
        comparison = await self.candidates.comparison(reviewed["comparison_id"], owner)
        if comparison.payload_sha256 != reviewed.get("payload_sha256"):
            raise ProtocolReviewConflict("Candidate comparison digest changed")
        if comparison.inputs.data_scope != request.data_scope:
            raise ProtocolReviewConflict("Displayed Data scope does not match the candidate comparison")
        snapshot = await self.candidates.inputs(comparison.inputs, owner)
        snapshot.records.update(candidate_snapshot.records)
        return snapshot, comparison

    async def previous(self, owner: str, key: str, digest: str) -> HumanProtocolProposalResponse | None:
        """Read only the owner-scoped key and refuse material replay changes."""
        cursor = await self.candidates.connection.execute(
            "SELECT request_digest, payload FROM console_app.protocol_proposals WHERE scope_id=%s AND owner=%s AND idempotency_key=%s",
            [self.candidates.scope_id, owner, key],
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        if row[0] != digest:
            raise ProtocolReviewConflict("Idempotency key already belongs to a different protocol request")
        return HumanProtocolProposalResponse.model_validate(row[1])

    async def retain(self, owner: str, key: str, digest: str, response: HumanProtocolProposalResponse) -> None:
        """Retain request identity in the same transaction as its objective and proposal."""
        await self.candidates.connection.execute(
            "INSERT INTO console_app.protocol_proposals (scope_id,owner,idempotency_key,request_digest,proposal_id,payload) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            [self.candidates.scope_id, owner, key, digest, response.proposal_id, Jsonb(response.model_dump(mode="json"))],
        )


class HumanProtocolProposalRepository:
    """Reuse candidate scope validation and canonical projection writes atomically."""

    def __init__(self, candidates: CandidateAuthoringRepository) -> None:
        """Bind the trusted candidate transaction repository."""
        self._candidates = candidates

    @asynccontextmanager
    async def session(self) -> AsyncIterator[HumanProtocolProposalSession]:
        """Yield one write transaction without starting any execution service."""
        async with self._candidates.session(write=True) as candidates:
            session = HumanProtocolProposalSession(candidates)
            await session.require_storage()
            yield session
