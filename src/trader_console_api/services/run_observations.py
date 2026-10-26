"""Ordinary human prose over exact commands; no scientific decision authority."""

from uuid import UUID

from ..contracts import PageInfo, TraderPrincipal
from ..repositories.run_observations import RunObservationRepository
from ..run_observation_contracts import RunObservation, RunObservationCreate, RunObservationsResponse
from .named_experiments import experiment_owner


class RunObservationService:
    """Authorize named command membership before storing or reopening observations."""

    def __init__(self, repository: RunObservationRepository) -> None:
        """Bind the scope-owned note repository."""
        self._repository = repository

    async def create(self, request: RunObservationCreate, principal: TraderPrincipal, *,
                     execution_id: UUID | None = None, experiment_id: UUID | None = None,
                     run_id: str | None = None) -> RunObservation:
        """Append normalized human prose without changing execution status or research evidence."""
        async with self._repository.session(experiment_owner(principal), write=True) as session:
            await session.require_storage()
            command = await session.execution(execution_id=execution_id, experiment_id=experiment_id, run_id=run_id)
            return await session.create(command, request)

    async def list(self, principal: TraderPrincipal, *, limit: int, offset: int,
                   execution_id: UUID | None = None, experiment_id: UUID | None = None,
                   run_id: str | None = None) -> RunObservationsResponse:
        """Return actual command identity with a bounded page, including empty notes on failures."""
        async with self._repository.session(experiment_owner(principal)) as session:
            await session.require_storage()
            command = await session.execution(execution_id=execution_id, experiment_id=experiment_id, run_id=run_id)
            rows, total = await session.list(command.execution_id, limit=limit, offset=offset)
        return RunObservationsResponse(execution=command, items=tuple(rows), page=PageInfo(
            limit=limit, offset=offset, total=total, has_more=offset + limit < total,
        ))
