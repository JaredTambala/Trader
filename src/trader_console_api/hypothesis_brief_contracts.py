"""Closed human hypothesis HTTP contracts adapted to canonical Research values."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .contracts import NextDecisionArtifactReference, PageInfo

Text = Annotated[str, Field(min_length=1, max_length=4000)]
Label = Annotated[str, Field(min_length=1, max_length=200)]


class HypothesisScopeContract(BaseModel):
    """Transport projection of the Research-owned intended universe and window."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    universe: Text
    timeframe: Label
    start: Label
    end: Label
    asset_class: Label | None = None
    source_policy: Label | None = None
    symbols: tuple[Label, ...] = Field(default=(), max_length=20)
    excluded_symbols: tuple[Label, ...] = Field(default=(), max_length=20)


class HypothesisDataRequirementContract(BaseModel):
    """Bounded requirement for downstream Data, without claiming Data evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    symbols: tuple[Label, ...] = Field(min_length=1, max_length=20)
    asset_class: Label
    timeframe: Label
    start: Label
    end: Label
    source: Label | None = None


class HypothesisBriefRequest(BaseModel):
    """One explicit immutable revision; the server supplies human attribution.

    A stable client-generated brief ID and revision identify retries. Acceptance
    requires the explicit accepted status and never authorizes an experiment.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    brief_id: Label
    revision: int = Field(ge=1, strict=True)
    question: Text
    mechanism: Text
    falsifier: Text
    scope: HypothesisScopeContract
    data_requirements: tuple[HypothesisDataRequirementContract, ...] = Field(min_length=1, max_length=20)
    strategy_intent: Text
    risk_intent: Text
    expected_evidence: tuple[Text, ...] = Field(min_length=1, max_length=30)
    assumptions: tuple[Text, ...] = Field(min_length=1, max_length=30)
    decision_rules: dict[Label, Text] = Field(min_length=1, max_length=30)
    supersedes_id: Label | None = None
    status: Literal["draft", "proposed", "accepted"]


class HypothesisBriefRecord(HypothesisBriefRequest):
    """Canonical revision with immutable identity and authenticated attribution."""

    artifact_type: Literal["hypothesis_card"]
    artifact_id: Label
    requested_by: Label
    actor: Label


class HypothesisBriefHandoffContract(BaseModel):
    """Digest-pinned canonical handoff for the three registered downstream roles."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    brief_ref: NextDecisionArtifactReference
    brief_id: Label
    revision: int = Field(ge=1)
    target_roles: tuple[Literal["Data Agent", "Strategy Engineering Agent", "Evaluation Agent"], ...]
    decision_rules: dict[str, str]


class HypothesisBriefResponse(BaseModel):
    """Persisted revision and canonical handoff; no execution authority is implied."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    hypothesis_brief: HypothesisBriefRecord
    downstream_handoff: HypothesisBriefHandoffContract
    idempotent_replay: bool = False


class HypothesisBriefListResponse(BaseModel):
    """Bounded latest revisions belonging to the authenticated scope owner."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[HypothesisBriefResponse, ...]
    page: PageInfo
