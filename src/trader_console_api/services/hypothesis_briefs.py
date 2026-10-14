"""Human-owned hypothesis authoring through canonical Research validation."""

from __future__ import annotations

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.governance import HypothesisBrief

from ..contracts import PageInfo, TraderPrincipal
from ..hypothesis_brief_contracts import (
    HypothesisBriefListResponse, HypothesisBriefRequest, HypothesisBriefResponse,
)
from ..repositories.database import ConsoleDatabaseUnavailable
from ..repositories.hypothesis_briefs import (
    HypothesisBriefConflict, HypothesisBriefEvidenceInvalid, HypothesisBriefNotFound,
    HypothesisBriefRepository,
)
from ..repositories.hypothesis_briefs_schema import HypothesisBriefStorageUnavailable

__all__ = [
    "ConsoleDatabaseUnavailable", "HypothesisBriefAuthorityError", "HypothesisBriefConflict",
    "HypothesisBriefEvidenceInvalid", "HypothesisBriefNotFound", "HypothesisBriefService",
    "HypothesisBriefStorageUnavailable", "HypothesisBriefValidationError",
]


class HypothesisBriefAuthorityError(RuntimeError):
    """Only an authenticated human may author or inspect private hypothesis briefs."""


class HypothesisBriefValidationError(RuntimeError):
    """The submitted scientific intent violates the canonical brief contract."""


class HypothesisBriefService:
    """Translate closed HTTP inputs to Research values without accepting actor claims."""

    def __init__(self, repository: HypothesisBriefRepository) -> None:
        """Bind the scope-owned persistence adapter."""
        self._repository = repository

    @staticmethod
    def _require_human(principal: TraderPrincipal) -> str:
        if not is_human_operator_principal(principal.principal_id):
            raise HypothesisBriefAuthorityError("Hypothesis authoring requires a human operator principal")
        return principal.principal_id

    async def create(self, request: HypothesisBriefRequest,
                     principal: TraderPrincipal) -> HypothesisBriefResponse:
        """Persist a first or successor revision with server-derived attribution."""
        owner = self._require_human(principal)
        payload = request.model_dump(mode="json", exclude_none=True)
        payload.update(artifact_type="hypothesis_card", requested_by=owner, actor=owner)
        try:
            brief = HypothesisBrief.from_dict(payload)
        except ValueError as exc:
            raise HypothesisBriefValidationError(str(exc)) from exc
        return await self._repository.persist(brief)

    async def get(self, brief_id: str, principal: TraderPrincipal,
                  revision: int | None = None) -> HypothesisBriefResponse:
        """Reopen the owner's latest or exact canonical brief revision."""
        owner = self._require_human(principal)
        return await self._repository.get(brief_id, owner, revision)

    async def list(self, principal: TraderPrincipal, *, limit: int,
                   offset: int) -> HypothesisBriefListResponse:
        """List bounded latest revisions within the authenticated owner and scope."""
        owner = self._require_human(principal)
        items, total = await self._repository.list(owner, limit, offset)
        return HypothesisBriefListResponse(
            items=tuple(items),
            page=PageInfo(limit=limit, offset=offset, total=total, has_more=offset + limit < total),
        )
