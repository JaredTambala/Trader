"""Authenticated qualification commands and bounded retained-capture discovery."""

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..data_qualification_contracts import DataQualificationJob, DataQualificationJobsResponse, DataQualificationRequest, DataQualificationResponse, FrozenEquitySnapshotsResponse
from ..services.data_qualifications import (
    DataQualificationAuthorityError, DataQualificationConflict, DataQualificationNotFound, DataQualificationService,
    DataQualificationStorageUnavailable,
)
from ..services.saved_data_scopes import SavedDataScopeDatabaseUnavailable, SavedDataScopeStorageUnavailable
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/market-data", tags=["data-qualification"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}


def get_data_qualification_service(request: Request) -> DataQualificationService:
    """Resolve the configured application boundary for the current Console scope."""
    return cast(DataQualificationService, request.app.state.data_qualification_service)


def _failure(exc: Exception) -> JSONResponse:
    status, code = 422, "data_qualification_invalid"
    if isinstance(exc, DataQualificationAuthorityError):
        status, code = 403, "data_qualification_human_required"
    elif isinstance(exc, DataQualificationNotFound):
        status, code = 404, "data_qualification_not_found"
    elif isinstance(exc, DataQualificationConflict):
        status, code = 409, "data_qualification_conflict"
    elif isinstance(exc, (SavedDataScopeStorageUnavailable, SavedDataScopeDatabaseUnavailable)):
        status, code = 503, "data_qualification_unavailable"
    elif isinstance(exc, DataQualificationStorageUnavailable):
        status, code = 503, "data_qualification_unavailable"
    elif isinstance(exc, TimeoutError):
        status, code = 503, "data_qualification_timeout"
    elif not isinstance(exc, ValueError):
        raise exc
    message = "Console database is unavailable" if isinstance(exc, SavedDataScopeDatabaseUnavailable) else str(exc)
    if isinstance(exc, TimeoutError):
        message = "Qualification exceeded its 60-second budget; retry the same key or choose a smaller source capture"
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.get("/snapshots", response_model=FrozenEquitySnapshotsResponse, responses=_ERRORS)
async def list_frozen_equity_snapshots(
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[DataQualificationService, Depends(get_data_qualification_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0,
) -> FrozenEquitySnapshotsResponse | JSONResponse:
    """Return source-aware capture metadata without transferring selected bars."""
    try:
        result = await service.snapshots(limit=limit, offset=offset, principal=principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/qualifications", response_model=DataQualificationJob, status_code=202, responses=_ERRORS)
async def qualify_existing_data(
    body: DataQualificationRequest, response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[DataQualificationService, Depends(get_data_qualification_service)],
) -> DataQualificationJob | JSONResponse:
    """Durably admit an exact stored selection for the separate qualification worker."""
    try:
        result = await service.submit(body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/qualifications/{qualification_id}", response_model=DataQualificationResponse, responses=_ERRORS)
async def get_data_qualification(
    qualification_id: Annotated[UUID, Path()], response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[DataQualificationService, Depends(get_data_qualification_service)],
) -> DataQualificationResponse | JSONResponse:
    """Reopen actual owner-bound evidence and report content or source drift explicitly."""
    try:
        result = await service.get(qualification_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/qualifications", response_model=DataQualificationJobsResponse, responses=_ERRORS)
async def list_data_qualification_jobs(
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[DataQualificationService, Depends(get_data_qualification_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0,
) -> DataQualificationJobsResponse | JSONResponse:
    """Recover bounded current-owner command history without revalidating stored source bars."""
    try:
        result = await service.list_jobs(limit=limit, offset=offset, principal=principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/qualifications/{qualification_id}/status", response_model=DataQualificationJob, responses=_ERRORS)
async def get_data_qualification_status(
    qualification_id: Annotated[UUID, Path()], response: Response,
    principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[DataQualificationService, Depends(get_data_qualification_service)],
) -> DataQualificationJob | JSONResponse:
    """Poll persisted progress and retained completion, without claiming fresh source validity."""
    try:
        result = await service.status(qualification_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
