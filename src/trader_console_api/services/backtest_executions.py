"""Application service for idempotent durable backtest execution commands."""

from __future__ import annotations

from uuid import UUID
from ..diagnostics import job_event

from ..contracts import (
    BacktestExecutionRecord,
    BacktestExecutionsResponse,
    BacktestExecutionSubmit,
    PageInfo,
    TraderPrincipal,
)
from ..repositories.backtest_executions import (
    BacktestExecutionDefinitionNotFound,
    BacktestExecutionNotFound,
    BacktestExecutionRepository,
)
from ..repositories.backtest_executions_schema import BacktestExecutionStorageUnavailable
from ..repositories.database import ConsoleDatabaseUnavailable
from .named_experiments import experiment_owner


ExecutionDatabaseUnavailable = ConsoleDatabaseUnavailable


class BacktestExecutionService:
    """Submit and observe durable execution commands without running a worker."""

    def __init__(self, repository: BacktestExecutionRepository) -> None:
        """Bind the scope-owned execution repository."""
        self._repository = repository

    async def submit(self, request: BacktestExecutionSubmit, principal: TraderPrincipal | None = None) -> BacktestExecutionRecord:
        """Create one queued command or return the idempotent existing command."""
        async with self._repository.session(write=True) as session:
            await session.require_storage()
            try:
                result = await session.submit(
                    request.definition_id,
                    idempotency_key=request.idempotency_key,
                    experiment_id=request.experiment_id,
                    definition_revision=request.definition_revision,
                    source_execution_id=request.source_execution_id,
                    owner=experiment_owner(principal) if principal is not None or request.experiment_id is not None else None,
                )
            except BacktestExecutionDefinitionNotFound as exc:
                raise BacktestExecutionNotFound(str(exc)) from exc

        job_event("console.job.admitted", "Durable execution receipt available", job_id=result.execution_id,
                  status=result.status, attempt=result.attempt, run_id=result.run_id, kind="saved_backtest")
        return result

    async def get(self, execution_id: UUID, principal: TraderPrincipal | None = None) -> BacktestExecutionRecord:
        """Return durable command status for one execution ID."""
        async with self._repository.session() as session:
            await session.require_storage()
            result = await session.get(execution_id)
            if result is not None and result.experiment_id is not None:
                await session.authorize_experiment(result.experiment_id, experiment_owner(principal) if principal is not None else None)
        if result is None:
            raise BacktestExecutionNotFound("Backtest execution not found")
        return result

    async def list(self, *, limit: int, offset: int, principal: TraderPrincipal | None = None, experiment_id: UUID | None = None) -> BacktestExecutionsResponse:
        """Return bounded command history for the configured scope."""
        async with self._repository.session() as session:
            await session.require_storage()
            owner = experiment_owner(principal) if principal is not None else None
            if experiment_id is not None:
                await session.authorize_experiment(experiment_id, owner)
            rows, total = await session.list(limit, offset, owner=owner, experiment_id=experiment_id)
        return BacktestExecutionsResponse(
            items=tuple(rows),
            page=PageInfo(limit=limit, offset=offset, total=total, has_more=offset + limit < total),
        )


__all__ = [
    "BacktestExecutionNotFound",
    "BacktestExecutionService",
    "BacktestExecutionStorageUnavailable",
    "ExecutionDatabaseUnavailable",
]
