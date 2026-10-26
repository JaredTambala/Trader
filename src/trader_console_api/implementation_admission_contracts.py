"""Human commands and source-free findings for maintained implementation admission."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .contracts import ImplementationLineage


class MaintainedImplementationProfile(BaseModel):
    """Current installed identity and actual retained admission findings.

    A lineage is present only after canonical passed admission. The complete
    validator report contains its real fixture results, blockers and warnings;
    source bodies and installed filesystem locations never leave the server.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    profile_id: str
    implementation_kind: Literal["strategy", "risk_manager"]
    catalogue_version: str
    name: str
    implementation_version_id: str
    implementation_version: str
    source_hash: str
    source_manifest_sha256: str
    status: Literal["unadmitted", "admitted", "blocked"]
    lineage: ImplementationLineage | None = None
    validation_report: dict[str, Any] | None = None
    blockers: tuple[str, ...] = ()


class MaintainedImplementationsResponse(BaseModel):
    """Finite server-maintained choices; discovery has no registration effects."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[MaintainedImplementationProfile, ...]


class ImplementationAdmissionRequest(BaseModel):
    """Explicitly validate exactly the installed version the human inspected."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9._:-]+$")
    catalogue_version: str = Field(min_length=1, max_length=100)
    expected_implementation_version_id: str = Field(min_length=1, max_length=200)
    expected_source_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class ImplementationAdmissionResponse(BaseModel):
    """Immutable owner-bound command receipt, with revalidated actual findings."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    admission_id: UUID
    profile: MaintainedImplementationProfile
    requested_by: str
    status: Literal["admitted", "blocked"]
    idempotent_replay: bool = False
