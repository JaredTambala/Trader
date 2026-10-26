"""Apply canonical candidate validation before exposing human inspection evidence."""

from typing import Literal

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.experiments.candidate_handoff import resolve_strategy_candidate_handoff
from trader_research.experiments.implementations import ImplementationVersion, load_passed_implementation
from trader_research.experiments.implementations.catalog import get_implementation
from trader_research.foundation import ResearchArtifactRecord, ResearchArtifactStoreError, json_payload_hash, parse_research_artifact_uri

from ..candidate_contracts import (
    CandidateArtifactEvidence, CandidateImplementationOption, CandidateImplementationSelection,
    CandidateImplementationsResponse, CandidateComparisonRequest, CandidateComparisonResponse,
    CandidateCreateRequest, CandidateCreateResponse, StrategyCandidateResponse,
)
from ..contracts import PageInfo, TraderPrincipal
from ..repositories.database import ConsoleDatabaseUnavailable as StrategyCandidateStorageUnavailable
from ..repositories.candidate_authoring import CandidateAuthoringRepository
from ..repositories.candidate_authoring_schema import CandidateAuthoringStorageUnavailable
from ..repositories.strategy_candidates import (
    StrategyCandidateAuthorityError,
    StrategyCandidateIncompatible,
    StrategyCandidateNotFound,
    StrategyCandidateRepository,
)
from .candidate_authoring import CandidateAuthoringService
from .registered_strategies import registered_lineage

__all__ = [
    "StrategyCandidateAuthorityError", "StrategyCandidateIncompatible", "StrategyCandidateNotFound",
    "StrategyCandidateService", "StrategyCandidateStorageUnavailable",
    "CandidateAuthoringStorageUnavailable",
]


def _evidence(record: ResearchArtifactRecord) -> CandidateArtifactEvidence:
    payload = dict(record.payload)
    if record.artifact_type == "implementation_version":
        canonical = ImplementationVersion.from_dict(record.payload).to_dict()
        if payload.get("policy") != canonical["policy"]:
            raise StrategyCandidateIncompatible("Candidate implementation authority policy differs from its canonical contract")
        fields = (
            "implementation_version_id", "implementation_kind", "name", "version", "source_hash",
            "entrypoint", "parameter_schema", "authoring_origin", "status", "policy",
        )
        if any(key not in payload for key in fields):
            raise StrategyCandidateIncompatible("Candidate implementation public evidence is incomplete")
        payload = {key: payload[key] for key in fields}
    return CandidateArtifactEvidence(
        artifact_type=record.artifact_type, artifact_id=record.artifact_id, uri=record.uri,
        domain_owner=record.domain_owner, payload_sha256=json_payload_hash(record.payload),
        source_hash=record.source_hash, payload=payload,
    )


class StrategyCandidateService:
    """Resolve exact source-free lineage without instantiating candidate code."""

    def __init__(self, repository: StrategyCandidateRepository,
                 authoring_repository: CandidateAuthoringRepository | None = None) -> None:
        """Bind the read-only canonical evidence repository."""
        self._repository = repository
        self._authoring = CandidateAuthoringService(authoring_repository) if authoring_repository is not None else None

    def _authoring_service(self) -> CandidateAuthoringService:
        if self._authoring is None:
            raise CandidateAuthoringStorageUnavailable("Candidate authoring is not configured")
        return self._authoring

    async def compare(self, request: CandidateComparisonRequest, principal: TraderPrincipal) -> CandidateComparisonResponse:
        """Retain the authenticated human's exact comparison without creating a candidate."""
        try:
            return await self._authoring_service().compare(request, principal)
        except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
            raise StrategyCandidateIncompatible(str(exc)) from exc

    async def get_comparison(self, identity: str, principal: TraderPrincipal) -> CandidateComparisonResponse:
        """Revalidate and reopen one owner-bound comparison."""
        try:
            return await self._authoring_service().get_comparison(identity, principal)
        except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
            raise StrategyCandidateIncompatible(str(exc)) from exc

    async def create(self, request: CandidateCreateRequest, principal: TraderPrincipal) -> CandidateCreateResponse:
        """Publish a canonical candidate, then reopen its exact full evidence for inspection."""
        try:
            identity, replay = await self._authoring_service().create(request, principal)
        except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
            raise StrategyCandidateIncompatible(str(exc)) from exc
        return CandidateCreateResponse(candidate=await self.get(identity, principal), idempotent_replay=replay)

    async def implementations(self, principal: TraderPrincipal, *, kind: Literal["strategy", "risk_manager"],
                              limit: int, offset: int) -> CandidateImplementationsResponse:
        """Expose bounded source-free choices after canonical admission revalidation."""
        if not is_human_operator_principal(principal.principal_id):
            raise StrategyCandidateAuthorityError("Implementation discovery requires a human operator principal")
        snapshot, identities, total = await self._repository.implementations(kind, limit, offset)
        items = []
        for identity in identities:
            try:
                result = get_implementation(snapshot, identity)
                if not result.ok:
                    raise ValueError(str(result.errors[0]["message"]))
                item = result.data["implementation"]
                if not item["direct_reuse_eligible"] or not item["validation_ref"]:
                    raise ValueError("No independent passed admission is available")
                _, validation_id = parse_research_artifact_uri(item["validation_ref"])
                implementation, validation = load_passed_implementation(snapshot, validation_id, expected_kind=kind)
                source = snapshot.load_artifact_record("implementation_version", identity)
                report = snapshot.load_artifact_record("implementation_validation_report", validation_id)
                if any(record.domain_owner != "Experiments" or record.status != record.payload.get("status")
                       or record.source_hash != record.payload.get("source_hash") for record in (source, report)):
                    raise ValueError("Implementation admission provenance differs from canonical evidence")
                _evidence(source)
                items.append(CandidateImplementationOption(
                    implementation_version_id=identity, name=implementation.name, implementation_kind=kind,
                    status="admitted", selection=CandidateImplementationSelection(
                        implementation_version_id=identity, implementation_validation_id=validation_id,
                        source_hash=implementation.source_hash, implementation_payload_sha256=json_payload_hash(source.payload),
                        validation_payload_sha256=json_payload_hash(report.payload),
                    ), parameter_schema=dict(implementation.parameter_schema), capabilities=implementation.capabilities,
                    runtime_contract=str(implementation.entrypoint["runtime_contract"]),
                    portfolio_mode=item["metadata"].get("portfolio_mode"),
                    lineage=registered_lineage(implementation, validation) if kind == "strategy" and implementation.runtime_requirements["execution_profile"] == "linux_bwrap" else None,
                    execution_profile=implementation.runtime_requirements["execution_profile"],
                    resource_bounds=dict(implementation.resource_bounds),
                ))
            except (ValueError, KeyError, TypeError, ResearchArtifactStoreError, StrategyCandidateIncompatible) as exc:
                items.append(CandidateImplementationOption(
                    implementation_version_id=identity, name=identity, implementation_kind=kind,
                    status="unavailable", blockers=(str(exc),),
                ))
        return CandidateImplementationsResponse(items=tuple(items), page=PageInfo(
            limit=limit, offset=offset, total=total, has_more=offset + limit < total,
        ))

    async def get(self, candidate_id: str, principal: TraderPrincipal) -> StrategyCandidateResponse:
        """Verify ownership, identity, specification and source lineage before projection."""
        if not is_human_operator_principal(principal.principal_id):
            raise StrategyCandidateAuthorityError("Candidate inspection requires a human operator principal")
        snapshot = await self._repository.get(candidate_id, principal.principal_id)
        result = resolve_strategy_candidate_handoff(candidate_ref=candidate_id, artifact_store=snapshot)
        if not result.ok:
            raise StrategyCandidateIncompatible(str(result.errors[0]["message"]))
        candidate = result.data["candidate"]

        def record(kind: str, identity: str) -> CandidateArtifactEvidence:
            return _evidence(snapshot.load_artifact_record(kind, identity))

        return StrategyCandidateResponse(
            candidate_id=candidate_id, status="admitted",
            candidate=record("strategy_candidate_handoff", candidate_id),
            brief=record("hypothesis_card", candidate["brief_ref"]["brief_ref"]["artifact_id"]),
            data_evidence=tuple(record(item["artifact_type"], item["artifact_id"]) for item in candidate["data_refs"]),
            strategy_specification=record("strategy_specification", result.data["strategy_specification"]["strategy_specification_id"]),
            strategy_validation=record("strategy_specification_validation_report", candidate["strategy_validation_ref"]),
            risk_stack_specification=record("risk_stack_specification", result.data["risk_stack_specification"]["risk_stack_specification_id"]),
            risk_validation=record("risk_stack_specification_validation_report", candidate["risk_validation_ref"]),
            implementations=tuple(_evidence(item) for item in snapshot.records.values() if item.artifact_type == "implementation_version"),
            implementation_validations=tuple(_evidence(item) for item in snapshot.records.values() if item.artifact_type == "implementation_validation_report"),
            catalogue_comparison=candidate["catalogue_comparison"], construction_decision=candidate["construction_decision"],
            next_decision=candidate["next_decision"],
        )
