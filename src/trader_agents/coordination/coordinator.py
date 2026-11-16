"""LangGraph Research Coordinator for the first agentic implementation slice."""

from __future__ import annotations

from trader_agents.checkpointing.budget import ReservedNode, delegation_allowance, settle_delegation

import asyncio
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any, Literal, cast, TYPE_CHECKING

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance import (
    AgentBudgetUsage,
    AgentDecisionStatus,
    ArtifactReportRef,
    ResearchIssue,
    ResearchSession,
    build_agent_decision_receipt,
)

from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.checkpointing import (
    AgentCheckpointState,
    validate_agent_checkpoint_state,
)
from trader_agents.contracts.domain import (
    AgentPhase,
    AgentRole,
    AgenticSliceResult,
    AgendaTaskProposal,
    BudgetUsage,
    CanonicalEvidenceRef,
    CoordinatorAction,
    CoordinatorAgenda,
    CoordinatorDecision,
    StrategyResearchAgenda,
    CompositeDataScope,
    OperatorCancellation,
    PublicIssue,
    SpecialistDelegation,
    SpecialistReturn,
    SpecialistStatus,
    ToolCallProposal,
    ToolObservation,
    build_delegation,
)
from trader_agents.specialists.data_research import DataResearchAgent
from trader_agents.contracts.inputs import (
    composite_data_scope_from_session,
    strategy_build_contract_from_session,
)
from trader_agents.contracts.responsibilities import responsibilities_for, validate_task_responsibility
from trader_agents.mcp.runtime import RoleScopedMcpRuntime
from trader_agents.observability.events import (
    AgentErrorCategory,
    AgentEventError,
    AgentEventName,
)
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.projections import (
    project_coordinator_agenda,
    project_coordinator_decision,
    project_specialist_return,
)
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation
from trader_agents.model_runtime.profiles import (
    AgentProgram,
    AgentProgramRegistry,
    ModelProfile,
    ModelProfileRegistry,
)
from .scheduler import SchedulingError, compute_ready_set
from trader_agents.specialists.strategy_engineering import StrategyEngineeringAgent
from trader_agents.model_runtime.structured import (
    ModelInvocationResult,
    StructuredModelRunner,
    StructuredOutputError,
)
from trader_agents.mcp.client import McpToolClient
from trader_agents.observability.tracing import (
    NoOpTraceSink,
    TraceCorrelation,
    TraceSink,
)

if TYPE_CHECKING:
    from .authoring import AuthoringExecution


@dataclass
class ResearchCoordinator:
    """Build the single-writer coordinator graph over isolated specialists.

    Attributes:
        model_runner: Strict coordinator model invocation boundary.
        mcp_client: Coordinator-owned MCP transport.
        data_agent: Isolated Data Research specialist runtime.
        strategy_agent: Isolated Strategy Engineering specialist runtime.
        tool_catalogue: Exact code-owned MCP catalogue.
        programs: Exact versioned agent-program registry.
        model_profiles: Exact admitted model-profile registry.
        trace_sink: Optional redacted trace backend.
        event_emitter: Process-scoped semantic event stream.
    """

    model_runner: StructuredModelRunner
    mcp_client: McpToolClient
    data_agent: DataResearchAgent | None
    strategy_agent: StrategyEngineeringAgent | None
    tool_catalogue: ToolCatalogue
    programs: AgentProgramRegistry
    model_profiles: ModelProfileRegistry
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)
    authoring_execution: AuthoringExecution | None = None

    def build_graph(
        self,
        *,
        session: ResearchSession,
        checkpointer: BaseCheckpointSaver[Any] | None,
    ) -> Any:
        """Compile the resumable first-slice LangGraph.

        Args:
            session: Immutable operator-approved research session.
            checkpointer: Operational saver. Production callers provide the
                dedicated Postgres saver; tests may inject an in-memory saver.

        Returns:
            Compiled graph with coordinator-only state writes and interrupts.
        """
        if session.purpose == "component_authoring":
            from .authoring import build_authoring_graph
            if self.authoring_execution is None:
                raise ValueError("component authoring requires its actual conversation binding")
            return build_authoring_graph(self, session=session, checkpointer=checkpointer,
                                         binding=self.authoring_execution)
        if self.authoring_execution is not None or self.data_agent is None or self.strategy_agent is None:
            raise ValueError("strategy research requires its explicitly composed Data and Engineering agents")
        coordinator_program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        profile = self.model_profiles.get(session.model_profile_id)

        async def ensure_session_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Idempotently persist the immutable session through MCP."""
            _validate_state_session(state, session)
            ledger = _ledger(session, state)
            runtime = self._coordinator_runtime(ledger)
            context = _coordinator_policy_context(
                session=session,
                state=state,
                catalogue=self.tool_catalogue,
                program_id=coordinator_program.program_id,
                phase=AgentPhase.INTERPRET,
                usage=ledger.usage,
            )
            proposal = ToolCallProposal(
                call_id=f"create-session-{session.session_id}",
                tool_name="research_create_agent_session",
                arguments={"session": session.to_dict()},
                purpose="Persist the exact operator-approved research boundary.",
                expected_evidence=["canonical research session ref"],
                mutation_reason="Create or idempotently confirm the immutable session.",
            )
            result = await runtime.execute(
                proposal,
                context=context,
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=coordinator_program.program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
            )
            if not result.observation.ok:
                raise RuntimeError("research session persistence failed")
            evidence = _merge_refs(
                _refs_from_state(state),
                result.observation.evidence_refs,
            )
            return {
                "status": "running",
                "phase": AgentPhase.INTERPRET.value,
                "budget_usage": ledger.usage.model_dump(mode="json"),
                "evidence_refs": _dump_refs(evidence),
            }

        async def interpret_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Ask the model for a visible bounded agenda."""
            _validate_state_session(state, session)
            ledger = _ledger(session, state)
            invocation = await _propose_coordinator_agenda(
                model_runner=self.model_runner,
                program=coordinator_program,
                profile=profile,
                session=session,
                catalogue=self.tool_catalogue,
                ledger=ledger,
                branch_id=str(state["branch_id"]),
                prior_agenda=dict(state.get("agenda", {})),
                accepted_specialist_returns=list(state.get("specialist_returns", [])),
                operator_response=dict(state.get("operator_response", {})),
                event_emitter=self.event_emitter,
            )
            agenda = invocation.output
            self.event_emitter.emit(
                name=AgentEventName.AGENDA_ACCEPTED,
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=coordinator_program.program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields=project_coordinator_agenda(agenda),
            )
            branch_by_task = {
                task.task_id: _branch_id(session.session_id, task.task_id)
                for task in agenda.tasks
            }
            existing_attempts = dict(state.get("task_attempts", {}))
            return {
                "agenda": agenda.model_dump(mode="json"),
                "branch_by_task": branch_by_task,
                "task_attempts": {
                    task.task_id: int(existing_attempts.get(task.task_id, 0))
                    for task in agenda.tasks
                },
                "completed_task_ids": [],
                "active_delegations": [],
                "operator_response": {},
                "status": "running",
                "phase": AgentPhase.INTERPRET.value,
                "budget_usage": ledger.usage.model_dump(mode="json"),
            }

        async def dispatch_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Dispatch legal work and checkpoint at an explicit join boundary."""
            _validate_state_session(state, session)
            agenda = CoordinatorAgenda.model_validate(state.get("agenda", {}))
            ledger = _ledger(session, state)
            attempts = dict(state.get("task_attempts", {}))
            branches = dict(state.get("branch_by_task", {}))
            active = [
                SpecialistDelegation.model_validate(item)
                for item in state.get("active_delegations", [])
            ]
            new_delegations: list[SpecialistDelegation] = []
            if not active:
                data_scope = composite_data_scope_from_session(session)
                mutation_keys = {
                    task.task_id: _mutation_keys_for_task(
                        task,
                        data_scope=data_scope,
                        branch_id=str(branches[task.task_id]),
                    )
                    for task in agenda.tasks
                }
                ready = compute_ready_set(
                    agenda,
                    completed_task_ids=list(state.get("completed_task_ids", [])),
                    eligible_dependency_ids=_eligible_task_ids(state),
                    mutation_keys_by_task=mutation_keys,
                    budget=session.budget,
                    usage=ledger.usage,
                )
                self.event_emitter.emit(
                    name=AgentEventName.SCHEDULING_COMPLETED,
                    correlation=_correlation(
                        session=session,
                        branch_id=str(state["branch_id"]),
                        program_id=coordinator_program.program_id,
                        tool_catalog_id=self.tool_catalogue.catalogue_id,
                    ),
                    role=AgentRole.RESEARCH_COORDINATOR.value,
                    fields={
                        "ready_task_count": len(ready),
                        "ready_task_ids": [item.task.task_id for item in ready],
                        "completed_task_count": len(
                            state.get("completed_task_ids", [])
                        ),
                    },
                )
                for scheduled in ready:
                    task = scheduled.task
                    attempt = int(attempts.get(task.task_id, 0)) + 1
                    attempts[task.task_id] = attempt
                    delegation = build_delegation(
                        session_id=session.session_id,
                        branch_id=str(branches[task.task_id]),
                        task=task,
                        required_input_refs=_refs_from_state(state),
                        permitted_side_effects=(
                            ["read_only", "local_mutating"]
                            if task.mutation_requested
                            else ["read_only"]
                        ),
                        reserved_model_calls=scheduled.reservation.model_calls,
                        reserved_tool_calls=scheduled.reservation.tool_calls,
                        reserved_tokens=scheduled.reservation.tokens,
                        reserved_duration_ms=scheduled.reservation.duration_ms,
                        reserved_mutations=scheduled.reservation.mutations,
                        reserved_revisions=scheduled.reservation.revisions,
                        attempt=attempt,
                    )
                    new_delegations.append(delegation)
                    self.event_emitter.emit(
                        name=AgentEventName.DELEGATION_STARTED,
                        correlation=_delegation_correlation(
                            session=session,
                            delegation=delegation,
                            programs=self.programs,
                            tool_catalog_id=self.tool_catalogue.catalogue_id,
                        ),
                        role=delegation.task.role,
                        fields={
                            "task_id": delegation.task.task_id,
                            "work_kind": delegation.task.work_kind,
                            "join_mode": delegation.task.join_mode,
                            "reserved_model_calls": delegation.reserved_model_calls,
                            "reserved_tool_calls": delegation.reserved_tool_calls,
                            "reserved_tokens": delegation.reserved_tokens,
                        },
                    )
                active.extend(new_delegations)
                if new_delegations:
                    for delegation in new_delegations:
                        ledger.merge(delegation_allowance(delegation))
                    return {
                        "delegations": [*state.get("delegations", []),
                                        *(item.model_dump(mode="json") for item in new_delegations)],
                        "active_delegations": [item.model_dump(mode="json") for item in active],
                        "task_attempts": attempts,
                        "budget_usage": ledger.usage.model_dump(mode="json"),
                        "phase": AgentPhase.INVESTIGATE.value,
                    }
            if not active:
                if set(state.get("completed_task_ids", [])) == {
                    task.task_id for task in agenda.tasks
                }:
                    self.event_emitter.emit_phase_change(
                        correlation=_correlation(
                            session=session,
                            branch_id=str(state["branch_id"]),
                            program_id=coordinator_program.program_id,
                            tool_catalog_id=self.tool_catalogue.catalogue_id,
                        ),
                        role=AgentRole.RESEARCH_COORDINATOR.value,
                        previous_phase=str(
                            state.get("phase") or AgentPhase.INTERPRET.value
                        ),
                        next_phase=AgentPhase.REVIEW.value,
                        transition_sequence=int(state.get("next_sequence", 1)),
                        reason="agenda_tasks_completed",
                    )
                    return {"phase": AgentPhase.REVIEW.value}
                # A non-ready terminal return blocks its dependants. Give the
                # Coordinator its retained outcomes to revisit or stop, rather
                # than silently treating those dependencies as satisfied.
                if state.get("specialist_returns"):
                    return {"phase": AgentPhase.REVIEW.value}
                raise SchedulingError("agenda has pending work but no legal ready task")

            running = [
                (
                    delegation,
                    asyncio.create_task(
                        self._run_specialist(
                            session=session,
                            delegation=delegation,
                            checkpointer=checkpointer,
                        )
                    ),
                )
                for delegation in active
            ]
            return_when = (
                asyncio.FIRST_COMPLETED
                if any(delegation.task.join_mode == "soft" for delegation in active)
                else asyncio.ALL_COMPLETED
            )
            done, pending = await asyncio.wait(
                [task for _, task in running],
                return_when=return_when,
            )
            for runtime_task in pending:
                runtime_task.cancel()
            if pending:
                with suppress(asyncio.CancelledError):
                    await asyncio.gather(*pending)
            joined = [
                (delegation, task.result())
                for delegation, task in running
                if task in done
            ]
            joined_delegations = [item[0] for item in joined]
            results = [item[1] for item in joined]
            self.event_emitter.emit(
                name=AgentEventName.JOIN_COMPLETED,
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=coordinator_program.program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={
                    "completed_delegation_ids": [
                        item.delegation_id for item in joined_delegations
                    ],
                    "pending_delegation_ids": [
                        delegation.delegation_id
                        for delegation, task in running
                        if task not in done
                    ],
                },
            )
            try:
                accepted, digests = _accept_specialist_returns(
                    state,
                    delegations=joined_delegations,
                    results=results,
                    current_attempts=attempts,
                    programs=self.programs,
                )
            except ValueError:
                for result in results:
                    self.event_emitter.emit(
                        name=AgentEventName.SPECIALIST_RETURN_REJECTED,
                        correlation=_return_review_correlation(
                            result,
                            session=session,
                            program_id=coordinator_program.program_id,
                            tool_catalog_id=self.tool_catalogue.catalogue_id,
                        ),
                        role=AgentRole.RESEARCH_COORDINATOR.value,
                        fields=project_specialist_return(result),
                        error=AgentEventError(
                            code="specialist_return_rejected",
                            category=AgentErrorCategory.DOMAIN_VALIDATION,
                            message="A specialist return failed coordinator admission.",
                        ),
                    )
                raise
            for result in accepted:
                self.event_emitter.emit(
                    name=AgentEventName.SPECIALIST_RETURN_ACCEPTED,
                    correlation=_return_review_correlation(
                        result,
                        session=session,
                        program_id=coordinator_program.program_id,
                        tool_catalog_id=self.tool_catalogue.catalogue_id,
                    ),
                    role=AgentRole.RESEARCH_COORDINATOR.value,
                    fields=project_specialist_return(result),
                )
            completed = list(state.get("completed_task_ids", []))
            for delegation, result in joined:
                if result.delegation_id == delegation.delegation_id:
                    completed.append(delegation.task.task_id)
                    settle_delegation(ledger, delegation, result.budget_used)
            evidence = _merge_refs(
                _refs_from_state(state),
                *(result.evidence_refs for result in results),
            )
            self.event_emitter.emit_phase_change(
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=coordinator_program.program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                previous_phase=str(state.get("phase") or AgentPhase.INTERPRET.value),
                next_phase=AgentPhase.REVIEW.value,
                transition_sequence=int(state.get("next_sequence", 1)),
                reason="specialist_join_completed",
            )
            return {
                "delegations": [
                    *state.get("delegations", []),
                    *(item.model_dump(mode="json") for item in new_delegations),
                ],
                "active_delegations": [
                    delegation.model_dump(mode="json")
                    for delegation, task in running
                    if task not in done
                ],
                "specialist_returns": [
                    *state.get("specialist_returns", []),
                    *(item.model_dump(mode="json") for item in accepted),
                ],
                "accepted_return_digests": digests,
                "completed_task_ids": list(dict.fromkeys(completed)),
                "task_attempts": attempts,
                "evidence_refs": _dump_refs(evidence),
                "budget_usage": ledger.usage.model_dump(mode="json"),
                "phase": AgentPhase.REVIEW.value,
                "status": "running",
            }

        async def review_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Verify every new return and ask the model for one public decision."""
            _validate_state_session(state, session)
            ledger = _ledger(session, state)
            returns = [
                SpecialistReturn.model_validate(item)
                for item in state.get("specialist_returns", [])
            ]
            cursor = int(state.get("review_cursor", 0))
            new_returns = returns[cursor:]
            coordinator_correlation = _correlation(
                session=session,
                branch_id=str(state["branch_id"]),
                program_id=coordinator_program.program_id,
                tool_catalog_id=self.tool_catalogue.catalogue_id,
            )
            evidence_to_review = _merge_refs(
                (),
                *(item.evidence_refs for item in new_returns),
            )
            self.event_emitter.emit(
                name=AgentEventName.EVIDENCE_REVIEW_STARTED,
                correlation=coordinator_correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={
                    "specialist_return_count": len(new_returns),
                    "evidence_count": len(evidence_to_review),
                    "evidence_types": sorted(
                        {item.artifact_type for item in evidence_to_review}
                    ),
                },
            )
            try:
                verified = await self._verify_evidence(
                    session=session,
                    state=state,
                    program_id=coordinator_program.program_id,
                    ledger=ledger,
                    references=evidence_to_review,
                )
            except (RuntimeError, ValueError, PolicyViolation):
                decision = _fail_closed_decision(
                    code="canonical_evidence_unverified",
                    message=(
                        "A specialist artifact could not be verified against its "
                        "canonical identity and revision. Inspect the retained "
                        "return and authorized read capability."
                    ),
                    reviewed_delegation_ids=[
                        item.delegation_id for item in new_returns
                    ],
                )
                return {
                    "decision": decision.model_dump(mode="json"),
                    "decision_usage": ledger.usage.model_dump(mode="json"),
                    "budget_usage": ledger.usage.model_dump(mode="json"),
                    "phase": AgentPhase.REVIEW.value,
                    "status": "committing_decision",
                }
            self.event_emitter.emit(
                name=AgentEventName.EVIDENCE_REVIEW_COMPLETED,
                correlation=coordinator_correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={
                    "verified_evidence_count": len(verified),
                    "verified_evidence_refs": [
                        str(item["reference"]["uri"]) for item in verified
                    ],
                },
            )
            agenda = CoordinatorAgenda.model_validate(state.get("agenda", {}))
            expected_reviewed_ids = [item.delegation_id for item in new_returns]
            verified_references = [item["reference"] for item in verified]
            decision_call_id: str | None = None
            try:
                invocation = await self.model_runner.invoke(
                    program=coordinator_program,
                    profile=profile,
                    output_type=CoordinatorDecision,
                    instruction=coordinator_program.instruction_for("strategy_review"),
                    public_context={
                        "purpose": session.purpose,
                        "allowed_responsibilities": [item.to_dict() for item in responsibilities_for(session.purpose)],
                        "session": _public_session(session),
                        "authority_facts": _coordinator_authority_facts(session, catalogue=self.tool_catalogue),
                        "scope_contracts": {
                            "data_scope": composite_data_scope_from_session(session).model_dump(mode="json"),
                        },
                        "agenda": agenda.model_dump(mode="json"),
                        "new_specialist_returns": [
                            item.model_dump(mode="json") for item in new_returns
                        ],
                        "all_specialist_returns": [
                            item.model_dump(mode="json") for item in returns
                        ],
                        "verified_artifacts": verified,
                        "operator_response": dict(state.get("operator_response", {})),
                        "decision_constraints": {
                            "reviewed_delegation_ids_must_equal": (
                                expected_reviewed_ids
                            ),
                            "affected_task_ids_must_be_subset_of": [
                                task.task_id for task in agenda.tasks
                            ],
                            "revision_revisit_or_fork_requires_affected_task_ids": (
                                True
                            ),
                            "cited_evidence_refs_must_be_selected_from": [
                                item["uri"] for item in verified_references
                            ],
                            "conclude_requires_ready_agenda_roles": sorted(
                                {task.role for task in agenda.tasks}
                            ),
                        },
                        "budget_used": ledger.usage.model_dump(mode="json"),
                    },
                    ledger=ledger,
                    correlation=_correlation(
                        session=session,
                        branch_id=str(state["branch_id"]),
                        program_id=coordinator_program.program_id,
                        tool_catalog_id=self.tool_catalogue.catalogue_id,
                    ),
                )
                decision = invocation.output
                decision_call_id = invocation.call_id
                _validate_coordinator_decision(
                    decision,
                    agenda=agenda,
                    delegations=[
                        SpecialistDelegation.model_validate(item)
                        for item in state.get("delegations", [])
                    ],
                    new_returns=new_returns,
                    all_returns=returns,
                    verified_refs=verified_references,
                    completed_task_ids=list(state.get("completed_task_ids", [])),
                )
            except (StructuredOutputError, ValueError) as exc:
                if decision_call_id is not None:
                    self.event_emitter.emit(
                        name=AgentEventName.ACTION_DOMAIN_REJECTED,
                        correlation=coordinator_correlation,
                        role=AgentRole.RESEARCH_COORDINATOR.value,
                        call_id=decision_call_id,
                        fields=project_coordinator_decision(decision),
                        error=AgentEventError(
                            code="coordinator_decision_rejected",
                            category=AgentErrorCategory.DOMAIN_VALIDATION,
                            message="The coordinator decision violated its public domain constraints.",
                        ),
                    )
                decision = _fail_closed_decision(
                    code="invalid_coordinator_decision",
                    message=str(exc),
                    reviewed_delegation_ids=expected_reviewed_ids,
                )
            else:
                self.event_emitter.emit(
                    name=AgentEventName.ACTION_DOMAIN_ACCEPTED,
                    correlation=coordinator_correlation,
                    role=AgentRole.RESEARCH_COORDINATOR.value,
                    call_id=decision_call_id,
                    fields=project_coordinator_decision(decision),
                )
            loop_fingerprints = dict(state.get("loop_fingerprints", {}))
            decision = _apply_coordinator_loop_policy(
                decision,
                agenda=agenda,
                new_returns=new_returns,
                delegations=[
                    SpecialistDelegation.model_validate(item)
                    for item in state.get("delegations", [])
                ],
                loop_fingerprints=loop_fingerprints,
            )
            if decision.action in {
                CoordinatorAction.REVISE,
                CoordinatorAction.REVISIT,
                CoordinatorAction.FORK,
            }:
                try:
                    ledger.record_revision()
                except PolicyViolation as exc:
                    decision = _fail_closed_decision(
                        code=exc.code,
                        message=str(exc),
                        reviewed_delegation_ids=[
                            item.delegation_id for item in new_returns
                        ],
                    )
            return {
                "decision": decision.model_dump(mode="json"),
                "decision_usage": ledger.usage.model_dump(mode="json"),
                "loop_fingerprints": loop_fingerprints,
                "budget_usage": ledger.usage.model_dump(mode="json"),
                "phase": AgentPhase.REVIEW.value,
                "status": "committing_decision",
            }

        async def commit_decision_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Persist and apply one already-checkpointed public decision."""
            _validate_state_session(state, session)
            decision = CoordinatorDecision.model_validate(state.get("decision", {}))
            returns = [
                SpecialistReturn.model_validate(item)
                for item in state.get("specialist_returns", [])
            ]
            cursor = int(state.get("review_cursor", 0))
            new_returns = returns[cursor:]
            agenda = CoordinatorAgenda.model_validate(state.get("agenda", {}))
            _validate_coordinator_decision(
                decision,
                agenda=agenda,
                delegations=[
                    SpecialistDelegation.model_validate(item)
                    for item in state.get("delegations", [])
                ],
                new_returns=new_returns,
                all_returns=returns,
                verified_refs=[
                    item.model_dump(mode="json") for item in _refs_from_state(state)
                ],
                completed_task_ids=list(state.get("completed_task_ids", [])),
            )
            ledger = _ledger(session, state)
            receipt_ref = await self._record_decision(
                session=session,
                state=state,
                decision=decision,
                program_id=coordinator_program.program_id,
                ledger=ledger,
            )
            updates = _apply_decision(
                state,
                session=session,
                decision=decision,
                returns=returns,
                receipt_ref=receipt_ref,
                budget=ledger.usage,
            )
            updates["review_cursor"] = len(returns)
            updates["decision"] = decision.model_dump(mode="json")
            updates["decision_receipt_ref"] = receipt_ref.model_dump(mode="json")
            updates["budget_usage"] = ledger.usage.model_dump(mode="json")
            updates["next_sequence"] = int(state.get("next_sequence", 1)) + 1
            self.event_emitter.emit_phase_change(
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=coordinator_program.program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                previous_phase=str(state.get("phase") or AgentPhase.REVIEW.value),
                next_phase=str(updates.get("phase") or AgentPhase.REVIEW.value),
                transition_sequence=int(updates["next_sequence"]),
                reason=f"coordinator_decision_{decision.action.value}",
            )
            return cast(AgentCheckpointState, updates)

        def operator_interrupt_node(
            state: AgentCheckpointState,
        ) -> AgentCheckpointState:
            """Suspend and accept one bounded public operator response."""
            pending = dict(state.get("pending_interrupt", {}))
            if not pending:
                raise ValueError("operator interrupt has no pending request")
            raw_response = interrupt(pending)
            if not isinstance(raw_response, Mapping):
                raise ValueError("operator resume value must be an object")
            response = {
                "approved": raw_response.get("approved"),
                "answer": str(raw_response.get("answer") or "").strip(),
                "operator_id": str(raw_response.get("operator_id") or "").strip(),
            }
            if response["operator_id"] != session.operator_id:
                raise ValueError("operator resume identity does not match the session")
            if not isinstance(response["approved"], bool):
                raise ValueError("operator resume approved must be a boolean")
            if not response["answer"] or len(str(response["answer"])) > 2_000:
                raise ValueError(
                    "operator resume answer must contain 1 to 2000 characters"
                )
            return {
                "operator_response": response,
                "pending_interrupt": {},
                "status": "running",
                "phase": AgentPhase.INTERPRET.value,
            }

        graph = StateGraph(AgentCheckpointState)
        def add_reserved(name, node, *, models=0, tools=0, duration):
            reserved = ReservedNode(name, session.budget, node, model_calls=models, tool_calls=tools,
                token_ceiling=profile.context_window_tokens * models, duration_ms=duration)
            graph.add_node("reserve_" + name, reserved.reserve)
            graph.add_node(name, reserved.execute)
            graph.add_edge("reserve_" + name, name)

        tool_time = round(self.mcp_client.read_timeout_seconds * 1000)
        model_time = round(profile.timeout_seconds * 1000)
        add_reserved("ensure_session", ensure_session_node, tools=1, duration=2 * tool_time)
        add_reserved("interpret_brief", interpret_node, models=coordinator_program.max_schema_repairs + 1, duration=model_time)
        graph.add_node("dispatch_ready_specialists", dispatch_node)
        def review_reads(state):
            returns = [SpecialistReturn.model_validate(item) for item in state.get("specialist_returns", [])]
            return len(_merge_refs((), *(item.evidence_refs for item in returns[int(state.get("review_cursor", 0)):])))
        add_reserved("review_evidence", review_node, models=coordinator_program.max_schema_repairs + 1,
            tools=review_reads, duration=lambda state: model_time + (review_reads(state) + 1) * tool_time)
        add_reserved("commit_decision", commit_decision_node, tools=1, duration=2 * tool_time)
        graph.add_node("await_operator", operator_interrupt_node)
        graph.add_edge(START, "reserve_ensure_session")
        graph.add_conditional_edges("ensure_session", lambda state: "reserve_ensure_session" if state["budget_retry"] else "reserve_interpret_brief")
        graph.add_conditional_edges(
            "interpret_brief",
            lambda state: "retry" if state["budget_retry"] else _route_after_interpret(state),
            {
                "dispatch": "dispatch_ready_specialists",
                "review": "reserve_review_evidence",
                "retry": "reserve_interpret_brief",
            },
        )
        graph.add_conditional_edges("dispatch_ready_specialists", lambda state: "dispatch_ready_specialists"
            if state["phase"] == AgentPhase.INVESTIGATE.value else "reserve_review_evidence")
        graph.add_conditional_edges("review_evidence", lambda state: "reserve_review_evidence" if state["budget_retry"] else "reserve_commit_decision")
        graph.add_conditional_edges(
            "commit_decision",
            lambda state: "retry" if state["budget_retry"] else _route_after_review(state),
            {
                "dispatch": "dispatch_ready_specialists",
                "interrupt": "await_operator",
                "end": END,
                "retry": "reserve_commit_decision",
            },
        )
        graph.add_edge("await_operator", "reserve_interpret_brief")
        self.add_cancellation_nodes(graph, session=session)
        return graph.compile(checkpointer=checkpointer)

    def add_cancellation_nodes(self, graph, *, session: ResearchSession) -> None:
        """Persist human stop independently of remaining research authority."""
        async def execute(state):
            return await self.cancel_state(session=session, state=state,
                cancellation=OperatorCancellation.model_validate(state["operator_cancellation"]), record_receipt=True)

        reserved = ReservedNode("cancellation_receipt", session.budget, execute, model_calls=0,
            tool_calls=1, token_ceiling=0, duration_ms=round(2 * self.mcp_client.read_timeout_seconds * 1000))

        async def prepare(state):
            ledger = _ledger(session, state)
            budget = session.budget
            usage = ledger.usage
            if (ledger.remaining_duration_ms <= 0 or usage.tool_calls >= budget.max_tool_calls or
                    usage.mutations >= budget.max_mutations or usage.total_tokens > budget.max_tokens):
                return await self.cancel_state(session=session, state=state,
                    cancellation=OperatorCancellation.model_validate(state["operator_cancellation"]), record_receipt=False)
            return reserved.reserve(state)

        def requested(state):
            """Named manual transition after the prior writer has stopped."""
            return {}

        graph.add_node("cancel_requested", requested)
        graph.add_node("reserve_cancellation", prepare)
        graph.add_node("cancel_receipt", reserved.execute)
        graph.add_edge("cancel_requested", "reserve_cancellation")
        graph.add_conditional_edges("reserve_cancellation", lambda state: END if state.get("terminal_result") else "cancel_receipt")
        graph.add_conditional_edges("cancel_receipt", lambda state: "reserve_cancellation" if state["budget_retry"] else END)

    async def cancel_state(
        self,
        *,
        session: ResearchSession,
        state: AgentCheckpointState,
        cancellation: OperatorCancellation,
        record_receipt: bool,
    ) -> AgentCheckpointState:
        """Build and persist one operator-authorized terminal cancellation.

        Args:
            session: Exact immutable research session being cancelled.
            state: Latest validated coordinator checkpoint state.
            cancellation: Bounded request from the owning operator.
            record_receipt: Whether a checkpointed agent allowance funds the audit write.

        Returns:
            Terminal checkpoint update carrying a canonical cancelled receipt.
        """
        _validate_state_session(state, session)
        if cancellation.operator_id != session.operator_id:
            raise ValueError("operator cancellation identity does not match session")
        if state.get("terminal_result"):
            raise ValueError("a terminal research session cannot be cancelled")
        ledger = _ledger(session, state)
        decision = _fail_closed_decision(
            code="operator_cancelled",
            message=cancellation.reason,
        ).model_copy(
            update={
                "summary": "The owning operator cancelled this research session.",
                "criteria_applied": ["explicit owning-operator cancellation"],
                "permitted_next_actions": [
                    "inspect retained evidence",
                    "start a new research session when appropriate",
                ],
            }
        )
        coordinator_program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        if not record_receipt:
            decision = decision.model_copy(update={"blockers": [*decision.blockers, PublicIssue(
                code="cancellation_receipt_unverified_budget_exhausted",
                message="Cancellation is retained locally; no further MCP receipt write is allowed by the exhausted budget.")]})
        receipt_ref = await self._record_decision(
            session=session,
            state=state,
            decision=decision,
            program_id=coordinator_program.program_id,
            ledger=ledger,
            status_override=AgentDecisionStatus.CANCELLED,
            metadata={
                "operator_id": cancellation.operator_id,
                "control_transition": "operator_cancellation",
            },
        ) if record_receipt else None
        returns = [
            SpecialistReturn.model_validate(item)
            for item in state.get("specialist_returns", [])
        ]
        result = AgenticSliceResult(
            session_id=session.session_id,
            branch_id=str(state["branch_id"]),
            status="cancelled",
            summary=decision.summary,
            data_return=_latest_return(returns, AgentRole.DATA_RESEARCH.value),
            strategy_return=_latest_return(
                returns,
                AgentRole.STRATEGY_ENGINEERING.value,
            ),
            decision=decision,
            decision_receipt_ref=receipt_ref,
            budget_used=ledger.usage,
            permitted_next_actions=decision.permitted_next_actions,
        )
        return {
            "status": "cancelled",
            "phase": AgentPhase.TERMINAL.value,
            "active_delegations": [],
            "pending_interrupt": {},
            "operator_response": {},
            "decision": decision.model_dump(mode="json"),
            "decision_receipt_ref": receipt_ref.model_dump(mode="json") if receipt_ref else {},
            "budget_reservation": {},
            "budget_retry": False,
            "budget_failure": {},
            "budget_usage": ledger.usage.model_dump(mode="json"),
            "blockers": [item.model_dump(mode="json") for item in decision.blockers],
            "terminal_result": result.model_dump(mode="json"),
            "next_sequence": int(state.get("next_sequence", 1)) + 1,
        }

    async def _run_specialist(
        self,
        *,
        session: ResearchSession,
        delegation: SpecialistDelegation,
        checkpointer: BaseCheckpointSaver[Any] | None,
    ) -> SpecialistReturn:
        """Run or resume the exact specialist named by one delegation."""
        if delegation.task.role == AgentRole.DATA_RESEARCH.value:
            program = self.programs.for_role(AgentRole.DATA_RESEARCH)
            return await self.data_agent.run(
                session=session,
                delegation=delegation,
                scope=_data_scope_for_task(
                    composite_data_scope_from_session(session),
                    delegation.task,
                ),
                program=program,
                profile=self.model_profiles.get(program.model_profile_id),
                checkpointer=checkpointer,
            )
        if delegation.task.role == AgentRole.STRATEGY_ENGINEERING.value:
            program = self.programs.for_role(AgentRole.STRATEGY_ENGINEERING)
            return await self.strategy_agent.run(
                session=session,
                delegation=delegation,
                build_contract=strategy_build_contract_from_session(
                    session,
                    branch_id=delegation.branch_id,
                ),
                program=program,
                profile=self.model_profiles.get(program.model_profile_id),
                checkpointer=checkpointer,
            )
        raise ValueError(f"unsupported specialist role: {delegation.task.role}")

    def _coordinator_runtime(self, ledger: BudgetLedger) -> RoleScopedMcpRuntime:
        """Build a coordinator-scoped MCP runtime over the shared transport."""
        return RoleScopedMcpRuntime(
            client=self.mcp_client,
            catalogue=self.tool_catalogue,
            ledger=ledger,
            trace_sink=self.trace_sink,
            event_emitter=self.event_emitter,
        )

    async def _verify_evidence(
        self,
        *,
        session: ResearchSession,
        state: AgentCheckpointState,
        program_id: str,
        ledger: BudgetLedger,
        references: Sequence[CanonicalEvidenceRef],
    ) -> list[dict[str, Any]]:
        """Dereference every material specialist ref through coordinator MCP."""
        runtime = self._coordinator_runtime(ledger)
        verified = []
        for reference in references:
            context = _coordinator_policy_context(
                session=session,
                state=state,
                catalogue=self.tool_catalogue,
                program_id=program_id,
                phase=AgentPhase.REVIEW,
                usage=ledger.usage,
            )
            proposal = ToolCallProposal(
                call_id=f"verify-{json_payload_hash(reference.model_dump(mode='json'))[:20]}",
                tool_name="research_read_artifact",
                arguments={
                    "artifact_ref": reference.uri,
                    "expected_artifact_type": reference.artifact_type,
                    "max_payload_bytes": 64_000,
                    "include_payload": reference.artifact_type in _DATA_REVIEW_TYPES,
                },
                purpose="Independently verify specialist canonical evidence.",
                expected_evidence=["exact canonical identity and payload hash"],
            )
            result = await runtime.execute(
                proposal,
                context=context,
                correlation=_correlation(
                    session=session,
                    branch_id=str(state["branch_id"]),
                    program_id=program_id,
                    tool_catalog_id=self.tool_catalogue.catalogue_id,
                ),
            )
            verified.append(_verified_canonical_read(reference, result.observation))
        return verified

    async def _record_decision(
        self,
        *,
        session: ResearchSession,
        state: AgentCheckpointState,
        decision: CoordinatorDecision,
        program_id: str,
        ledger: BudgetLedger,
        status_override: AgentDecisionStatus | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> CanonicalEvidenceRef:
        """Persist one append-only public decision receipt through MCP."""
        status = status_override or _receipt_status(decision.action)
        decision_usage = BudgetUsage.model_validate(state["decision_usage"])
        receipt = build_agent_decision_receipt(
            session_id=session.session_id,
            branch_id=str(state["branch_id"]),
            sequence=int(state.get("next_sequence", 1)),
            actor="Research Coordinator",
            program_id=program_id,
            model_profile_id=session.model_profile_id,
            action=decision.action.value,
            status=status,
            summary=decision.summary,
            evidence_refs=tuple(
                _artifact_ref(item) for item in decision.cited_evidence_refs
            ),
            budget_used=AgentBudgetUsage(
                model_calls=decision_usage.model_calls,
                tool_calls=decision_usage.tool_calls,
                tokens=decision_usage.total_tokens,
                duration_ms=decision_usage.duration_ms,
                mutations=decision_usage.mutations,
                revisions=decision_usage.revisions,
            ),
            blockers=_receipt_blockers(decision),
            next_actions=tuple(decision.permitted_next_actions),
            metadata={
                "tool_catalog_id": self.tool_catalogue.catalogue_id,
                "reviewed_delegation_ids": decision.reviewed_delegation_ids,
                **dict(metadata or {}),
            },
        )
        runtime = self._coordinator_runtime(ledger)
        context = _coordinator_policy_context(
            session=session,
            state=state,
            catalogue=self.tool_catalogue,
            program_id=program_id,
            phase=(
                AgentPhase.AWAITING_OPERATOR
                if decision.action is CoordinatorAction.ASK_OPERATOR
                else AgentPhase.TERMINAL
                if decision.action
                in {
                    CoordinatorAction.CONCLUDE,
                    CoordinatorAction.STOP_FAIL_CLOSED,
                }
                else AgentPhase.REVIEW
            ),
            usage=ledger.usage,
        )
        proposal = ToolCallProposal(
            call_id=f"decision-{receipt.receipt_id}",
            tool_name="research_record_agent_decision",
            arguments={"receipt": receipt.to_dict()},
            purpose="Persist the accepted public coordinator transition.",
            expected_evidence=["canonical decision receipt"],
            mutation_reason="Append the coordinator's public evidence decision.",
        )
        correlation = _correlation(
            session=session,
            branch_id=str(state["branch_id"]),
            program_id=program_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        with self.trace_sink.span(
            "agent.coordinator.commit_decision",
            span_type="CHAIN",
            attributes={
                **correlation.attributes(),
                "trader.receipt_id": receipt.receipt_id,
                "trader.decision_action": decision.action.value,
                "trader.decision_status": status.value,
                "trader.decision_sequence": receipt.sequence,
                "trader.evidence_count": len(receipt.evidence_refs),
            },
        ):
            result = await runtime.execute(
                proposal,
                context=context,
                correlation=correlation,
            )
        if not result.observation.ok:
            raise RuntimeError("coordinator decision receipt persistence failed")
        reference = next(
            (
                item
                for item in result.observation.evidence_refs
                if item.artifact_type == "agent_decision_receipt"
            ),
            None,
        )
        if reference is None:
            raise RuntimeError("decision persistence returned no canonical receipt ref")
        self.event_emitter.emit(
            name=AgentEventName.DECISION_COMMITTED,
            correlation=correlation,
            role=AgentRole.RESEARCH_COORDINATOR.value,
            transition_sequence=receipt.sequence,
            fields={
                **project_coordinator_decision(decision),
                "decision_status": status.value,
                "receipt_ref": reference.uri,
            },
        )
        return reference


def _validate_state_session(
    state: Mapping[str, Any],
    session: ResearchSession,
) -> None:
    """Require checkpoint and immutable session identities to match."""
    validate_agent_checkpoint_state(state)
    if state.get("session_id") != session.session_id:
        raise ValueError("checkpoint belongs to another research session")
    if state.get("session_digest") != session.session_digest:
        raise ValueError("checkpoint session digest has drifted")


def _ledger(
    session: ResearchSession,
    state: Mapping[str, Any],
) -> BudgetLedger:
    """Restore the cumulative public ledger from checkpoint state."""
    return BudgetLedger(
        session.budget,
        usage=BudgetUsage.model_validate(state.get("budget_usage", {})),
    )


async def _propose_coordinator_agenda(
    *,
    model_runner: StructuredModelRunner,
    program: AgentProgram,
    profile: ModelProfile,
    session: ResearchSession,
    catalogue: ToolCatalogue,
    ledger: BudgetLedger,
    branch_id: str,
    prior_agenda: Mapping[str, Any] | None = None,
    accepted_specialist_returns: Sequence[Mapping[str, Any]] = (),
    operator_response: Mapping[str, Any] | None = None,
    event_emitter: AgentEventEmitter | None = None,
) -> ModelInvocationResult[StrategyResearchAgenda]:
    """Invoke the production Coordinator agenda boundary in isolation.

    This seam deliberately stops before specialist dispatch. It lets focused
    model-choice contracts exercise the exact instruction, trusted context,
    and semantic validation used by the full graph without
    introducing MCP, persistence, or specialist uncertainty.

    Args:
        model_runner: Strict structured model invocation boundary.
        program: Exact Coordinator program selected for the session.
        profile: Exact admitted model profile.
        session: Immutable operator-approved research boundary.
        catalogue: Code-owned role and phase capability catalogue.
        ledger: Session budget ledger charged for provider calls.
        branch_id: Stable Coordinator branch identity for tracing.
        prior_agenda: Optional previously visible agenda on resumed work.
        accepted_specialist_returns: Public specialist returns already accepted.
        operator_response: Optional public response to an earlier interrupt.
        event_emitter: Optional semantic event stream for this isolated boundary.

    Returns:
        Validated agenda and bounded model-call measurements.
    """
    if session.purpose != "strategy_research":
        raise ValueError("strategy agenda invocation requires strategy_research purpose")
    responsibilities = responsibilities_for(session.purpose)
    data_scope = composite_data_scope_from_session(session)
    authority_facts = _coordinator_authority_facts(
        session,
        catalogue=catalogue,
    )
    correlation = _correlation(
        session=session,
        branch_id=branch_id,
        program_id=program.program_id,
        tool_catalog_id=catalogue.catalogue_id,
    )
    invocation = await model_runner.invoke(
        program=program,
        profile=profile,
        output_type=StrategyResearchAgenda,
        instruction=program.instruction_for("strategy_agenda"),
        public_context={
            "session": _public_session(session),
            "authority_facts": authority_facts,
            "allowed_responsibilities": [item.to_dict() for item in responsibilities],
            "prior_agenda": dict(prior_agenda or {}),
            "accepted_specialist_returns": list(accepted_specialist_returns),
            "operator_response": dict(operator_response or {}),
            "scope_contracts": {
                "data_scope": data_scope.model_dump(mode="json"),
                "implementation_specification_present": (
                    session.implementation_specification is not None
                ),
            },
        },
        ledger=ledger,
        correlation=correlation,
    )
    emitter = event_emitter or AgentEventEmitter()
    try:
        _validate_first_slice_agenda(invocation.output, data_scope=data_scope)
    except ValueError:
        emitter.emit(
            name=AgentEventName.ACTION_DOMAIN_REJECTED,
            correlation=correlation,
            role=AgentRole.RESEARCH_COORDINATOR.value,
            call_id=invocation.call_id,
            fields=project_coordinator_agenda(invocation.output),
            error=AgentEventError(
                code="coordinator_agenda_rejected",
                category=AgentErrorCategory.DOMAIN_VALIDATION,
                message="The coordinator agenda violated its public domain constraints.",
            ),
        )
        raise
    emitter.emit(
        name=AgentEventName.ACTION_DOMAIN_ACCEPTED,
        correlation=correlation,
        role=AgentRole.RESEARCH_COORDINATOR.value,
        call_id=invocation.call_id,
        fields=project_coordinator_agenda(invocation.output),
    )
    return invocation


def _coordinator_policy_context(
    *,
    session: ResearchSession,
    state: Mapping[str, Any],
    catalogue: ToolCatalogue,
    program_id: str,
    phase: AgentPhase,
    usage: BudgetUsage,
) -> PolicyContext:
    """Build fresh trusted policy state for coordinator lifecycle calls."""
    return PolicyContext(
        session=session,
        role=AgentRole.RESEARCH_COORDINATOR,
        phase=phase,
        program_id=program_id,
        tool_catalogue=catalogue,
        usage=usage,
        runtime_state={
            "branch_id": state.get("branch_id"),
            "next_sequence": state.get("next_sequence", 1),
        },
        loop_fingerprints=dict(state.get("loop_fingerprints", {})),
    )


def _validate_first_slice_agenda(
    agenda: CoordinatorAgenda,
    *,
    data_scope: CompositeDataScope,
) -> None:
    """Validate legal specialist decomposition for the first agentic slice.

    A compact agenda may select either or both available specialist roles and
    contain one complete task for each selected role. Larger Data scopes may
    instead be partitioned into disjoint investigations whose evidence is joined
    by one reconciliation task. Strategy catalogue work may similarly fan out,
    but every construction task must wait for all catalogue tasks. These
    structural rules are code-owned so the model cannot invent unsafe
    parallelism or omit approved Data scope after selecting that responsibility.

    Args:
        agenda: Model-proposed visible task graph.
        data_scope: Exact operator-approved composite Data requirement.

    Raises:
        ValueError: If task ownership, scope coverage, or join semantics are
            invalid.
    """
    for task in agenda.tasks:
        validate_task_responsibility(task.role, task.work_kind, purpose="strategy_research")
    if agenda.material_ambiguities:
        if agenda.tasks:
            raise ValueError("an agenda with a material ambiguity cannot contain tasks")
        return

    data_tasks = [
        task for task in agenda.tasks if task.role == AgentRole.DATA_RESEARCH.value
    ]
    strategy_tasks = [
        task
        for task in agenda.tasks
        if task.role == AgentRole.STRATEGY_ENGINEERING.value
    ]
    if data_tasks:
        approved_scope_ids = {item.item_id for item in data_scope.items}
        for task in data_tasks:
            unknown = set(task.scope_item_ids) - approved_scope_ids
            if unknown:
                raise ValueError(
                    "Data task claims unknown scope items: "
                    + ", ".join(sorted(unknown))
                )
        if len(data_tasks) == 1:
            task = data_tasks[0]
            if task.work_kind != "complete" or task.join_mode != "hard":
                raise ValueError("a single Data task must be a hard-join complete task")
            if task.scope_item_ids and set(task.scope_item_ids) != approved_scope_ids:
                raise ValueError("a complete Data task must cover the full scope")
        else:
            _validate_decomposed_data_tasks(
                data_tasks,
                approved_scope_ids=approved_scope_ids,
            )

    if strategy_tasks:
        _validate_strategy_tasks(strategy_tasks)


def _validate_decomposed_data_tasks(
    data_tasks: Sequence[AgendaTaskProposal],
    *,
    approved_scope_ids: set[str],
) -> None:
    """Validate disjoint Data investigations and their reconciliation join.

    Args:
        data_tasks: Data-owned tasks from one coordinator agenda.
        approved_scope_ids: Exact item identities in the approved Data scope.

    Raises:
        ValueError: If investigations overlap, omit scope, or lack one hard
            reconciliation join.
    """
    reconciliation = [task for task in data_tasks if task.work_kind == "reconcile"]
    investigations = [task for task in data_tasks if task.work_kind == "investigate"]
    if len(reconciliation) != 1 or len(investigations) < 2:
        raise ValueError(
            "decomposed Data work requires independent investigations "
            "and exactly one reconciliation"
        )
    if len(investigations) + 1 != len(data_tasks):
        raise ValueError(
            "decomposed Data work may contain only investigations and "
            "one reconciliation"
        )
    claimed: set[str] = set()
    for task in investigations:
        scope_ids = set(task.scope_item_ids)
        if not scope_ids:
            raise ValueError("each Data investigation must claim explicit scope items")
        overlap = claimed.intersection(scope_ids)
        if overlap:
            raise ValueError(
                "parallel Data investigations overlap scope items: "
                + ", ".join(sorted(overlap))
            )
        claimed.update(scope_ids)
    if claimed != approved_scope_ids:
        raise ValueError(
            "parallel Data investigations must cover the full approved scope"
        )
    join_task = reconciliation[0]
    investigation_ids = {task.task_id for task in investigations}
    if join_task.join_mode != "hard":
        raise ValueError("Data reconciliation must use a hard join")
    if not investigation_ids.issubset(set(join_task.dependencies)):
        raise ValueError("Data reconciliation must depend on every investigation")
    if join_task.scope_item_ids and set(join_task.scope_item_ids) != approved_scope_ids:
        raise ValueError("Data reconciliation must cover the full scope")


def _validate_strategy_tasks(
    strategy_tasks: Sequence[AgendaTaskProposal],
) -> None:
    """Validate one complete Strategy task or a catalogue/construction graph.

    Args:
        strategy_tasks: Strategy-owned tasks from one coordinator agenda.

    Raises:
        ValueError: If the task structure omits a required hard join.
    """
    if len(strategy_tasks) == 1:
        task = strategy_tasks[0]
        if task.work_kind != "complete" or task.join_mode != "hard":
            raise ValueError("a single Strategy task must be a hard-join complete task")
        return

    catalogue_tasks = [task for task in strategy_tasks if task.work_kind == "catalogue"]
    construction_tasks = [
        task for task in strategy_tasks if task.work_kind == "construct"
    ]
    if not catalogue_tasks or not construction_tasks:
        raise ValueError(
            "decomposed Strategy work requires catalogue and construction tasks"
        )
    if len(catalogue_tasks) + len(construction_tasks) != len(strategy_tasks):
        raise ValueError(
            "decomposed Strategy work may contain only catalogue and construction tasks"
        )
    catalogue_ids = {task.task_id for task in catalogue_tasks}
    for task in construction_tasks:
        if task.join_mode != "hard":
            raise ValueError("Strategy construction must use a hard join")
        if not catalogue_ids.issubset(set(task.dependencies)):
            raise ValueError(
                "Strategy construction must depend on every catalogue task"
            )


def _data_scope_for_task(
    data_scope: CompositeDataScope,
    task: AgendaTaskProposal,
) -> CompositeDataScope:
    """Return the exact approved Data subscope assigned to one task."""
    if not task.scope_item_ids or task.work_kind in {"complete", "reconcile"}:
        return data_scope
    requested = set(task.scope_item_ids)
    items = [item for item in data_scope.items if item.item_id in requested]
    if len(items) != len(requested):
        raise ValueError("Data task subscope contains an unknown scope item")
    return data_scope.model_copy(
        update={
            "scope_id": stable_research_id(
                "composite_data_subscope",
                {
                    "parent_scope_id": data_scope.scope_id,
                    "task_id": task.task_id,
                    "scope_item_ids": sorted(requested),
                },
            ),
            "items": items,
        }
    )


def _mutation_keys_for_task(
    task: AgendaTaskProposal,
    *,
    data_scope: CompositeDataScope,
    branch_id: str,
) -> tuple[str, ...]:
    """Derive trusted resource locks for one model-proposed mutating task."""
    if not task.mutation_requested:
        return ()
    if task.role == AgentRole.DATA_RESEARCH.value:
        scope_ids = task.scope_item_ids or [item.item_id for item in data_scope.items]
        return tuple(f"data-scope-item:{item_id}" for item_id in sorted(scope_ids))
    return (f"candidate-branch:{branch_id}",)


_DATA_REVIEW_TYPES = frozenset({"dataset_manifest", "data_quality_report"})


def _verified_canonical_read(
    reference: CanonicalEvidenceRef,
    observation: ToolObservation,
) -> dict[str, Any]:
    """Match a coordinator reread to the specialist's exact artifact revision."""
    if not observation.ok:
        raise RuntimeError(f"canonical evidence verification failed: {reference.uri}")
    returned = {item.uri: item for item in observation.evidence_refs}
    if reference.uri not in returned:
        raise RuntimeError("canonical read did not return the requested exact ref")
    if returned[reference.uri] != reference:
        raise RuntimeError("canonical evidence revision does not match specialist ref")
    record = observation.summary.get("record")
    if not isinstance(record, Mapping):
        raise RuntimeError("canonical read returned no bounded record metadata")
    if (
        record.get("artifact_type") != reference.artifact_type
        or record.get("artifact_id") != reference.artifact_id
    ):
        raise RuntimeError("canonical evidence identity does not match specialist ref")
    if record.get("domain_owner") != reference.domain_owner:
        raise RuntimeError("canonical evidence owner does not match specialist ref")
    if record.get("payload_hash") != reference.payload_sha256:
        raise RuntimeError("canonical evidence digest does not match specialist ref")
    verified = {
        "reference": reference.model_dump(mode="json"),
        "status": record.get("status"),
        "producer_tool": record.get("producer_tool"),
        "payload_hash": record.get("payload_hash"),
        "source_hash": record.get("source_hash"),
    }
    if reference.artifact_type in _DATA_REVIEW_TYPES:
        payload = record.get("payload")
        if not isinstance(payload, Mapping):
            raise RuntimeError("canonical Data read returned no bounded payload")
        if json_payload_hash(payload) != reference.payload_sha256:
            raise RuntimeError("canonical Data payload digest does not match specialist ref")
        verified["payload"] = dict(payload)
    return verified


def _accept_specialist_returns(
    state: Mapping[str, Any],
    *,
    delegations: Sequence[SpecialistDelegation],
    results: Sequence[SpecialistReturn],
    current_attempts: Mapping[str, int],
    programs: AgentProgramRegistry,
) -> tuple[list[SpecialistReturn], dict[str, str]]:
    """Validate isolated returns and reject replay/conflicting identities."""
    if len(delegations) != len(results):
        raise ValueError("specialist result cardinality does not match dispatch")
    agenda = CoordinatorAgenda.model_validate(state.get("agenda", {}))
    tasks_by_id = {task.task_id: task for task in agenda.tasks}
    digests = dict(state.get("accepted_return_digests", {}))
    accepted = []
    for delegation, result in zip(delegations, results, strict=True):
        if delegation.session_id != state.get("session_id"):
            raise ValueError("specialist delegation belongs to another run")
        branch_by_task = state.get("branch_by_task", {})
        if branch_by_task.get(delegation.task.task_id) != delegation.branch_id:
            raise ValueError("specialist delegation branch does not match task scope")
        if tasks_by_id.get(delegation.task.task_id) != delegation.task:
            raise ValueError("specialist delegation scope does not match agenda")
        expected_attempt = stable_research_id(
            "specialist_attempt",
            {
                "delegation_id": delegation.delegation_id,
                "attempt": current_attempts.get(delegation.task.task_id),
            },
        )
        if delegation.attempt_id != expected_attempt:
            raise ValueError("stale specialist attempt cannot replace newer return")
        if result.delegation_id != delegation.delegation_id:
            raise ValueError("specialist return delegation identity mismatch")
        if result.attempt_id != delegation.attempt_id:
            raise ValueError("specialist return attempt identity mismatch")
        if result.session_id != delegation.session_id:
            raise ValueError("specialist return session identity mismatch")
        if result.branch_id != delegation.branch_id:
            raise ValueError("specialist return branch identity mismatch")
        if result.role != delegation.task.role:
            raise ValueError("specialist return role does not match task owner")
        program = programs.for_role(AgentRole(result.role))
        if result.program_id != program.program_id:
            raise ValueError("specialist return program is incompatible")
        if result.model_profile_id != program.model_profile_id:
            raise ValueError("specialist return model profile is incompatible")
        if result.tool_catalog_id != state.get("tool_catalog_id"):
            raise ValueError("specialist return tool catalogue is incompatible")
        digest = json_payload_hash(result.model_dump(mode="json"))
        existing = digests.get(result.delegation_id)
        if existing is not None and existing != digest:
            raise ValueError("delegation return replayed with conflicting content")
        if existing is None:
            accepted.append(result)
            digests[result.delegation_id] = digest
    return accepted, digests


def _eligible_task_ids(state: Mapping[str, Any]) -> list[str]:
    """Derive dependency eligibility from each task's current retained return."""
    return _ready_task_ids(
        delegations=[
            SpecialistDelegation.model_validate(payload)
            for payload in state.get("delegations", [])
        ],
        returns=[
            SpecialistReturn.model_validate(payload)
            for payload in state.get("specialist_returns", [])
        ],
        completed_task_ids=list(state.get("completed_task_ids", [])),
    )


def _ready_task_ids(
    *,
    delegations: Sequence[SpecialistDelegation],
    returns: Sequence[SpecialistReturn],
    completed_task_ids: Sequence[str],
) -> list[str]:
    """Return completed tasks whose newest delegation has a ready result."""
    latest_by_task = {item.task.task_id: item.delegation_id for item in delegations}
    by_delegation = {item.delegation_id: item for item in returns}
    return [
        task_id
        for task_id in completed_task_ids
        if (result := by_delegation.get(latest_by_task.get(task_id, ""))) is not None
        and result.status is SpecialistStatus.READY
    ]


def _validate_coordinator_decision(
    decision: CoordinatorDecision,
    *,
    agenda: CoordinatorAgenda,
    delegations: Sequence[SpecialistDelegation],
    new_returns: Sequence[SpecialistReturn],
    all_returns: Sequence[SpecialistReturn],
    verified_refs: Sequence[Mapping[str, Any]],
    completed_task_ids: Sequence[str],
) -> None:
    """Validate model-owned transition against verified public state."""
    expected_reviewed = {item.delegation_id for item in new_returns}
    if set(decision.reviewed_delegation_ids) != expected_reviewed:
        raise ValueError("coordinator must review every newly joined specialist return")
    verified_identities = {
        CanonicalEvidenceRef.model_validate(item) for item in verified_refs
    }
    if not set(decision.cited_evidence_refs).issubset(verified_identities):
        raise ValueError(
            "coordinator cited evidence that was not independently verified"
        )
    known_tasks = {task.task_id for task in agenda.tasks}
    if not set(decision.affected_task_ids).issubset(known_tasks):
        raise ValueError("coordinator decision affects an unknown agenda task")
    if (
        decision.action
        in {
            CoordinatorAction.REVISE,
            CoordinatorAction.REVISIT,
            CoordinatorAction.FORK,
        }
        and not decision.affected_task_ids
    ):
        raise ValueError("revision, revisit, or fork requires affected tasks")
    if decision.action is CoordinatorAction.CONCLUDE:
        if set(completed_task_ids) != known_tasks:
            raise ValueError("conclusion requires every agenda task to be completed")
        if (
            set(
                _ready_task_ids(
                    delegations=delegations,
                    returns=all_returns,
                    completed_task_ids=completed_task_ids,
                )
            )
            != known_tasks
        ):
            raise ValueError(
                "conclusion requires every current agenda task to be ready"
            )


def _apply_coordinator_loop_policy(
    decision: CoordinatorDecision,
    *,
    agenda: CoordinatorAgenda,
    new_returns: Sequence[SpecialistReturn],
    delegations: Sequence[SpecialistDelegation],
    loop_fingerprints: dict[str, int],
) -> CoordinatorDecision:
    """Stop materially equivalent coordinator transitions from looping.

    The fingerprint deliberately excludes model prose, delegation IDs,
    candidate IDs, and artifact IDs. It retains the structural agenda,
    affected responsibilities, evidence types, specialist verdict classes,
    and blocker codes. Paraphrasing or producing another equivalent candidate
    therefore cannot reset the loop guard, while genuinely different evidence
    or a different approved task structure creates a new transition class.

    Args:
        decision: Validated model-proposed coordinator transition.
        agenda: Current code-validated agenda.
        new_returns: Newly joined specialist results under review.
        delegations: Accepted delegation history used to recover task identity.
        loop_fingerprints: Mutable checkpoint-owned semantic counters.

    Returns:
        The original decision, or a deterministic fail-closed decision when
        the same semantic transition class was already accepted once.
    """
    guarded_actions = {
        CoordinatorAction.REVISE,
        CoordinatorAction.REVISIT,
        CoordinatorAction.FORK,
        CoordinatorAction.ASK_OPERATOR,
    }
    if decision.action not in guarded_actions:
        return decision
    tasks_by_delegation = {item.delegation_id: item.task for item in delegations}
    return_classes = []
    for item in new_returns:
        task = tasks_by_delegation.get(item.delegation_id)
        return_classes.append(
            {
                "task_id": task.task_id if task is not None else "unknown",
                "role": item.role,
                "work_kind": task.work_kind if task is not None else "unknown",
                "scope_item_ids": (
                    sorted(task.scope_item_ids) if task is not None else []
                ),
                "status": item.status.value,
                "evidence_types": sorted(
                    reference.artifact_type for reference in item.evidence_refs
                ),
                "blocker_codes": sorted(blocker.code for blocker in item.blockers),
            }
        )
    fingerprint = json_payload_hash(
        {
            "action": decision.action.value,
            "affected_task_ids": sorted(decision.affected_task_ids),
            "agenda": [
                {
                    "task_id": task.task_id,
                    "role": task.role,
                    "work_kind": task.work_kind,
                    "join_mode": task.join_mode,
                    "scope_item_ids": sorted(task.scope_item_ids),
                    "dependencies": sorted(task.dependencies),
                    "mutation_requested": task.mutation_requested,
                }
                for task in sorted(agenda.tasks, key=lambda item: item.task_id)
            ],
            "return_classes": sorted(
                return_classes,
                key=lambda item: (item["task_id"], item["role"]),
            ),
            "cited_evidence_types": sorted(
                reference.artifact_type for reference in decision.cited_evidence_refs
            ),
            "blocker_codes": sorted(item.code for item in decision.blockers),
        }
    )
    prior_count = int(loop_fingerprints.get(fingerprint, 0))
    if prior_count >= 1:
        return _fail_closed_decision(
            code="low_information_loop",
            message=(
                "The coordinator repeated a materially equivalent transition "
                "without a new evidence class or task structure."
            ),
            reviewed_delegation_ids=[item.delegation_id for item in new_returns],
        )
    loop_fingerprints[fingerprint] = prior_count + 1
    return decision


def _apply_decision(
    state: Mapping[str, Any],
    *,
    session: ResearchSession,
    decision: CoordinatorDecision,
    returns: Sequence[SpecialistReturn],
    receipt_ref: CanonicalEvidenceRef,
    budget: BudgetUsage,
) -> dict[str, Any]:
    """Apply one validated model decision as deterministic graph state."""
    updates: dict[str, Any] = {"phase": AgentPhase.REVIEW.value}
    if decision.action is CoordinatorAction.ASK_OPERATOR:
        updates.update(
            {
                "status": "awaiting_operator",
                "phase": AgentPhase.AWAITING_OPERATOR.value,
                "pending_interrupt": {
                    "kind": "operator_clarification_required",
                    "question": decision.operator_question,
                    "requested_action": "answer_or_decline",
                    "resume_schema": {
                        "type": "object",
                        "required": ["approved", "answer", "operator_id"],
                    },
                },
            }
        )
        return updates
    if decision.action in {
        CoordinatorAction.CONCLUDE,
        CoordinatorAction.STOP_FAIL_CLOSED,
    }:
        status: Literal["completed", "blocked"] = (
            "completed" if decision.action is CoordinatorAction.CONCLUDE else "blocked"
        )
        data_return = _latest_return(returns, AgentRole.DATA_RESEARCH.value)
        strategy_return = _latest_return(
            returns,
            AgentRole.STRATEGY_ENGINEERING.value,
        )
        result = AgenticSliceResult(
            session_id=session.session_id,
            branch_id=str(state["branch_id"]),
            status=status,
            summary=decision.summary,
            data_return=data_return,
            strategy_return=strategy_return,
            decision=decision,
            decision_receipt_ref=receipt_ref,
            budget_used=budget,
            permitted_next_actions=decision.permitted_next_actions,
        )
        updates.update(
            {
                "status": "completed" if status == "completed" else "blocked",
                "phase": AgentPhase.TERMINAL.value,
                "pending_interrupt": {},
                "terminal_result": result.model_dump(mode="json"),
            }
        )
        return updates
    completed = list(state.get("completed_task_ids", []))
    if decision.action in {
        CoordinatorAction.REVISE,
        CoordinatorAction.REVISIT,
        CoordinatorAction.FORK,
    }:
        affected = set(decision.affected_task_ids)
        completed = [task_id for task_id in completed if task_id not in affected]
        if decision.action is CoordinatorAction.FORK:
            branches = dict(state.get("branch_by_task", {}))
            for task_id in affected:
                branches[task_id] = stable_research_id(
                    "agent_fork_branch",
                    {
                        "session_id": session.session_id,
                        "task_id": task_id,
                        "prior_branch": branches[task_id],
                        "sequence": state.get("next_sequence", 1),
                    },
                )
            updates["branch_by_task"] = branches
    updates.update(
        {
            "status": "running",
            "completed_task_ids": completed,
            "pending_interrupt": {},
        }
    )
    return updates


def _fail_closed_decision(
    *,
    code: str,
    message: str,
    reviewed_delegation_ids: Sequence[str] = (),
) -> CoordinatorDecision:
    """Build a deterministic public stop when model output violates policy."""
    return CoordinatorDecision(
        action=CoordinatorAction.STOP_FAIL_CLOSED,
        summary="The coordinator stopped because its proposed transition failed policy validation.",
        reviewed_delegation_ids=list(reviewed_delegation_ids),
        criteria_applied=["deterministic coordinator transition policy"],
        blockers=[PublicIssue(code=code, message=message[:1_000])],
        permitted_next_actions=["inspect the blocker and start a corrected session"],
    )


def _route_after_interpret(
    state: AgentCheckpointState,
) -> Literal["dispatch", "review"]:
    """Route explicit ambiguities to review before specialist dispatch."""
    agenda = CoordinatorAgenda.model_validate(state.get("agenda", {}))
    return "review" if agenda.material_ambiguities else "dispatch"


def _route_after_review(
    state: AgentCheckpointState,
) -> Literal["dispatch", "interrupt", "end"]:
    """Route only from accepted public coordinator state."""
    status = str(state.get("status") or "")
    if status == "awaiting_operator":
        return "interrupt"
    if status in {"completed", "blocked", "cancelled", "failed"}:
        return "end"
    return "dispatch"


def _public_session(session: ResearchSession) -> dict[str, Any]:
    """Return the same admitted requirements for agenda formation and review."""
    return {
        "session_id": session.session_id,
        "purpose": session.purpose,
        "objective": session.objective,
        "success_definition": session.success_definition,
        "approval_policy": dict(session.approval_policy),
        "scope_envelope": dict(session.scope_envelope),
        "implementation_specification": session.implementation_specification,
        "python_quality_guide": session.python_quality_guide,
        "budget": session.budget.to_dict(),
    }


def _coordinator_authority_facts(
    session: ResearchSession,
    *,
    catalogue: ToolCatalogue,
) -> dict[str, Any]:
    """Return code-owned authority facts for coordinator interpretation.

    The model must distinguish missing research evidence from missing operator
    authority. Tool exposure is the canonical policy projection, so these facts
    are derived from the same catalogue and immutable approval policy that will
    govern a later specialist dispatch.

    Args:
        session: Immutable operator-approved research boundary.
        catalogue: Exact role and phase-aware tool catalogue.

    Returns:
        JSON-native delegation, investigation, and mutation authority facts.
    """
    data_tools = {
        definition.name: definition
        for definition in catalogue.available(
            role=AgentRole.DATA_RESEARCH,
            phase=AgentPhase.REMEDIATE,
            approval_policy=session.approval_policy,
        )
    }
    strategy_tools = {
        definition.name
        for definition in catalogue.available(
            role=AgentRole.STRATEGY_ENGINEERING,
            phase=AgentPhase.CONSTRUCT,
            approval_policy=session.approval_policy,
        )
    }
    return {
        "specialist_delegation_authorized": True,
        "read_only_investigation_authorized": True,
        "missing_prior_evidence_disposition": "delegate_investigation",
        "data_evidence_retention": {
            "tool_name": "data_create_research_snapshot",
            "authorized": "data_create_research_snapshot" in data_tools,
            "side_effect": (
                data_tools["data_create_research_snapshot"].side_effect.value
                if "data_create_research_snapshot" in data_tools
                else None
            ),
        },
        "data_loading_within_scope_authorized": ("data_ensure_loaded" in data_tools),
        "coding_workspace_authorized": "coding_create_workspace" in strategy_tools,
        "scope_expansion_authorized": False,
        "live_or_paper_trading_authorized": False,
    }


def _branch_id(session_id: str, task_id: str) -> str:
    """Derive one stable root specialist branch identity."""
    return stable_research_id(
        "agent_branch",
        {"session_id": session_id, "task_id": task_id},
    )


def _correlation(
    *,
    session: ResearchSession,
    branch_id: str,
    program_id: str,
    tool_catalog_id: str,
) -> TraceCorrelation:
    """Build the coordinator's stable redacted trace identities."""
    return TraceCorrelation(
        session_id=session.session_id,
        branch_id=branch_id,
        program_id=program_id,
        model_profile_id=session.model_profile_id,
        tool_catalog_id=tool_catalog_id,
    )


def _delegation_correlation(
    *,
    session: ResearchSession,
    delegation: SpecialistDelegation,
    programs: AgentProgramRegistry,
    tool_catalog_id: str,
) -> TraceCorrelation:
    """Build exact specialist identities for a delegation event."""
    program = programs.for_role(AgentRole(delegation.task.role))
    return TraceCorrelation(
        session_id=session.session_id,
        branch_id=delegation.branch_id,
        delegation_id=delegation.delegation_id,
        attempt_id=delegation.attempt_id,
        program_id=program.program_id,
        model_profile_id=program.model_profile_id,
        tool_catalog_id=tool_catalog_id,
    )


def _return_review_correlation(
    result: SpecialistReturn,
    *,
    session: ResearchSession,
    program_id: str,
    tool_catalog_id: str,
) -> TraceCorrelation:
    """Build coordinator identities while retaining returned delegation lineage."""
    return TraceCorrelation(
        session_id=result.session_id,
        branch_id=result.branch_id,
        delegation_id=result.delegation_id,
        attempt_id=result.attempt_id,
        program_id=program_id,
        model_profile_id=session.model_profile_id,
        tool_catalog_id=tool_catalog_id,
    )


def _refs_from_state(state: Mapping[str, Any]) -> list[CanonicalEvidenceRef]:
    """Parse exact canonical refs from checkpoint state."""
    return [
        CanonicalEvidenceRef.model_validate(item)
        for item in state.get("evidence_refs", [])
    ]


def _merge_refs(
    first: Sequence[CanonicalEvidenceRef],
    *groups: Sequence[CanonicalEvidenceRef],
) -> list[CanonicalEvidenceRef]:
    """Merge exact refs in first-seen order by canonical URI."""
    merged: dict[str, CanonicalEvidenceRef] = {}
    for group in (first, *groups):
        for item in group:
            existing = merged.get(item.uri)
            if existing is not None and existing != item:
                raise ValueError(
                    "canonical evidence URI has conflicting revision identity"
                )
            merged[item.uri] = item
    return list(merged.values())


def _dump_refs(
    references: Sequence[CanonicalEvidenceRef],
) -> list[dict[str, Any]]:
    """Serialize exact refs for operational state."""
    return [item.model_dump(mode="json") for item in references]


def _artifact_ref(reference: CanonicalEvidenceRef) -> ArtifactReportRef:
    """Convert the strict agent ref to the canonical governance contract."""
    return ArtifactReportRef(
        artifact_id=reference.artifact_id,
        artifact_type=reference.artifact_type,
        domain_owner=reference.domain_owner,
        uri=reference.uri,
    )


def _receipt_status(action: CoordinatorAction) -> AgentDecisionStatus:
    """Map coordinator action to canonical receipt lifecycle."""
    if action is CoordinatorAction.ASK_OPERATOR:
        return AgentDecisionStatus.AWAITING_OPERATOR
    if action is CoordinatorAction.STOP_FAIL_CLOSED:
        return AgentDecisionStatus.BLOCKED
    if action is CoordinatorAction.CONCLUDE:
        return AgentDecisionStatus.TERMINAL
    return AgentDecisionStatus.ACCEPTED


def _receipt_blockers(
    decision: CoordinatorDecision,
) -> tuple[ResearchIssue, ...]:
    """Translate public blockers and operator questions to receipt issues."""
    blockers = tuple(
        ResearchIssue(
            code=item.code,
            message=item.message,
            details=item.details,
        )
        for item in decision.blockers
    )
    if blockers or decision.action is not CoordinatorAction.ASK_OPERATOR:
        return blockers
    return (
        ResearchIssue(
            code="operator_input_required",
            message=str(decision.operator_question or "Operator input is required."),
        ),
    )


def _latest_return(
    returns: Sequence[SpecialistReturn],
    role: str,
) -> SpecialistReturn | None:
    """Return the latest accepted specialist result for one role."""
    return next((item for item in reversed(returns) if item.role == role), None)
