"""Authenticated read-only candidate inspection route."""

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..candidate_contracts import (
    CandidateImplementationsResponse, StrategyCandidateResponse, CandidateComparisonRequest,
    CandidateComparisonResponse, CandidateCreateRequest, CandidateCreateResponse,
)
from ..contracts import ApiError, TraderPrincipal
from ..services.strategy_candidates import (
    StrategyCandidateAuthorityError, StrategyCandidateIncompatible, StrategyCandidateNotFound,
    StrategyCandidateService, StrategyCandidateStorageUnavailable,
    CandidateAuthoringStorageUnavailable,
)
from .paper_operator_commands import _error, require_operator_principal

router = APIRouter(prefix="/api/strategy-candidates", tags=["strategy-candidates"])


def _failure(exc: Exception) -> JSONResponse:
    if isinstance(exc, StrategyCandidateAuthorityError):
        return _error(403, "candidate_owner_required", str(exc))
    if isinstance(exc, StrategyCandidateNotFound):
        return _error(404, "candidate_not_found", str(exc))
    if isinstance(exc, StrategyCandidateIncompatible):
        return _error(409, "candidate_evidence_incompatible", str(exc))
    if isinstance(exc, (StrategyCandidateStorageUnavailable, CandidateAuthoringStorageUnavailable)):
        return _error(503, "candidate_storage_unavailable", "Canonical candidate or comparison storage is unavailable")
    raise exc


def get_strategy_candidate_service(request: Request) -> StrategyCandidateService:
    """Resolve the service composed over this process's isolated database."""
    return cast(StrategyCandidateService, request.app.state.strategy_candidate_service)


@router.post("/comparisons", response_model=CandidateComparisonResponse, status_code=201,
             responses={code: {"model": ApiError} for code in (401, 403, 409, 503)})
async def compare_candidate(
    request_body: CandidateComparisonRequest, response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[StrategyCandidateService, Depends(get_strategy_candidate_service)],
) -> CandidateComparisonResponse | JSONResponse:
    """Retain bounded compatibility evidence for the exact human-selected inputs."""
    try:
        result = await service.compare(request_body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/comparisons/{comparison_id}", response_model=CandidateComparisonResponse,
            responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 503)})
async def get_candidate_comparison(
    comparison_id: Annotated[str, Path(min_length=1, max_length=200)], response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[StrategyCandidateService, Depends(get_strategy_candidate_service)],
) -> CandidateComparisonResponse | JSONResponse:
    """Reopen one retained comparison and refuse stale or substituted evidence."""
    try:
        result = await service.get_comparison(comparison_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("", response_model=CandidateCreateResponse, status_code=201,
             responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 503)})
async def create_candidate(
    request_body: CandidateCreateRequest, response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[StrategyCandidateService, Depends(get_strategy_candidate_service)],
) -> CandidateCreateResponse | JSONResponse:
    """Create an inspectable candidate from a reviewed comparison without executing it."""
    try:
        result = await service.create(request_body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/implementations", response_model=CandidateImplementationsResponse,
            responses={code: {"model": ApiError} for code in (401, 403, 409, 503)})
async def get_candidate_implementations(
    response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[StrategyCandidateService, Depends(get_strategy_candidate_service)],
    kind: Literal["strategy", "risk_manager"] = "strategy",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CandidateImplementationsResponse | JSONResponse:
    """Discover exact admitted choices; excluded versions remain explicit and unselectable."""
    try:
        result = await service.implementations(principal, kind=kind, limit=limit, offset=offset)
    except StrategyCandidateAuthorityError as exc:
        return _error(403, "candidate_owner_required", str(exc))
    except StrategyCandidateIncompatible as exc:
        return _error(409, "candidate_evidence_incompatible", str(exc))
    except StrategyCandidateStorageUnavailable:
        return _error(503, "candidate_storage_unavailable", "Canonical candidate storage is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/{candidate_id}", response_model=StrategyCandidateResponse,
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 503)},
)
async def get_strategy_candidate(
    candidate_id: Annotated[str, Path(min_length=1, max_length=200)],
    response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[StrategyCandidateService, Depends(get_strategy_candidate_service)],
) -> StrategyCandidateResponse | JSONResponse:
    """Inspect one exact candidate; missing or altered lineage never grants authority."""
    try:
        result = await service.get(candidate_id, principal)
    except StrategyCandidateAuthorityError as exc:
        return _error(403, "candidate_owner_required", str(exc))
    except StrategyCandidateNotFound as exc:
        return _error(404, "candidate_not_found", str(exc))
    except StrategyCandidateIncompatible as exc:
        return _error(409, "candidate_evidence_incompatible", str(exc))
    except StrategyCandidateStorageUnavailable:
        return _error(503, "candidate_storage_unavailable", "Canonical candidate storage is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result
