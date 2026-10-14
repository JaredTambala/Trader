"""Human prospective protocol authoring through the configured Console scope."""

from typing import Annotated, cast
from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.responses import JSONResponse

from ..contracts import ApiError, TraderPrincipal
from ..protocol_proposal_contracts import HumanProtocolProposalRequest, HumanProtocolProposalResponse
from ..services.protocol_proposals import (
    CandidateAuthoringStorageUnavailable, ConsoleDatabaseUnavailable, HumanProtocolProposalService,
    HumanProtocolProposalStorageUnavailable, ProtocolReviewConflict, StrategyCandidateAuthorityError,
    StrategyCandidateIncompatible, StrategyCandidateNotFound,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/strategy-candidates", tags=["protocol-proposals"])


def get_human_protocol_proposal_service(request: Request) -> HumanProtocolProposalService:
    """Resolve the configured human-authoring service without transport-owned persistence."""
    return cast(HumanProtocolProposalService, request.app.state.human_protocol_proposal_service)


@router.post("/{candidate_id}/protocol-proposals", response_model=HumanProtocolProposalResponse, status_code=201,
    responses={401: {"model": ApiError}, 403: {"model": ApiError}, 404: {"model": ApiError},
               409: {"model": ApiError}, 422: {"model": ApiError}, 503: {"model": ApiError}})
async def create_human_protocol_proposal(
    candidate_id: Annotated[str, Path(min_length=1, max_length=200)], request_body: HumanProtocolProposalRequest,
    response: Response, principal: Annotated[TraderPrincipal, Depends(require_operator_principal)],
    service: Annotated[HumanProtocolProposalService, Depends(get_human_protocol_proposal_service)],
) -> HumanProtocolProposalResponse | JSONResponse:
    """Create only an unapproved exploratory protocol from exact accepted candidate evidence."""
    try:
        result = await service.create(candidate_id, request_body, principal)
    except (StrategyCandidateAuthorityError, StrategyCandidateNotFound, StrategyCandidateIncompatible,
            ProtocolReviewConflict, HumanProtocolProposalStorageUnavailable,
            CandidateAuthoringStorageUnavailable, ConsoleDatabaseUnavailable) as exc:
        status, code = 422, "human_protocol_evidence_blocked"
        if isinstance(exc, StrategyCandidateAuthorityError):
            status, code = 403, "human_protocol_owner_required"
        elif isinstance(exc, StrategyCandidateNotFound):
            status, code = 404, "human_protocol_candidate_not_found"
        elif isinstance(exc, ProtocolReviewConflict):
            status, code = 409, "human_protocol_conflict"
        elif isinstance(exc, (HumanProtocolProposalStorageUnavailable, CandidateAuthoringStorageUnavailable, ConsoleDatabaseUnavailable)):
            status, code = 503, "human_protocol_storage_unavailable"
        message = "Console database is unavailable" if isinstance(exc, ConsoleDatabaseUnavailable) else str(exc)
        return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(mode="json"),
                            headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return result
