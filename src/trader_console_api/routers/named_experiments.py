"""Authenticated Console metadata routes, separate from producer experiment discovery."""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..named_experiment_contracts import NamedExperiment, NamedExperimentCreate, NamedExperimentEdit, NamedExperimentsResponse
from ..contracts import ConsoleDatabaseUnavailable
from ..named_experiment_contracts import NamedExperimentConflict
from ..named_experiment_contracts import NamedExperimentNotFound
from ..named_experiment_contracts import NamedExperimentStorageUnavailable
from ..services.named_experiments import NamedExperimentAuthorityError, NamedExperimentService
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/named-experiments", tags=["named-experiments"])
_ERRORS: dict[int | str, dict[str, type[ApiError]]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 503)}
Principal = Annotated[TraderPrincipal, Depends(require_operator_principal)]


def get_named_experiment_service(request: Request) -> NamedExperimentService:
    """Resolve the process-composed metadata service."""
    return cast(NamedExperimentService, request.app.state.named_experiment_service)


Service = Annotated[NamedExperimentService, Depends(get_named_experiment_service)]


def _failure(exc: Exception) -> JSONResponse:
    """Translate metadata and authority errors without revealing storage internals."""
    if isinstance(exc, NamedExperimentNotFound):
        status, code, message = 404, "named_experiment_not_found", str(exc)
    elif isinstance(exc, NamedExperimentConflict):
        status, code, message = 409, "named_experiment_conflict", str(exc)
    elif isinstance(exc, NamedExperimentAuthorityError):
        status, code, message = 403, "named_experiment_owner_required", str(exc)
    elif isinstance(exc, (NamedExperimentStorageUnavailable, ConsoleDatabaseUnavailable)):
        status, code, message = 503, "named_experiment_unavailable", "Named experiment storage is unavailable"
    else:
        raise exc
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.post("", response_model=NamedExperiment, status_code=201, responses=_ERRORS)
async def create_named_experiment(body: NamedExperimentCreate, response: Response, principal: Principal,
                                  service: Service) -> NamedExperiment | JSONResponse:
    """Create one owner-bound identity or return its exact creation replay."""
    try:
        result = await service.create(body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("", response_model=NamedExperimentsResponse, responses=_ERRORS)
async def list_named_experiments(response: Response, principal: Principal, service: Service,
                                limit: Annotated[int, Query(ge=1, le=100)] = 20,
                                offset: Annotated[int, Query(ge=0)] = 0) -> NamedExperimentsResponse | JSONResponse:
    """List a bounded owner-filtered page."""
    try:
        result = await service.list(principal, limit=limit, offset=offset)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{experiment_id}", response_model=NamedExperiment, responses=_ERRORS)
async def get_named_experiment(experiment_id: UUID, response: Response, principal: Principal,
                               service: Service) -> NamedExperiment | JSONResponse:
    """Reopen only the authenticated owner's metadata."""
    try:
        result = await service.get(experiment_id, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.put("/{experiment_id}", response_model=NamedExperiment, responses=_ERRORS)
async def edit_named_experiment(experiment_id: UUID, body: NamedExperimentEdit, response: Response,
                                principal: Principal, service: Service) -> NamedExperiment | JSONResponse:
    """Replace name/question with optimistic revision conflict detection."""
    try:
        result = await service.edit(experiment_id, body, principal)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
