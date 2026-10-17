"""Authenticated human execution through canonical candidate and ResearchJob admission."""

from trader.runtime.operator_control import is_human_operator_principal
from ..diagnostics import job_event

from ..candidate_execution_contracts import CandidateExecutionRequest, CandidateExecutionResponse
from ..contracts import TraderPrincipal
from ..repositories.candidate_executions import (
    CandidateExecutionConflict, CandidateExecutionNotFound, CandidateExecutionRepository,
)
from ..repositories.candidate_executions_schema import CandidateExecutionStorageUnavailable
from ..repositories.database import ConsoleDatabaseUnavailable
from ..repositories.hypothesis_briefs import HypothesisBriefEvidenceInvalid
from ..repositories.hypothesis_briefs_schema import HypothesisBriefStorageUnavailable
from ..repositories.candidate_authoring_schema import CandidateAuthoringStorageUnavailable
from ..repositories.saved_data_scopes_schema import SavedDataScopeStorageUnavailable
from ..repositories.protocol_reviews import ProtocolReviewConflict, ProtocolReviewNotFound
from ..repositories.protocol_reviews_schema import ProtocolReviewStorageUnavailable
from ..repositories.strategy_candidates import StrategyCandidateAuthorityError, StrategyCandidateIncompatible, StrategyCandidateNotFound

__all__ = ["CandidateExecutionService", "CandidateExecutionConflict", "CandidateExecutionNotFound",
           "CandidateExecutionStorageUnavailable", "ConsoleDatabaseUnavailable", "StrategyCandidateAuthorityError",
           "StrategyCandidateIncompatible", "StrategyCandidateNotFound"]


class CandidateExecutionService:
    """Bind actual human attribution and deployment-controlled execution provenance."""

    def __init__(self, repository: CandidateExecutionRepository, *, code_identity: str | None = None,
                 environment_identity: str | None = None) -> None:
        """Bind persistence and trusted pins which the configured worker must match."""
        self._repository = repository
        self._code_identity = code_identity
        self._environment_identity = environment_identity

    @staticmethod
    def _owner(principal: TraderPrincipal) -> str:
        if not is_human_operator_principal(principal.principal_id):
            raise StrategyCandidateAuthorityError("Candidate execution requires an authenticated human operator")
        return principal.principal_id

    async def submit(self, candidate_id: str, request: CandidateExecutionRequest,
                     principal: TraderPrincipal) -> CandidateExecutionResponse:
        """Queue the exact approved candidate once using server-controlled worker pins."""
        owner = self._owner(principal)
        if not self._code_identity or not self._environment_identity:
            raise CandidateExecutionStorageUnavailable("Configure trusted Research worker code and environment identities before execution")
        try:
            result = await self._repository.submit(candidate_id, request, owner, self._code_identity, self._environment_identity)
            job_event("console.job.admitted", "Durable research job receipt available", job_id=result.job_id,
                      attempt=result.attempt, status=result.status, reused=result.idempotent_replay, kind="research")
            return result
        except (HypothesisBriefEvidenceInvalid, ProtocolReviewConflict, ProtocolReviewNotFound) as exc:
            raise CandidateExecutionConflict(str(exc)) from exc
        except (HypothesisBriefStorageUnavailable, CandidateAuthoringStorageUnavailable, SavedDataScopeStorageUnavailable, ProtocolReviewStorageUnavailable) as exc:
            raise CandidateExecutionStorageUnavailable(str(exc)) from exc

    async def get(self, candidate_id: str, job_id: str, principal: TraderPrincipal) -> CandidateExecutionResponse:
        """Read the durable lifecycle under the same authenticated owner and scope."""
        try:
            return await self._repository.get(candidate_id, job_id, self._owner(principal))
        except ProtocolReviewNotFound as exc:
            raise CandidateExecutionConflict(str(exc)) from exc
