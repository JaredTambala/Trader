"""Public status for one owner-scoped research PDF edition."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024


AttachmentStatus = Literal["queued", "indexing", "indexed", "failed"]


class SourceImportReadiness(BaseModel):
    """Local import configuration only. No external availability probe or secrets."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    originals_writable: bool
    embeddings_configured: bool


class SourceAttachment(BaseModel):
    """Transport status and canonical identity, with original paths kept private."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    attachment_id: str
    title: str
    status: AttachmentStatus
    content_sha256: str
    source_id: str | None
    replaces_attachment_id: str | None
    is_current: bool
    failure_code: str | None
    failure_message: str | None


class SourceAttachmentInspection(SourceAttachment):
    """Exact receipt with physical PDF pages the retained extraction could not read."""

    pages_without_text: tuple[int, ...] | None = None


class SourceAttachments(BaseModel):
    """One bounded page of attachments visible to the authenticated researcher."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[SourceAttachment, ...]
    next_offset: int | None


class SourceAttachmentNotFound(LookupError):
    """No exact attachment exists in the caller's owner and scope."""


class SourceAttachmentConflict(ValueError):
    """An immutable request or edition predecessor differs."""


class SourceAttachmentAuthorityError(PermissionError):
    """Attaching a research source requires an authenticated human owner."""


class SourceAttachmentMediaError(ValueError):
    """The submitted document is outside the PDF attachment profile."""


class SourceAttachmentTooLarge(ValueError):
    """The submitted bytes exceed the bounded PDF profile."""


class SourceAttachmentsUnavailable(RuntimeError):
    """The private attachment journal is unavailable to the application."""
