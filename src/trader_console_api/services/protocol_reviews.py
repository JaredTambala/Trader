"""Owner-scoped prospective review using canonical Research approval semantics."""

from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import json_payload_hash
from trader_research.governance import ApprovalStatus, apply_experiment_protocol_approvals
from trader_research.governance.orchestration.proposals import ExperimentProtocolProposal
from trader_research.governance.orchestration.protocols import ResearchObjective

from ..contracts import TraderPrincipal
from ..protocol_review_contracts import (
    ProtocolDecisionReceipt, ProtocolDecisionRequest, ProtocolReviewPins, ProtocolReviewResponse,
)
from ..repositories.protocol_reviews import ProtocolReviewConflict, ProtocolReviewRepository, ProtocolReviewSession, ProtocolReviewNotFound
from ..repositories.database import ConsoleDatabaseUnavailable
from ..repositories.protocol_reviews_schema import ProtocolReviewStorageUnavailable

__all__ = ["ProtocolReviewService", "ProtocolReviewAuthorityError", "ProtocolReviewConflict",
           "ProtocolReviewNotFound", "ProtocolReviewStorageUnavailable", "ConsoleDatabaseUnavailable"]


class ProtocolReviewAuthorityError(RuntimeError):
    """Only the exact human owner may inspect or decide a proposal."""


def _pins(proposal: ExperimentProtocolProposal) -> ProtocolReviewPins:
    reference = proposal.protocol.session_ref
    return ProtocolReviewPins(
        proposal_sha256=json_payload_hash(proposal.to_dict()), design_digest=proposal.design_digest,
        session_id=reference.artifact_id if reference else None,
        session_digest=reference.metadata["session_digest"] if reference else None,
    )


def _prospective_design(proposal: ExperimentProtocolProposal) -> dict:
    """Return canonical design settings without expanding evidence or arbitrary metadata."""
    def public(value):
        if isinstance(value, dict):
            is_reference = {"artifact_type", "artifact_id", "uri", "domain_owner"}.issubset(value)
            return {key: ({name: item[name] for name in ("payload_sha256", "source_hash", "session_digest") if name in item}
                          if is_reference and key == "metadata" and isinstance(item, dict) else public(item))
                    for key, item in value.items()}
        if isinstance(value, list):
            return [public(item) for item in value]
        return value
    payload = proposal.protocol.to_dict()
    # Session identity is separately pinned; no referenced input or result body is read into this response.
    for key in ("session_ref", "requested_by", "proposed_by", "artifact_type", "status"):
        payload.pop(key, None)
    return public(payload)


class ProtocolReviewService:
    """Apply one immutable human decision to an exact prospective protocol."""

    def __init__(self, repository: ProtocolReviewRepository) -> None:
        """Bind the configured scope repository."""
        self._repository = repository

    async def _proposal(self, session: ProtocolReviewSession, proposal_id: str,
                        principal: TraderPrincipal) -> ExperimentProtocolProposal:
        if not is_human_operator_principal(principal.principal_id):
            raise ProtocolReviewAuthorityError("An authenticated human operator is required")
        record = await session.artifact("experiment_protocol_proposal", proposal_id)
        proposal = ExperimentProtocolProposal.from_dict(record.payload)
        if (record.artifact_id != proposal.proposal_id or record.domain_owner != "Experiments"
                or record.producer_tool not in {"research_create_experiment_protocol_proposal", "research_create_human_experiment_protocol_proposal"}
                or record.actor != proposal.proposed_by or record.requested_by != proposal.requested_by
                or record.status != "proposed"):
            raise ProtocolReviewConflict("Canonical proposal identity or producer changed")
        if record.producer_tool == "research_create_human_experiment_protocol_proposal" and record.actor != principal.principal_id:
            raise ProtocolReviewAuthorityError("Only the actual human proposal author may review it")
        owners = {item.requested_from for item in proposal.protocol.approvals}
        if owners != {principal.principal_id}:
            raise ProtocolReviewAuthorityError("Only the exact proposal owner may inspect or decide it")
        if record.producer_tool == "research_create_human_experiment_protocol_proposal":
            await self._validate_human_objective(session, proposal, principal.principal_id)
        await session.validate_inputs(proposal)
        return proposal

    async def _validate_human_objective(self, session, proposal, owner) -> None:
        record = await session.artifact("research_objective", proposal.objective_id)
        objective = ResearchObjective.from_dict(record.payload)
        if (record.producer_tool != "research_create_human_experiment_protocol_proposal"
                or record.actor != owner or record.requested_by != owner
                or record.domain_owner != "Orchestration" or record.schema_version != "1"
                or objective.actor != owner or objective.requested_by != owner
                or json_payload_hash(record.payload) != proposal.objective_digest):
            raise ProtocolReviewConflict("The human objective no longer matches the exact prospective proposal")
        kinds = {reference.artifact_type for reference in objective.supplied_artifact_refs}
        if not {"strategy_candidate_handoff", "hypothesis_card"}.issubset(kinds):
            raise ProtocolReviewConflict("The human objective is missing its exact candidate or accepted intent")
        for reference in objective.supplied_artifact_refs:
            retained = await session.artifact(reference.artifact_type, reference.artifact_id)
            if (reference.uri != retained.uri or reference.domain_owner != retained.domain_owner
                    or reference.metadata.get("payload_sha256") != json_payload_hash(retained.payload)):
                raise ProtocolReviewConflict("The human proposal's candidate or accepted intent changed")

    async def _validate_receipt(self, session, retained, proposal, principal) -> None:
        receipt = retained.receipt
        if (receipt.proposal_id != proposal.proposal_id or receipt.pins != _pins(proposal)
                or receipt.operator_id != principal.principal_id):
            raise ProtocolReviewConflict("Retained decision identity changed")
        if receipt.decision == "revise":
            if receipt.protocol_id is not None or receipt.protocol_sha256 is not None:
                raise ProtocolReviewConflict("Revision request cannot carry an approved protocol")
            return
        record = await session.artifact("experiment_protocol", receipt.protocol_id)
        approval_status = ApprovalStatus.APPROVED if receipt.decision == "approve" else ApprovalStatus.REJECTED
        decisions = tuple(replace(item, status=approval_status, decided_by=receipt.operator_id,
                                  rationale=receipt.rationale) for item in proposal.protocol.approvals)
        expected = apply_experiment_protocol_approvals(proposal, decisions)
        if (record.artifact_id != expected.protocol_id or record.domain_owner != "Experiments"
                or dict(record.payload) != expected.to_dict()
                or json_payload_hash(record.payload) != receipt.protocol_sha256):
            raise ProtocolReviewConflict("Retained protocol no longer matches the human decision")

    async def get(self, proposal_id: str, principal: TraderPrincipal) -> ProtocolReviewResponse:
        """Read exact prospective settings, canonical pins and a retained owner decision."""
        async with self._repository.session() as session:
            await session.require_storage()
            proposal = await self._proposal(session, proposal_id, principal)
            retained = await session.decision(proposal_id)
            if retained:
                await self._validate_receipt(session, retained, proposal, principal)
            elif await session.has_protocol(proposal.protocol.protocol_id):
                raise ProtocolReviewConflict("This protocol already has a canonical decision outside this Console receipt")
            return ProtocolReviewResponse(
                proposal_id=proposal_id, objective_id=proposal.objective_id, owner_id=principal.principal_id,
                pins=_pins(proposal), protocol_id=proposal.protocol.protocol_id,
                design=_prospective_design(proposal), decision=retained.receipt if retained else None,
                permitted_decisions=() if retained else ("approve", "deny", "revise"),
            )

    async def decide(self, proposal_id: str, request: ProtocolDecisionRequest,
                     principal: TraderPrincipal) -> ProtocolDecisionReceipt:
        """Revalidate exact evidence and atomically persist an owner decision, without execution."""
        async with self._repository.session(write=True) as session:
            await session.require_storage()
            proposal = await self._proposal(session, proposal_id, principal)
            pins = _pins(proposal)
            supplied = ProtocolReviewPins.model_validate(request.model_dump(include=set(ProtocolReviewPins.model_fields)))
            if supplied != pins:
                raise ProtocolReviewConflict("Proposal or session pins changed; reopen the exact proposal")
            request_digest = json_payload_hash({"proposal_id": proposal_id, "operator": principal.principal_id,
                                               "request": request.model_dump(mode="json")})
            existing = await session.decision(proposal_id, request.idempotency_key)
            if existing:
                if existing.request_digest != request_digest or existing.idempotency_key != request.idempotency_key:
                    raise ProtocolReviewConflict("Proposal was already decided or idempotency key has different content")
                await self._validate_receipt(session, existing, proposal, principal)
                return existing.receipt
            if await session.has_protocol(proposal.protocol.protocol_id):
                raise ProtocolReviewConflict("This protocol already has a canonical decision; create a new proposal")
            protocol = None
            if request.decision != "revise":
                approval_status = ApprovalStatus.APPROVED if request.decision == "approve" else ApprovalStatus.REJECTED
                decisions = tuple(replace(item, status=approval_status, decided_by=principal.principal_id,
                                          rationale=request.rationale) for item in proposal.protocol.approvals)
                protocol = apply_experiment_protocol_approvals(proposal, decisions)
            receipt = ProtocolDecisionReceipt(
                decision_id=str(uuid4()), proposal_id=proposal_id, pins=pins,
                decision=request.decision, rationale=request.rationale, operator_id=principal.principal_id,
                decided_at=datetime.now(timezone.utc), protocol_id=protocol.protocol_id if protocol else None,
                protocol_sha256=json_payload_hash(protocol.to_dict()) if protocol else None,
            )
            await session.save(receipt, request_digest=request_digest,
                               idempotency_key=request.idempotency_key, protocol=protocol)
            return receipt
