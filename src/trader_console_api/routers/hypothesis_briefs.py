"""Authenticated human hypothesis create/revise and exact-revision read routes."""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..hypothesis_brief_contracts import (
    HypothesisBriefListResponse, HypothesisBriefRequest, HypothesisBriefResponse,
)
from ..services.hypothesis_briefs import (
    ConsoleDatabaseUnavailable, HypothesisBriefAuthorityError, HypothesisBriefConflict,
    HypothesisBriefEvidenceInvalid, HypothesisBriefNotFound, HypothesisBriefService,
    HypothesisBriefStorageUnavailable, HypothesisBriefValidationError,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/hypothesis-briefs", tags=["hypothesis-briefs"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}


def get_hypothesis_brief_service(request: Request) -> HypothesisBriefService:
    """Resolve the application-composed, scope-owned brief service."""
    return cast(HypothesisBriefService, request.app.state.hypothesis_brief_service)


def _failure(exc: Exception) -> JSONResponse:
    mapping = (
        (HypothesisBriefAuthorityError, 403, "hypothesis_brief_human_required"),
        (HypothesisBriefNotFound, 404, "hypothesis_brief_not_found"),
        (HypothesisBriefConflict, 409, "hypothesis_brief_conflict"),
        (HypothesisBriefEvidenceInvalid, 409, "hypothesis_brief_evidence_invalid"),
        (HypothesisBriefValidationError, 422, "hypothesis_brief_invalid"),
        (HypothesisBriefStorageUnavailable, 503, "hypothesis_brief_storage_unavailable"),
        (ConsoleDatabaseUnavailable, 503, "database_unavailable"),
    )
    for error_type, status, code in mapping:
        if isinstance(exc, error_type):
            message = "Console database is unavailable" if status == 503 and code == "database_unavailable" else str(exc)
            return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(),
                                headers={"Cache-Control": "no-store"})
    raise exc


@router.post("", response_model=HypothesisBriefResponse, status_code=201, responses=_ERRORS)
async def create_hypothesis_brief(
    request_body: HypothesisBriefRequest,
    response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[HypothesisBriefService, Depends(get_hypothesis_brief_service)],
) -> HypothesisBriefResponse | JSONResponse:
    """Create or append one immutable revision; exact retries return the original."""
    try:
        result = await service.create(request_body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("", response_model=HypothesisBriefListResponse, responses=_ERRORS)
async def list_hypothesis_briefs(
    response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[HypothesisBriefService, Depends(get_hypothesis_brief_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HypothesisBriefListResponse | JSONResponse:
    """List the authenticated owner's latest revisions in the configured scope."""
    try:
        result = await service.list(principal, limit=limit, offset=offset)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{brief_id}", response_model=HypothesisBriefResponse, responses=_ERRORS)
async def get_hypothesis_brief(
    brief_id: Annotated[str, Path(min_length=1, max_length=200)],
    response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[HypothesisBriefService, Depends(get_hypothesis_brief_service)],
    revision: Annotated[int | None, Query(ge=1)] = None,
) -> HypothesisBriefResponse | JSONResponse:
    """Reopen one exact immutable revision or the latest owner-visible revision."""
    try:
        result = await service.get(brief_id, principal, revision)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
