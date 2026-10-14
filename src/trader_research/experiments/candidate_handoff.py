"""Build a deterministic, lineage-complete strategy candidate handoff.

The handoff is the research-owned boundary between a revisioned hypothesis and
an inspectable strategy/risk candidate. It never grants execution authority and
never substitutes for controlled model qualification or human admission.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from trader_research.foundation import (
    ApplicationResult,
    ResearchArtifactNotFound,
    ResearchArtifactStore,
    ResearchArtifactStoreError,
    error_result,
    json_payload_hash,
    load_artifact_ref,
    stable_research_id,
    success_result,
)
from trader_research.foundation.artifacts import SCHEMA_VERSION, parse_research_artifact_uri
from trader_research.experiments.specifications.risk import load_passed_risk_stack_specification
from trader_research.experiments.specifications.strategy import load_passed_strategy_specification
from trader_research.governance import (
    DOMAIN_OWNER_BY_ARTIFACT_TYPE,
    HypothesisBriefHandoff,
    resolve_hypothesis_brief_handoff,
)
from trader_research.governance.artifacts import (
    RISK_STACK_SPECIFICATION,
    RISK_STACK_SPECIFICATION_VALIDATION_REPORT,
    STRATEGY_SPECIFICATION,
    STRATEGY_SPECIFICATION_VALIDATION_REPORT,
)
from trader_research.governance.handoffs import ArtifactReportRef


STRATEGY_CANDIDATE_HANDOFF = "strategy_candidate_handoff"
RESEARCH_CREATE_STRATEGY_CANDIDATE_HANDOFF = "research_create_strategy_candidate_handoff"
RESEARCH_RESOLVE_STRATEGY_CANDIDATE_HANDOFF = "research_resolve_strategy_candidate_handoff"


@dataclass(frozen=True)
class StrategyCandidateHandoff:
    """Immutable references and decisions for one admitted candidate."""

    candidate_id: str
    brief_ref: Mapping[str, Any]
    strategy_validation_ref: str
    risk_validation_ref: str
    catalogue_comparison: Mapping[str, Any]
    construction_decision: str
    next_decision: str
    data_refs: tuple[Mapping[str, Any], ...]
    status: str = "admitted"

    def __post_init__(self) -> None:
        """Validate the source-free handoff shape and explicit authority boundary."""
        if not self.candidate_id.strip():
            raise ValueError("candidate_id is required")
        if not self.strategy_validation_ref.strip() or not self.risk_validation_ref.strip():
            raise ValueError("strategy and risk validation references are required")
        if self.construction_decision not in {"exact_reuse", "bounded_adaptation", "new_authorship"}:
            raise ValueError("unsupported construction decision")
        if self.status != "admitted":
            raise ValueError("candidate handoff status must be admitted")
        if not self.next_decision.strip():
            raise ValueError("next decision is required")
        comparison = dict(self.catalogue_comparison)
        if not str(comparison.get("comparison_id") or "").strip():
            raise ValueError("catalogue comparison_id is required")
        if comparison.get("decision_authority") != "strategy_engineering_agent":
            raise ValueError("catalogue comparison authority is invalid")
        object.__setattr__(self, "brief_ref", dict(self.brief_ref))
        object.__setattr__(self, "catalogue_comparison", comparison)
        references = tuple(ArtifactReportRef.from_dict(item) for item in self.data_refs)
        if len(references) != 2 or {item.artifact_type for item in references} != {"dataset_manifest", "data_quality_report"}:
            raise ValueError("candidate requires one exact dataset manifest and quality report")
        if any(not item.metadata.get("payload_sha256") for item in references):
            raise ValueError("candidate Data references require pinned payload digests")
        object.__setattr__(self, "data_refs", tuple(item.to_dict() for item in references))

    def to_dict(self) -> dict[str, Any]:
        """Return the source-free JSON representation."""
        return {
            "artifact_type": STRATEGY_CANDIDATE_HANDOFF,
            "schema_version": SCHEMA_VERSION,
            "candidate_id": self.candidate_id,
            "brief_ref": dict(self.brief_ref),
            "strategy_validation_ref": self.strategy_validation_ref,
            "risk_validation_ref": self.risk_validation_ref,
            "catalogue_comparison": dict(self.catalogue_comparison),
            "construction_decision": self.construction_decision,
            "next_decision": self.next_decision,
            "status": self.status,
            "data_refs": [dict(item) for item in self.data_refs],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StrategyCandidateHandoff":
        """Parse and validate one persisted handoff."""
        return cls(
            candidate_id=str(payload.get("candidate_id") or ""),
            brief_ref=_mapping(payload.get("brief_ref"), "brief_ref"),
            strategy_validation_ref=str(payload.get("strategy_validation_ref") or ""),
            risk_validation_ref=str(payload.get("risk_validation_ref") or ""),
            catalogue_comparison=_mapping(payload.get("catalogue_comparison"), "catalogue_comparison"),
            construction_decision=str(payload.get("construction_decision") or ""),
            next_decision=str(payload.get("next_decision") or ""),
            status=str(payload.get("status") or ""),
            data_refs=tuple(payload.get("data_refs") or ()),
        )


def create_strategy_candidate_handoff(
    *,
    brief_handoff: HypothesisBriefHandoff | Mapping[str, Any],
    catalogue_comparison: Mapping[str, Any],
    construction_decision: str,
    strategy_validation_ref: str,
    risk_validation_ref: str,
    next_decision: str,
    data_refs: Sequence[Mapping[str, Any]],
    artifact_store: ResearchArtifactStore | None,
) -> ApplicationResult:
    """Persist a candidate only when every upstream artifact is passed and exact."""
    command = RESEARCH_CREATE_STRATEGY_CANDIDATE_HANDOFF
    if artifact_store is None:
        return error_result(command=command, code="research_artifact_store_required", message="A ResearchArtifactStore is required.")
    try:
        parsed_handoff = brief_handoff if isinstance(brief_handoff, HypothesisBriefHandoff) else HypothesisBriefHandoff.from_dict(brief_handoff)
        brief_result = resolve_hypothesis_brief_handoff(
            handoff=parsed_handoff,
            recipient="Strategy Engineering Agent",
            artifact_store=artifact_store,
        )
        if not brief_result.ok:
            raise ValueError(str(brief_result.errors[0].get("message") or "hypothesis handoff is unavailable"))
        comparison = dict(catalogue_comparison)
        if construction_decision == "exact_reuse" and comparison.get("direct_reuse_eligible") is not True:
            raise ValueError("exact reuse requires a directly reusable catalogue comparison")
        strategy_report = _passed_validation(artifact_store, strategy_validation_ref, STRATEGY_SPECIFICATION_VALIDATION_REPORT, STRATEGY_SPECIFICATION)
        risk_report = _passed_validation(artifact_store, risk_validation_ref, RISK_STACK_SPECIFICATION_VALIDATION_REPORT, RISK_STACK_SPECIFICATION)
        normalized_data_refs = tuple(ArtifactReportRef.from_dict(item).to_dict() for item in data_refs)
        _validate_data_refs(artifact_store, normalized_data_refs)
        candidate_id = stable_research_id("strategy_candidate_handoff", {
            "brief_ref": parsed_handoff.to_dict(),
            "catalogue_comparison": comparison,
            "construction_decision": construction_decision,
            "strategy_validation_ref": strategy_report["validation_id"],
            "risk_validation_ref": risk_report["validation_id"],
            "next_decision": next_decision,
            "data_refs": list(normalized_data_refs),
        })
        candidate = StrategyCandidateHandoff(
            candidate_id=candidate_id,
            brief_ref=parsed_handoff.to_dict(),
            strategy_validation_ref=str(strategy_report["validation_id"]),
            risk_validation_ref=str(risk_report["validation_id"]),
            catalogue_comparison=comparison,
            construction_decision=construction_decision,
            next_decision=next_decision,
            data_refs=normalized_data_refs,
        )
        payload = candidate.to_dict()
        try:
            existing = artifact_store.load_artifact_record(STRATEGY_CANDIDATE_HANDOFF, candidate_id)
        except ResearchArtifactNotFound:
            existing = None
        if existing is not None and dict(existing.payload) != payload:
            raise ValueError("candidate handoff revision conflicts with existing identity")
        record = existing or artifact_store.save_artifact(
            artifact_type=STRATEGY_CANDIDATE_HANDOFF,
            artifact_id=candidate_id,
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[STRATEGY_CANDIDATE_HANDOFF],
            producer_tool=command,
            payload=payload,
            status="admitted",
            source_hash=json_payload_hash(payload),
            metadata={"brief_id": parsed_handoff.brief_id, "brief_revision": parsed_handoff.revision},
        )
    except (ValueError, ResearchArtifactStoreError) as exc:
        return error_result(command=command, code="strategy_candidate_handoff_failed", message=str(exc))
    return success_result(
        command=command,
        data={"candidate": payload, "idempotent_replay": existing is not None},
        artifacts={"strategy_candidate_handoff": record.reference().to_dict()},
    )


def resolve_strategy_candidate_handoff(
    *, candidate_ref: str,
    artifact_store: ResearchArtifactStore | None,
) -> ApplicationResult:
    """Re-read and revalidate every lineage edge of one candidate handoff."""
    command = RESEARCH_RESOLVE_STRATEGY_CANDIDATE_HANDOFF
    if artifact_store is None:
        return error_result(command=command, code="research_artifact_store_required", message="A ResearchArtifactStore is required.")
    try:
        payload = load_artifact_ref(artifact_store, STRATEGY_CANDIDATE_HANDOFF, candidate_ref)
        candidate = StrategyCandidateHandoff.from_dict(payload)
        if candidate.to_dict() != dict(payload):
            raise ValueError("candidate payload differs from the canonical handoff shape")
        requested_id = parse_research_artifact_uri(candidate_ref)[1] if candidate_ref.startswith("research://") else candidate_ref
        if candidate.candidate_id != requested_id:
            raise ValueError("candidate reference does not match the persisted identity")
        _validate_data_refs(artifact_store, candidate.data_refs)
        brief_result = resolve_hypothesis_brief_handoff(
            handoff=candidate.brief_ref,
            recipient="Strategy Engineering Agent",
            artifact_store=artifact_store,
        )
        if not brief_result.ok:
            raise ValueError("candidate hypothesis lineage is no longer resolvable")
        identity = {key: value for key, value in candidate.to_dict().items()
                    if key not in {"artifact_type", "schema_version", "candidate_id", "status"}}
        if stable_research_id(STRATEGY_CANDIDATE_HANDOFF, identity) != candidate.candidate_id:
            raise ValueError("candidate identity does not match canonical content")
        strategy, strategy_report = load_passed_strategy_specification(artifact_store, candidate.strategy_validation_ref)
        risk, risk_report = load_passed_risk_stack_specification(artifact_store, candidate.risk_validation_ref)
        comparison = candidate.catalogue_comparison
        if candidate.construction_decision == "exact_reuse" and comparison.get("direct_reuse_eligible") is not True:
            raise ValueError("exact reuse requires a directly reusable catalogue comparison")
        for field, expected in (("implementation_version_id", strategy["implementation_version_id"]),
                                ("validation_ref", strategy["implementation_validation_id"])):
            actual = comparison.get(field)
            if field == "validation_ref" and isinstance(actual, str) and actual.startswith("research://"):
                ref_kind, actual = parse_research_artifact_uri(actual)
                if ref_kind != "implementation_validation_report":
                    raise ValueError("catalogue comparison validation type is incompatible")
            if field in comparison and actual != expected:
                raise ValueError(f"catalogue comparison {field} does not match candidate strategy")
        record = artifact_store.load_artifact_record(STRATEGY_CANDIDATE_HANDOFF, candidate.candidate_id)
        if dict(record.payload) != dict(payload) or record.source_hash != json_payload_hash(payload):
            raise ValueError("candidate record payload or source hash drifted")
    except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
        return error_result(command=command, code="strategy_candidate_handoff_resolution_failed", message=str(exc))
    return success_result(command=command, data={
        "candidate": candidate.to_dict(), "hypothesis_brief": brief_result.data["hypothesis_brief"],
        "strategy_specification": dict(strategy), "strategy_validation_report": dict(strategy_report),
        "risk_stack_specification": dict(risk), "risk_validation_report": dict(risk_report),
    }, artifacts={"strategy_candidate_handoff": record.reference().to_dict()})


def _passed_validation(
    store: ResearchArtifactStore,
    ref: str,
    report_type: str,
    specification_type: str,
) -> Mapping[str, Any]:
    if specification_type == STRATEGY_SPECIFICATION:
        specification, report = load_passed_strategy_specification(store, ref)
    else:
        specification, report = load_passed_risk_stack_specification(store, ref)
    if specification.get("artifact_type") != specification_type or report.get("artifact_type") != report_type:
        raise ValueError("candidate validation points to an incompatible specification")
    return report


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be an object")
    return dict(value)


def _validate_data_refs(store: ResearchArtifactStore, references: Sequence[Mapping[str, Any]]) -> None:
    """Reopen the exact manifest and quality payloads without inferring readiness."""
    if len(references) != 2 or {item.get("artifact_type") for item in references} != {"dataset_manifest", "data_quality_report"}:
        raise ValueError("candidate requires exact manifest and quality evidence")
    for raw in references:
        reference = ArtifactReportRef.from_dict(raw)
        record = store.load_artifact_record(reference.artifact_type, reference.artifact_id)
        if (record.domain_owner != reference.domain_owner or record.uri != reference.uri
                or record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[reference.artifact_type]
                or reference.metadata.get("payload_sha256") != json_payload_hash(record.payload)
                or reference.metadata.get("source_hash") != record.source_hash):
            raise ValueError("candidate Data evidence identity or digest drifted")
