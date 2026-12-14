"""Authenticated upload, progress and retry for reusable research PDFs."""

from typing import Annotated, Any, TYPE_CHECKING

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..source_attachment_contracts import (
    MAX_ATTACHMENT_BYTES, SourceAttachment, SourceAttachmentAuthorityError, SourceAttachmentConflict,
    SourceAttachmentInspection, SourceAttachmentMediaError, SourceAttachmentNotFound, SourceAttachments, SourceAttachmentsUnavailable,
    SourceAttachmentTooLarge, SourceImportReadiness,
)
from .paper_operator_commands import require_operator_principal


if TYPE_CHECKING:
    from ..services.source_attachments import SourceAttachmentService


router = APIRouter(prefix="/api/research/source-attachments", tags=["source-attachments"])
_errors: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 413, 415, 422, 503)}
_principal = Annotated[TraderPrincipal, Depends(require_operator_principal)]
_attachment = Annotated[str, Path(pattern=r"^source_attachment_[0-9a-f]{16}$")]


def _service(request: Request) -> "SourceAttachmentService":
    service = getattr(request.app.state, "source_attachment_service", None)
    if service is None:
        raise SourceAttachmentsUnavailable()
    return service


def _failure(exc: Exception) -> JSONResponse:
    status, code = 422, "source_attachment_invalid"
    message = str(exc)
    if isinstance(exc, SourceAttachmentNotFound):
        status, code = 404, "source_attachment_not_found"
    elif isinstance(exc, SourceAttachmentAuthorityError):
        status, code = 403, "source_attachment_human_required"
    elif isinstance(exc, SourceAttachmentConflict):
        status, code = 409, "source_attachment_conflict"
    elif isinstance(exc, SourceAttachmentTooLarge):
        status, code = 413, "source_attachment_too_large"
    elif isinstance(exc, SourceAttachmentMediaError):
        status, code = 415, "source_attachment_unsupported"
    elif isinstance(exc, SourceAttachmentsUnavailable):
        status, code = 503, "source_attachments_unavailable"
        message = "The private research attachment store is unavailable."
    elif not isinstance(exc, ValueError):
        raise exc
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


async def _pdf_bytes(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/pdf":
        raise SourceAttachmentMediaError("Upload a document with content type application/pdf.")
    length = request.headers.get("content-length")
    if length is not None and int(length) > MAX_ATTACHMENT_BYTES:
        raise SourceAttachmentTooLarge("PDF attachments are capped at 32 MiB.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_ATTACHMENT_BYTES:
            raise SourceAttachmentTooLarge("PDF attachments are capped at 32 MiB.")
        data.extend(chunk)
    return bytes(data)


@router.post(
    "", response_model=SourceAttachment, status_code=202, responses=_errors,
    openapi_extra={"requestBody": {"required": True, "content": {"application/pdf": {
        "schema": {"type": "string", "format": "binary"},
    }}}},
)
async def submit_source_attachment(
    request: Request, response: Response, background: BackgroundTasks, principal: _principal,
    operation_key: Annotated[str, Query(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9._-]+$")],
    title: Annotated[str, Query(min_length=1, max_length=300)],
    replaces_attachment_id: Annotated[str | None, Query(pattern=r"^source_attachment_[0-9a-f]{16}$")] = None,
) -> SourceAttachment | JSONResponse:
    """Save original bytes and queue one exact research edition."""
    try:
        service = _service(request)
        attachment = await service.submit(principal, operation_key=operation_key, title=title,
                                          data=await _pdf_bytes(request), replaces=replaces_attachment_id)
        if attachment.status == "queued":
            background.add_task(service.index, principal, attachment.attachment_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return attachment


@router.get("", response_model=SourceAttachments, responses=_errors)
async def source_attachment_history(
    request: Request, response: Response, principal: _principal,
    q: Annotated[str, Query(max_length=300)] = "",
    source_id: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> SourceAttachments | JSONResponse:
    """Find a bounded page of the owner's attachments and their current state."""
    try:
        page = await _service(request).list(principal, query=q, offset=offset, limit=limit, source_id=source_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return page


@router.get("/readiness", response_model=SourceImportReadiness, responses=_errors)
def source_import_readiness(
    request: Request, response: Response, principal: _principal,
) -> SourceImportReadiness | JSONResponse:
    """Report local storage and embedding configuration for an authenticated human."""
    try:
        readiness = _service(request).readiness(principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return readiness


@router.get("/{attachment_id}", response_model=SourceAttachmentInspection, responses=_errors)
async def source_attachment_status(
    request: Request, response: Response, principal: _principal, attachment_id: _attachment,
) -> SourceAttachmentInspection | JSONResponse:
    """Read one owned edition and any page-level extraction evidence."""
    try:
        attachment = await _service(request).inspect(principal, attachment_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return attachment


@router.get("/{attachment_id}/document", response_class=Response, responses={
    **_errors, 200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
})
async def source_attachment_document(request: Request, principal: _principal, attachment_id: _attachment) -> Response:
    """Read the exact uploaded PDF under the same owner and scope as its receipt."""
    try:
        data = await _service(request).original(principal, attachment_id)
    except Exception as exc:
        return _failure(exc)
    return Response(data, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "attachment", "Content-Security-Policy": "sandbox; default-src 'none'",
    })


@router.post("/{attachment_id}/retry", response_model=SourceAttachment, status_code=202, responses=_errors)
async def retry_source_attachment(
    request: Request, response: Response, background: BackgroundTasks, principal: _principal, attachment_id: _attachment,
) -> SourceAttachment | JSONResponse:
    """Ask the worker to recover the same bytes and operation identity."""
    try:
        service = _service(request)
        attachment = await service.retry(principal, attachment_id)
        if attachment.status == "queued":
            background.add_task(service.index, principal, attachment_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return attachment
