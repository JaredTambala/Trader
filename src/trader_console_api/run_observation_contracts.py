"""Ordinary human observations, separate from governed scientific decisions."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .contracts import BacktestExecutionRecord, PageInfo


class RunObservationCreate(BaseModel):
    """Append human prose only if the displayed execution/run identity still matches."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    observation: str = Field(min_length=1, max_length=5000)
    next_action: str | None = Field(default=None, max_length=2000)
    expected_run_id: str | None = Field(max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=200)

    @field_validator("observation", "next_action", "idempotency_key", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        """Normalize surrounding whitespace before validating required prose."""
        return value.strip() if isinstance(value, str) else value


class RunObservation(BaseModel):
    """One immutable owner observation with the execution's actual run identity at write."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    observation_id: UUID
    scope_id: str
    experiment_id: UUID
    execution_id: UUID
    run_id: str | None
    owner: str
    observation: str
    next_action: str | None
    idempotency_key: str
    created_at: datetime


class RunObservationsResponse(BaseModel):
    """Bounded notes and current command identity, including failures without published runs."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    execution: BacktestExecutionRecord
    items: tuple[RunObservation, ...]
    page: PageInfo


class RunObservationNotFound(RuntimeError):
    """No owner-authorized named execution matches the requested observation target."""


class RunObservationConflict(RuntimeError):
    """The command's run identity changed or an idempotency key changed prose."""


class RunObservationStorageUnavailable(RuntimeError):
    """Run observation storage is absent or incompatible; install it explicitly."""
