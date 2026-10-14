"""Human comparison and candidate construction through canonical Research services."""

from typing import Any

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.experiments import (
    create_risk_stack_specification, create_strategy_candidate_handoff, create_strategy_specification,
    validate_risk_stack_specification, validate_strategy_specification,
)
from trader_research.experiments.implementations import load_passed_implementation, validate_parameters
from trader_research.experiments.implementations.catalog import ImplementationComparisonRequest, compare_implementation
from trader_research.foundation import ApplicationResult, json_payload_hash, stable_research_id
from trader_research.governance import resolve_hypothesis_brief_handoff

from ..candidate_contracts import CandidateComparisonRequest, CandidateComparisonResponse, CandidateCreateRequest
from ..contracts import NextDecisionArtifactReference, TraderPrincipal
from ..repositories.candidate_authoring import CandidateAuthoringRepository, StagedCandidateArtifacts, comparison_digest
from ..repositories.strategy_candidates import StrategyCandidateAuthorityError, StrategyCandidateIncompatible


def _data(result: ApplicationResult) -> Any:
    if not result.ok:
        raise StrategyCandidateIncompatible(str(result.errors[0]["message"]))
    return result.data


def _comparison(request: CandidateComparisonRequest, snapshot: StagedCandidateArtifacts,
                owner: str, scope_id: str) -> CandidateComparisonResponse:
    _data(resolve_hypothesis_brief_handoff(handoff=request.brief_handoff.model_dump(mode="json"),
                                         recipient="Strategy Engineering Agent", artifact_store=snapshot))
    if len(request.risk_requirements) != len(request.risk_managers):
        raise StrategyCandidateIncompatible("Every risk manager requires its own declared compatibility requirements")
    comparisons = []
    blockers: list[str] = []
    selections = (request.strategy, *request.risk_managers)
    requirements = (request.requirements, *request.risk_requirements)
    for index, (selected, requirement) in enumerate(zip(selections, requirements, strict=True)):
        kind = "strategy" if index == 0 else "risk_manager"
        implementation, report = load_passed_implementation(snapshot, selected.implementation_validation_id, expected_kind=kind)
        if implementation.implementation_version_id != selected.implementation_version_id or implementation.source_hash != selected.source_hash:
            raise StrategyCandidateIncompatible("Selected implementation differs from its passed admission")
        parameter_blockers = validate_parameters(implementation.parameter_schema, selected.parameters)
        blockers.extend(f"{kind}[{index}]: {item}" for item in parameter_blockers)
        comparison = _data(compare_implementation(snapshot, ImplementationComparisonRequest(
            implementation_ref=selected.implementation_version_id,
            build_contract={"implementation_kind": kind, "runtime_contract": implementation.entrypoint["runtime_contract"],
                            **requirement.model_dump(mode="json")},
        )))
        # The catalogue may discover a different admission for the same version;
        # the human-selected exact report must remain the one being compared.
        expected_uri = snapshot.load_artifact_record("implementation_validation_report", report["validation_id"]).uri
        if comparison["validation_ref"] != expected_uri:
            raise StrategyCandidateIncompatible("Comparison admission differs from the selected exact report")
        comparisons.append(comparison)
        blockers.extend(f"{kind}[{index}] {field['field']}: {field['status']}" for field in comparison["fields"] if field["status"] != "match")
    data_refs = []
    for kind, identity in (("dataset_manifest", request.data_scope.manifest_artifact_id), ("data_quality_report", request.data_scope.quality_artifact_id)):
        record = snapshot.load_artifact_record(kind, identity)
        data_refs.append(NextDecisionArtifactReference.model_validate({"artifact_type": kind, "artifact_id": identity, "domain_owner": record.domain_owner,
                          "uri": record.uri, "metadata": {"payload_sha256": json_payload_hash(record.payload), "source_hash": record.source_hash}}))
    identity = stable_research_id("console_candidate_comparison", {
        "owner": owner, "scope_id": scope_id, "inputs": request.model_dump(mode="json"), "data_refs": [item.model_dump(mode="json") for item in data_refs],
        "comparisons": comparisons, "blockers": blockers,
    })
    response = CandidateComparisonResponse(
        comparison_id=identity, payload_sha256="0" * 64, inputs=request, data_refs=tuple(data_refs),
        comparison=comparisons[0], risk_comparisons=tuple(comparisons[1:]), eligible=not blockers,
        blockers=tuple(blockers),
    )
    return response.model_copy(update={"payload_sha256": comparison_digest(response)})


class CandidateAuthoringService:
    """Retain exact compatibility and create candidates only after human review."""

    def __init__(self, repository: CandidateAuthoringRepository) -> None:
        """Bind the scope-owned atomic persistence boundary."""
        self._repository = repository

    @staticmethod
    def _owner(principal: TraderPrincipal) -> str:
        if not is_human_operator_principal(principal.principal_id):
            raise StrategyCandidateAuthorityError("Candidate authoring requires a human operator principal")
        return principal.principal_id

    async def compare(self, request: CandidateComparisonRequest, principal: TraderPrincipal) -> CandidateComparisonResponse:
        """Retain complete comparison evidence without creating a candidate or a job."""
        owner = self._owner(principal)
        async with self._repository.session(write=True) as session:
            snapshot = await session.inputs(request, owner)
            response = _comparison(request, snapshot, owner, session.scope_id)
            await session.retain(response, owner)
            return response

    async def get_comparison(self, identity: str, principal: TraderPrincipal) -> CandidateComparisonResponse:
        """Reopen the exact retained comparison only while all its pinned evidence still matches."""
        owner = self._owner(principal)
        async with self._repository.session() as session:
            retained = await session.comparison(identity, owner)
            snapshot = await session.inputs(retained.inputs, owner)
            if _comparison(retained.inputs, snapshot, owner, session.scope_id) != retained:
                raise StrategyCandidateIncompatible("Retained comparison inputs or compatibility evidence changed")
            return retained

    async def create(self, request: CandidateCreateRequest, principal: TraderPrincipal) -> tuple[str, bool]:
        """Atomically publish specifications and a candidate from one reviewed comparison."""
        owner = self._owner(principal)
        async with self._repository.session(write=True) as session:
            retained = await session.comparison(request.comparison_id, owner)
            if retained.payload_sha256 != request.comparison_payload_sha256:
                raise StrategyCandidateIncompatible("Reviewed comparison digest does not match retained evidence")
            snapshot = await session.inputs(retained.inputs, owner)
            current = _comparison(retained.inputs, snapshot, owner, session.scope_id)
            if current != retained or not current.eligible:
                raise StrategyCandidateIncompatible("Comparison is stale or blocked: " + "; ".join(current.blockers))
            inputs = retained.inputs
            strategy = _data(create_strategy_specification(
                implementation_validation_ref=inputs.strategy.implementation_validation_id,
                parameters=inputs.strategy.parameters, portfolio_mode=str(inputs.requirements.portfolio_mode),
                artifact_store=snapshot,
            ))["strategy_specification"]
            strategy_report = _data(validate_strategy_specification(
                strategy_specification_id=strategy["strategy_specification_id"], artifact_store=snapshot,
            ))["strategy_specification_validation_report"]
            risk = _data(create_risk_stack_specification(
                risk_managers=[{"implementation_validation_ref": item.implementation_validation_id, "parameters": item.parameters} for item in inputs.risk_managers],
                artifact_store=snapshot,
            ))["risk_stack_specification"]
            risk_report = _data(validate_risk_stack_specification(risk_stack_specification_id=risk["risk_stack_specification_id"], artifact_store=snapshot))["risk_stack_specification_validation_report"]
            result = _data(create_strategy_candidate_handoff(
                brief_handoff=inputs.brief_handoff.model_dump(mode="json"), data_refs=[item.model_dump(mode="json") for item in retained.data_refs],
                catalogue_comparison={**retained.comparison, "human_review": {
                    "comparison_id": retained.comparison_id, "payload_sha256": retained.payload_sha256,
                }}, construction_decision="exact_reuse",
                strategy_validation_ref=strategy_report["validation_id"], risk_validation_ref=risk_report["validation_id"],
                next_decision=request.next_decision, artifact_store=snapshot,
            ))
            replay = await session.persist(snapshot)
            return result["candidate"]["candidate_id"], replay
