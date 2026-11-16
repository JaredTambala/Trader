"""Component-authoring purpose branch of the existing Research Coordinator.

Models select responsibilities and review actual specialist evidence. The graph
owns only public control state; trusted application binding owns turn authority,
and all capability execution still crosses the role-scoped MCP boundary.
"""

from __future__ import annotations

from trader_agents.checkpointing.budget import ReservedNode, delegation_allowance, settle_delegation

from trader_agents.contracts.responsibilities import responsibilities_for, validate_task_responsibility

from collections.abc import Mapping, Sequence
from typing import Any, Protocol, TYPE_CHECKING

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from trader_research.governance import AgentBudget, ResearchSession

from trader_agents.checkpointing import AgentCheckpointState, checkpoint_safe_observation, validate_agent_checkpoint_state
from trader_agents.contracts.authoring import (
    AuthoringCheckpoint, AuthoringCoordinatorTurn, AuthoringDelegationChoice, AuthoringInvocation,
)
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, AgenticSliceResult, BudgetUsage, CanonicalEvidenceRef, CoordinatorAction,
    CoordinatorAgenda, CoordinatorDecision, PublicIssue, SpecialistDelegation, SpecialistReturn,
    SpecialistStatus, ToolCallProposal, build_delegation,
)
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.structured import StructuredOutputError

if TYPE_CHECKING:
    from .coordinator import ResearchCoordinator


AUTHORING_READ_TOOLS = frozenset({
    "research_get_component", "research_get_component_brief", "research_get_component_work",
    "research_get_component_attempt", "research_get_component_receipt",
    "research_get_conversation", "research_get_conversation_history",
})
_COMPONENT_EVIDENCE = frozenset({"component_definition", "component_formal_report", "component_reference_cases",
    "implementation_version", "implementation_validation_report"})


class AuthoringExecution(Protocol):
    """Trusted host adapter for one actual admitted public turn and its specialists."""

    invocation: AuthoringInvocation
    initial_evidence: Sequence[CanonicalEvidenceRef]
    reconciling: bool

    async def guard(self, *, publishing: bool = False) -> None:
        """Recheck owner, active attempt, immutable context, stop flag and current work."""

    async def validate_evidence(self, references: Sequence[CanonicalEvidenceRef]) -> None:
        """Resolve exact owner/scope/digests before any material evidence read or publication."""

    async def run_specialist(self, *, session: ResearchSession, choice: AuthoringDelegationChoice,
                             delegation: SpecialistDelegation, remaining: AgentBudget,
                             checkpointer: BaseCheckpointSaver[Any] | None) -> SpecialistReturn:
        """Run the actual selected specialist with independently scoped MCP authority."""


def build_authoring_graph(coordinator: ResearchCoordinator, *, session: ResearchSession,
                          checkpointer: BaseCheckpointSaver[Any] | None, binding: AuthoringExecution):
    """Compile the same Coordinator's explicit bounded component-authoring purpose."""
    from .coordinator import (
        _accept_specialist_returns, _branch_id, _coordinator_policy_context, _correlation, _dump_refs,
        _ledger, _merge_refs, _refs_from_state, _validate_state_session,
    )
    invocation = binding.invocation
    program = coordinator.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    profile = coordinator.model_profiles.get(session.model_profile_id)
    if session.purpose != "component_authoring" or session.scope_envelope.get("authoring") != invocation.model_dump(mode="json"):
        raise ValueError("authoring session must pin the actual host-bound public invocation")

    def lifecycle(state):
        value = AuthoringCheckpoint.model_validate(state["authoring"])
        if value.invocation_id != invocation.invocation_id:
            raise ValueError("authoring checkpoint belongs to a different exact public invocation")
        return value

    def update(state, changes):
        validate_agent_checkpoint_state({**state, **changes})
        return changes

    def context(state, ledger, phase=AgentPhase.REVIEW):
        return _coordinator_policy_context(session=session, state=state, catalogue=coordinator.tool_catalogue,
            program_id=program.program_id, phase=phase, usage=ledger.usage)

    def correlation(state):
        return _correlation(session=session, branch_id=state["branch_id"], program_id=program.program_id,
                            tool_catalog_id=coordinator.tool_catalogue.catalogue_id)

    def fail(state, ledger, error):
        code = error.code if isinstance(error, PolicyViolation) else "authoring_coordination_failed"
        returns = [SpecialistReturn.model_validate(item) for item in state["specialist_returns"]]
        verified = set(lifecycle(state).verified_delegation_ids)
        safe_refs = _merge_refs(list(binding.initial_evidence), [ref for item in returns
            if item.delegation_id in verified for ref in item.evidence_refs])
        decision = CoordinatorDecision(action=CoordinatorAction.STOP_FAIL_CLOSED, summary=str(error)[:1500],
            reviewed_delegation_ids=[item.delegation_id for item in returns], criteria_applied=["actual authority and evidence"],
            cited_evidence_refs=safe_refs[-24:], blockers=[PublicIssue(code=code, message=str(error)[:1000])])
        return update(state, {"decision": decision.model_dump(mode="json"), "decision_usage": ledger.usage.model_dump(mode="json"),
                              "budget_usage": ledger.usage.model_dump(mode="json"),
                              "authoring": lifecycle(state).model_copy(update={"pending": None}).model_dump(mode="json")})

    async def ensure(state):
        _validate_state_session(state, session)
        await binding.guard()
        ledger = _ledger(session, state)
        proposal = ToolCallProposal(call_id="create-session-" + session.session_id, tool_name="research_create_agent_session",
            arguments={"session": session.to_dict()}, purpose="Retain the exact admitted public turn and bounded authority.",
            expected_evidence=["research_session"], mutation_reason="Retain one linked immutable authoring attempt.")
        execution = await coordinator._coordinator_runtime(ledger).execute(proposal,
            context=context(state, ledger, AgentPhase.INTERPRET), correlation=correlation(state))
        if not execution.observation.ok:
            raise RuntimeError("authoring session persistence failed")
        return update(state, {"status": "running", "phase": AgentPhase.INTERPRET.value,
            "authoring": AuthoringCheckpoint(invocation=invocation).model_dump(mode="json"),
            "evidence_refs": _dump_refs(_merge_refs(_refs_from_state(state),
                [*execution.observation.evidence_refs, *binding.initial_evidence])),
            "budget_usage": ledger.usage.model_dump(mode="json")})

    async def choose(state):
        _validate_state_session(state, session)
        current = lifecycle(state)
        ledger = _ledger(session, state)
        try:
            await binding.guard()
            runtime = coordinator._coordinator_runtime(ledger)
            tools = [tool for tool in await runtime.available_tools(context(state, ledger)) if tool["name"] in AUTHORING_READ_TOOLS]
            public = {"purpose": "component_authoring", "invocation_id": invocation.invocation_id,
                "allowed_responsibilities": [item.to_dict() for item in responsibilities_for(session.purpose)],
                "turn": invocation.model_dump(mode="json"), "available_tools": tools,
                "specialist_returns": state["specialist_returns"], "evidence_refs": state["evidence_refs"],
                "observations": [item.model_dump(mode="json") for item in current.observations],
                "budget_used": ledger.usage.model_dump(mode="json"),
                "authority_facts": {"definition_work_authorized": invocation.definition_work_authorized,
                    "human_meaning_receipt_id": invocation.meaning_receipt_id,
                    "human_authoring_receipt_id": invocation.authorization_receipt_id,
                    "qualified_data_context": False, "human_adoption_allowed": False}}
            decision = await coordinator.model_runner.invoke(program=program, profile=profile,
                output_type=AuthoringCoordinatorTurn, ledger=ledger, correlation=correlation(state),
                instruction=program.instruction_for("component_turn"), public_context=public)
            await binding.guard()
            turn = decision.output
            if turn.invocation_id != invocation.invocation_id:
                raise PolicyViolation("authoring_stale_model_turn", "model choice belongs to another admitted turn")
            if turn.action == "explain_snapshot":
                raise PolicyViolation("authoring_snapshot_not_requested", "Snapshot explanation requires its separately admitted explain turn.")
            if turn.action == "call_tool":
                _validate_read(turn.tool_call, invocation, _refs_from_state(state))
            elif turn.action == "delegate":
                if binding.reconciling:
                    raise PolicyViolation("authoring_recovery_review_only", "Recovery may review retained source results; new research needs a new human turn.")
                _validate_delegation(turn.delegation, invocation, state)
            else:
                _validate_decision(turn.decision, current, state)
            return update(state, {"authoring": current.model_copy(update={"pending": turn}).model_dump(mode="json"),
                                  "budget_usage": ledger.usage.model_dump(mode="json")})
        except (PolicyViolation, StructuredOutputError, ValueError, RuntimeError) as exc:
            return fail(state, ledger, exc)

    async def dispatch(state):
        current = lifecycle(state)
        turn = current.pending
        ledger = _ledger(session, state)
        try:
            await binding.guard()
            if turn.action == "return_result":
                await binding.validate_evidence(turn.decision.cited_evidence_refs)
                return update(state, {"decision": turn.decision.model_dump(mode="json"),
                    "decision_usage": ledger.usage.model_dump(mode="json"),
                    "authoring": current.model_copy(update={"pending": None}).model_dump(mode="json")})
            if turn.action == "call_tool":
                _validate_read(turn.tool_call, invocation, _refs_from_state(state))
                execution = await coordinator._coordinator_runtime(ledger).execute(turn.tool_call,
                    context=context(state, ledger), correlation=correlation(state))
                await binding.validate_evidence(execution.observation.evidence_refs)
                await binding.guard()
                fingerprints = dict(state["loop_fingerprints"])
                key = execution.authorized_call.fingerprint
                fingerprints[key] = fingerprints.get(key, 0) + 1
                return update(state, {"evidence_refs": _dump_refs(_merge_refs(_refs_from_state(state), execution.observation.evidence_refs)),
                    "budget_usage": ledger.usage.model_dump(mode="json"), "loop_fingerprints": fingerprints,
                    "authoring": current.model_copy(update={"pending": None,
                        "observations": (*current.observations, checkpoint_safe_observation(execution.observation))[-8:]}).model_dump(mode="json")})
            choice = turn.delegation
            _validate_delegation(choice, invocation, state, recovering=True)
            active = state["active_delegations"]
            if not active:
                remaining = _remaining(session.budget, ledger.usage, mutation=choice.task.mutation_requested,
                    review_calls=program.max_schema_repairs + 1, context_window_tokens=profile.context_window_tokens)
                branch = _branch_id(session.session_id, choice.task.task_id)
                permitted_types = (_COMPONENT_EVIDENCE - {"implementation_version", "implementation_validation_report"}
                    if choice.task.role == "quant_methods_agent" else _COMPONENT_EVIDENCE)
                references = [ref for ref in _refs_from_state(state) if ref.artifact_type in permitted_types]
                # The guard verifies owner/scope, while each specialist further
                # narrows these actual refs to its independent responsibility.
                await binding.validate_evidence(references)
                delegation = build_delegation(session_id=session.session_id, branch_id=branch, task=choice.task,
                    required_input_refs=references, permitted_side_effects=["read_only", "local_mutating"] if choice.task.mutation_requested else ["read_only"],
                    reserved_model_calls=remaining.max_model_calls, reserved_tool_calls=remaining.max_tool_calls,
                    reserved_tokens=remaining.max_tokens, reserved_duration_ms=ledger.remaining_duration_ms,
                    reserved_mutations=remaining.max_mutations, reserved_revisions=remaining.max_revisions, attempt=1)
                tasks = CoordinatorAgenda.model_validate(state["agenda"]).tasks if state["agenda"] else []
                ledger.merge(delegation_allowance(delegation))
                return update(state, {"agenda": CoordinatorAgenda(objective_summary=session.objective, tasks=[*tasks, choice.task]).model_dump(mode="json"),
                    "delegations": [*state["delegations"], delegation.model_dump(mode="json")],
                    "active_delegations": [delegation.model_dump(mode="json")],
                    "task_attempts": {**state["task_attempts"], choice.task.task_id: 1},
                    "branch_by_task": {**state["branch_by_task"], choice.task.task_id: branch},
                    "budget_usage": ledger.usage.model_dump(mode="json")})
            delegation = SpecialistDelegation.model_validate(active[0])
            remaining = AgentBudget(max_model_calls=delegation.reserved_model_calls,
                max_tool_calls=delegation.reserved_tool_calls, max_tokens=delegation.reserved_tokens,
                max_duration_seconds=(delegation.reserved_duration_ms + 999) // 1000,
                max_mutations=delegation.reserved_mutations,
                max_revisions=delegation.reserved_revisions, concurrency_limit=1)
            returned = await binding.run_specialist(session=session, choice=choice, delegation=delegation,
                                                    remaining=remaining, checkpointer=checkpointer)
            accepted, digests = _accept_specialist_returns(state, delegations=[delegation], results=[returned],
                current_attempts=state["task_attempts"], programs=coordinator.programs)
            for item in accepted:
                settle_delegation(ledger, delegation, item.budget_used)
            joined = update(state, {"specialist_returns": [*state["specialist_returns"], *(item.model_dump(mode="json") for item in accepted)],
                "accepted_return_digests": digests, "active_delegations": [],
                "completed_task_ids": [*state["completed_task_ids"], choice.task.task_id],
                "evidence_refs": _dump_refs(_merge_refs(_refs_from_state(state), returned.evidence_refs)),
                "budget_usage": ledger.usage.model_dump(mode="json")})
            # Retain the actual return before independent verification. A failed
            # owner/hash read cannot erase a negative or late specialist result.
            return joined
        except (PolicyViolation, ValueError, RuntimeError) as exc:
            return fail(state, ledger, exc)

    async def verify(state):
        current = lifecycle(state)
        ledger = _ledger(session, state)
        try:
            returned = SpecialistReturn.model_validate(state["specialist_returns"][-1])
            await binding.validate_evidence(returned.evidence_refs)
            await coordinator._verify_evidence(session=session, state=state, program_id=program.program_id,
                ledger=ledger, references=returned.evidence_refs)
            await binding.guard(publishing=True)
            return update(state, {"authoring": current.model_copy(update={"pending": None,
                "verified_delegation_ids": (*current.verified_delegation_ids, returned.delegation_id)}).model_dump(mode="json"),
                "budget_usage": ledger.usage.model_dump(mode="json")})
        except (PolicyViolation, ValueError, RuntimeError) as exc:
            return fail(state, ledger, exc)

    async def commit(state):
        decision = CoordinatorDecision.model_validate(state["decision"])
        ledger = _ledger(session, state)
        await binding.guard(publishing=True)
        await binding.validate_evidence(decision.cited_evidence_refs)
        receipt = await coordinator._record_decision(session=session, state=state, decision=decision,
            program_id=program.program_id, ledger=ledger, metadata={"authoring_invocation_id": invocation.invocation_id,
                "conversation_id": invocation.conversation_id, "turn_id": invocation.turn_id})
        status = {CoordinatorAction.CONCLUDE: "completed", CoordinatorAction.ASK_OPERATOR: "awaiting_operator",
                  CoordinatorAction.STOP_FAIL_CLOSED: "blocked"}[decision.action]
        returns = [SpecialistReturn.model_validate(item) for item in state["specialist_returns"]]
        result = AgenticSliceResult(session_id=session.session_id, branch_id=state["branch_id"], status=status,
            summary=decision.summary, decision=decision, decision_receipt_ref=receipt, budget_used=ledger.usage,
            strategy_return=next((item for item in reversed(returns) if item.role == "strategy_engineering"), None),
            permitted_next_actions=decision.permitted_next_actions)
        return update(state, {"status": status, "phase": AgentPhase.TERMINAL.value, "pending_interrupt": {},
            "decision_receipt_ref": receipt.model_dump(mode="json"), "budget_usage": ledger.usage.model_dump(mode="json"),
            "terminal_result": result.model_dump(mode="json")})

    def after_dispatch(state):
        if state["decision"]:
            return "reserve_commit"
        if state["active_delegations"]:
            return "dispatch"
        if lifecycle(state).pending is not None:
            return "reserve_verify"
        return "reserve_choose"

    graph = StateGraph(AgentCheckpointState)
    tool_time = round(coordinator.mcp_client.read_timeout_seconds * 1000)
    def add_reserved(name, node, models, tools, duration):
        reserved = ReservedNode(name, session.budget, node, model_calls=models, tool_calls=tools,
            token_ceiling=models * profile.context_window_tokens, duration_ms=duration)
        graph.add_node("reserve_" + name, reserved.reserve)
        graph.add_node(name, reserved.execute)
        graph.add_edge("reserve_" + name, name)
    add_reserved("ensure", ensure, 0, 1, 2 * tool_time)
    add_reserved("choose", choose, program.max_schema_repairs + 1, 0, round(profile.timeout_seconds * 1000) + tool_time)
    add_reserved("read", dispatch, 0, 1, 2 * tool_time)
    add_reserved("verify", verify, 0,
        lambda state: len(state["specialist_returns"][-1]["evidence_refs"]),
        lambda state: (len(state["specialist_returns"][-1]["evidence_refs"]) + 1) * tool_time)
    add_reserved("commit", commit, 0, 1, 2 * tool_time)
    graph.add_node("dispatch", dispatch)
    graph.add_edge(START, "reserve_ensure")
    graph.add_conditional_edges("ensure", lambda state: "reserve_ensure" if state["budget_retry"] else "reserve_choose")
    graph.add_conditional_edges("choose", lambda state: "reserve_choose" if state["budget_retry"] else
        ("reserve_commit" if state["decision"] else ("reserve_read" if lifecycle(state).pending.action == "call_tool" else "dispatch")))
    graph.add_conditional_edges("dispatch", after_dispatch)
    graph.add_conditional_edges("read", lambda state: "reserve_read" if state["budget_retry"] else after_dispatch(state))
    graph.add_conditional_edges("verify", lambda state: "reserve_verify" if state["budget_retry"] else
        ("reserve_commit" if state["decision"] else "reserve_choose"))
    graph.add_conditional_edges("commit", lambda state: "reserve_commit" if state["budget_retry"] else END)
    coordinator.add_cancellation_nodes(graph, session=session)
    return graph.compile(checkpointer=checkpointer)


def _validate_read(proposal, invocation, references):
    if proposal.tool_name not in AUTHORING_READ_TOOLS:
        raise PolicyViolation("authoring_coordinator_tool_forbidden", "this authoring Coordinator can only read scoped public evidence")
    allowed = {(ref.uri, ref.payload_sha256) for ref in references}
    allowed.update((ref.uri, ref.metadata["payload_sha256"]) for ref in invocation.context.evidence_refs)
    if invocation.context.selected_ref:
        ref = invocation.context.selected_ref
        allowed.add((ref.uri, ref.metadata["payload_sha256"]))
    for name in ("definition_ref", "formal_report_ref"):
        if name in proposal.arguments:
            value = proposal.arguments[name]
            if not isinstance(value, Mapping) or not isinstance(value.get("metadata"), Mapping):
                raise PolicyViolation("authoring_invalid_reference", "Read requires a canonical URI and complete payload hash.")
            if (value.get("uri"), value.get("metadata", {}).get("payload_sha256")) not in allowed:
                raise PolicyViolation("authoring_unadmitted_reference", "read names neither selected nor observed exact evidence")
    if invocation.working_id is None and proposal.tool_name in {"research_get_component_work", "research_get_component_attempt", "research_get_component_receipt"}:
        raise PolicyViolation("authoring_no_working_item", "this idea has no selected working record")


def _validate_delegation(choice, invocation, state, *, recovering=False):
    task = choice.task
    validate_task_responsibility(task.role, task.work_kind, purpose="component_authoring")
    if invocation.intent.value == "explain":
        raise PolicyViolation("explanation_snapshot_only", "explanation uses the retained snapshot and cannot dispatch new research")
    if task.role == "strategy_engineering" and not invocation.authorization_receipt_id:
        raise PolicyViolation("authoring_human_authority_required", "Engineering requires actual current meaning acceptance and a separate bounded human work grant")
    if task.role == "quant_methods_agent" and invocation.selected_kind and choice.component_kind != invocation.selected_kind:
        raise PolicyViolation("authoring_selected_kind_changed", "Methods cannot change the selected component kind")
    if task.join_mode != "hard" or task.scope_item_ids:
        raise PolicyViolation("authoring_join_invalid", "bounded component work requires exact hard-joined specialist responsibility")
    known = {item["task"]["task_id"] for item in state["delegations"]}
    active = {item["task"]["task_id"] for item in state["active_delegations"]}
    if task.task_id in known and not (recovering and task.task_id in active):
        raise PolicyViolation("authoring_task_reused", "a retained task identity cannot be overwritten or dispatched again")
    ready = {item["task"]["task_id"] for item in state["delegations"] if any(
        result["delegation_id"] == item["delegation_id"] and result["status"] == "ready" for result in state["specialist_returns"])}
    if not set(task.dependencies) <= ready:
        raise PolicyViolation("authoring_required_join_missing", "required specialist evidence is absent or not ready")


def _validate_decision(decision, lifecycle, state):
    returns = [SpecialistReturn.model_validate(item) for item in state["specialist_returns"]]
    ids = {item.delegation_id for item in returns}
    if set(decision.reviewed_delegation_ids) != ids or not ids <= set(lifecycle.verified_delegation_ids):
        raise PolicyViolation("authoring_required_join_missing", "every actual specialist return must be independently verified and reviewed")
    observed = {item["uri"]: CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]}
    if any(observed.get(ref.uri) != ref for ref in decision.cited_evidence_refs):
        raise PolicyViolation("authoring_unobserved_evidence", "decision cites evidence absent from actual observations")
    if decision.action is CoordinatorAction.CONCLUDE and any(item.status is not SpecialistStatus.READY for item in returns):
        raise PolicyViolation("authoring_required_work_not_ready", "required partial, blocked or failed work cannot become a completed handoff")


def _remaining(budget: AgentBudget, usage: BudgetUsage, *, mutation: bool,
               review_calls: int, context_window_tokens: int) -> AgentBudget:
    """Allocate the admitted remainder after reserving one complete Coordinator review.

    Review includes the program's permitted structural repairs at the profile's
    declared context ceiling. No separate hidden token cap overrides the human's
    bounded session policy. Existing delegation reservations retain their exact
    original allowance during recovery.
    """
    calls = min(24, budget.max_model_calls - usage.model_calls - review_calls)
    tools = min(24, budget.max_tool_calls - usage.tool_calls - 5)
    mutations = budget.max_mutations - usage.mutations - 1
    if mutation:
        tools = min(tools, mutations)
    tokens = budget.max_tokens - usage.total_tokens - review_calls * context_window_tokens
    # AgentBudget uses whole seconds; the delegation separately pins the exact
    # millisecond remainder so conversion neither discards nor grants work.
    seconds = (budget.max_duration_seconds * 1000 - usage.duration_ms + 999) // 1000
    if min(calls, tools, tokens, seconds) <= 0:
        raise PolicyViolation("authoring_budget_exhausted", "insufficient remaining budget for specialist work and its required review")
    return AgentBudget(max_model_calls=calls, max_tool_calls=tools, max_tokens=tokens,
        max_duration_seconds=seconds, max_mutations=max(0, mutations),
        max_revisions=max(0, budget.max_revisions - usage.revisions), concurrency_limit=1)
