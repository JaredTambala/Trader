"""Compose human candidate evidence and canonical unapproved proposal creation."""

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.experiments.candidate_handoff import resolve_strategy_candidate_handoff
from trader_research.foundation import ResearchArtifactStoreError, json_payload_hash
from trader_research.experiments.human_proposals import HumanProtocolAssumptions, create_human_experiment_protocol_proposal

from ..contracts import TraderPrincipal
from ..protocol_proposal_contracts import HumanProtocolProposalRequest, HumanProtocolProposalResponse
from ..repositories.protocol_proposals import HumanProtocolProposalRepository
from ..repositories.protocol_proposals_schema import HumanProtocolProposalStorageUnavailable
from ..repositories.strategy_candidates import StrategyCandidateAuthorityError, StrategyCandidateIncompatible, StrategyCandidateNotFound
from ..repositories.candidate_authoring_schema import CandidateAuthoringStorageUnavailable
from ..repositories.database import ConsoleDatabaseUnavailable
from ..repositories.protocol_reviews import ProtocolReviewConflict
from .candidate_authoring import _comparison

__all__ = ["HumanProtocolProposalService", "HumanProtocolProposalStorageUnavailable", "StrategyCandidateAuthorityError",
           "StrategyCandidateIncompatible", "StrategyCandidateNotFound", "ProtocolReviewConflict",
           "CandidateAuthoringStorageUnavailable", "ConsoleDatabaseUnavailable"]


class HumanProtocolProposalService:
    """Persist an unapproved exploratory protocol for exactly the reviewed candidate."""

    def __init__(self, repository: HumanProtocolProposalRepository) -> None:
        """Bind one scope-owned candidate and proposal transaction boundary."""
        self._repository = repository

    async def create(self, candidate_id: str, request: HumanProtocolProposalRequest,
                     principal: TraderPrincipal) -> HumanProtocolProposalResponse:
        """Validate owner, exact candidate/brief/Data and idempotency before staging artifacts."""
        owner = principal.principal_id
        if not is_human_operator_principal(owner):
            raise StrategyCandidateAuthorityError("Human proposal authoring requires a human operator")
        digest = json_payload_hash({"candidate_id": candidate_id, "owner": owner, "request": request.model_dump(mode="json")})
        try:
            async with self._repository.session() as session:
                previous = await session.previous(owner, request.idempotency_key, digest)
                snapshot, comparison = await session.inputs(candidate_id, request, owner)
                current = _comparison(comparison.inputs, snapshot, owner, session.candidates.scope_id)
                if current != comparison or not current.eligible:
                    raise StrategyCandidateIncompatible("Retained candidate comparison is stale or blocked")
                self._check_selection(candidate_id, snapshot, comparison)
                candidate = snapshot.load_artifact_record("strategy_candidate_handoff", candidate_id)
                assumptions = HumanProtocolAssumptions(**request.model_dump(include=set(HumanProtocolAssumptions.__dataclass_fields__)))
                result = create_human_experiment_protocol_proposal(
                    candidate_ref={"artifact_type": candidate.artifact_type, "artifact_id": candidate.artifact_id,
                        "domain_owner": candidate.domain_owner, "uri": candidate.uri,
                        "metadata": {"payload_sha256": request.candidate_payload_sha256}},
                    brief_payload_sha256=request.brief_payload_sha256, assumptions=assumptions,
                    owner=owner, artifact_store=snapshot)
                if not result.ok:
                    raise StrategyCandidateIncompatible(str(result.errors[0]["message"]))
                proposal = result.data["experiment_protocol_proposal"]
                response = HumanProtocolProposalResponse(candidate_id=candidate_id, proposal_id=proposal["proposal_id"],
                    objective_id=proposal["objective_id"], proposal_sha256=json_payload_hash(proposal),
                    design_digest=proposal["design_digest"], proposed_by=owner,
                    review_path=f"/research/protocols/{proposal['proposal_id']}", idempotent_replay=False)
                if previous is not None:
                    if previous != response:
                        raise ProtocolReviewConflict("Retained proposal no longer matches its exact request")
                    for record in snapshot.pending.values():
                        retained = await session.candidates.artifact(record.artifact_type, record.artifact_id)
                        if (dict(retained.payload) != dict(record.payload)
                                or retained.actor != owner or retained.requested_by != owner
                                or retained.producer_tool != record.producer_tool):
                            raise ProtocolReviewConflict("Retained canonical proposal lineage changed")
                    return response.model_copy(update={"idempotent_replay": True})
                await session.candidates.persist(snapshot)
                await session.retain(owner, request.idempotency_key, digest, response)
                return response
        except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
            raise StrategyCandidateIncompatible(str(exc)) from exc

    @staticmethod
    def _check_selection(candidate_id, snapshot, comparison) -> None:
        resolved = resolve_strategy_candidate_handoff(candidate_ref=candidate_id, artifact_store=snapshot)
        if not resolved.ok:
            raise StrategyCandidateIncompatible(str(resolved.errors[0]["message"]))
        candidate = resolved.data["candidate"]
        strategy = resolved.data["strategy_specification"]
        risks = resolved.data["risk_stack_specification"]["risk_managers"]
        inputs = comparison.inputs
        if (candidate["brief_ref"] != inputs.brief_handoff.model_dump(mode="json")
                or candidate["data_refs"] != [item.model_dump(mode="json") for item in comparison.data_refs]
                or strategy["implementation_validation_id"] != inputs.strategy.implementation_validation_id
                or strategy["parameters"] != inputs.strategy.parameters
                or len(risks) != len(inputs.risk_managers)
                or any(item["implementation_validation_id"] != selected.implementation_validation_id
                       or item["parameters"] != selected.parameters for item, selected in zip(risks, inputs.risk_managers, strict=True))):
            raise StrategyCandidateIncompatible("Candidate differs from its exact human-reviewed comparison")
