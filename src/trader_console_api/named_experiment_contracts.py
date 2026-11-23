"""Human-owned named experiment metadata; immutable inputs remain in definitions."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from .contracts import PageInfo


class NamedExperimentMetadata(BaseModel):
    """Editable experiment name and optional research question."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str = Field(min_length=1, max_length=120)
    question: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "question", mode="before")
    @classmethod
    def normalize_text(cls, value: object, info: ValidationInfo) -> object:
        """Trim surrounding whitespace; empty optional questions become absent."""
        if isinstance(value, str):
            value = value.strip()
            return None if info.field_name == "question" and not value else value
        return value


class NamedExperimentCreate(NamedExperimentMetadata):
    """Create one generated experiment identity or replay an exact creation request."""

    idempotency_key: str = Field(min_length=1, max_length=200)


class NamedExperimentEdit(NamedExperimentMetadata):
    """Replace editable metadata only if the supplied revision remains current."""

    expected_revision: int = Field(ge=1)


class NamedExperiment(NamedExperimentMetadata):
    """Scoped, authenticated owner metadata independent of each run's data scope."""

    experiment_id: UUID
    scope_id: str
    owner: str
    revision: int = Field(ge=1)
    idempotency_key: str
    created_at: datetime
    updated_at: datetime


class NamedExperimentsResponse(BaseModel):
    """Bounded owner-filtered page of named experiments."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[NamedExperiment, ...]
    page: PageInfo


class NamedExperimentNotFound(RuntimeError):
    """The experiment is absent or belongs to another owner or Console scope."""


class NamedExperimentConflict(RuntimeError):
    """An idempotency key changed intent or an edit used a stale revision."""


class NamedExperimentStorageUnavailable(RuntimeError):
    """Named experiment storage is absent or incompatible; install it explicitly."""
