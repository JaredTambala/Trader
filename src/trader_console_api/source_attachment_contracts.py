"""Public status for one owner-scoped research PDF edition."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


AttachmentStatus = Literal["queued", "indexing", "indexed", "failed"]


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


class SourceAttachments(BaseModel):
    """One bounded page of attachments visible to the authenticated researcher."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[SourceAttachment, ...]
    next_offset: int | None
