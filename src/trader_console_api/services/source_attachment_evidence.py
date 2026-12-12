"""Combine exact uploaded PDF grants with the configured research corpus."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import zip_longest
from typing import Any

import psycopg

from trader_research.foundation import ApplicationResult, error_result, success_result
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.component_evidence import ComponentEvidenceService, ComponentSourcePin

from ..repositories.source_attachments import scoped_attachment_pins
from ..repositories.source_attachments_schema import select_attachment_knowledge


class AttachmentEvidence(ComponentEvidenceService):
    """Keep attached originals exploratory and retain the existing formal grant behavior."""

    def __init__(self, connection: psycopg.Connection[dict[str, Any]], *,
                 owner: str, scope: str, pins: tuple[ComponentSourcePin, ...],
                 library: ComponentEvidenceService | None) -> None:
        super().__init__(PostgresKnowledgeStore.from_connection(connection), requested_by=owner,
                         scope_id=scope, source_pins=pins, exploratory_book=True)
        self._connection = connection
        self._attachment_ids = frozenset(pin.source_id for pin in pins)
        self._library = library

    def _browse_collections(self) -> tuple[ComponentEvidenceService, ...]:
        """Enumerate the same active uploads and configured library available to this Coordinator."""
        return (self, self._library) if self._library is not None else (self,)

    def search(self, query: str, *, source_ids: Sequence[str] | None = None, top_k: int = 5) -> ApplicationResult:
        """Search current attachments and preserve scoped discovery in the configured corpus."""
        if not isinstance(query, str) or not 0 < len(query.strip()) <= 2000:
            return self._search_denied("Evidence query requires one to 2000 characters.")
        if type(top_k) is not int or not 1 <= top_k <= 8:
            return self._search_denied("Evidence search admits one to eight results.")
        if source_ids is not None and (not 1 <= len(source_ids) <= 16 or len(source_ids) != len(set(source_ids))):
            return self._search_denied("Select one to sixteen distinct permitted source identifiers.")
        static = None
        if source_ids is None:
            uploaded = super().search(query, top_k=top_k)
        else:
            pins = tuple(pin for source_id in source_ids for pin in scoped_attachment_pins(
                self._connection, self.requested_by, self.scope_id, source_id=source_id, current_only=True,
            ))
            dynamic = {pin.source_id for pin in pins}
            static = tuple(source_id for source_id in source_ids if source_id not in dynamic)
            if static and self._library is None:
                return self._search_denied("Source is outside the owner's selected corpus.")
            if not pins:
                assert self._library is not None
                return self._library.search(query, source_ids=static, top_k=top_k)
            uploaded = self._attached_sources(pins).search(query, top_k=top_k)
        if self._library is None or static == ():
            return uploaded
        configured = self._library.search(query, source_ids=static, top_k=top_k)
        if not uploaded.ok or not configured.ok:
            failed, other = (uploaded, configured) if not uploaded.ok else (configured, uploaded)
            if source_ids is not None or not other.ok:
                return failed
            return success_result(command=other.command, data=other.data, artifacts=other.artifacts,
                                  warnings=(*other.warnings, "One permitted source collection was unavailable."))
        a = uploaded.data["evidence_retrieval_report"]
        b = configured.data["evidence_retrieval_report"]
        # Independent retrieval scores are not directly comparable across stores.
        results = [item for pair in zip_longest(a["results"], b["results"]) for item in pair if item is not None]
        report = {
            **a, "filters": {
                **a["filters"], "source_ids": [*a["filters"]["source_ids"], *b["filters"]["source_ids"]],
            }, "results": results[:top_k], "retrieval_mode": b["retrieval_mode"],
            "embedding_calls": a["embedding_calls"] + b["embedding_calls"],
        }
        return success_result(command=uploaded.command,
                              data={**uploaded.data, "evidence_retrieval_report": report},
                              warnings=() if results else uploaded.warnings)

    def _attached_sources(self, pins: tuple[ComponentSourcePin, ...]) -> ComponentEvidenceService:
        return ComponentEvidenceService(self.store, requested_by=self.requested_by, scope_id=self.scope_id,
                                        source_pins=pins, exploratory_book=True)

    @staticmethod
    def _search_denied(message: str) -> ApplicationResult:
        return error_result(command="research_search_component_evidence",
                            code="component_evidence_unavailable", message=message)

    def read(self, source_id: str, chunk_ids: Sequence[str], *, max_chars_per_chunk: int = 4000) -> ApplicationResult:
        """Reopen an exact archived or current edition only for its original owner."""
        if source_id in self._attachment_ids:
            return super().read(source_id, chunk_ids, max_chars_per_chunk=max_chars_per_chunk)
        historical = scoped_attachment_pins(self._connection, self.requested_by, self.scope_id, source_id=source_id)
        if historical:
            return self._attached_sources(historical).read(source_id, chunk_ids, max_chars_per_chunk=max_chars_per_chunk)
        if self._library is not None:
            return self._library.read(source_id, chunk_ids, max_chars_per_chunk=max_chars_per_chunk)
        return super().read(source_id, chunk_ids, max_chars_per_chunk=max_chars_per_chunk)

    def verify_field(self, reference: str, *, kind: str, operation: str | None, field_path: str, value: Any) -> None:
        """Never turn an uploaded scholarly passage into formal verification authority."""
        if self._library is None:
            return super().verify_field(reference, kind=kind, operation=operation, field_path=field_path, value=value)
        self._library.verify_field(reference, kind=kind, operation=operation, field_path=field_path, value=value)


def attached_component_evidence(
    connection: psycopg.Connection[dict[str, Any]], *, owner: str, scope: str,
    library: ComponentEvidenceService | None,
) -> ComponentEvidenceService | None:
    """Resolve the same owner/scope on every tool operation before adding any upload."""
    pins = scoped_attachment_pins(connection, owner, scope)
    if not pins:
        return library
    select_attachment_knowledge(connection)
    return AttachmentEvidence(connection, owner=owner, scope=scope, pins=pins, library=library)
