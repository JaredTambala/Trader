"""HTTP resources for market data and backtest evidence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import (
    ApiError,
    BarsResponse,
    ComparisonEvidence,
    ExperimentRunsResponse,
    ExperimentsResponse,
    MAX_MARKET_DATA_BARS_PER_PAGE,
    MarketDatasetsResponse,
    MarketDataEvidenceResponse,
    RiskDecisionsResponse,
    RunDetail,
    RunChartResponse,
    RunTradesResponse,
)
from ..services import ResourceDatabaseUnavailable, ResourceService
from ..repositories.named_experiments_schema import NamedExperimentStorageUnavailable

router = APIRouter(prefix="/api", tags=["resources"])
Limit = Annotated[int, Query(ge=1, le=5000)]
BarsLimit = Annotated[int, Query(ge=1, le=MAX_MARKET_DATA_BARS_PER_PAGE)]
Offset = Annotated[int, Query(ge=0)]


async def resource_owner(request: Request) -> str | None:
    """Authenticate supplied credentials while retaining public historical standalone reads."""
    if not request.headers.get("authorization") or getattr(request.app.state, "authentication_provider", None) is None:
        return None
    from .paper_operator_commands import require_operator_principal
    principal = await require_operator_principal(request)
    return principal.principal_id if principal.principal_id.startswith(("human:", "operator:")) else None


def get_resource_service(request: Request, owner: Annotated[str | None, Depends(resource_owner)]) -> ResourceService:
    """Resolve request-owned evidence without changing the shared application service."""
    service = cast(ResourceService, request.app.state.resource_service)
    return service.for_owner(owner) if owner is not None else service


def _unavailable(message: str = "Console database is unavailable") -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content=ApiError(
            code="database_unavailable",
            message=message,
        ).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/market-data/datasets",
    response_model=MarketDatasetsResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 503)},
)
async def market_datasets(
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    limit: Limit = 100,
    offset: Offset = 0,
) -> MarketDatasetsResponse | JSONResponse:
    """List available symbol/timeframe/source market-data slices."""
    try:
        result = await service.market_datasets(limit=limit, offset=offset)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/market-data/evidence",
    response_model=MarketDataEvidenceResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 503)},
)
async def market_data_evidence(
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    symbols: Annotated[str, Query(min_length=1, max_length=2000)],
    asset_class: Literal["stock", "crypto"] = "stock",
    timeframe: Annotated[str, Query(min_length=1, max_length=32)] = "1Min",
    interval: Annotated[str | None, Query(max_length=32)] = None,
    bar_type: Annotated[str, Query(min_length=1, max_length=64)] = "trade_bar",
    provider: Annotated[str | None, Query(max_length=100)] = None,
    source_policy: Annotated[str | None, Query(max_length=100)] = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> MarketDataEvidenceResponse | JSONResponse:
    """Return qualified Data evidence for one exact bounded scope."""
    requested_symbols = tuple(item.strip().upper() for item in symbols.split(",") if item.strip())
    if not requested_symbols:
        raise HTTPException(status_code=422, detail="symbols must contain at least one symbol")
    if start is None or end is None:
        raise HTTPException(status_code=422, detail="start and end are required for exact evidence")
    if end < start:
        raise HTTPException(status_code=422, detail="end must not precede start")
    try:
        result = await service.market_data_evidence(
            asset_class=asset_class,
            symbols=requested_symbols,
            timeframe=timeframe,
            interval=interval or timeframe,
            bar_type=bar_type,
            start=start,
            end=end,
            provider=provider,
            source_policy=source_policy,
        )
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/market-data/bars",
    response_model=BarsResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 503)},
)
async def market_data_bars(
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    symbol: Annotated[str, Query(min_length=1, max_length=32)],
    asset_class: Literal["stock", "crypto"] = "stock",
    timeframe: Annotated[str, Query(min_length=1, max_length=32)] = "1Min",
    source: Annotated[str | None, Query(max_length=100)] = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: BarsLimit = 1000,
    offset: Offset = 0,
) -> BarsResponse | JSONResponse:
    """Return bounded OHLCV observations ordered from earliest to latest."""
    if start is not None and end is not None and end < start:
        raise HTTPException(status_code=422, detail="end must not precede start")
    try:
        result = await service.bars(
            asset_class=asset_class,
            symbol=symbol,
            timeframe=timeframe,
            source=source,
            start=start,
            end=end,
            limit=limit,
            offset=offset,
        )
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/experiments",
    response_model=ExperimentsResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 503)},
)
async def experiments(
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    limit: Limit = 100,
    offset: Offset = 0,
) -> ExperimentsResponse | JSONResponse:
    """Discover experiment groups from published backtest runs."""
    try:
        result = await service.experiments(limit=limit, offset=offset)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/experiments/{experiment_id}/runs",
    response_model=ExperimentRunsResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 503)},
)
async def experiment_runs(
    experiment_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    compatible_with_run_id: Annotated[str | None, Query(min_length=1)] = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> ExperimentRunsResponse | JSONResponse:
    """List runs and comparison eligibility within one experiment."""
    try:
        result = await service.experiment_runs(
            experiment_id=experiment_id,
            compatible_with_run_id=compatible_with_run_id,
            limit=limit,
            offset=offset,
        )
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/runs/{run_id}/risk-decisions",
    response_model=RiskDecisionsResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 404, 503)},
)
async def risk_decisions(
    run_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    manager_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    outcome: Literal["approved", "transformed", "rejected"] | None = None,
    cycle_id: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    client_order_id: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> RiskDecisionsResponse | JSONResponse:
    """Return a bounded, filterable manager decision trace for one run."""
    try:
        result = await service.risk_decisions(
            run_id=run_id,
            manager_id=manager_id,
            outcome=outcome,
            cycle_id=cycle_id,
            client_order_id=client_order_id,
            limit=limit,
            offset=offset,
        )
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    if result is None:
        return JSONResponse(
            status_code=404,
            content=ApiError(
                code="run_not_found",
                message=f"No published run was found for {run_id}",
            ).model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/runs/{run_id}/comparison-evidence",
    response_model=ComparisonEvidence,
    responses={status: {"model": ApiError} for status in (401, 403, 404, 503)},
)
async def comparison_evidence(
    run_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    section_limit: Limit = 1000,
) -> ComparisonEvidence | JSONResponse:
    """Return the published sections required for one run's comparison review."""
    try:
        result = await service.comparison_evidence(run_id=run_id, section_limit=section_limit)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    if result is None:
        return JSONResponse(
            status_code=404,
            content=ApiError(
                code="run_not_found",
                message=f"No published run was found for {run_id}",
            ).model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/runs/{run_id}/chart",
    response_model=RunChartResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 404, 503)},
)
async def run_chart(
    run_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    start: datetime | None = None,
    end: datetime | None = None,
    max_points: Annotated[int, Query(ge=100, le=5000)] = 1000,
) -> RunChartResponse | JSONResponse:
    """Reduce the entire run or an inclusive UTC range to bounded original points."""
    for value in (start, end):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(status_code=422, detail="Chart bounds must include a UTC offset")
    start = start.astimezone(UTC) if start is not None else None
    end = end.astimezone(UTC) if end is not None else None
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="Chart start must not exceed end")
    try:
        result = await service.run_chart(run_id=run_id, start=start, end=end, max_points=max_points)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    if result is None:
        return _run_not_found(run_id)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/runs/{run_id}/trades",
    response_model=RunTradesResponse,
    responses={status: {"model": ApiError} for status in (401, 403, 404, 503)},
)
async def run_trades(
    run_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Offset = 0,
) -> RunTradesResponse | JSONResponse:
    """Return exact fills with stable producer ordering and complete page totals."""
    try:
        result = await service.run_trades(run_id=run_id, limit=limit, offset=offset)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    if result is None:
        return _run_not_found(run_id)
    response.headers["Cache-Control"] = "no-store"
    return result


def _run_not_found(run_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content=ApiError(
            code="run_not_found", message=f"No published run was found for {run_id}",
        ).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/runs/{run_id}",
    response_model=RunDetail,
    responses={status: {"model": ApiError} for status in (401, 403, 404, 503)},
)
async def run_detail(
    run_id: str,
    response: Response,
    service: Annotated[ResourceService, Depends(get_resource_service)],
    section_limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> RunDetail | JSONResponse:
    """Return a backtest run and its published evidence sections."""
    try:
        result = await service.run_detail(run_id=run_id, section_limit=section_limit)
    except (ResourceDatabaseUnavailable, NamedExperimentStorageUnavailable) as exc:
        return _unavailable(str(exc) if isinstance(exc, NamedExperimentStorageUnavailable) else "Console database is unavailable")
    if result is None:
        return JSONResponse(
            status_code=404,
            content=ApiError(
                code="run_not_found",
                message=f"No published run was found for {run_id}",
            ).model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
    response.headers["Cache-Control"] = "no-store"
    return result
