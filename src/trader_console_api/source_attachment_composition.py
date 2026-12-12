"""Compose private attachment uploads and per-operation source readers."""

from typing import Any

import psycopg

from trader_research.knowledge.component_evidence import ComponentEvidenceService
from trader_research.knowledge.embeddings import build_embedding_provider_from_env

from .configuration import ConsoleApiSettings
from .repositories.source_attachments import AttachmentIndex, SourceAttachmentRepository
from .services.source_attachment_evidence import AttachmentEvidence
from .services.source_attachments import SourceAttachmentService


def build_source_attachment_service(settings: ConsoleApiSettings) -> SourceAttachmentService:
    """Bind the scoped journal, private originals and configured embedding provider for uploads."""
    root = settings.source_attachment_root
    if root is None:
        raise ValueError("Source attachments require a configured originals directory.")
    repository = SourceAttachmentRepository(settings.database_url.get_secret_value(), settings.scope.scope_id,
                                            max_connections=settings.pool_max_size)
    return SourceAttachmentService(repository, root, build_embedding_provider_from_env)


def attached_component_evidence(
    connection: psycopg.Connection[dict[str, Any]], *, owner: str, scope: str,
    library: ComponentEvidenceService | None,
) -> ComponentEvidenceService | None:
    """Include active attachments for this authenticated reader, retaining the configured library."""
    index = AttachmentIndex(connection, owner, scope)
    pins = index.pins()
    if not pins:
        return library
    return AttachmentEvidence(index, pins=pins, library=library)
