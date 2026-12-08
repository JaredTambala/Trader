"""Authenticated human authoring and conversation commands over actual Research services."""

from __future__ import annotations

import asyncio
from pathlib import Path

from trader_console_api.investigation_editors import InvestigationEditors, editor_key
from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import ApplicationResult, ArtifactReference
from trader_research.foundation import ResearchArtifactNotFound as ResearchArtifactNotFound
from trader_research.foundation import ResearchArtifactStoreError as ResearchArtifactStoreError
from trader_research.governance import ComponentDecisionCommand, ComponentWorkingState
from trader_research.governance import ComponentDecisionConflict as ComponentDecisionConflict
from trader_research.governance import ComponentDecisionDenied as ComponentDecisionDenied
from trader_research.governance import ComponentDecisionNotFound as ComponentDecisionNotFound
from trader_research.governance.agentic import PublicConversation, TurnCommand
from trader_research.governance.agentic import ConversationConflict as ConversationConflict
from trader_research.governance.agentic import ConversationNotFound as ConversationNotFound

from ..contracts import TraderPrincipal
from ..research_authoring_contracts import (
    ComponentAttemptPage, ComponentCheckRequest, ComponentCheckResponse, ComponentCreateRequest,
    ComponentDecisionResponse, ComponentOpenRequest, ComponentReceiptPage, ComponentRevisionRequest,
    ComponentWorkingView, ConversationCommandResponse, ConversationHistoryPage,
    ConversationView, SignalDraftRequest, SignalDraftView,
)
from .signal_drafts import draft_base, signal_draft
from ..repositories.research_authoring import (
    ResearchAuthoringRepository, ResearchAuthoringSession,
)
from ..repositories.research_authoring import ResearchAuthoringConflict as ResearchAuthoringConflict
from ..repositories.research_authoring import ResearchAuthoringStorageUnavailable as ResearchAuthoringStorageUnavailable
from ..contracts import ConsoleDatabaseUnavailable as ConsoleDatabaseUnavailable


class ResearchAuthoringAuthorityError(RuntimeError):
    """Only an authenticated human may use this private Console command boundary."""


class ResearchAuthoringInvalid(RuntimeError):
    """Submitted component meaning or exact evidence does not satisfy its contract."""


class ResearchAuthoringService:
    """Translate authenticated HTTP intent without duplicating domain decision logic.

    Formal commands record public intent. Explicit local draft checks delegate
    a saved snapshot to the isolated Research container after the transaction.
    """

    def __init__(self, repository: ResearchAuthoringRepository, *, editor_ports: dict[str, int] | None = None,
                 workspaces: dict[str, Path] | None = None, source_root: Path | None = None,
                 draft_image: str | None = None, editors: InvestigationEditors | None = None) -> None:
        """Bind the server-owned repository and transactional scope."""
        self._repository = repository
        self._editor_ports = dict(editor_ports or {})
        self._workspaces = dict(workspaces or {})
        self._source_root = source_root
        self._draft_image = draft_image
        self._editors = editors
        self._draft_check = asyncio.Lock()

    async def signal_draft(self, conversation_id: str, request: SignalDraftRequest,
                           principal: TraderPrincipal) -> SignalDraftView:
        """Resolve both owned resources before any local file or container access."""
        conversation = await self.read_conversation(conversation_id, principal)
        if not conversation.editable_workspace or not self._source_root or not self._draft_image:
            raise ResearchAuthoringInvalid("No writable investigation is configured for this conversation.")
        key = editor_key(conversation_id, _owner(principal), self._editor_ports, self._editors)
        if key is None:
            raise ResearchAuthoringInvalid("The investigation editor is unavailable.")
        trusted = self._source_root / key
        if trusted.parent != self._source_root:
            raise ResearchAuthoringInvalid("Invalid editor binding.")
        base, initial = await self._repository.execute(_owner(principal), lambda session: draft_base(session, request))
        args = (self._workspaces[key], trusted, self._draft_image, request, base, initial)
        try:
            if request.action == "check":
                if self._draft_check.locked():
                    raise ComponentDecisionConflict("Another draft check is running. Retry when it finishes.")
                async with self._draft_check:
                    return await asyncio.to_thread(signal_draft, *args)
            return await asyncio.to_thread(signal_draft, *args)
        except OSError as exc:
            raise ResearchAuthoringInvalid("Cannot read this draft. Reopen it and check that both files are saved.") from exc

    async def create_component(self, request: ComponentCreateRequest, principal: TraderPrincipal) -> ComponentWorkingView:
        """Retain canonical original meaning and open its root in one transaction."""
        owner = _owner(principal)
        def create(session: ResearchAuthoringSession) -> ComponentWorkingView:
            if request.definition.get("predecessor") is not None:
                raise ResearchAuthoringInvalid("Create a manual revision through the existing working root")
            if "book_links" in request.definition:
                raise ResearchAuthoringInvalid("Book links must come from verified research readings")
            result = session.methods.define(request.definition)
            _require_result(result)
            reference = ArtifactReference(**result.artifacts["definition"])
            return _working_view(session, session.decisions.create(reference))
        return await self._repository.execute(owner, create)

    async def open_component(self, request: ComponentOpenRequest, principal: TraderPrincipal) -> ComponentWorkingView:
        """Establish operational state for an existing exact root without approval."""
        return await self._repository.execute(_owner(principal),
            lambda session: _working_view(session, session.decisions.create(request.definition_ref)))

    async def read_component(self, working_id: str, principal: TraderPrincipal) -> ComponentWorkingView:
        """Read the current exact owned selection without creating or accepting it."""
        return await self._repository.component(working_id, _owner(principal))

    async def revise_component(self, working_id: str, request: ComponentRevisionRequest,
                               principal: TraderPrincipal) -> ComponentDecisionResponse:
        """Atomically retain a manual successor and its revision-checked selection receipt."""
        owner = _owner(principal)
        def revise(session: ResearchAuthoringSession) -> ComponentDecisionResponse:
            session.decisions.read(working_id)
            if "predecessor" in request.definition:
                raise ResearchAuthoringInvalid("The exact base_ref supplies the successor's predecessor")
            if "book_links" in request.definition:
                raise ResearchAuthoringInvalid("Manual edits inherit book links from the exact base revision")
            base = session.decisions.evidence.get_definition(request.base_ref).to_dict()
            result = session.methods.define({
                **request.definition, "predecessor": request.base_ref.to_dict(),
                **({"book_links": base["book_links"]} if "book_links" in base else {}),
            })
            _require_result(result)
            reference = ArtifactReference(**result.artifacts["definition"])
            receipt = session.decisions.decide(working_id, ComponentDecisionCommand(
                operation_key=request.operation_key, expected_revision=request.expected_revision,
                action="select_version", definition_ref=reference, rationale=request.rationale))
            return ComponentDecisionResponse(receipt=receipt, working=_working_view(session, session.decisions.read(working_id)))
        return await self._repository.execute(owner, revise)

    async def check_component(self, working_id: str, request: ComponentCheckRequest,
                              principal: TraderPrincipal) -> ComponentCheckResponse:
        """Retain actual formal outcomes for an exact version recorded by this root."""
        owner = _owner(principal)
        def check(session: ResearchAuthoringSession) -> ComponentCheckResponse:
            state = session.decisions.read(working_id)
            references = (state.initial_definition_ref, state.definition_ref,
                          *(receipt.command.definition_ref for receipt in state.receipts))
            if request.definition_ref not in references:
                raise ComponentDecisionNotFound("This exact definition is not recorded in the owned working item")
            result = session.methods.validate(request.definition_ref)
            if "formal_report" not in result.artifacts:
                _require_result(result)
                raise ResearchAuthoringInvalid("Formal checking returned no retained report")
            return ComponentCheckResponse(
                definition_ref=request.definition_ref,
                formal_report_ref=ArtifactReference(**result.artifacts["formal_report"]),
                reference_cases_ref=(ArtifactReference(**result.artifacts["reference_cases"])
                                     if "reference_cases" in result.artifacts else None),
                report=dict(result.data["formal_report"]), working=_working_view(session, state))
        return await self._repository.execute(owner, check)

    async def decide_component(self, working_id: str, request: ComponentDecisionCommand,
                               principal: TraderPrincipal) -> ComponentDecisionResponse:
        """Use the sole human decision owner for accept, authorize, adopt, reject and selection."""
        owner = _owner(principal)
        def decide(session: ResearchAuthoringSession) -> ComponentDecisionResponse:
            if request.action in {"authorize_work", "adopt"}:
                state = session.decisions.read(working_id)
                if not any(receipt.command.operation_key == request.operation_key for receipt in state.receipts):
                    _require_runtime_signal(session, request.definition_ref)
            receipt = session.decisions.decide(working_id, request)
            return ComponentDecisionResponse(receipt=receipt, working=_working_view(session, session.decisions.read(working_id)))
        return await self._repository.execute(owner, decide)

    async def component_receipts(self, working_id: str, principal: TraderPrincipal, *,
                                 after_revision: int, limit: int) -> ComponentReceiptPage:
        """Read a bounded SQL page of immutable human facts after authorizing its root."""
        _page(after_revision, limit)
        return await self._repository.receipts(working_id, _owner(principal), after_revision, limit)

    async def component_attempts(self, working_id: str, principal: TraderPrincipal, *,
                                 after_revision: int, limit: int) -> ComponentAttemptPage:
        """Read bounded original reservations with their actual current outcome."""
        _page(after_revision, limit)
        return await self._repository.attempts(working_id, _owner(principal), after_revision, limit)

    async def start_conversation(self, request: TurnCommand, principal: TraderPrincipal) -> ConversationCommandResponse:
        """Persist the first public idea and return its authentic intent receipt."""
        owner = _owner(principal)
        def start(session: ResearchAuthoringSession) -> ConversationCommandResponse:
            state, receipt = session.conversations.start(request)
            return ConversationCommandResponse(receipt=receipt, conversation=self._with_editor(_conversation_view(state), owner, reserve=True))
        return await self._repository.execute(owner, start)

    async def read_conversation(self, conversation_id: str, principal: TraderPrincipal) -> ConversationView:
        """Read bounded public context without returning the complete transcript."""
        owner = _owner(principal)
        return self._with_editor(await self._repository.conversation(conversation_id, owner), owner)

    def _with_editor(self, conversation: ConversationView, owner: str, *, reserve: bool = False) -> ConversationView:
        key = editor_key(conversation.conversation_id, owner, self._editor_ports, self._editors, reserve=reserve)
        port = self._editor_ports.get(key) if key else None
        editable = bool(port and self._draft_image and key in self._workspaces)
        return conversation.model_copy(update={"editor_port": port, "editable_workspace": editable})

    async def submit_turn(self, conversation_id: str, request: TurnCommand,
                          principal: TraderPrincipal) -> ConversationCommandResponse:
        """Record exact retry, answer, revision or stop intent without dispatching a model."""
        owner = _owner(principal)
        def submit(session: ResearchAuthoringSession) -> ConversationCommandResponse:
            if request.intent == "execute" and request.context.selected_ref is not None:
                state = session.conversations.read(conversation_id)
                if not any(turn.operation_key == request.operation_key for turn in state.turns):
                    _require_runtime_signal(session, request.context.selected_ref)
            if self._editors and request.intent in ("execute", "check_retained"):
                session.conversations.read(conversation_id)
                if editor_key(conversation_id, owner, self._editor_ports, self._editors, reserve=True) is None:
                    raise ResearchAuthoringInvalid("No free investigation editor. Add a private local slot and retry.")
            receipt = session.conversations.submit(conversation_id, request)
            return ConversationCommandResponse(receipt=receipt,
                conversation=self._with_editor(_conversation_view(session.conversations.read(conversation_id)), owner))
        return await self._repository.execute(owner, submit)

    async def conversation_history(self, conversation_id: str, principal: TraderPrincipal, *,
                                    after_sequence: int, limit: int) -> ConversationHistoryPage:
        """Reopen a page of deliberate public turns and actual dispatch dispositions."""
        _page(after_sequence, limit)
        return await self._repository.history(conversation_id, _owner(principal), after_sequence, limit)


def _require_runtime_signal(session: ResearchAuthoringSession, ref: ArtifactReference) -> None:
    """Only an accepted bar contract can become a new Console runtime signal."""
    if ref.artifact_type == "component_definition":
        definition = session.decisions.evidence.get_definition(ref)
        if definition.kind == "signal" and definition.to_dict()["operation"] != "bar_signal_v1":
            raise ComponentDecisionDenied("Ask Methods to propose a revision over completed OHLCV bars before authorizing a Trader Signal.")


def _owner(principal: TraderPrincipal) -> str:
    if not is_human_operator_principal(principal.principal_id):
        raise ResearchAuthoringAuthorityError("Research authoring requires the authenticated human owner")
    return principal.principal_id


def _require_result(result: ApplicationResult) -> None:
    if not result.ok:
        if any(error.get("code") == "component_unavailable" for error in result.errors):
            raise ComponentDecisionNotFound("Exact component evidence is unavailable in this owner/scope")
        message = "; ".join(str(error.get("message", "Canonical component validation failed")) for error in result.errors)
        raise ResearchAuthoringInvalid(message)


def _working_view(session: ResearchAuthoringSession, state: ComponentWorkingState) -> ComponentWorkingView:
    definition = session.decisions.evidence.get_definition(state.definition_ref)
    latest = next((item for item in reversed(state.attempts) if item.pins.definition_ref == state.definition_ref), None)
    meaning = next((receipt for receipt in reversed(state.receipts) if receipt.receipt_id == state.meaning_receipt_id), None)
    grant = next((r for r in reversed(state.receipts) if r.receipt_id == state.authorization_receipt_id), None)
    remaining = None
    if grant and grant.command.budget and grant.pins and grant.pins.definition_ref == state.definition_ref:
        used = sum(a.authorization_receipt_id == grant.receipt_id for a in state.attempts)
        remaining = max(0, grant.command.budget.max_attempts - used)
    return ComponentWorkingView(working_id=state.working_id, revision=state.revision,
        accepted_formal_report_sha256=meaning.pins.formal_report_ref.metadata["payload_sha256"] if meaning and meaning.pins else None,
        definition_ref=state.definition_ref, definition=definition.to_dict(),
        meaning_receipt_id=state.meaning_receipt_id, authorization_receipt_id=state.authorization_receipt_id,
        adoption_receipt_id=state.adoption_receipt_id, latest_attempt=latest, remaining_checks=remaining)


def _conversation_view(state: PublicConversation) -> ConversationView:
    active = next((item for item in state.attempts if item.attempt_id == state.active_attempt_id), None)
    return ConversationView(conversation_id=state.conversation_id, revision=state.revision,
        context=state.context, snapshot=state.snapshot(), active_attempt=active)


def _page(after: int, limit: int) -> None:
    if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ResearchAuthoringInvalid("History requires a nonnegative cursor and page size 1–100")
