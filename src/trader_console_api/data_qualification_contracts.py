"""Bounded human commands over existing data and their retained evidence receipts."""

from datetime import UTC, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from .data_scope_contracts import BacktestDataScopeHandoff, SavedDataScope


class EquityQualificationPolicy(BaseModel):
    """Optional study-specific session and decision-window eligibility requirements."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_clock: time = time(11, 30)
    history_minutes: int = Field(default=60, ge=1, le=390)
    maximum_age_seconds: int = Field(default=60, ge=0, le=86400)
    normal_sessions_only: bool = True
    require_positive_volume: bool = True

    @field_validator("decision_clock")
    @classmethod
    def exact_local_minute(cls, value: time) -> time:
        """Reject ambiguous or sub-minute New York decision clocks."""
        if value.tzinfo or value.second or value.microsecond:
            raise ValueError("Decision clock must be an exact New York minute")
        return value


class DataQualificationRequest(BaseModel):
    """Exact existing-data selection; actor, source facts and evidence are server-owned."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=120)
    asset_class: Literal["stock", "crypto"]
    symbols: tuple[str, ...] = Field(min_length=1, max_length=20)
    timeframe: str = Field(min_length=1, max_length=32)
    start: datetime
    end: datetime
    provider: str = Field(min_length=1, max_length=100)
    source: str | None = Field(default=None, max_length=100)
    equity_snapshot_id: str | None = Field(default=None, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=200)
    equity_policy: EquityQualificationPolicy | None = None
    accept_extended_hours: bool = False

    @field_validator("symbols")
    @classmethod
    def canonical_symbols(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Canonicalize the selected cohort before identity or storage."""
        return tuple(sorted({symbol.strip().upper() for symbol in value if symbol.strip()}))

    @field_validator("start", "end")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        """Require explicit UTC-convertible window boundaries."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Qualification timestamps must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def bounded_selection(self) -> "DataQualificationRequest":
        """Reject empty/reversed/overlong selections and incompatible capture requests."""
        if not self.symbols or self.start >= self.end:
            raise ValueError("Select symbols and an increasing UTC window")
        if (self.end - self.start).days > 1096:
            raise ValueError("Qualification supports at most three years per selected window")
        if self.equity_snapshot_id and self.asset_class != "stock":
            raise ValueError("Frozen equity snapshots require stock data")
        if self.equity_policy and not self.equity_snapshot_id:
            raise ValueError("Equity eligibility requires a frozen source-aware snapshot")
        return self


class DataQualificationResponse(BaseModel):
    """Persisted canonical Data evidence, exact saved scope and explicit readiness."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qualification_id: UUID
    scope_id: str
    owner: str
    status: Literal["qualified", "blocked", "stale"]
    idempotent_replay: bool = False
    saved_scope: SavedDataScope
    handoff: BacktestDataScopeHandoff
    manifest: dict[str, JsonValue]
    quality: dict[str, JsonValue]
    equity_quality: dict[str, JsonValue] | None = None
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    policy: EquityQualificationPolicy | None = None
    created_at: datetime


class FrozenEquitySnapshot(BaseModel):
    """Capture metadata for selection without transferring its bars to the browser."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_id: str
    row_count: int
    timeframe: str
    start: datetime
    end: datetime
    symbols: tuple[str, ...]
    source: dict[str, JsonValue]


class FrozenEquitySnapshotsResponse(BaseModel):
    """Bounded metadata page and server calendar availability."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[FrozenEquitySnapshot, ...]
    total: int
    limit: int
    offset: int
    calendar_id: str | None = None
    calendar_status: Literal["available", "unavailable"]


class DataQualificationJobError(BaseModel):
    """Actionable worker failure, distinct from a retained blocked Data finding."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    message: str
    retryable: bool = False


class DataQualificationJob(BaseModel):
    """Owner-bound durable progress; completed results retain the Data readiness outcome.

    Status reads report committed progress, not fresh source revalidation. Historical
    receipts project completed state without inventing execution timestamps or attempts.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    qualification_id: UUID
    scope_id: str
    owner: str
    status: Literal["queued", "running", "completed", "failed"]
    phase: Literal["queued", "reading_source", "verifying_source", "qualifying", "retaining", "completed", "failed"]
    attempt: int = Field(ge=0)
    created_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    finished_at: datetime | None = None
    processed_items: int | None = Field(default=None, ge=0)
    total_items: int | None = Field(default=None, ge=0)
    error: DataQualificationJobError | None = None
    result: DataQualificationResponse | None = None
    idempotent_replay: bool = False

    @model_validator(mode="after")
    def coherent_completion(self) -> "DataQualificationJob":
        """Reject corrupt lifecycle or foreign completion payloads at the persistence boundary."""
        if (self.status == "completed") != (self.result is not None):
            raise ValueError("Only completed qualification commands may carry a result, and completion requires it")
        if (self.status == "failed") != (self.error is not None):
            raise ValueError("Failed qualification commands require an error; other states cannot carry one")
        if self.result is not None and (self.result.qualification_id != self.qualification_id
                or self.result.owner != self.owner or self.result.scope_id != self.scope_id):
            raise ValueError("Qualification result identity, owner and scope must match the command")
        return self


class DataQualificationJobsResponse(BaseModel):
    """Bounded owner/scope recovery listing of admitted qualification commands."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[DataQualificationJob, ...]
    total: int
    limit: int
    offset: int
