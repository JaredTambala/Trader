"""Authenticated Library reads without execution or human-decision side effects."""

from trader.runtime.operator_control import is_human_operator_principal

from ..component_library_contracts import (
    ComponentEvidenceKind, ComponentEvidencePage, ComponentLibraryDetail, ComponentLibraryPage, ComponentLibraryQuery,
    ComponentSourceCheck, SourcePassage,
)
from ..contracts import TraderPrincipal
from ..repositories.component_library import (
    ComponentLibraryInvalid, ComponentLibraryNotFound, ComponentLibraryRepository,
)
from ..contracts import ConsoleDatabaseUnavailable
from .component_sources import recorded_sources

__all__ = ["ComponentLibraryService", "ComponentLibraryAuthorityError", "ComponentLibraryInvalid",
           "ComponentLibraryNotFound", "ConsoleDatabaseUnavailable"]


class ComponentLibraryAuthorityError(RuntimeError):
    """Private Library evidence requires an authenticated human owner."""


class ComponentLibraryService:
    """Bind collection and exact-version reads to the authenticated principal."""

    def __init__(self, repository: ComponentLibraryRepository) -> None:
        """Use the application's configured scope and bounded query adapter."""
        self._repository = repository

    @staticmethod
    def _owner(principal: TraderPrincipal) -> str:
        if not is_human_operator_principal(principal.principal_id):
            raise ComponentLibraryAuthorityError("Component Library requires a human operator")
        return principal.principal_id

    async def list(self, principal: TraderPrincipal, query: ComponentLibraryQuery, *,
                   history: str | None = None) -> ComponentLibraryPage:
        """Return one scoped page, optionally within an exact version's lineage."""
        return await self._repository.list(self._owner(principal), query, history=history)

    async def get(self, principal: TraderPrincipal, definition_id: str) -> ComponentLibraryDetail:
        """Reopen canonical meaning without claiming it is adopted or profitable."""
        return await self._repository.get(self._owner(principal), definition_id)

    async def sources(self, principal: TraderPrincipal, definition_id: str) -> ComponentSourceCheck:
        """Read recorded origins only after resolving an exact owner-visible revision."""
        detail = await self.get(principal, definition_id)
        return recorded_sources(detail.definition)

    async def passage(self, principal: TraderPrincipal, definition_id: str, citation_id: str) -> SourcePassage:
        """Refuse passage access without a verified local edition."""
        await self.get(principal, definition_id)
        raise ComponentLibraryNotFound("No authorised passage is available for this revision")

    async def evidence(self, principal: TraderPrincipal, definition_id: str, artifact_type: ComponentEvidenceKind,
                       artifact_id: str, *, offset: int, limit: int) -> ComponentEvidencePage:
        """Inspect retained formal answers or actual checks without new worker effects."""
        try:
            return await self._repository.evidence(self._owner(principal), definition_id, artifact_type, artifact_id,
                                                   offset=offset, limit=limit)
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ComponentLibraryInvalid):
                raise
            raise ComponentLibraryInvalid("Retained component check is incompatible with the evidence contract") from exc
