"""Authenticated maintained source discovery, explicit admission and receipt reopen."""

from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..implementation_admission_contracts import ImplementationAdmissionRequest, ImplementationAdmissionResponse, MaintainedImplementationsResponse
from ..services.implementation_admissions import (
    ConsoleDatabaseUnavailable, ImplementationAdmissionConflict, ImplementationAdmissionNotFound,
    ImplementationAdmissionStorageUnavailable, ImplementationAdmissionAuthorityError, ImplementationAdmissionService,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/backtests", tags=["implementation-admission"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}


def get_implementation_admission_service(request: Request) -> ImplementationAdmissionService:
    """Resolve the process-owned command boundary; no caller chooses its store."""
    return cast(ImplementationAdmissionService, request.app.state.implementation_admission_service)


def _failure(exc: Exception) -> JSONResponse:
    status, code, message = 422, "implementation_admission_invalid", str(exc)
    if isinstance(exc, ImplementationAdmissionAuthorityError):
        status, code = 403, "implementation_admission_human_required"
    elif isinstance(exc, ImplementationAdmissionNotFound):
        status, code = 404, "implementation_admission_not_found"
    elif isinstance(exc, ImplementationAdmissionConflict):
        status, code = 409, "implementation_admission_conflict"
    elif isinstance(exc, (ConsoleDatabaseUnavailable, ImplementationAdmissionStorageUnavailable, TimeoutError)):
        status, code = 503, "implementation_admission_unavailable"
        message = "Implementation admission storage or bounded execution is unavailable; retry the same request"
    elif not isinstance(exc, ValueError):
        raise exc
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.get("/maintained-implementations", response_model=MaintainedImplementationsResponse, responses=_ERRORS)
async def maintained_implementations(
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[ImplementationAdmissionService, Depends(get_implementation_admission_service)],
) -> MaintainedImplementationsResponse | JSONResponse:
    """Discover exact installed choices and actual findings without creating evidence."""
    try:
        result = await service.discover(principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/maintained-implementations/{kind}/{profile_id}/admissions", response_model=ImplementationAdmissionResponse,
             status_code=201, responses=_ERRORS)
async def admit_maintained_implementation(
    kind: Literal["strategy", "risk_manager"], profile_id: Annotated[str, Path(min_length=1, max_length=100)],
    body: ImplementationAdmissionRequest, response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[ImplementationAdmissionService, Depends(get_implementation_admission_service)],
) -> ImplementationAdmissionResponse | JSONResponse:
    """Actually register and validate only the inspected server-maintained source version."""
    try:
        result = await service.submit(kind, profile_id, body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    if result.idempotent_replay:
        response.status_code = 200
    return result


@router.get("/implementation-admissions/{admission_id}", response_model=ImplementationAdmissionResponse, responses=_ERRORS)
async def get_implementation_admission(
    admission_id: UUID, response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[ImplementationAdmissionService, Depends(get_implementation_admission_service)],
) -> ImplementationAdmissionResponse | JSONResponse:
    """Reopen owner-bound evidence and reject current source or canonical-report drift."""
    try:
        result = await service.get(admission_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
