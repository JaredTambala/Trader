"""Authenticated application boundary for editable named experiment metadata."""

from uuid import UUID

from ..contracts import PageInfo, TraderPrincipal
from ..named_experiment_contracts import NamedExperiment, NamedExperimentCreate, NamedExperimentEdit, NamedExperimentsResponse
from ..repositories.named_experiments import NamedExperimentRepository
from ..named_experiment_contracts import NamedExperimentNotFound


class NamedExperimentAuthorityError(RuntimeError):
    """Named experiment commands require an explicit authenticated human owner."""


def experiment_owner(principal: TraderPrincipal | None) -> str:
    """Derive the owner from authenticated identity, rejecting nonhuman namespaces."""
    if principal is None or not principal.principal_id.startswith(("human:", "operator:")) or not principal.principal_id.partition(":")[2].strip():
        raise NamedExperimentAuthorityError("An authenticated human experiment owner is required")
    return principal.principal_id


class NamedExperimentService:
    """Create, reopen, list and optimistically edit owner-bound experiment metadata."""

    def __init__(self, repository: NamedExperimentRepository) -> None:
        """Bind the Console metadata repository."""
        self._repository = repository

    async def create(self, request: NamedExperimentCreate, principal: TraderPrincipal) -> NamedExperiment:
        """Persist or replay one creation request under the authenticated owner."""
        async with self._repository.session(experiment_owner(principal), write=True) as session:
            await session.require_storage()
            return await session.create(request)

    async def get(self, experiment_id: UUID, principal: TraderPrincipal) -> NamedExperiment:
        """Reopen a named experiment without leaking another owner's existence."""
        async with self._repository.session(experiment_owner(principal)) as session:
            await session.require_storage()
            result = await session.get(experiment_id)
        if result is None:
            raise NamedExperimentNotFound("Named experiment not found")
        return result

    async def edit(self, experiment_id: UUID, request: NamedExperimentEdit, principal: TraderPrincipal) -> NamedExperiment:
        """Apply metadata only when the caller's revision remains current."""
        async with self._repository.session(experiment_owner(principal), write=True) as session:
            await session.require_storage()
            return await session.edit(experiment_id, request)

    async def list(self, principal: TraderPrincipal, *, limit: int, offset: int) -> NamedExperimentsResponse:
        """List only the authenticated owner's experiments in the configured scope."""
        async with self._repository.session(experiment_owner(principal)) as session:
            await session.require_storage()
            rows, total = await session.list(limit, offset)
        return NamedExperimentsResponse(items=tuple(rows), page=PageInfo(
            limit=limit, offset=offset, total=total, has_more=offset + limit < total,
        ))
