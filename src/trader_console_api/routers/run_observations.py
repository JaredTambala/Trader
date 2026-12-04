"""Authenticated ordinary observations for named runs and failed execution commands."""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..candidate_execution_contracts import BacktestExecutionStorageUnavailable
from ..contracts import ConsoleDatabaseUnavailable
from ..named_experiment_contracts import NamedExperimentNotFound
from ..named_experiment_contracts import NamedExperimentStorageUnavailable
from ..run_observation_contracts import RunObservationConflict
from ..run_observation_contracts import RunObservationNotFound
from ..run_observation_contracts import RunObservationStorageUnavailable
from ..run_observation_contracts import RunObservation, RunObservationCreate, RunObservationsResponse
from ..services.named_experiments import NamedExperimentAuthorityError
from ..services.run_observations import RunObservationService
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api", tags=["run-observations"])
Principal = Annotated[TraderPrincipal, Depends(require_operator_principal)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
RunId = Annotated[str, Path(min_length=1, max_length=200)]
_ERRORS: dict[int | str, dict[str, type[ApiError]]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 503)}


def get_run_observation_service(request: Request) -> RunObservationService:
    """Resolve the process-composed ordinary observation service."""
    return cast(RunObservationService, request.app.state.run_observation_service)


Service = Annotated[RunObservationService, Depends(get_run_observation_service)]


def _failure(exc: Exception) -> JSONResponse:
    """Map known authority, missing storage and changed-identity failures explicitly."""
    if isinstance(exc, (RunObservationNotFound, NamedExperimentNotFound)):
        status, code, message = 404, "run_observation_target_not_found", "No owner-authorized named execution is available for observations"
    elif isinstance(exc, RunObservationConflict):
        status, code, message = 409, "run_observation_conflict", str(exc)
    elif isinstance(exc, NamedExperimentAuthorityError):
        status, code, message = 403, "run_observation_owner_required", str(exc)
    elif isinstance(exc, (RunObservationStorageUnavailable, NamedExperimentStorageUnavailable,
                          BacktestExecutionStorageUnavailable, ConsoleDatabaseUnavailable)):
        status, code, message = 503, "run_observation_unavailable", "Observation storage is unavailable; install the explicit schema or retry the database connection"
    else:
        raise exc
    return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


@router.get("/runs/{run_id}/observations", response_model=RunObservationsResponse, responses=_ERRORS)
async def run_observations(run_id: RunId, response: Response, principal: Principal, service: Service,
                           limit: Limit = 20, offset: Offset = 0) -> RunObservationsResponse | JSONResponse:
    """Resolve the exact owner-bound command for a producer run; historical reads confer no note ownership."""
    try:
        result = await service.list(principal, run_id=run_id, limit=limit, offset=offset)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/runs/{run_id}/observations", response_model=RunObservation, status_code=201, responses=_ERRORS)
async def create_run_observation(run_id: RunId, body: RunObservationCreate, response: Response,
                                 principal: Principal, service: Service) -> RunObservation | JSONResponse:
    """Append ordinary prose to the command's retained run identity without scientific claims."""
    try:
        result = await service.create(body, principal, run_id=run_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/named-experiments/{experiment_id}/executions/{execution_id}/observations",
            response_model=RunObservationsResponse, responses=_ERRORS)
async def execution_observations(experiment_id: UUID, execution_id: UUID, response: Response,
                                 principal: Principal, service: Service,
                                 limit: Limit = 20, offset: Offset = 0) -> RunObservationsResponse | JSONResponse:
    """Reopen exact command notes even when a failed execution has no published producer run."""
    try:
        result = await service.list(principal, experiment_id=experiment_id, execution_id=execution_id,
                                    limit=limit, offset=offset)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/named-experiments/{experiment_id}/executions/{execution_id}/observations",
             response_model=RunObservation, status_code=201, responses=_ERRORS)
async def create_execution_observation(experiment_id: UUID, execution_id: UUID, body: RunObservationCreate,
                                       response: Response, principal: Principal,
                                       service: Service) -> RunObservation | JSONResponse:
    """Record a human observation while requiring exact displayed command/run membership."""
    try:
        result = await service.create(body, principal, experiment_id=experiment_id, execution_id=execution_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
