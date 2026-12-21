"""Admit and index a local PDF through the maintained knowledge services."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from hashlib import sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import stable_research_id
from trader_research.knowledge.component_evidence import ComponentSourcePin, component_generation_digest
from trader_research.knowledge.embeddings import EmbeddingConfigurationError, EmbeddingProvider
from trader_research.knowledge.ingestion import ingest_documents
from trader_research.knowledge.sources import register_source
from trader_research.knowledge.store import KnowledgeStoreError

from ..contracts import TraderPrincipal
from ..diagnostics import emit
from ..repositories.source_attachments import AttachmentWork, SourceAttachmentRepository
from ..repositories.source_documents import read_regular_file
from ..source_attachment_contracts import (
    MAX_ATTACHMENT_BYTES, SourceAttachment, SourceAttachmentAuthorityError, SourceAttachmentConflict, SourceAttachmentInspection, SourceAttachmentMediaError,
    SourceAttachments, SourceAttachmentsUnavailable, SourceAttachmentTooLarge, SourceImportReadiness,
)


def _owner(principal: TraderPrincipal) -> str:
    if not is_human_operator_principal(principal.principal_id):
        raise SourceAttachmentAuthorityError("Source attachments require an authenticated human researcher.")
    return principal.principal_id


def _materialize(root: Path, work: AttachmentWork) -> Path:
    """Materialize a checksum-bound original for the path-based registration API."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = root / f"{work.state.attachment_id}-{work.state.content_sha256}.pdf"
    if sha256(work.data).hexdigest() != work.state.content_sha256:
        raise ValueError("The retained attachment bytes do not match their digest.")
    with NamedTemporaryFile(dir=root, prefix=".pending-pdf-", delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(work.data)
            pending.flush()
            os.fsync(pending.fileno())
            try:
                os.link(temporary, target)
            except FileExistsError:
                pass
        finally:
            temporary.unlink(missing_ok=True)
    if sha256(read_regular_file(target, MAX_ATTACHMENT_BYTES)).hexdigest() != work.state.content_sha256:
        raise ValueError("The saved attachment original differs from its digest.")
    return target


class SourceAttachmentService:
    """Coordinate durable attachment commands and grant access only after indexing."""

    def __init__(self, repository: SourceAttachmentRepository, root: Path,
                 embedding_provider: Callable[[], EmbeddingProvider]) -> None:
        self._repository = repository
        self._root = root.resolve()
        self._embedding_provider = embedding_provider

    def readiness(self, principal: TraderPrincipal) -> SourceImportReadiness:
        """Check local permissions and provider construction without writing or embedding."""
        _owner(principal)
        location = self._root
        try:
            while not location.exists() and location != location.parent:
                location = location.parent
            writable = location.is_dir() and os.access(location, os.W_OK | os.X_OK)
        except OSError:
            writable = False
        try:
            provider = self._embedding_provider()
            configured = bool(provider.provider.strip() and provider.model.strip())
        except EmbeddingConfigurationError:
            configured = False
        return SourceImportReadiness(originals_writable=writable, embeddings_configured=configured)

    async def submit(self, principal: TraderPrincipal, *, operation_key: str, title: str, data: bytes,
                     replaces: str | None) -> SourceAttachment:
        """Store the admitted bytes and replay a stable operation key."""
        owner = _owner(principal)
        title = title.strip()
        if not title:
            raise ValueError("Provide a title for the source.")
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise SourceAttachmentTooLarge("PDF attachments are capped at 32 MiB.")
        if not data.startswith(b"%PDF-"):
            raise SourceAttachmentMediaError("Upload an exact PDF document.")
        identity = stable_research_id("source_attachment", {
            "principal": owner, "scope": self._repository.scope_id, "operation_key": operation_key,
        })
        return await asyncio.to_thread(self._repository.submit, owner, identity, title=title,
                                       digest=sha256(data).hexdigest(), data=data, replaces=replaces)

    async def retry(self, principal: TraderPrincipal, attachment_id: str) -> SourceAttachment:
        """Request recovery in the authenticated researcher's scope."""
        return await asyncio.to_thread(self._repository.retry, _owner(principal), attachment_id)

    async def inspect(self, principal: TraderPrincipal, attachment_id: str) -> SourceAttachmentInspection:
        """Read the receipt and page extraction evidence for this owner."""
        return await asyncio.to_thread(self._repository.inspect, _owner(principal), attachment_id)

    async def original(self, principal: TraderPrincipal, attachment_id: str) -> bytes:
        """Reopen the exact original even when indexing failed or a successor exists."""
        return await asyncio.to_thread(self._repository.original, _owner(principal), attachment_id)

    async def list(self, principal: TraderPrincipal, *, query: str, offset: int, limit: int,
                   source_id: str | None = None) -> SourceAttachments:
        """Find historical and current attachments by title without revealing other owners."""
        return await asyncio.to_thread(self._repository.list, _owner(principal), query=query.strip(),
                                       offset=offset, limit=limit, source_id=source_id)

    def index(self, principal: TraderPrincipal, attachment_id: str) -> None:
        """Process one queued edition while holding its indexing lease."""
        owner = _owner(principal)
        try:
            with self._repository.claim(owner, attachment_id) as work:
                if work is not None:
                    self._index_claimed(owner, work)
        except SourceAttachmentsUnavailable:
            # A lost store connection leaves the durable command recoverable
            # when the owner's explicit retry reacquires the lease.
            emit("console.attachment.status_unconfirmed", "Could not confirm the attachment status update",
                 level="WARNING")

    def _index_claimed(self, owner: str, work: AttachmentWork) -> None:
        try:
            path = _materialize(self._root, work)
        except (OSError, ValueError):
            self._repository.fail(owner, work, "original_unavailable", "The retained PDF could not be reopened.")
            return
        try:
            store = work.open_index()
        except KnowledgeStoreError:
            self._repository.fail(owner, work, "indexing_unavailable", "The private attachment index is not installed.")
            return
        registered = register_source(
            artifact_root=self._root, path=path, title=work.state.title, source_type="method_textbook",
            access_policy="private_console_attachment", allowed_roots=(self._root,), knowledge_store=store,
        )
        if not registered.ok:
            self._repository.fail(owner, work, "registration_failed", "The local knowledge store could not register this PDF.")
            return
        source = registered.data["knowledge_source_manifest"]
        if source["file_hash"] != work.state.content_sha256:
            self._repository.fail(owner, work, "original_unavailable", "The retained PDF digest no longer matches.")
            return
        try:
            chunks = store.load_chunks(source["source_id"])
            if not chunks:
                provider = self._embedding_provider()
                indexed = ingest_documents(artifact_root=self._root, source_ids=(source["source_id"],),
                                           embedding_provider=provider, knowledge_store=store)
                if not indexed.ok:
                    code = indexed.errors[0]["code"]
                    if code in {"ingestion_error", "ingestion_blocked"}:
                        self._repository.fail(owner, work, "unreadable_pdf", "No searchable text could be extracted from this PDF.")
                    else:
                        self._repository.fail(owner, work, "indexing_failed", "The PDF could not be indexed. Retry this edition.")
                    return
                chunks = store.load_chunks(source["source_id"])
            if not 1 <= len(chunks) <= 8192:
                self._repository.fail(owner, work, "source_size_unsupported", "This PDF exceeds the searchable edition limit.")
                return
            pin = ComponentSourcePin(source["source_id"], source["file_hash"], component_generation_digest(chunks))
            self._repository.finish(owner, work, pin)
        except EmbeddingConfigurationError:
            self._repository.fail(owner, work, "embedding_unavailable", "Configure the embedding provider and model for the Console API, then retry this edition.")
        except ImportError:
            self._repository.fail(owner, work, "pdf_reader_unavailable", "The configured PDF reader is unavailable.")
        except SourceAttachmentConflict as exc:
            self._repository.fail(owner, work, "replacement_conflict", str(exc))
        except KnowledgeStoreError:
            self._repository.fail(owner, work, "indexing_failed", "The PDF could not be indexed. Retry this edition.")
