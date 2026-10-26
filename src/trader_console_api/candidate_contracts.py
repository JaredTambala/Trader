"""Source-free, exact candidate evidence exposed to its human owner."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .contracts import ImplementationLineage, NextDecisionArtifactReference, PageInfo
from .data_scope_contracts import BacktestDataScopeHandoff
from .hypothesis_brief_contracts import HypothesisBriefHandoffContract

Identity = Annotated[str, Field(min_length=1, max_length=200)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class CandidateArtifactEvidence(BaseModel):
    """One canonical artifact identity, digest and bounded public payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_type: str
    artifact_id: str
    uri: str
    domain_owner: str
    payload_sha256: str
    source_hash: str | None = None
    payload: dict[str, Any]


class StrategyCandidateResponse(BaseModel):
    """Verified candidate lineage without execution or promotion authority."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    candidate_id: str
    status: Literal["admitted"]
    candidate: CandidateArtifactEvidence
    brief: CandidateArtifactEvidence
    data_evidence: tuple[CandidateArtifactEvidence, ...] = Field(min_length=2, max_length=2)
    strategy_specification: CandidateArtifactEvidence
    strategy_validation: CandidateArtifactEvidence
    risk_stack_specification: CandidateArtifactEvidence
    risk_validation: CandidateArtifactEvidence
    implementations: tuple[CandidateArtifactEvidence, ...] = Field(min_length=1, max_length=33)
    implementation_validations: tuple[CandidateArtifactEvidence, ...] = Field(min_length=1, max_length=33)
    catalogue_comparison: dict[str, Any]
    construction_decision: Literal["exact_reuse", "bounded_adaptation", "new_authorship"]
    next_decision: str
    blockers: tuple[str, ...] = ()
    execution_authorized: Literal[False] = False
    limitations: tuple[str, ...] = (
        "Implementation admission is not experimental evidence or permission to execute",
        "Candidate creation, protocol approval and execution require separate commands",
    )


class CandidateImplementationSelection(BaseModel):
    """An exact admitted version and report, with both displayed payloads pinned."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    implementation_version_id: Identity
    implementation_validation_id: Identity
    source_hash: Digest
    implementation_payload_sha256: Digest
    validation_payload_sha256: Digest
    parameters: dict[str, Any] = Field(default_factory=dict, max_length=50)


class CandidateImplementationOption(BaseModel):
    """Source-free discovery result; unavailable admission has no selectable identity."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    implementation_version_id: Identity
    name: str
    implementation_kind: Literal["strategy", "risk_manager"]
    status: Literal["admitted", "unavailable"]
    selection: CandidateImplementationSelection | None = None
    parameter_schema: dict[str, Any] = Field(default_factory=dict)
    lineage: ImplementationLineage | None = None
    execution_profile: str | None = None
    resource_bounds: dict[str, Any] = Field(default_factory=dict)
    capabilities: tuple[str, ...] = ()
    runtime_contract: str | None = None
    portfolio_mode: str | None = None
    blockers: tuple[str, ...] = ()


class CandidateImplementationsResponse(BaseModel):
    """A bounded page of exact versions with honest admission availability."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[CandidateImplementationOption, ...]
    page: PageInfo


class CandidateCompatibilityRequirements(BaseModel):
    """Human-declared build requirements; missing requirements remain unknown."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    portfolio_mode: str | None = Field(default=None, max_length=200)
    required_capabilities: tuple[Identity, ...] = Field(default=(), max_length=30)


class CandidateComparisonRequest(BaseModel):
    """Reviewed intent, Data and exact implementation choices to compare and retain."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    brief_handoff: HypothesisBriefHandoffContract
    data_scope: BacktestDataScopeHandoff
    strategy: CandidateImplementationSelection
    risk_managers: tuple[CandidateImplementationSelection, ...] = Field(min_length=1, max_length=32)
    requirements: CandidateCompatibilityRequirements
    risk_requirements: tuple[CandidateCompatibilityRequirements, ...] = Field(min_length=1, max_length=32)


class CandidateComparisonResponse(BaseModel):
    """Immutable comparison and exact inputs for one later human candidate command."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    comparison_id: Identity
    payload_sha256: Digest
    inputs: CandidateComparisonRequest
    data_refs: tuple[NextDecisionArtifactReference, ...] = Field(min_length=2, max_length=2)
    comparison: dict[str, Any]
    risk_comparisons: tuple[dict[str, Any], ...]
    eligible: bool
    blockers: tuple[str, ...] = ()
    limitations: tuple[str, ...] = (
        "Compatibility checks declared fields; it does not establish semantic equivalence or efficacy",
        "This authoring path requires one exact Data requirement and existing independently admitted versions",
        "Candidate creation uses exact reuse; source generation and adaptation require separate admission",
    )


class CandidateCreateRequest(BaseModel):
    """Create only from an exact, owner-retained compatible comparison."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    comparison_id: Identity
    comparison_payload_sha256: Digest
    next_decision: str = Field(min_length=1, max_length=2000)


class CandidateCreateResponse(BaseModel):
    """The immutable canonical candidate and exact retry result."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    candidate: StrategyCandidateResponse
    idempotent_replay: bool
