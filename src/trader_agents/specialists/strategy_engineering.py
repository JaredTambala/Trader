"""Model/tool control loop for first-slice Strategy Engineering."""

from __future__ import annotations

from trader_agents.checkpointing.budget import ReservedNode

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance import AgentBudget, ResearchSession

from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.checkpointing import (
    SpecialistCheckpointState,
    build_specialist_checkpoint_state,
    checkpoint_safe_observation,
    checkpoint_step,
    specialist_checkpoint_digest,
    specialist_thread_config,
    validate_specialist_checkpoint_state,
)
from trader_agents.contracts.domain import (
    AgentPhase,
    AgentRole,
    BudgetUsage,
    CanonicalEvidenceRef,
    PublicIssue,
    SpecialistConclusion,
    SpecialistDelegation,
    SpecialistReturn,
    SpecialistStatus,
    StrategyAgentTurn,
    StrategyBuildContract,
    ToolCallProposal,
    ToolObservation,
    build_specialist_return,
)
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from .component_engineering import (
    ComponentSubmissionUncertain,
    component_operation_key, execute_pending_component, initial_component_lifecycle,
    prepare_submission, update_component_lifecycle, validate_component_conclusion, validate_component_request,
)
from trader_agents.mcp.runtime import RoleScopedMcpRuntime
from trader_agents.observability.events import (
    AgentErrorCategory,
    AgentEventError,
    AgentEventName,
)
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.projections import (
    project_agent_turn,
    project_checkpoint,
    project_specialist_return,
)
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.model_runtime.structured import (
    StructuredModelRunner,
    StructuredOutputError,
)
from trader_agents.mcp.client import McpToolClient
from trader_agents.observability.tracing import (
    NoOpTraceSink,
    TraceCorrelation,
    TraceSink,
)


@dataclass
class StrategyEngineeringAgent:
    """Investigate, build, and independently admit one exact candidate.

    Attributes:
        model_runner: Strict model invocation boundary.
        mcp_client: Transport used only through the role-scoped MCP runtime.
        tool_catalogue: Code-owned first-slice operation catalogue.
        trace_sink: Optional redacted trace backend.
        event_emitter: Process-scoped semantic event stream.
    """

    model_runner: StructuredModelRunner
    mcp_client: McpToolClient
    tool_catalogue: ToolCatalogue
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)

    async def run(
        self,
        *,
        session: ResearchSession,
        delegation: SpecialistDelegation,
        build_contract: StrategyBuildContract | ComponentEngineeringRequest,
        program: AgentProgram,
        profile: ModelProfile,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> SpecialistReturn:
        """Execute or recover one catalogue/coding/admission invocation.

        Args:
            session: Immutable operator authority and global ceilings.
            delegation: Exact task, branch, side effects, and reservation.
            build_contract: Behaviorally complete approved implementation input.
            program: Exact Strategy Engineering model program.
            profile: Exact admitted model profile.
            checkpointer: Optional isolated operational checkpoint backend.

        Returns:
            Trusted specialist return with immutable evidence and measured use.
        """
        _validate_entry(session, delegation, build_contract, program, profile)
        correlation = _specialist_correlation(
            session=session,
            delegation=delegation,
            program=program,
            profile=profile,
            catalogue=self.tool_catalogue,
        )
        graph = self._build_graph(
            session=session,
            delegation=delegation,
            build_contract=build_contract,
            program=program,
            profile=profile,
            checkpointer=checkpointer,
        )
        initial = build_specialist_checkpoint_state(
            session_id=session.session_id,
            session_digest=session.session_digest,
            delegation=delegation,
            role=AgentRole.STRATEGY_ENGINEERING,
            phase=AgentPhase.INVESTIGATE.value,
            program_id=program.program_id,
            model_profile_id=profile.profile_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
            lifecycle=_initial_lifecycle_state(delegation, build_contract),
        )
        if checkpointer is None:
            output = await graph.ainvoke(initial)
        else:
            config = specialist_thread_config(
                session_id=session.session_id,
                delegation_id=delegation.delegation_id,
            )
            snapshot = await graph.aget_state(config)
            if snapshot.values:
                _validate_checkpoint_identity(
                    snapshot.values,
                    session=session,
                    delegation=delegation,
                    program=program,
                    profile=profile,
                    catalogue=self.tool_catalogue,
                )
                self.event_emitter.emit(
                    name=AgentEventName.CHECKPOINT_RECOVERED,
                    correlation=correlation,
                    role=AgentRole.STRATEGY_ENGINEERING.value,
                    transition_sequence=_checkpoint_sequence(snapshot.values),
                    fields=_checkpoint_fields(snapshot.values),
                )
                if isinstance(build_contract, ComponentEngineeringRequest):
                    validate_component_request(build_contract, snapshot.values["lifecycle"])
                terminal = _terminal_return(snapshot.values)
                if terminal is not None:
                    return self._emit_return(terminal, correlation=correlation)
                if snapshot.values["budget_failure"]:
                    if not isinstance(build_contract, ComponentEngineeringRequest):
                        raise ValueError("unexpected recoverable budget failure outside component authoring")
                    await graph.aupdate_state(config, {"budget_failure": {}}, as_node="model_tool_step")
                output = await graph.ainvoke(None, config, durability="sync")
            else:
                output = await graph.ainvoke(initial, config, durability="sync")
            self.event_emitter.emit(
                name=AgentEventName.CHECKPOINT_SAVED,
                correlation=correlation,
                role=AgentRole.STRATEGY_ENGINEERING.value,
                transition_sequence=_checkpoint_sequence(output),
                fields=_checkpoint_fields(output),
            )
        terminal = _terminal_return(output)
        if terminal is None:
            raise RuntimeError("Strategy specialist graph returned no terminal result")
        return self._emit_return(terminal, correlation=correlation)

    def _emit_return(
        self,
        result: SpecialistReturn,
        *,
        correlation: TraceCorrelation,
    ) -> SpecialistReturn:
        """Emit and return one bounded Strategy specialist result."""
        self.event_emitter.emit(
            name=AgentEventName.SPECIALIST_RETURNED,
            correlation=correlation,
            role=AgentRole.STRATEGY_ENGINEERING.value,
            fields=project_specialist_return(result),
        )
        return result

    def _build_graph(
        self,
        *,
        session: ResearchSession,
        delegation: SpecialistDelegation,
        build_contract: StrategyBuildContract | ComponentEngineeringRequest,
        program: AgentProgram,
        profile: ModelProfile,
        checkpointer: BaseCheckpointSaver[Any] | None,
    ) -> Any:
        """Compile one isolated checkpointed Strategy model/tool loop.

        Complete repository and candidate source stays transient. A recovered
        agent receives hashes and lifecycle facts and must re-read any source it
        still needs through the same role-scoped MCP boundary.
        """
        transient_observations: dict[str, ToolObservation] = {}
        correlation = TraceCorrelation(
            session_id=session.session_id,
            branch_id=delegation.branch_id,
            delegation_id=delegation.delegation_id,
            attempt_id=delegation.attempt_id,
            program_id=program.program_id,
            model_profile_id=profile.profile_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )

        async def step_node(
            checkpoint: SpecialistCheckpointState,
        ) -> SpecialistCheckpointState:
            """Run one model choice or reconcile one retained component source command."""
            _validate_checkpoint_identity(
                checkpoint,
                session=session,
                delegation=delegation,
                program=program,
                profile=profile,
                catalogue=self.tool_catalogue,
            )
            ledger = BudgetLedger(
                _delegation_budget(session, delegation),
                usage=BudgetUsage.model_validate(checkpoint.get("budget_usage", {})),
                duration_limit_ms=delegation.reserved_duration_ms,
            )
            runtime = RoleScopedMcpRuntime(
                client=self.mcp_client,
                catalogue=self.tool_catalogue,
                ledger=ledger,
                trace_sink=self.trace_sink,
                event_emitter=self.event_emitter,
            )
            phase = AgentPhase(str(checkpoint["phase"]))
            observations = [
                ToolObservation.model_validate(item)
                for item in checkpoint.get("observations", [])
            ]
            observed_refs = {
                reference.uri: reference
                for reference in (
                    CanonicalEvidenceRef.model_validate(item)
                    for item in checkpoint.get("evidence_refs", [])
                )
            }
            loop_fingerprints = dict(checkpoint.get("loop_fingerprints", {}))
            lifecycle = dict(checkpoint.get("lifecycle", {}))
            if isinstance(build_contract, ComponentEngineeringRequest):
                validate_component_request(build_contract, lifecycle)
            successful_steps = list(checkpoint.get("successful_steps", []))
            try:
                if isinstance(build_contract, ComponentEngineeringRequest) and lifecycle.get("pending_submission"):
                    context = _policy_context(session=session, delegation=delegation, build_contract=build_contract,
                        program=program, catalogue=self.tool_catalogue, phase=phase, usage=ledger.usage,
                        loop_fingerprints=loop_fingerprints, state=lifecycle, step_sequence=int(checkpoint["step_sequence"]))
                    executions = await execute_pending_component(runtime, context, correlation, build_contract, lifecycle)
                    for execution in executions:
                        observations.append(checkpoint_safe_observation(execution.observation))
                        transient_observations[execution.observation.call_id] = execution.observation
                        for reference in execution.observation.evidence_refs:
                            observed_refs[reference.uri] = reference
                        fingerprint = execution.authorized_call.fingerprint
                        loop_fingerprints[fingerprint] = loop_fingerprints.get(fingerprint, 0) + 1
                    if lifecycle["admission_failed"]:
                        await _cleanup_workspace(runtime=runtime, session=session, delegation=delegation,
                            build_contract=build_contract, program=program, phase=phase, ledger=ledger,
                            loop_fingerprints=loop_fingerprints, state=lifecycle, correlation=correlation)
                    return _validated_update(checkpoint, {
                        "observations": [item.model_dump(mode="json") for item in observations[-24:]],
                        "evidence_refs": [item.model_dump(mode="json") for item in observed_refs.values()],
                        "lifecycle": lifecycle, "budget_usage": ledger.usage.model_dump(mode="json"),
                        "loop_fingerprints": loop_fingerprints, "step_sequence": int(checkpoint["step_sequence"]) + 1,
                    })
                if ledger.usage.model_calls >= delegation.reserved_model_calls:
                    raise PolicyViolation(
                        "delegation_model_budget_exhausted",
                        "Strategy Engineering did not conclude inside its model reservation",
                    )
                context = _policy_context(
                    session=session,
                    delegation=delegation,
                    build_contract=build_contract,
                    program=program,
                    catalogue=self.tool_catalogue,
                    phase=phase,
                    usage=ledger.usage,
                    loop_fingerprints=loop_fingerprints,
                    state=lifecycle,
                    step_sequence=int(checkpoint["step_sequence"]),
                )
                tools = await runtime.available_tools(context)
                invocation = await self.model_runner.invoke(
                    program=program,
                    profile=profile,
                    output_type=StrategyAgentTurn,
                    instruction=(
                        "Choose exactly one next action. Search and compare before "
                        "choose_build. For adapt/author, use only the workspace, "
                        "package, registration, and admission tools. Return a "
                        "grounded conclusion only when lifecycle evidence permits. "
                        + ("This component request pins meaning, not a strategy/order contract. Read the exact component brief "
                           "and current work first; derive kind/name/config only from that brief. Return semantic ambiguities "
                           "through the Coordinator to Methods. Source checks use research_submit_python_revision and the fixed "
                           "independent cases. Never change meaning, expected answers or human decisions. A checked candidate "
                           "with component_disposition human_review may be returned for human review without new code. "
                           "Source-only repair requires unchanged pins, cleanup, remaining authority and a new immutable package."
                           if isinstance(build_contract, ComponentEngineeringRequest) else "")
                    ),
                    public_context={
                        "delegation": delegation.model_dump(mode="json"),
                        "build_contract": build_contract.model_dump(mode="json"),
                        "phase": phase.value,
                        "lifecycle": _public_lifecycle(lifecycle),
                        "available_tools": list(tools),
                        "observations": _model_observations(
                            observations,
                            transient_observations,
                        ),
                        "recovery_note": (
                            "Complete source and command output are not checkpointed. "
                            "Re-read an authorized repository, candidate, or catalogue "
                            "resource when a recovered summary is insufficient."
                        ),
                        "budget_used": ledger.usage.model_dump(mode="json"),
                    },
                    ledger=ledger,
                    correlation=correlation,
                )
                turn = invocation.output
                try:
                    _validate_strategy_turn(
                        turn,
                        successful_steps=successful_steps,
                    )
                except ValueError:
                    self.event_emitter.emit(
                        name=AgentEventName.ACTION_DOMAIN_REJECTED,
                        correlation=correlation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        call_id=invocation.call_id,
                        fields=project_agent_turn(turn),
                        error=AgentEventError(
                            code="strategy_action_rejected",
                            category=AgentErrorCategory.DOMAIN_VALIDATION,
                            message="The Strategy action violated its public domain constraints.",
                        ),
                    )
                    raise
                self.event_emitter.emit(
                    name=AgentEventName.ACTION_DOMAIN_ACCEPTED,
                    correlation=correlation,
                    role=AgentRole.STRATEGY_ENGINEERING.value,
                    call_id=invocation.call_id,
                    fields=project_agent_turn(turn),
                )
                if turn.action == "return_result":
                    conclusion = _required_conclusion(turn)
                    if isinstance(build_contract, ComponentEngineeringRequest) and conclusion.status is SpecialistStatus.READY:
                        current = ToolCallProposal(
                            call_id=f"component-final-work-{checkpoint['step_sequence']}",
                            tool_name="research_get_component_work", arguments={},
                            purpose="Check that the returned candidate still belongs to the current human work revision.",
                            expected_evidence=["unchanged meaning, authority and working revision"],
                        )
                        checked = await runtime.execute(current, context=context, correlation=correlation)
                        if not checked.observation.ok:
                            raise PolicyViolation("component_final_read_failed", "current work cannot be verified before returning the candidate")
                        update_component_lifecycle(lifecycle, request=build_contract, proposal=current,
                                                   observation=checked.observation)
                    _validate_strategy_conclusion(
                        conclusion,
                        state=lifecycle,
                    )
                    await _cleanup_workspace(
                        runtime=runtime,
                        session=session,
                        delegation=delegation,
                        build_contract=build_contract,
                        program=program,
                        phase=AgentPhase.TERMINAL,
                        ledger=ledger,
                        loop_fingerprints=loop_fingerprints,
                        state=lifecycle,
                        correlation=correlation,
                    )
                    specialist_result = build_specialist_return(
                        delegation=delegation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        program_id=program.program_id,
                        model_profile_id=profile.profile_id,
                        tool_catalog_id=self.tool_catalogue.catalogue_id,
                        conclusion=conclusion,
                        budget_used=ledger.usage,
                        available_evidence_refs=list(observed_refs.values()),
                    )
                    self.event_emitter.emit_phase_change(
                        correlation=correlation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        previous_phase=phase.value,
                        next_phase=AgentPhase.TERMINAL.value,
                        transition_sequence=int(checkpoint["step_sequence"]) + 1,
                        reason="specialist_returned",
                    )
                    return _validated_update(
                        checkpoint,
                        {
                            "status": "completed",
                            "phase": AgentPhase.TERMINAL.value,
                            "lifecycle": lifecycle,
                            "budget_usage": ledger.usage.model_dump(mode="json"),
                            "terminal_return": specialist_result.model_dump(
                                mode="json"
                            ),
                            "step_sequence": int(checkpoint["step_sequence"]) + 1,
                        },
                    )
                if turn.action == "choose_build":
                    previous_phase = phase
                    phase = _accept_build_decision(turn, lifecycle)
                    self.event_emitter.emit_phase_change(
                        correlation=correlation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        previous_phase=previous_phase.value,
                        next_phase=phase.value,
                        transition_sequence=int(checkpoint["step_sequence"]) + 1,
                        reason="build_approach_selected",
                    )
                    return _validated_update(
                        checkpoint,
                        {
                            "phase": phase.value,
                            "lifecycle": lifecycle,
                            "budget_usage": ledger.usage.model_dump(mode="json"),
                            "step_sequence": int(checkpoint["step_sequence"]) + 1,
                        },
                    )
                if turn.action == "change_phase":
                    previous_phase = phase
                    phase = _next_strategy_phase(
                        phase,
                        turn.next_phase,
                        state=lifecycle,
                        contract=build_contract,
                        ledger=ledger,
                        delegation=delegation,
                    )
                    self.event_emitter.emit_phase_change(
                        correlation=correlation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        previous_phase=previous_phase.value,
                        next_phase=phase.value,
                        transition_sequence=int(checkpoint["step_sequence"]) + 1,
                        reason="model_phase_change",
                    )
                    return _validated_update(
                        checkpoint,
                        {
                            "phase": phase.value,
                            "lifecycle": lifecycle,
                            "budget_usage": ledger.usage.model_dump(mode="json"),
                            "step_sequence": int(checkpoint["step_sequence"]) + 1,
                        },
                    )
                proposal = turn.tool_call
                if proposal is None:
                    raise ValueError("call_tool turn is missing a tool proposal")
                if isinstance(build_contract, ComponentEngineeringRequest) and proposal.tool_name == "research_submit_python_revision":
                    proposal = prepare_submission(proposal, build_contract, lifecycle)
                    runtime.policy.authorize(proposal, context)
                    lifecycle["pending_submission"] = dict(proposal.arguments)
                    return _validated_update(checkpoint, {"lifecycle": lifecycle,
                        "budget_usage": ledger.usage.model_dump(mode="json"),
                        "step_sequence": int(checkpoint["step_sequence"]) + 1})
                execution = await runtime.execute(
                    proposal,
                    context=context,
                    correlation=correlation,
                )
                fingerprint = execution.authorized_call.fingerprint
                prior = loop_fingerprints.get(fingerprint, 0)
                if prior:
                    ledger.record_revision()
                loop_fingerprints[fingerprint] = prior + 1
                transient_observations[execution.observation.call_id] = (
                    execution.observation
                )
                observations.append(checkpoint_safe_observation(execution.observation))
                observations = observations[-24:]
                for reference in execution.observation.evidence_refs:
                    observed_refs[reference.uri] = reference
                _update_lifecycle(
                    lifecycle,
                    proposal=proposal,
                    observation=execution.observation,
                )
                if isinstance(build_contract, ComponentEngineeringRequest):
                    update_component_lifecycle(lifecycle, request=build_contract, proposal=proposal,
                                               observation=execution.observation)
                if (
                    proposal.tool_name.startswith("research_validate_")
                    and not execution.observation.ok
                ):
                    await _cleanup_workspace(
                        runtime=runtime,
                        session=session,
                        delegation=delegation,
                        build_contract=build_contract,
                        program=program,
                        phase=phase,
                        ledger=ledger,
                        loop_fingerprints=loop_fingerprints,
                        state=lifecycle,
                        correlation=correlation,
                    )
                if execution.observation.ok:
                    successful_steps.append(
                        checkpoint_step(
                            tool_name=proposal.tool_name,
                            arguments=proposal.arguments,
                        )
                    )
                if (
                    execution.observation.ok
                    and proposal.tool_name == "coding_package_candidate"
                ):
                    previous_phase = phase
                    phase = AgentPhase.ADMIT
                    self.event_emitter.emit_phase_change(
                        correlation=correlation,
                        role=AgentRole.STRATEGY_ENGINEERING.value,
                        previous_phase=previous_phase.value,
                        next_phase=phase.value,
                        transition_sequence=int(checkpoint["step_sequence"]) + 1,
                        reason="candidate_packaged",
                    )
                return _validated_update(
                    checkpoint,
                    {
                        "phase": phase.value,
                        "observations": [
                            item.model_dump(mode="json") for item in observations
                        ],
                        "successful_steps": successful_steps[-32:],
                        "evidence_refs": [
                            item.model_dump(mode="json")
                            for item in observed_refs.values()
                        ],
                        "loop_fingerprints": loop_fingerprints,
                        "lifecycle": lifecycle,
                        "budget_usage": ledger.usage.model_dump(mode="json"),
                        "step_sequence": int(checkpoint["step_sequence"]) + 1,
                    },
                )
            except (
                PolicyViolation,
                StructuredOutputError,
                RuntimeError,
                ValueError,
            ) as exc:
                cleanup_error: Exception | None = None
                try:
                    await _cleanup_workspace(
                        runtime=runtime,
                        session=session,
                        delegation=delegation,
                        build_contract=build_contract,
                        program=program,
                        phase=AgentPhase.TERMINAL,
                        ledger=ledger,
                        loop_fingerprints=loop_fingerprints,
                        state=lifecycle,
                        correlation=correlation,
                    )
                except (PolicyViolation, RuntimeError, ValueError) as cleanup_exc:
                    cleanup_error = cleanup_exc
                specialist_result = _failed_return(
                    delegation=delegation,
                    program=program,
                    profile=profile,
                    catalogue=self.tool_catalogue,
                    ledger=ledger,
                    observed_refs=list(observed_refs.values()),
                    error=cleanup_error or exc,
                )
                self.event_emitter.emit_phase_change(
                    correlation=correlation,
                    role=AgentRole.STRATEGY_ENGINEERING.value,
                    previous_phase=phase.value,
                    next_phase=AgentPhase.TERMINAL.value,
                    transition_sequence=int(checkpoint["step_sequence"]) + 1,
                    reason="specialist_failed",
                )
                return _validated_update(
                    checkpoint,
                    {
                        "status": "failed",
                        "phase": AgentPhase.TERMINAL.value,
                        "lifecycle": lifecycle,
                        "budget_usage": ledger.usage.model_dump(mode="json"),
                        "terminal_return": specialist_result.model_dump(mode="json"),
                        "step_sequence": int(checkpoint["step_sequence"]) + 1,
                    },
                )

        graph = StateGraph(SpecialistCheckpointState)
        def pending(state):
            """A retained source command reconciles without another model choice."""
            return bool(state["lifecycle"].get("pending_submission"))
        reserved = ReservedNode("engineering_step", _delegation_budget(session, delegation), step_node,
            model_calls=lambda state: 0 if pending(state) else program.max_schema_repairs + 1,
            tool_calls=5,
            token_ceiling=lambda state: 0 if pending(state) else profile.context_window_tokens * (program.max_schema_repairs + 1),
            duration_ms=lambda state: round(((0 if pending(state) else profile.timeout_seconds)
                + 6 * self.mcp_client.read_timeout_seconds) * 1000),
            duration_limit_ms=delegation.reserved_duration_ms,
            recoverable_error=ComponentSubmissionUncertain)

        def uncertain_node(state):
            """Signal the exact effect-recovery boundary after usage is committed."""
            raise ComponentSubmissionUncertain(state["budget_failure"]["message"])

        graph.add_node("reserve_step", reserved.reserve)
        graph.add_node("model_tool_step", cast(Any, reserved.execute))
        graph.add_node("source_uncertain", uncertain_node)
        graph.add_edge(START, "reserve_step")
        graph.add_edge("reserve_step", "model_tool_step")
        graph.add_conditional_edges(
            "model_tool_step",
            lambda state: "uncertain" if state["budget_failure"] else
                ("continue" if state["budget_retry"] else _route_specialist_step(state)),
            {"continue": "reserve_step", "end": END, "uncertain": "source_uncertain"},
        )
        return graph.compile(checkpointer=checkpointer)


def _specialist_correlation(
    *,
    session: ResearchSession,
    delegation: SpecialistDelegation,
    program: AgentProgram,
    profile: ModelProfile,
    catalogue: ToolCatalogue,
) -> TraceCorrelation:
    """Build the stable public correlation for one Strategy invocation."""
    return TraceCorrelation(
        session_id=session.session_id,
        branch_id=delegation.branch_id,
        delegation_id=delegation.delegation_id,
        attempt_id=delegation.attempt_id,
        program_id=program.program_id,
        model_profile_id=profile.profile_id,
        tool_catalog_id=catalogue.catalogue_id,
    )


def _checkpoint_sequence(state: Mapping[str, Any]) -> int:
    """Return the positive specialist transition represented by a checkpoint."""
    value = state.get("step_sequence", 1)
    return (
        value
        if isinstance(value, int) and not isinstance(value, bool) and value > 0
        else 1
    )


def _checkpoint_fields(state: Mapping[str, Any]) -> dict[str, Any]:
    """Project Strategy checkpoint identity without copying recoverable state."""
    sequence = _checkpoint_sequence(state)
    return project_checkpoint(
        checkpoint_digest=specialist_checkpoint_digest(state),
        transition_sequence=sequence,
        status=str(state.get("status") or "running"),
        phase=str(state.get("phase") or AgentPhase.INVESTIGATE.value),
    )


def _validate_entry(
    session: ResearchSession,
    delegation: SpecialistDelegation,
    contract: StrategyBuildContract | ComponentEngineeringRequest,
    program: AgentProgram,
    profile: ModelProfile,
) -> None:
    """Validate exact role, session, program, profile, and contract pins."""
    if delegation.task.role != AgentRole.STRATEGY_ENGINEERING.value:
        raise ValueError("Strategy Engineering received another role's delegation")
    if delegation.session_id != session.session_id:
        raise ValueError("Strategy delegation belongs to another session")
    if contract.session_id != session.session_id:
        raise ValueError("build contract belongs to another session")
    expected_purpose = "component_authoring" if isinstance(contract, ComponentEngineeringRequest) else "strategy_research"
    if session.purpose != expected_purpose:
        raise ValueError(f"Engineering entry requires a {expected_purpose} session")
    if contract.branch_id != delegation.branch_id:
        raise ValueError("build contract belongs to another branch")
    if program.role is not AgentRole.STRATEGY_ENGINEERING:
        raise ValueError("Strategy Engineering requires the Strategy program")
    if program.program_id not in session.agent_program_ids:
        raise ValueError("Strategy program is not admitted by the session")
    if profile.profile_id != session.model_profile_id:
        raise ValueError("Strategy model profile does not match the session")


def _validate_checkpoint_identity(
    state: Mapping[str, Any],
    *,
    session: ResearchSession,
    delegation: SpecialistDelegation,
    program: AgentProgram,
    profile: ModelProfile,
    catalogue: ToolCatalogue,
) -> None:
    """Require recovered state to match every immutable invocation pin."""
    validate_specialist_checkpoint_state(state)
    expected = {
        "session_id": session.session_id,
        "session_digest": session.session_digest,
        "delegation_id": delegation.delegation_id,
        "delegation_digest": json_payload_hash(delegation.model_dump(mode="json")),
        "branch_id": delegation.branch_id,
        "attempt_id": delegation.attempt_id,
        "role": AgentRole.STRATEGY_ENGINEERING.value,
        "program_id": program.program_id,
        "model_profile_id": profile.profile_id,
        "tool_catalog_id": catalogue.catalogue_id,
    }
    mismatched = [
        key
        for key, expected_value in expected.items()
        if state.get(key) != expected_value
    ]
    if mismatched:
        raise ValueError(
            "Strategy specialist checkpoint identity drift: " + ", ".join(mismatched)
        )


def _validated_update(
    state: Mapping[str, Any],
    update: Mapping[str, Any],
) -> SpecialistCheckpointState:
    """Validate the complete next state before returning a graph update."""
    candidate = {**dict(state), **dict(update)}
    validate_specialist_checkpoint_state(candidate)
    return cast(SpecialistCheckpointState, dict(update))


def _route_specialist_step(
    state: SpecialistCheckpointState,
) -> str:
    """Continue until a strict terminal specialist return is checkpointed."""
    return "end" if state.get("terminal_return") else "continue"


def _terminal_return(
    state: Mapping[str, Any],
) -> SpecialistReturn | None:
    """Parse a checkpointed terminal return when one is present."""
    payload = state.get("terminal_return")
    if not isinstance(payload, Mapping) or not payload:
        return None
    return SpecialistReturn.model_validate(payload)


def _model_observations(
    observations: list[ToolObservation],
    transient: Mapping[str, ToolObservation],
) -> list[dict[str, Any]]:
    """Overlay transient raw observations onto persisted safe projections."""
    projected = []
    for observation in observations[-12:]:
        selected = transient.get(observation.call_id, observation)
        projected.append(selected.model_dump(mode="json"))
    return projected


def _delegation_budget(
    session: ResearchSession,
    delegation: SpecialistDelegation,
) -> AgentBudget:
    """Build hard local ceilings from a scheduler reservation."""
    return AgentBudget(
        max_model_calls=delegation.reserved_model_calls,
        max_tool_calls=delegation.reserved_tool_calls,
        max_tokens=delegation.reserved_tokens,
        max_duration_seconds=min(session.budget.max_duration_seconds, (delegation.reserved_duration_ms + 999) // 1000),
        max_mutations=min(
            session.budget.max_mutations,
            delegation.reserved_mutations,
        ),
        max_revisions=min(session.budget.max_revisions, delegation.reserved_revisions),
        concurrency_limit=1,
    )


def _initial_lifecycle_state(
    delegation: SpecialistDelegation,
    contract: StrategyBuildContract | ComponentEngineeringRequest | None = None,
) -> dict[str, Any]:
    """Build public lifecycle facts without model text or source content."""
    return {
        "catalogue_searched": False,
        "catalogue_result_count": None,
        "comparison_completed": False,
        "direct_reuse_eligible": False,
        "build_decision": None,
        "repair_count": 0,
        "candidate_attempt_id": _candidate_attempt_id(delegation, 0),
        "workspace_id": None,
        "workspace_destroyed": False,
        "checks_passed": [],
        "package_id": None,
        "package_source_hash": None,
        "implementation_ref": None,
        "admission_passed": False,
        "admission_failed": False,
        **(initial_component_lifecycle(contract, delegation) if isinstance(contract, ComponentEngineeringRequest) else {}),
    }


def _candidate_attempt_id(
    delegation: SpecialistDelegation,
    repair_count: int,
) -> str:
    """Derive immutable candidate-attempt lineage from the delegation."""
    return stable_research_id(
        "candidate_attempt",
        {
            "delegation_id": delegation.delegation_id,
            "specialist_attempt_id": delegation.attempt_id,
            "repair_count": repair_count,
        },
    )


def _policy_context(
    *,
    session: ResearchSession,
    delegation: SpecialistDelegation,
    build_contract: StrategyBuildContract | ComponentEngineeringRequest,
    program: AgentProgram,
    catalogue: ToolCatalogue,
    phase: AgentPhase,
    usage: BudgetUsage,
    loop_fingerprints: Mapping[str, int],
    state: Mapping[str, Any],
    step_sequence: int | None = None,
) -> PolicyContext:
    """Build fresh trusted policy context after every accepted transition."""
    return PolicyContext(
        session=session,
        role=AgentRole.STRATEGY_ENGINEERING,
        phase=phase,
        program_id=program.program_id,
        tool_catalogue=catalogue,
        usage=usage,
        runtime_state={
            **dict(state),
            **({"step_sequence": step_sequence} if step_sequence is not None else {}),
        },
        loop_fingerprints=loop_fingerprints,
        delegation=delegation,
        build_contract=build_contract,
    )


def _accept_build_decision(
    turn: StrategyAgentTurn,
    state: dict[str, Any],
) -> AgentPhase:
    """Validate catalogue evidence before accepting reuse/adapt/author."""
    decision = turn.build_decision
    if decision is None:
        raise ValueError("choose_build requires build_decision")
    if state.get("build_decision") is not None:
        raise PolicyViolation(
            "build_decision_already_recorded",
            "build approach cannot change without a new candidate attempt",
        )
    if not state.get("catalogue_searched"):
        raise PolicyViolation(
            "catalogue_search_required",
            "build approach requires prior implementation search",
        )
    result_count = state.get("catalogue_result_count")
    compared = bool(state.get("comparison_completed"))
    if decision in {"reuse", "adapt"} and not compared:
        raise PolicyViolation(
            "implementation_comparison_required",
            f"{decision} requires a field-level implementation comparison",
        )
    if decision == "author" and result_count != 0 and not compared:
        raise PolicyViolation(
            "implementation_comparison_required",
            "authorship requires comparison or evidence that search found no candidate",
        )
    if decision == "reuse" and not state.get("direct_reuse_eligible"):
        raise PolicyViolation(
            "direct_reuse_not_eligible",
            "reuse requires an admitted field-level compatible implementation",
        )
    state["build_decision"] = decision
    return AgentPhase.INVESTIGATE if decision == "reuse" else AgentPhase.CONSTRUCT


def _validate_strategy_turn(
    turn: StrategyAgentTurn,
    *,
    successful_steps: Sequence[Mapping[str, Any]],
) -> None:
    """Validate one Strategy turn against public lifecycle evidence.

    Args:
        turn: Schema-valid proposed Strategy action.
        successful_steps: Accepted MCP operations in lifecycle order.
    Raises:
        ValueError: If the proposal repeats a search without changed evidence.
    """
    if turn.action == "call_tool" and turn.tool_call is not None:
        proposal = turn.tool_call
        if proposal.tool_name == "research_search_implementations" and any(
            step.get("tool_name") == proposal.tool_name
            and step.get("arguments") == proposal.arguments
            for step in successful_steps
        ):
            raise ValueError("an identical implementation search cannot be repeated")


def _next_strategy_phase(
    current: AgentPhase,
    proposed: str | None,
    *,
    state: dict[str, Any],
    contract: StrategyBuildContract | ComponentEngineeringRequest,
    ledger: BudgetLedger,
    delegation: SpecialistDelegation,
) -> AgentPhase:
    """Validate forward construction and bounded admission-repair transitions."""
    if proposed is None:
        raise ValueError("change_phase requires next_phase")
    target = AgentPhase(proposed)
    if current is AgentPhase.CONSTRUCT and target is AgentPhase.ADMIT:
        if not state.get("package_id"):
            raise PolicyViolation(
                "candidate_package_required",
                "admission phase requires an exact candidate package",
            )
        return target
    if current is AgentPhase.ADMIT and target is AgentPhase.CONSTRUCT:
        if not state.get("admission_failed"):
            raise PolicyViolation(
                "admission_failure_required",
                "repair requires actionable failed admission evidence",
            )
        if not state.get("workspace_destroyed"):
            raise PolicyViolation(
                "workspace_cleanup_required",
                "failed candidate workspace must be destroyed before repair",
            )
        repair_count = int(state.get("repair_count") or 0) + 1
        repair_limit = state["effective_max_repairs"] if isinstance(contract, ComponentEngineeringRequest) else contract.max_repairs
        if repair_count > repair_limit:
            raise PolicyViolation(
                "candidate_repair_exhausted",
                "candidate repair limit is exhausted",
            )
        ledger.record_revision()
        if isinstance(contract, ComponentEngineeringRequest):
            if state["remaining_attempts"] < 1:
                raise PolicyViolation("component_authoring_exhausted", "human source-check budget is exhausted")
            state.update(repair_predecessor=state.get("checked_implementation"),
                         submission_operation_key=component_operation_key(delegation, repair_count),
                         component_authority_verified=False, component_disposition=None,
                         checked_implementation=None, checked_report=None)
        state.update(
            {
                "repair_count": repair_count,
                "candidate_attempt_id": (delegation.attempt_id if isinstance(contract, ComponentEngineeringRequest)
                                         else _candidate_attempt_id(delegation, repair_count)),
                "workspace_id": None,
                "workspace_destroyed": False,
                "checks_passed": [],
                "package_id": None,
                "package_source_hash": None,
                "implementation_ref": None,
                "admission_passed": False,
                "admission_failed": False,
            }
        )
        return target
    raise PolicyViolation(
        "invalid_strategy_phase_transition",
        f"Strategy phase cannot move from {current.value} to {target.value}",
    )


def _update_lifecycle(
    state: dict[str, Any],
    *,
    proposal: ToolCallProposal,
    observation: ToolObservation,
) -> None:
    """Project accepted MCP observations into bounded lifecycle facts."""
    name = proposal.tool_name
    summary = observation.summary
    if name == "research_search_implementations" and observation.ok:
        state["catalogue_searched"] = True
        state["catalogue_result_count"] = _optional_integer(summary.get("result_count"))
    elif name == "research_compare_implementation" and observation.ok:
        state["comparison_completed"] = True
        state["direct_reuse_eligible"] = bool(summary.get("direct_reuse_eligible"))
    elif name == "coding_create_workspace" and observation.ok:
        workspace = _mapping(summary.get("workspace"))
        state["workspace_id"] = str(workspace.get("workspace_id") or "")
        state["workspace_destroyed"] = False
    elif name == "coding_run_check" and observation.ok:
        check = _mapping(summary.get("check"))
        check_name = str(check.get("check_name") or "")
        if check_name:
            state["checks_passed"] = [
                *state.get("checks_passed", []),
                check_name,
            ]
    elif name == "coding_package_candidate" and observation.ok:
        package = _mapping(summary.get("candidate_package"))
        state["package_id"] = str(package.get("package_id") or "")
        state["package_source_hash"] = str(package.get("source_hash") or "")
    elif name.startswith("research_register_") and observation.ok:
        reference = _first_ref(observation, "implementation_version")
        state["implementation_ref"] = reference.uri if reference else None
    elif name.startswith("research_validate_"):
        state["admission_passed"] = observation.ok
        state["admission_failed"] = not observation.ok
    elif name == "coding_destroy_workspace" and observation.ok:
        state["workspace_destroyed"] = True


async def _cleanup_workspace(
    *,
    runtime: RoleScopedMcpRuntime,
    session: ResearchSession,
    delegation: SpecialistDelegation,
    build_contract: StrategyBuildContract | ComponentEngineeringRequest,
    program: AgentProgram,
    phase: AgentPhase,
    ledger: BudgetLedger,
    loop_fingerprints: dict[str, int],
    state: dict[str, Any],
    correlation: TraceCorrelation,
) -> None:
    """Destroy an active workspace through the same policy/MCP boundary."""
    workspace_id = str(state.get("workspace_id") or "")
    if not workspace_id or state.get("workspace_destroyed"):
        return
    context = _policy_context(
        session=session,
        delegation=delegation,
        build_contract=build_contract,
        program=program,
        catalogue=runtime.catalogue,
        phase=phase,
        usage=ledger.usage,
        loop_fingerprints=loop_fingerprints,
        state=state,
    )
    proposal = ToolCallProposal(
        call_id=f"cleanup-{state['candidate_attempt_id']}",
        tool_name="coding_destroy_workspace",
        arguments={"workspace_id": workspace_id},
        purpose="Destroy the disposable candidate workspace after terminal use.",
        expected_evidence=["workspace destruction status"],
        mutation_reason="Required terminal cleanup of isolated candidate state.",
    )
    result = await runtime.execute(
        proposal,
        context=context,
        correlation=correlation,
    )
    if not result.observation.ok:
        raise RuntimeError("candidate workspace cleanup failed")
    state["workspace_destroyed"] = True


def _validate_strategy_conclusion(
    conclusion: SpecialistConclusion,
    *,
    state: Mapping[str, Any],
) -> None:
    """Require admitted exact evidence for a ready Strategy verdict."""
    if "component_request_digest" in state:
        validate_component_conclusion(conclusion, state)
        return
    if conclusion.status is not SpecialistStatus.READY:
        return
    decision = state.get("build_decision")
    if decision == "reuse":
        if not state.get("direct_reuse_eligible"):
            raise ValueError("ready reuse conclusion lacks direct-reuse evidence")
    elif decision in {"adapt", "author"}:
        if not state.get("admission_passed"):
            raise ValueError("ready built candidate lacks passed admission")
    else:
        raise ValueError("ready Strategy conclusion lacks a build decision")
    artifact_types = {item.artifact_type for item in conclusion.evidence_refs}
    required = {"implementation_version", "implementation_validation_report"}
    if not required.issubset(artifact_types):
        raise ValueError(
            "ready Strategy conclusion requires implementation and admission refs"
        )


def _required_conclusion(turn: StrategyAgentTurn) -> SpecialistConclusion:
    """Return the selected conclusion or reject an inconsistent turn."""
    if turn.final_conclusion is None:
        raise ValueError("return_result turn is missing final_conclusion")
    return turn.final_conclusion


def _failed_return(
    *,
    delegation: SpecialistDelegation,
    program: AgentProgram,
    profile: ModelProfile,
    catalogue: ToolCatalogue,
    ledger: BudgetLedger,
    observed_refs: list[CanonicalEvidenceRef],
    error: Exception,
) -> SpecialistReturn:
    """Build a bounded fail-closed return for runtime/policy failures."""
    code = error.code if isinstance(error, PolicyViolation) else "strategy_agent_failed"
    details = (
        {"validation_errors": error.validation_errors}
        if isinstance(error, StructuredOutputError)
        else {}
    )
    conclusion = SpecialistConclusion(
        status=SpecialistStatus.FAILED,
        unresolved_questions=[delegation.task.question],
        findings=["Strategy Engineering did not reach a validated admission verdict."],
        evidence_refs=observed_refs,
        blockers=[PublicIssue(code=code, message=str(error)[:1_000], details=details)],
        advisory_next_actions=["review the blocker before any new candidate attempt"],
    )
    return build_specialist_return(
        delegation=delegation,
        role=AgentRole.STRATEGY_ENGINEERING.value,
        program_id=program.program_id,
        model_profile_id=profile.profile_id,
        tool_catalog_id=catalogue.catalogue_id,
        conclusion=conclusion,
        budget_used=ledger.usage,
        available_evidence_refs=observed_refs,
    )


def _public_lifecycle(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return lifecycle facts safe for model context and tracing."""
    return {key: value for key, value in state.items() if key != "package_source_hash"}


def _first_ref(
    observation: ToolObservation,
    artifact_type: str,
) -> CanonicalEvidenceRef | None:
    """Return the first exact observed ref of one artifact type."""
    return next(
        (
            reference
            for reference in observation.evidence_refs
            if reference.artifact_type == artifact_type
        ),
        None,
    )


def _mapping(value: object) -> Mapping[str, Any]:
    """Normalize an optional mapping in one bounded observation."""
    return dict(value) if isinstance(value, Mapping) else {}


def _optional_integer(value: object) -> int | None:
    """Return an exact non-boolean integer or no value."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value
