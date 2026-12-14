"""Trusted conversation authority surrounding actual specialist MCP invocations.

This application adapter resolves public turn and human-decision facts. Models
never call these services: specialist capability execution uses the injected
SDK MCP connection and the existing Methods or Engineering graph.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from langgraph.checkpoint.base import BaseCheckpointSaver

from trader_mcp.protocol.authoring import AuthoringToolContext, ROLE_TOOL_POLICY
from trader_mcp.protocol.contracts import SideEffect
from trader_research.foundation import ArtifactReference, BookLink, json_payload_hash
from trader_research.governance import (
    AgentBudget, AuthoringReservation, ComponentDecisionReceipt, ComponentDecisionService, ComponentWorkingState,
    ConversationContext, ConversationService, DOMAIN_OWNER_BY_ARTIFACT_TYPE, ResearchSession,
)

from trader_agents.checkpointing import specialist_thread_config
from trader_agents.checkpointing.session_writer import check_session_writer
from trader_agents.contracts.authoring import AuthoringDelegationChoice, AuthoringInvocation, MethodsAuthoringTask
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.contracts.domain import AgentRole, CanonicalEvidenceRef, SpecialistDelegation, SpecialistReturn
from trader_agents.contracts.methods import (
    METHODS_ARTIFACT_TYPES, FailedFormalCheck, MethodsAuthority, MethodsInterface, MethodsLimits, MethodsRequest, ComponentResearchEntry,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.middleware import validate_pending_command
from trader_agents.model_runtime.native_state import AgentInvocationPins, NATIVE_CHECKPOINT_VERSION
from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_agents.specialists.strategy_engineering import BuildContract, StrategyEngineeringAgent, engineering_invocation_id
from trader_agents.specialists.component_engineering import component_operation_key

if TYPE_CHECKING:
    from .conversation import ConversationAuthoringWorker


OpenAuthoringMcp = Callable[
    [AuthoringToolContext, AuthoringInvocation], AbstractAsyncContextManager[McpSessionBinding]
]

COMPONENT_EVIDENCE_TYPES = METHODS_ARTIFACT_TYPES | {"implementation_version", "implementation_validation_report"}


async def authoring_reconciliation_ready(
    invocation: AuthoringInvocation, worker: ConversationAuthoringWorker,
) -> bool:
    """Admit review recovery only for the exact terminal source reservations."""
    if invocation.working_id is None:
        return False
    terminal = await terminal_authoring_reservations(invocation, worker)
    if not terminal:
        return False
    revision = invocation.selected_revision
    current = worker.decisions.read(invocation.working_id)
    if (current.definition_ref != invocation.context.selected_ref
            or current.meaning_receipt_id != invocation.meaning_receipt_id
            or current.authorization_receipt_id != invocation.authorization_receipt_id
            or any(item.revision > revision for item in current.receipts)):
        return False
    progress = [item for item in current.attempts if item.revision > revision]
    return (current.revision == revision + len(progress)
            and {item.reservation_id for item in progress} == {item.reservation_id for item in terminal})


async def terminal_authoring_reservations(
    invocation: AuthoringInvocation, worker: ConversationAuthoringWorker,
) -> tuple[AuthoringReservation, ...]:
    """Join source outcomes to native Engineering commands for historical closure."""
    if invocation.working_id is None:
        return ()
    decisions = worker.decisions
    current = decisions.read(invocation.working_id)
    authority = next((item for item in current.receipts
        if item.receipt_id == invocation.authorization_receipt_id
        and item.command.action == "authorize_work" and item.meaning_receipt_id == invocation.meaning_receipt_id
        and item.pins is not None and item.pins.definition_ref == invocation.context.selected_ref), None)
    if authority is None:
        return ()
    session = worker._session(invocation)
    program = worker.programs.for_role(AgentRole.STRATEGY_ENGINEERING)
    profile = worker.model_profiles.get(session.model_profile_id)
    terminal: list[AuthoringReservation] = []
    for delegation in await worker.authoring_delegations(invocation):
        saved = await worker.checkpointer.aget_tuple(specialist_thread_config(
            session_id=session.session_id, delegation_id=delegation.delegation_id))
        if saved is None:
            continue
        request = _engineering_request(invocation, delegation, authority)
        pins = AgentInvocationPins(
            session_id=session.session_id, session_digest=session.session_digest,
            invocation_id=engineering_invocation_id(delegation, request), role=AgentRole.STRATEGY_ENGINEERING,
            program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=worker.tool_catalogue.catalogue_id,
        )
        state = saved.checkpoint["channel_values"]
        if (type(state.get("checkpoint_version")) is not int
                or state["checkpoint_version"] != NATIVE_CHECKPOINT_VERSION):
            return ()
        if (state.get("pins") != pins.model_dump(mode="json")
                or state.get("role_state", {}).get("invocation_id") != pins.invocation_id):
            return ()
        try:
            matched = _native_submission_outcomes(state, current, request, delegation)
        except (KeyError, TypeError, ValueError):
            return ()
        terminal.extend(matched)
    return tuple(sorted(terminal, key=lambda item: item.revision))


def _engineering_request(
    invocation: AuthoringInvocation, delegation: SpecialistDelegation, authority: ComponentDecisionReceipt,
) -> ComponentEngineeringRequest:
    if invocation.working_id is None or authority.pins is None or authority.command.budget is None:
        raise ValueError("Engineering needs the retained working record and exact authority")
    return ComponentEngineeringRequest(
        session_id=delegation.session_id, branch_id=delegation.branch_id,
        conversation_id=invocation.conversation_id, working_id=invocation.working_id,
        pins=authority.pins, expected_revision=invocation.selected_revision,
        authorization_receipt_id=authority.receipt_id,
        max_repairs=min(2, delegation.reserved_revisions, authority.command.budget.max_attempts - 1),
    )


def _native_submission_outcomes(
    state: Mapping[str, Any], current: ComponentWorkingState, request: ComponentEngineeringRequest,
    delegation: SpecialistDelegation,
) -> tuple[AuthoringReservation, ...]:
    lifecycle = state["role_state"]["lifecycle"]
    if lifecycle["component_request_digest"] != json_payload_hash(request.model_dump(mode="json")):
        raise ValueError("checkpointed source history belongs to a different Engineering request")
    commands = list(lifecycle["submission_history"])
    if any(not isinstance(item["attempt_digest"], str) or len(item["attempt_digest"]) != 64
           for item in commands):
        raise ValueError("settled source history must identify the exact terminal attempt")
    command = validate_pending_command(state)
    if command is not None and command.tool_name == "research_submit_python_revision":
        if command.recovery != "reconcile":
            raise ValueError("source submission is not reconciliation-only")
        commands.append({"arguments": command.arguments, "attempt_digest": None})
    if len(commands) > request.max_repairs + 1:
        raise ValueError("more submission outcomes than admitted source operations")
    actor = "agent:" + delegation.attempt_id
    attempts = {item.operation_key: item for item in current.attempts if item.actor == actor}
    matched = []
    for repair, retained in enumerate(commands):
        operation = component_operation_key(delegation, repair)
        item = attempts.get(operation)
        arguments = retained["arguments"]
        if (item is None or item.status not in {"completed", "failed"}
                or item.authorization_receipt_id != request.authorization_receipt_id
                or item.pins != request.pins or item.revision <= request.expected_revision
                or arguments["operation_key"] != operation
                or arguments["definition_ref"] != item.pins.definition_ref.to_dict()
                or arguments["formal_report_ref"] != item.pins.formal_report_ref.to_dict()
                or type(arguments["expected_revision"]) is not int or arguments["expected_revision"] != item.revision - 1
                or type(arguments["timeout_seconds"]) is not int or arguments["timeout_seconds"] != item.timeout_seconds
                or retained["attempt_digest"] is not None
                and retained["attempt_digest"] != json_payload_hash(item.model_dump(mode="json"))):
            raise ValueError("checkpointed source submission differs from the terminal reservation")
        matched.append(item)
    return tuple(matched)


def evidence_reference(reference: ArtifactReference) -> CanonicalEvidenceRef:
    """Normalize a verified canonical pin without adding caller-provided ownership."""
    if not reference.uri:
        raise ValueError("Canonical evidence requires an immutable URI.")
    return CanonicalEvidenceRef(artifact_type=reference.artifact_type,
        artifact_id=reference.uri.rsplit("/", 1)[-1], uri=reference.uri,
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[reference.artifact_type],
        payload_sha256=reference.metadata["payload_sha256"])


def artifact_reference(reference: CanonicalEvidenceRef) -> ArtifactReference:
    """Return the sole canonical URI and complete-payload pin shape."""
    return ArtifactReference(artifact_type=reference.artifact_type, uri=reference.uri,
                             metadata={"payload_sha256": reference.payload_sha256})


def tool_context(invocation: AuthoringInvocation, *, requested_by: str, role: AgentRole,
                 delegation: SpecialistDelegation | None = None) -> AuthoringToolContext:
    """Intersect actual role capabilities with this admitted turn's effect authority."""
    governance_role = {AgentRole.RESEARCH_COORDINATOR: "research_coordinator",
        AgentRole.QUANTITATIVE_METHODS: "quant_methods_agent",
        AgentRole.STRATEGY_ENGINEERING: "strategy_engineering_agent"}[role]
    effects = {SideEffect.READ_ONLY}
    if delegation and "local_mutating" in delegation.permitted_side_effects:
        if (role is AgentRole.QUANTITATIVE_METHODS and invocation.definition_work_authorized
                or role is AgentRole.STRATEGY_ENGINEERING and invocation.authorization_receipt_id):
            effects.add(SideEffect.LOCAL_MUTATING)
    actor_id = delegation.attempt_id if delegation else invocation.attempt_id
    return AuthoringToolContext(requested_by=requested_by, scope_id=invocation.scope_id,
        actor="agent:" + actor_id, role=governance_role, conversation_id=invocation.conversation_id,
        attempt_id=actor_id, delegation_id=delegation.delegation_id if delegation else invocation.attempt_id,
        capabilities=ROLE_TOOL_POLICY[governance_role], effects=frozenset(effects),
        working_id=invocation.working_id,
        definition_ref=invocation.context.selected_ref if role is AgentRole.STRATEGY_ENGINEERING else None,
        authorization_receipt_id=invocation.authorization_receipt_id,
        seeds={"python": 0} if role is AgentRole.STRATEGY_ENGINEERING else {})


@dataclass
class BoundAuthoringExecution:
    """Revalidate one durable turn while keeping agent decisions outside services."""

    invocation: AuthoringInvocation
    conversations: ConversationService
    decisions: ComponentDecisionService
    worker: Any
    reconciling: bool = False

    @property
    def predecessor_books(self) -> tuple[BookLink, ...] | None:
        """Resolve the selected predecessor's bookmarks, including an explicitly unsourced definition."""
        reference = self.invocation.context.selected_ref
        return self.decisions.evidence.get_definition(reference).book_links if reference else None

    @property
    def initial_evidence(self) -> tuple[CanonicalEvidenceRef, ...]:
        """Expose only exact references captured by the actual human turn."""
        context = self.invocation.context
        pins = (*context.evidence_refs, *((context.selected_ref,) if context.selected_ref else ()))
        return tuple(evidence_reference(pin) for pin in pins)

    async def guard(self, *, publishing: bool = False) -> None:
        """Fence cancellation, replacement, lost writer and foreign revision progress."""
        invocation = self.invocation
        await check_session_writer()
        state = self.conversations.read(invocation.conversation_id)
        attempt = next((item for item in state.attempts if item.attempt_id == invocation.attempt_id), None)
        if (attempt is None or state.active_attempt_id != invocation.attempt_id
                or attempt.writer_id != invocation.writer_id or attempt.turn_id != invocation.turn_id
                or attempt.context != invocation.context):
            raise PolicyViolation("authoring_attempt_replaced", "The original attempt no longer owns this conversation.")
        if attempt.stop_requested:
            raise PolicyViolation("authoring_stop_requested", "The owner stopped this attempt; inspect any retained work before continuing.")
        if state.context.selected_ref != invocation.context.selected_ref:
            raise PolicyViolation("authoring_context_changed", "The selected definition changed while this attempt was running.")
        self.conversations.validate_context(invocation.context)
        if invocation.working_id is None:
            return
        revision = invocation.selected_revision
        current = self.decisions.read(invocation.working_id)
        if (current.definition_ref != invocation.context.selected_ref
                or current.meaning_receipt_id != invocation.meaning_receipt_id
                or current.authorization_receipt_id != invocation.authorization_receipt_id
                or any(receipt.revision > revision for receipt in current.receipts)):
            raise PolicyViolation("authoring_human_decision_changed", "A newer human decision supersedes this attempt's selected authority.")
        progress = [item for item in current.attempts if item.revision > revision]
        if current.revision != revision + len(progress):
            raise PolicyViolation("authoring_unknown_revision", "Working revision advanced without an attributable execution reservation.")
        allowed_actors = await self.worker.authoring_actors(invocation)
        if any(item.actor not in allowed_actors or item.authorization_receipt_id != invocation.authorization_receipt_id
               for item in progress):
            raise PolicyViolation("authoring_foreign_execution", "Another execution advanced this working record; review its actual reservation.")

    async def validate_evidence(self, references: Sequence[CanonicalEvidenceRef]) -> None:
        """Resolve public component evidence and this attempt's own session receipts."""
        public = []
        for reference in references:
            if reference.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE.get(reference.artifact_type):
                raise ValueError("evidence names an incompatible canonical owner")
            if reference.artifact_type in COMPONENT_EVIDENCE_TYPES:
                public.append(artifact_reference(reference))
                continue
            if reference.artifact_type not in {"research_session", "agent_decision_receipt"}:
                raise ValueError("evidence is outside this component-authoring responsibility")
            record = self.decisions.artifacts.load_artifact_record(reference.artifact_type, reference.artifact_id)
            expected_session = self.worker.session_id(self.invocation.attempt_id)
            if (json_payload_hash(record.payload) != reference.payload_sha256
                    or record.domain_owner != reference.domain_owner
                    or record.payload.get("session_id") != expected_session):
                raise ValueError("session evidence does not belong to this exact conversation attempt")
        for offset in range(0, len(public), 24):
            self.conversations.validate_context(ConversationContext(evidence_refs=tuple(public[offset:offset + 24])))

    async def run_specialist(self, *, session: ResearchSession, choice: AuthoringDelegationChoice,
                             delegation: SpecialistDelegation, remaining: AgentBudget,
                             checkpointer: BaseCheckpointSaver[Any] | None) -> SpecialistReturn:
        """Execute the real chosen graph over an independently initialized MCP session."""
        await self.guard()
        role = AgentRole(choice.task.role)
        context = tool_context(self.invocation, requested_by=self.conversations.requested_by,
                               role=role, delegation=delegation)
        if isinstance(choice.task, MethodsAuthoringTask):
            context = replace(context, book_links=choice.task.book_links)
        if self.reconciling:
            from trader_mcp.protocol.authoring import authoring_effect
            context = replace(context, capabilities=frozenset(name for name in context.capabilities
                if authoring_effect(name) is SideEffect.READ_ONLY or name == "coding_destroy_workspace"))
        program = self.worker.programs.for_role(role)
        profile = self.worker.model_profiles.get(session.model_profile_id)
        async with self.worker.open_mcp(context, self.invocation) as client:
            if isinstance(choice.task, MethodsAuthoringTask):
                request = self._methods_request(choice.task, delegation, remaining)

                async def guard(request_value: MethodsRequest) -> None:
                    if request_value != request:
                        raise ValueError("Methods changed its exact host-bound request")
                    await self.guard()

                specialist = QuantitativeMethodsAgent(self.worker.model, client,
                    self.worker.tool_catalogue, request_guard=guard, event_emitter=self.worker.event_emitter)
                return await specialist.run(session=session, request=request, program=program,
                                            profile=profile, checkpointer=checkpointer)
            if role is not AgentRole.STRATEGY_ENGINEERING:
                raise PolicyViolation("authoring_specialist_unavailable", "This turn has no qualified Data scope for that responsibility.")
            invocation = self.invocation
            if invocation.working_id is None or invocation.authorization_receipt_id is None:
                raise PolicyViolation("authoring_grant_required", "Engineering requires an exact work grant.")
            authority = self.decisions.get_authoring_authority(invocation.working_id, invocation.authorization_receipt_id)
            if authority.pins is None:
                raise PolicyViolation("authoring_grant_required", "The coding grant must identify the accepted meaning.")
            selected = self.decisions.evidence.get_definition(authority.pins.definition_ref)
            if selected.kind == "signal" and selected.to_dict()["operation"] != "bar_signal_v1":
                raise PolicyViolation("ohlcv_signal_revision_required",
                                      "Request a Methods revision over completed OHLCV bars before building a Trader Signal.")
            build = _engineering_request(invocation, delegation, authority)

            async def check_build(request_value: BuildContract) -> None:
                if request_value != build:
                    raise ValueError("Engineering changed its exact host-bound request")
                await self.guard()

            engineer = StrategyEngineeringAgent(self.worker.model, client, self.worker.tool_catalogue,
                request_guard=check_build, event_emitter=self.worker.event_emitter)
            return await engineer.run(session=session, delegation=delegation, build_contract=build,
                                        program=program, profile=profile, checkpointer=checkpointer)

    def _methods_request(self, task: MethodsAuthoringTask, delegation: SpecialistDelegation,
                         remaining: AgentBudget) -> MethodsRequest:
        invocation = self.invocation
        kind = task.component_kind
        purpose = task.question
        interface = MethodsInterface(input_kind="session_total_return_index" if kind == "signal" else "signed_score_snapshot",
            output_kind="target_weights" if kind == "allocation" else "signed_score_snapshot",
            validator_sha256=invocation.validator_sha256)
        if kind == "signal" and task.signal_interface in {None, "ohlcv_bars"}:
            from trader_research.methodology import bar_validator_digest

            interface = MethodsInterface(input_kind="ohlcv_bars", output_kind="signal_evaluation",
                numerical_profile="finite_scalar", validator_sha256=bar_validator_digest())
        if task.signal_interface == "named_observations":
            from trader_research.methodology import case_validator_digests, review_validator_digest

            interface = MethodsInterface(input_kind="named_observations", output_kind="scalar_score",
                numerical_profile="rational_half_even_12", validator_sha256=review_validator_digest(),
                case_validator_sha256s=case_validator_digests())
        human_text = "\n".join(value for value in (
            "Human request: " + invocation.text,
            ("Original idea: " + invocation.original_idea) if invocation.original_idea else None,
            *(f"Earlier question ({item.reply.field_path}): {item.question_text}\nHuman answer: {item.reply.answer}"
              for item in invocation.prior_clarifications),
            ("Actual question: " + invocation.question_text) if invocation.question_text else None,
        ) if value)
        constraints = tuple(human_text[offset:offset + 800] for offset in range(0, len(human_text), 800))
        if len(constraints) > 16:
            raise PolicyViolation("methods_context_budget", "The complete human context exceeds this bounded Methods request; clarify a smaller question.")
        answers = tuple(item.reply for item in invocation.prior_clarifications)
        if invocation.answer:
            answers += (invocation.answer,)
        failed_check = None
        if invocation.context.selected_ref is not None:
            for reference in invocation.context.evidence_refs:
                if reference.artifact_type != "component_formal_report":
                    continue
                report = self.decisions.evidence.get_formal_report(reference)
                if report.get("definition") != invocation.context.selected_ref.to_dict():
                    raise PolicyViolation("methods_report_target_changed", "Select the formal report for this exact definition.")
                if report.get("valid") is False:
                    if failed_check is not None or report.get("validator_sha256") != interface.validator_sha256:
                        raise PolicyViolation("methods_report_ambiguous", "Select one current failed report for this definition.")
                    failed_check = FailedFormalCheck(report_ref=evidence_reference(reference), blockers=report["blockers"])
        return MethodsRequest(delegation=delegation, working_revision=invocation.turn_revision, failed_check=failed_check,
            component_kind=kind, purpose=purpose,
            entry=ComponentResearchEntry(public_event_id=invocation.turn_id, constraints=constraints,
                document_editions=invocation.context.document_editions or (),
                known_rules=task.source_rules, evidence_notes=task.evidence_notes, book_links=task.book_links,
                unresolved_fields=task.unresolved_fields,
                ingredient_refs=tuple(ref for ref in delegation.required_input_refs
                    if ref.artifact_type == "component_definition" and ref.uri != (
                        invocation.context.selected_ref.uri if invocation.context.selected_ref else None))),
            interface_contract=interface, question_answers=answers,
            authority=MethodsAuthority(requested_by=self.conversations.requested_by, scope_id=invocation.scope_id,
                conversation_id=invocation.conversation_id, working_id=invocation.working_id,
                definition_work_authorized=invocation.definition_work_authorized,
                meaning_receipt_id=invocation.meaning_receipt_id),
            budget=MethodsLimits(max_duration_seconds=min(600, remaining.max_duration_seconds),
                max_revisions=min(8, remaining.max_revisions), max_artifact_bytes=32_000),
            predecessor_ref=(evidence_reference(invocation.context.selected_ref)
                if invocation.context.selected_ref else None))
