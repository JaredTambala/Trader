"""Authenticated public dialogue and version-bound human component commands."""

from collections.abc import Awaitable
from typing import Annotated, Any, TypeVar, cast

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from trader_research.governance import ComponentDecisionCommand
from trader_research.governance.agentic import TurnCommand

from ..contracts import ApiError, TraderPrincipal
from ..research_authoring_contracts import (
    ComponentAttemptPage, ComponentCheckRequest, ComponentCheckResponse, ComponentCreateRequest,
    ComponentDecisionResponse, ComponentOpenRequest, ComponentReceiptPage, ComponentRevisionRequest,
    ComponentWorkingView, ConversationCommandResponse, ConversationHistoryPage, ConversationView,
    SignalDraftRequest, SignalDraftView,
)
from ..services.research_authoring import (
    ComponentDecisionConflict, ComponentDecisionDenied, ComponentDecisionNotFound, ConsoleDatabaseUnavailable,
    ConversationConflict, ConversationNotFound, ResearchArtifactNotFound, ResearchArtifactStoreError,
    ResearchAuthoringAuthorityError, ResearchAuthoringConflict, ResearchAuthoringInvalid,
    ResearchAuthoringService, ResearchAuthoringStorageUnavailable,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/research", tags=["research-authoring"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}
Identity = Annotated[str, Path(min_length=1, max_length=200)]
Principal = Annotated[TraderPrincipal, Depends(require_operator_principal)]
Limit = Annotated[int, Query(ge=1, le=100)]
After = Annotated[int, Query(ge=0)]
T = TypeVar("T")


def get_research_authoring_service(request: Request) -> ResearchAuthoringService:
    """Resolve the normal application-composed service, with no request-owned identity."""
    return cast(ResearchAuthoringService, request.app.state.research_authoring_service)


Service = Annotated[ResearchAuthoringService, Depends(get_research_authoring_service)]


async def _run(response: Response, operation: Awaitable[T]) -> T | JSONResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await operation
    except Exception as exc:
        mapping = (
            (ResearchAuthoringAuthorityError, 403, "research_human_required"),
            ((ComponentDecisionNotFound, ConversationNotFound, ResearchArtifactNotFound), 404, "research_not_found"),
            ((ComponentDecisionConflict, ConversationConflict, ResearchAuthoringConflict), 409, "research_revision_conflict"),
            (ComponentDecisionDenied, 409, "research_evidence_or_authority_unavailable"),
            ((ResearchAuthoringInvalid, ValueError), 422, "research_request_invalid"),
            (ResearchAuthoringStorageUnavailable, 503, "research_storage_unavailable"),
            ((ConsoleDatabaseUnavailable, ResearchArtifactStoreError), 503, "research_storage_unavailable"),
        )
        for error_type, status, code in mapping:
            if isinstance(exc, error_type):
                message = "Research storage is unavailable or not installed" if status == 503 else str(exc)
                return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(),
                                    headers={"Cache-Control": "no-store"})
        raise


@router.post("/conversations/{conversation_id}/signal-draft", response_model=SignalDraftView, responses=_ERRORS)
async def signal_draft(conversation_id: Identity, request_body: SignalDraftRequest, response: Response,
                       principal: Principal, service: Service) -> SignalDraftView | JSONResponse:
    """Open, preview, check or freeze the two editor files for one exact owned revision."""
    return await _run(response, service.signal_draft(conversation_id, request_body, principal))


@router.post("/components", response_model=ComponentWorkingView, status_code=201, responses=_ERRORS)
async def create_component(request_body: ComponentCreateRequest, response: Response,
                           principal: Principal, service: Service) -> ComponentWorkingView | JSONResponse:
    """Retain an original canonical definition and operational root without accepting it."""
    return await _run(response, service.create_component(request_body, principal))


@router.post("/components/open", response_model=ComponentWorkingView, responses=_ERRORS)
async def open_component(request_body: ComponentOpenRequest, response: Response,
                         principal: Principal, service: Service) -> ComponentWorkingView | JSONResponse:
    """Open an existing exact root, retaining its current selection on retry."""
    return await _run(response, service.open_component(request_body, principal))


@router.get("/components/{working_id}", response_model=ComponentWorkingView, responses=_ERRORS)
async def read_component(working_id: Identity, response: Response,
                         principal: Principal, service: Service) -> ComponentWorkingView | JSONResponse:
    """Reopen owned current state without mutation or growing history payloads."""
    return await _run(response, service.read_component(working_id, principal))


@router.post("/components/{working_id}/revisions", response_model=ComponentDecisionResponse, responses=_ERRORS)
async def revise_component(working_id: Identity, request_body: ComponentRevisionRequest, response: Response,
                           principal: Principal, service: Service) -> ComponentDecisionResponse | JSONResponse:
    """Commit a manual successor and exact working-selection receipt together."""
    return await _run(response, service.revise_component(working_id, request_body, principal))


@router.post("/components/{working_id}/formal-checks", response_model=ComponentCheckResponse, responses=_ERRORS)
async def check_component(working_id: Identity, request_body: ComponentCheckRequest, response: Response,
                          principal: Principal, service: Service) -> ComponentCheckResponse | JSONResponse:
    """Retain actual independent semantic checks, including blocked outcomes."""
    return await _run(response, service.check_component(working_id, request_body, principal))


@router.post("/components/{working_id}/decisions", response_model=ComponentDecisionResponse, responses=_ERRORS)
async def decide_component(working_id: Identity, request_body: ComponentDecisionCommand, response: Response,
                           principal: Principal, service: Service) -> ComponentDecisionResponse | JSONResponse:
    """Record separate human meaning acceptance, work authorization or exact checked adoption."""
    return await _run(response, service.decide_component(working_id, request_body, principal))


@router.get("/components/{working_id}/receipts", response_model=ComponentReceiptPage, responses=_ERRORS)
async def component_receipts(working_id: Identity, response: Response, principal: Principal,
                             service: Service, after_revision: After = 0, limit: Limit = 30) -> ComponentReceiptPage | JSONResponse:
    """Read one bounded page of immutable human decision receipts."""
    return await _run(response, service.component_receipts(working_id, principal, after_revision=after_revision, limit=limit))


@router.get("/components/{working_id}/attempts", response_model=ComponentAttemptPage, responses=_ERRORS)
async def component_attempts(working_id: Identity, response: Response, principal: Principal,
                             service: Service, after_revision: After = 0, limit: Limit = 30) -> ComponentAttemptPage | JSONResponse:
    """Read original reservations with their actual pending, failed or ambiguous outcomes."""
    return await _run(response, service.component_attempts(working_id, principal, after_revision=after_revision, limit=limit))


@router.post("/conversations", response_model=ConversationCommandResponse, status_code=201, responses=_ERRORS)
async def start_conversation(request_body: TurnCommand, response: Response, principal: Principal,
                             service: Service) -> ConversationCommandResponse | JSONResponse:
    """Persist an idea and an idempotent receipt without claiming model execution."""
    return await _run(response, service.start_conversation(request_body, principal))


@router.get("/conversations/{conversation_id}", response_model=ConversationView, responses=_ERRORS)
async def read_conversation(conversation_id: Identity, response: Response, principal: Principal,
                            service: Service) -> ConversationView | JSONResponse:
    """Read the actual current revision and bounded selected context."""
    return await _run(response, service.read_conversation(conversation_id, principal))


@router.post("/conversations/{conversation_id}/turns", response_model=ConversationCommandResponse, responses=_ERRORS)
async def submit_turn(conversation_id: Identity, request_body: TurnCommand, response: Response,
                      principal: Principal, service: Service) -> ConversationCommandResponse | JSONResponse:
    """Record an exact public intent, question answer or stop request."""
    return await _run(response, service.submit_turn(conversation_id, request_body, principal))


@router.get("/conversations/{conversation_id}/turns", response_model=ConversationHistoryPage, responses=_ERRORS)
async def conversation_history(conversation_id: Identity, response: Response, principal: Principal,
                               service: Service, after_sequence: After = 0, limit: Limit = 30) -> ConversationHistoryPage | JSONResponse:
    """Page deliberate public dialogue and actual dispatch state, never a provider transcript."""
    return await _run(response, service.conversation_history(conversation_id, principal, after_sequence=after_sequence, limit=limit))
