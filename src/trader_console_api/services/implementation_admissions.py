"""Explicit human admission over server-owned maintained implementation identities."""

import asyncio
from typing import Literal
from uuid import UUID, uuid4

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.experiments.implementations import (
    MAINTAINED_PROFILES, ImplementationVersion, load_passed_implementation, maintained_implementation,
    register_risk_manager_implementation, register_strategy_implementation,
    validate_risk_manager_implementation, validate_strategy_implementation,
)
from trader_research.foundation import ContextualResearchArtifactStore, InMemoryResearchArtifactStore, ResearchArtifactStoreError, json_payload_hash

from ..contracts import ImplementationLineage, ImplementationValidationReport, TraderPrincipal
from ..implementation_admission_contracts import (
    ImplementationAdmissionRequest, ImplementationAdmissionResponse,
    MaintainedImplementationProfile, MaintainedImplementationsResponse,
)
from ..contracts import ConsoleDatabaseUnavailable
from ..repositories.implementation_admissions_schema import ImplementationAdmissionStorageUnavailable
from ..repositories.implementation_admissions import (
    ImplementationAdmissionConflict, ImplementationAdmissionNotFound, ImplementationAdmissionRepository,
    ImplementationAdmissionSession,
)
from ..repositories.strategy_candidates import CandidateSnapshot


__all__ = ["ImplementationAdmissionService", "ImplementationAdmissionConflict", "ImplementationAdmissionNotFound",
           "ImplementationAdmissionAuthorityError", "ImplementationAdmissionStorageUnavailable", "ConsoleDatabaseUnavailable"]


class ImplementationAdmissionAuthorityError(ValueError):
    """Only an authenticated human may inspect or admit maintained code."""


def _human(principal: TraderPrincipal) -> str:
    if not is_human_operator_principal(principal.principal_id):
        raise ImplementationAdmissionAuthorityError("Maintained implementation admission requires a human operator")
    return principal.principal_id


def _profile(implementation: ImplementationVersion, snapshot: CandidateSnapshot,
             validation_id: str | None = None) -> MaintainedImplementationProfile:
    kind: Literal["strategy", "risk_manager"]
    if implementation.implementation_kind == "strategy":
        kind = "strategy"
    elif implementation.implementation_kind == "risk_manager":
        kind = "risk_manager"
    else:
        raise ValueError("Maintained profiles must be strategies or risk managers")
    metadata = implementation.metadata
    report = None
    lineage = None
    blockers: tuple[str, ...] = ()
    reports = snapshot.list_artifacts(artifact_type="implementation_validation_report")
    reports = tuple(row for row in reports if row.payload.get("implementation_version_id") == implementation.implementation_version_id
                    and (validation_id is None or row.artifact_id == validation_id))
    if reports:
        record = reports[-1]
        report = dict(record.payload)
        if report.get("status") == "passed":
            actual, canonical = load_passed_implementation(snapshot, record.artifact_id, expected_kind=implementation.implementation_kind)
            if actual.to_dict() != implementation.to_dict():
                raise ValueError("Retained implementation differs from current server-owned version")
            for source in (record, snapshot.load_artifact_record("implementation_version", implementation.implementation_version_id)):
                if (source.domain_owner != "Experiments" or source.source_hash != implementation.source_hash
                        or source.status != source.payload.get("status")):
                    raise ValueError("Implementation record provenance differs from canonical admission")
            lineage = ImplementationLineage(
                profile_id=metadata["profile_id"], implementation_version_id=implementation.implementation_version_id,
                implementation_kind=kind, implementation_name=implementation.name,
                implementation_version=implementation.version, source_hash=implementation.source_hash,
                implementation_validation_id=record.artifact_id, decision="exact_reuse",
                validation_report=ImplementationValidationReport.model_validate({key: canonical[key] for key in (
                    "validation_id", "implementation_version_id", "implementation_kind", "source_hash", "status", "valid", "blockers", "warnings",
                )}),
            )
        else:
            blockers = tuple(str(item) for item in report.get("blockers", ()))
    return MaintainedImplementationProfile(
        profile_id=metadata["profile_id"], implementation_kind=kind,
        catalogue_version=metadata["catalogue_version"], name=implementation.name,
        implementation_version_id=implementation.implementation_version_id, implementation_version=implementation.version,
        source_hash=implementation.source_hash, source_manifest_sha256=metadata["source_manifest_sha256"],
        status="admitted" if lineage else ("blocked" if report else "unadmitted"),
        lineage=lineage, validation_report=report, blockers=blockers,
    )


def _admit(implementation: ImplementationVersion, owner: str) -> InMemoryResearchArtifactStore:
    """Call canonical registration and validation; never synthesize report payloads."""
    store = InMemoryResearchArtifactStore()
    contextual = ContextualResearchArtifactStore(store, requested_by=owner, actor=owner)
    register = register_strategy_implementation if implementation.implementation_kind == "strategy" else register_risk_manager_implementation
    validate = validate_strategy_implementation if implementation.implementation_kind == "strategy" else validate_risk_manager_implementation
    result = register(
        name=implementation.name, version=implementation.version, source_code=implementation.source_code,
        factory_name=implementation.entrypoint["factory_name"], parameter_schema=implementation.parameter_schema,
        dependencies=implementation.dependencies, authoring_origin=implementation.authoring_origin,
        capabilities=implementation.capabilities, runtime_requirements=implementation.runtime_requirements,
        resource_bounds=implementation.resource_bounds, provenance_refs=implementation.provenance_refs,
        metadata=implementation.metadata, artifact_store=contextual,
    )
    if not result.ok:
        raise ValueError(str(result.errors))
    result = validate(implementation_version_id=implementation.implementation_version_id, artifact_store=contextual)
    if "implementation_validation_report" not in result.data:
        raise ValueError(str(result.errors))
    return store


class ImplementationAdmissionService:
    """Run a bounded explicit admission and retain exact owner-scoped replay identity."""

    def __init__(self, repository: ImplementationAdmissionRepository) -> None:
        self.repository = repository

    async def discover(self, principal: TraderPrincipal) -> MaintainedImplementationsResponse:
        """Expose finite current source identities and revalidated reports without writes."""
        _human(principal)
        implementations = await asyncio.to_thread(lambda: tuple(maintained_implementation(kind, profile) for kind, profile in MAINTAINED_PROFILES))
        async with self.repository.session() as session:
            snapshot = await session.snapshot(tuple(item.implementation_version_id for item in implementations))
        try:
            return await asyncio.to_thread(lambda: MaintainedImplementationsResponse(items=tuple(_profile(item, snapshot) for item in implementations)))
        except (ValueError, ResearchArtifactStoreError) as exc:
            raise ImplementationAdmissionConflict(str(exc)) from exc

    async def submit(self, kind: Literal["strategy", "risk_manager"], profile_id: str,
                     request: ImplementationAdmissionRequest, principal: TraderPrincipal) -> ImplementationAdmissionResponse:
        """Register and actually validate the exact inspected version, atomically and idempotently."""
        owner = _human(principal)
        implementation = await asyncio.to_thread(maintained_implementation, kind, profile_id)
        if (request.catalogue_version != implementation.metadata["catalogue_version"]
                or request.expected_implementation_version_id != implementation.implementation_version_id
                or request.expected_source_hash != implementation.source_hash):
            raise ImplementationAdmissionConflict("Installed maintained source changed; refresh before explicit admission")
        digest = json_payload_hash({"kind": kind, "profile_id": profile_id, **request.model_dump()})
        async with asyncio.timeout(30):
            async with self.repository.session(write=True) as session:
                await session.lock()
                prior = await session.receipt(owner, key=request.idempotency_key)
                if prior:
                    if prior[0] != digest:
                        raise ImplementationAdmissionConflict("Idempotency key already names a different admission request")
                    return (await self._reopen(session, prior[1])).model_copy(update={"idempotent_replay": True})
                store = await asyncio.to_thread(_admit, implementation, owner)
                await session.persist_artifacts(store)
                snapshot = await session.snapshot((implementation.implementation_version_id,))
                profile = await asyncio.to_thread(_profile, implementation, snapshot)
                response = ImplementationAdmissionResponse(admission_id=uuid4(), profile=profile,
                    requested_by=owner, status="admitted" if profile.lineage else "blocked")
                await session.retain(request, digest, response)
                return response

    async def get(self, identity: UUID, principal: TraderPrincipal) -> ImplementationAdmissionResponse:
        """Reopen only the human's exact receipt and fail on retained or installed drift."""
        owner = _human(principal)
        async with self.repository.session() as session:
            prior = await session.receipt(owner, identity=identity)
            if prior is None:
                raise ImplementationAdmissionNotFound("Implementation admission was not found for this owner and scope")
            return await self._reopen(session, prior[1])

    async def _reopen(self, session: ImplementationAdmissionSession,
                      response: ImplementationAdmissionResponse) -> ImplementationAdmissionResponse:
        selected = response.profile
        implementation = await asyncio.to_thread(maintained_implementation, selected.implementation_kind, selected.profile_id)
        if implementation.implementation_version_id != selected.implementation_version_id:
            raise ImplementationAdmissionConflict("Installed maintained source differs from retained admission; explicitly readmit current source")
        report = selected.validation_report
        if report is None:
            raise ImplementationAdmissionConflict("Retained admission has no actual validation report")
        snapshot = await session.snapshot((implementation.implementation_version_id,), str(report["validation_id"]))
        try:
            current = await asyncio.to_thread(_profile, implementation, snapshot, str(report["validation_id"]))
        except (ValueError, ResearchArtifactStoreError) as exc:
            raise ImplementationAdmissionConflict(str(exc)) from exc
        if current != selected:
            raise ImplementationAdmissionConflict("Retained admission findings differ from canonical research evidence")
        return response
