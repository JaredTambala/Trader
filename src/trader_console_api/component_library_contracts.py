"""Bounded Library views of component definitions, check results and documentary sources."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from trader_research.foundation import ArtifactReference
from .contracts import PageInfo

ComponentKind = Literal["signal", "composite", "allocation"]
CheckStatus = Literal["unchecked", "passed", "blocked"]
HumanStatus = Literal["undecided", "adopted", "rejected"]
LibrarySort = Literal["newest", "name"]
ComponentEvidenceKind = Literal["component_formal_report", "component_reference_cases", "implementation_validation_report"]


class ComponentLibraryQuery(BaseModel):
    """Server-side filters; cursors bind every filter and the authenticated owner."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    search: str = Field(default="", max_length=200)
    kind: ComponentKind | None = None
    formal: CheckStatus | None = None
    technical: CheckStatus | None = None
    human: HumanStatus | None = None
    sort: LibrarySort = "newest"
    limit: int = Field(default=30, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=16000)


class ComponentLibraryItem(BaseModel):
    """An exact semantic version with independent check and human decision facts.

    These historical facts confer no execution authority or predictive claim.
    The latest technical attempt and latest human decision may concern different
    implementation versions; each carries its own exact evidence reference.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    definition_id: str
    lineage_root_id: str
    definition_ref: ArtifactReference
    name: str
    purpose: str
    kind: ComponentKind
    created_at: datetime
    formal: CheckStatus
    formal_report_ref: ArtifactReference | None = None
    technical: CheckStatus
    implementation_ref: ArtifactReference | None = None
    technical_report_ref: ArtifactReference | None = None
    human: HumanStatus
    human_receipt_id: str | None = None
    human_implementation_ref: ArtifactReference | None = None
    has_successor: bool
    scientific_status: Literal["unassessed"] = "unassessed"


class ComponentLibraryPage(BaseModel):
    """A stable keyset page; refresh without a cursor to include later commits."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[ComponentLibraryItem, ...]
    next_cursor: str | None


class NumericalExampleResult(BaseModel):
    """One worked meaning example calculated from a named proposal variant."""

    name: str
    inputs: dict[str, str | None]
    raw: str | None
    score: str | None
    status: Literal["available", "unavailable"]


class SignalCaller(BaseModel):
    """Compare the accepted operation with the adopted or latest checked entry point."""

    required: str
    recorded: str | None
    check: Literal["passed", "blocked"] | None


class ComponentLibraryDetail(BaseModel):
    """Canonical meaning and latest evidence, without source code or model traces."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    item: ComponentLibraryItem
    definition: dict[str, Any]
    signal_caller: SignalCaller | None = None
    independent_numerical_cases: bool = False
    numerical_examples: dict[str, list[NumericalExampleResult]] = Field(default_factory=dict)
    originating_conversation_id: str | None = Field(default=None, description=(
        "Owner-visible conversation for the adopted check or, before adoption, the latest check. "
        "Null when the retained evidence does not identify exactly one conversation."
    ))
    checked_workspace_id: str | None = Field(default=None, pattern=r"^coding_workspace_[a-zA-Z0-9_-]+$",
        description="Unique local candidate folder matching the selected implementation in that conversation.")
    formal_blockers: tuple[str, ...]
    technical_blockers: tuple[str, ...]


class ComponentEvidencePage(BaseModel):
    """An exact immutable check with complete canonical case rows, never source code."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    artifact_ref: ArtifactReference
    definition_ref: ArtifactReference
    metadata: dict[str, Any]
    cases: tuple[dict[str, Any], ...]
    page: PageInfo


class SourceCitation(BaseModel):
    """Inspection status of a cited edition. Availability makes no claim about interpretation."""

    citation_id: str
    title: str
    edition: str | None
    location: str
    status: Literal["available", "unavailable", "unverified"]
    reason: str | None
    note_index: int | None = None
    document_start: int | None = None


class SourceRule(BaseModel):
    """A material choice as recorded in the selected definition."""

    field: str
    value: Any
    origin: Literal["operator_specified", "trader_proposed", "source_supported", "unknown"]
    reference: str | None
    citations: list[SourceCitation]


class ComponentSourceCheck(BaseModel):
    """Recorded choices and documentary context, independent of implementation checks."""

    definition_id: str
    rules: list[SourceRule]
    notes: list[str]
    context: list[SourceCitation]


class SourcePassage(BaseModel):
    """Plain passage text and, for a PDF, one page rendered to a PNG."""

    definition_id: str
    citation_id: str
    format: Literal["pdf", "docx", "text"]
    text: str
    image_base64: str | None
    page_number: int | None = None
    page_count: int | None = None
