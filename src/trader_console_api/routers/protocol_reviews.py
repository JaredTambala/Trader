"""Authenticated transport for prospective protocol review and human decisions."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..protocol_review_contracts import ProtocolDecisionReceipt, ProtocolDecisionRequest, ProtocolReviewResponse
from ..services.protocol_reviews import (
    ConsoleDatabaseUnavailable, ProtocolReviewConflict, ProtocolReviewNotFound,
    ProtocolReviewStorageUnavailable, ProtocolReviewAuthorityError, ProtocolReviewService,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/protocol-proposals", tags=["protocol-review"])


def get_protocol_review_service(request: Request) -> ProtocolReviewService:
    """Resolve the scope-owned service composed by the application."""
    return cast(ProtocolReviewService, request.app.state.protocol_review_service)


def _failure(exc: Exception) -> JSONResponse:
    status, code = 422, "protocol_review_evidence_blocked"
    if isinstance(exc, ProtocolReviewAuthorityError):
        status, code = 403, "protocol_review_owner_required"
    elif isinstance(exc, ProtocolReviewNotFound):
        status, code = 404, "protocol_review_not_found"
    elif isinstance(exc, ProtocolReviewConflict):
        status, code = 409, "protocol_review_conflict"
    elif isinstance(exc, ProtocolReviewStorageUnavailable):
        status, code = 503, "protocol_review_storage_unavailable"
    elif isinstance(exc, ConsoleDatabaseUnavailable):
        status, code = 503, "database_unavailable"
    elif not isinstance(exc, ValueError):
        raise exc
    message = "Console database is unavailable" if isinstance(exc, ConsoleDatabaseUnavailable) else str(exc)
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.get("/{proposal_id}", response_model=ProtocolReviewResponse,
            responses={401: {"model": ApiError}, 403: {"model": ApiError}, 404: {"model": ApiError},
                       409: {"model": ApiError}, 422: {"model": ApiError}, 503: {"model": ApiError}})
async def get_protocol_review(
    proposal_id: Annotated[str, Path(min_length=1, max_length=200)], response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[ProtocolReviewService, Depends(get_protocol_review_service)],
) -> ProtocolReviewResponse | JSONResponse:
    """Read one exact owner proposal without expanding protected artifact payloads."""
    try:
        result = await service.get(proposal_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/{proposal_id}/decisions", response_model=ProtocolDecisionReceipt, status_code=201,
             responses={401: {"model": ApiError}, 403: {"model": ApiError}, 404: {"model": ApiError},
                        409: {"model": ApiError}, 422: {"model": ApiError}, 503: {"model": ApiError}})
async def decide_protocol(
    proposal_id: Annotated[str, Path(min_length=1, max_length=200)], request_body: ProtocolDecisionRequest,
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[ProtocolReviewService, Depends(get_protocol_review_service)],
) -> ProtocolDecisionReceipt | JSONResponse:
    """Retain an explicit approve, deny or revision request; never start execution."""
    try:
        result = await service.decide(proposal_id, request_body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
