"""Authenticated Library reads without execution or human-decision side effects."""

import asyncio
from pathlib import Path

from pydantic import SecretStr
from trader_research.foundation import BookLink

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
from ..repositories.source_documents import book_context, document_context
from .component_sources import recorded_sources

__all__ = ["ComponentLibraryService", "ComponentLibraryAuthorityError", "ComponentLibraryInvalid",
           "ComponentLibraryNotFound", "ConsoleDatabaseUnavailable"]


class ComponentLibraryAuthorityError(RuntimeError):
    """Private Library evidence requires an authenticated human owner."""


class ComponentLibraryService:
    """Bind collection and exact-version reads to the authenticated principal."""

    def __init__(self, repository: ComponentLibraryRepository, *, source_review_path: Path | None = None,
                 corpus_path: Path | None = None, book_dsn: SecretStr | None = None,
                 attachment_dsn: SecretStr | None = None) -> None:
        """Use the application's configured scope and bounded query adapter."""
        self._repository = repository
        self._source_review_path = source_review_path
        self._corpus_path, self._book_dsn = corpus_path, book_dsn
        self._attachment_dsn = attachment_dsn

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

    async def adoption(self, principal: TraderPrincipal, definition_id: str, receipt_id: str) -> ComponentLibraryDetail:
        """Read the exact implementation and independent report selected by a scoped adoption."""
        return await self._repository.get(self._owner(principal), definition_id, adoption=receipt_id)

    async def sources(self, principal: TraderPrincipal, definition_id: str) -> ComponentSourceCheck:
        """Read recorded origins only after resolving an exact owner-visible revision."""
        review, _ = await self._read_sources(principal, definition_id)
        return review

    async def document(self, principal: TraderPrincipal, definition_id: str, citation_id: str) -> bytes:
        """Return the verified original only for an owned bookmark with a current book grant."""
        detail = await self.get(principal, definition_id)
        review = recorded_sources(detail.definition)
        data = await self._books(principal, detail, review, citation_id)
        if data is not None:
            return data
        if review.context:
            raise ComponentLibraryInvalid(review.context[0].reason)
        raise ComponentLibraryNotFound("No authorised document is available for this citation")

    async def _books(self, principal: TraderPrincipal, detail: ComponentLibraryDetail,
                     review: ComponentSourceCheck, citation_id: str | None) -> bytes | None:
        links = tuple(BookLink(**item) for item in detail.definition.get("book_links", ()))
        if not links:
            return None
        return await asyncio.to_thread(book_context, self._corpus_path, self._book_dsn,
            principal.principal_id, detail.definition["scope_id"], review, links, citation_id, self._attachment_dsn)

    async def passage(self, principal: TraderPrincipal, definition_id: str, citation_id: str) -> SourcePassage:
        """Open one passage only while the grant and exact edition still match."""
        review, passage = await self._read_sources(principal, definition_id, citation_id)
        if passage is not None:
            return passage
        for citation in [*review.context, *(c for r in review.rules for c in r.citations)]:
            if citation.citation_id == citation_id and citation.reason:
                raise ComponentLibraryInvalid(citation.reason)
        raise ComponentLibraryNotFound("No authorised passage is available for this revision")

    async def _read_sources(self, principal: TraderPrincipal, definition_id: str,
                            citation_id: str | None = None) -> tuple[ComponentSourceCheck, SourcePassage | None]:
        detail = await self.get(principal, definition_id)
        review = recorded_sources(detail.definition)
        if citation_id is None:
            await self._books(principal, detail, review, None)
        if any(rule.origin == "source_supported" for rule in review.rules):
            assertion = await self._repository.assertions(detail.definition, review, citation_id)
            if assertion is not None:
                return review, assertion
        try:
            passage = await asyncio.to_thread(document_context, self._source_review_path,
                                              principal.principal_id, detail.definition["scope_id"],
                                              review, citation_id)
        except (OSError, ValueError) as exc:
            raise ComponentLibraryInvalid("The local document review grant is unavailable or invalid") from exc
        return review, passage

    async def evidence(self, principal: TraderPrincipal, definition_id: str | None, artifact_type: ComponentEvidenceKind,
                       artifact_id: str, *, offset: int, limit: int) -> ComponentEvidencePage:
        """Inspect retained formal answers or actual checks without new worker effects."""
        try:
            return await self._repository.evidence(self._owner(principal), definition_id, artifact_type, artifact_id,
                                                   offset=offset, limit=limit)
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ComponentLibraryInvalid):
                raise
            raise ComponentLibraryInvalid("Retained component check is incompatible with the evidence contract") from exc
