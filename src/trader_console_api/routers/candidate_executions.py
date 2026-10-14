"""Authenticated candidate execution commands and durable ResearchJob reads."""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.responses import JSONResponse

from ..candidate_execution_contracts import CandidateExecutionRequest, CandidateExecutionResponse
from ..contracts import ApiError, TraderPrincipal
from ..services.candidate_executions import (
    CandidateExecutionConflict, CandidateExecutionNotFound, CandidateExecutionService,
    CandidateExecutionStorageUnavailable, ConsoleDatabaseUnavailable, StrategyCandidateAuthorityError,
    StrategyCandidateIncompatible, StrategyCandidateNotFound,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/strategy-candidates", tags=["candidate-execution"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}


def get_candidate_execution_service(request: Request) -> CandidateExecutionService:
    """Resolve the configured scope-owned service."""
    return cast(CandidateExecutionService, request.app.state.candidate_execution_service)


def _failure(exc: Exception) -> JSONResponse:
    status, code = 422, "candidate_execution_evidence_blocked"
    if isinstance(exc, StrategyCandidateAuthorityError):
        status, code = 403, "candidate_execution_owner_required"
    elif isinstance(exc, (CandidateExecutionNotFound, StrategyCandidateNotFound)):
        status, code = 404, "candidate_execution_not_found"
    elif isinstance(exc, (CandidateExecutionConflict, StrategyCandidateIncompatible)):
        status, code = 409, "candidate_execution_conflict"
    elif isinstance(exc, CandidateExecutionStorageUnavailable):
        status, code = 503, "candidate_execution_unavailable"
    elif isinstance(exc, ConsoleDatabaseUnavailable):
        status, code = 503, "database_unavailable"
    elif not isinstance(exc, ValueError):
        raise exc
    message = "Console database is unavailable" if isinstance(exc, ConsoleDatabaseUnavailable) else str(exc)
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.post("/{candidate_id}/executions", response_model=CandidateExecutionResponse, status_code=201, responses=_ERRORS)
async def submit_candidate_execution(
    candidate_id: Annotated[str, Path(min_length=1, max_length=200)], request_body: CandidateExecutionRequest,
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[CandidateExecutionService, Depends(get_candidate_execution_service)],
) -> CandidateExecutionResponse | JSONResponse:
    """Admit one exact approved proposal; retries retain the canonical job identity."""
    try:
        result = await service.submit(candidate_id, request_body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    if result.idempotent_replay:
        response.status_code = 200
    return result


@router.get("/{candidate_id}/executions/{job_id}", response_model=CandidateExecutionResponse, responses=_ERRORS)
async def get_candidate_execution(
    candidate_id: Annotated[str, Path(min_length=1, max_length=200)], job_id: Annotated[str, Path(min_length=1, max_length=200)],
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[CandidateExecutionService, Depends(get_candidate_execution_service)],
) -> CandidateExecutionResponse | JSONResponse:
    """Read the existing canonical lifecycle without admitting another job."""
    try:
        result = await service.get(candidate_id, job_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
