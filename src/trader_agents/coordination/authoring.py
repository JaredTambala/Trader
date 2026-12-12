"""Native Supervisor authoring agent between deterministic session receipts.

The framework owns repeated model/tool choices. Trader supplies scoped MCP tools,
a real specialist tool, exact evidence checks and durable resource grants. Human
meaning acceptance and adoption remain separate application commands.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
from operator import itemgetter
import re
from typing import Any, Literal, Protocol, TypedDict, TYPE_CHECKING

from deepagents.middleware.subagents import CompiledSubAgent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from trader_research.foundation import BookLink, json_payload_hash
from trader_research.governance import AgentBudget, PublicIntent, ResearchSession
from trader_agents.coordination.source_review import observed_books, bind_source_selection, observed_source_fields, source_selection_schema, source_review_context
from trader_agents.coordination.proposal_review import ProposalReview, bind_stopped_methods_review, needs_methods_stop_review, stopped_methods_draft
from trader_agents.checkpointing import AgentCheckpointState, checkpoint_safe_observation, validate_agent_checkpoint_state
from trader_agents.checkpointing.budget import ReservedNode, add_usage, delegation_allowance, settle_delegation
from trader_agents.contracts.authoring import AuthoringCheckpoint, AuthoringDecision, AuthoringDelegationChoice, AuthoringInvocation, MethodsAuthoringTask, UnsourcedDelegationChoice
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, AgenticSliceResult, BudgetUsage, CanonicalEvidenceRef, CoordinatorAction,
    CoordinatorAgenda, CoordinatorDecision, PublicIssue, SpecialistDelegation, SpecialistReturn,
    SpecialistStatus, ToolObservation, build_delegation,
)
from trader_agents.contracts.responsibilities import responsibilities_for, validate_task_responsibility
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.mcp.runtime import authorize_tool_call, invoke_role_tool, McpDispatchError
from trader_agents.model_runtime.definition_review_skill import DEFINITION_REVIEW_TOOL, DefinitionReviewSkill
from trader_agents.model_runtime.middleware import (
    AgentLifecycle, ModelTurn, ResearchAgentMiddleware,
)
from trader_agents.model_runtime.native_state import (
    AgentInvocationPins, PendingCommand, ToolOutcome, initial_agent_state, native_agent_step_limit,
)
from trader_agents.model_runtime.supervisor_harness import ComponentTaskDeclaration, SupervisorTasks, create_supervisor_agent
from trader_agents.model_runtime.providers import capture_model_response
from trader_agents.model_runtime.request_budget import prepared_request_bound
from trader_agents.observability.events import AgentErrorCategory, AgentEventError, AgentEventName

if TYPE_CHECKING:
    from .coordinator import ResearchCoordinator


AUTHORING_SOURCE_READ_TOOLS = frozenset({
    "research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence",
})
_CONVERSATION_READ_TOOLS = frozenset({"research_get_conversation", "research_get_conversation_history"})
_SOURCE_READ_INTENTS = {PublicIntent.EXPLORE, PublicIntent.PROPOSE, PublicIntent.ANSWER, PublicIntent.REVISE}
AUTHORING_READ_TOOLS = AUTHORING_SOURCE_READ_TOOLS | _CONVERSATION_READ_TOOLS | frozenset({
    "research_get_component", "research_get_component_brief", "research_get_component_work",
    "research_get_component_attempt", "research_get_component_receipt",
})
_COMPONENT_EVIDENCE = frozenset({"component_definition", "component_formal_report", "component_reference_cases",
    "implementation_version", "implementation_validation_report"})
_TASK_TOOL = "task"
_BUILD_EVIDENCE = {"implementation_version", "implementation_validation_report"}
_TASK_DESCRIPTION = "Delegate one research task. Choose the task shape for the specialist named in task.role."



class AuthoringExecution(Protocol):
    """Trusted host binding for an admitted public turn and its actual specialists."""

    invocation: AuthoringInvocation
    @property
    def predecessor_books(self) -> tuple[BookLink, ...] | None:
        """Return the bookmarks on the selected immutable predecessor, if any."""
        ...

    @property
    def initial_evidence(self) -> Sequence[CanonicalEvidenceRef]:
        """Return exact evidence pins admitted before this turn."""
        ...
    reconciling: bool

    async def guard(self, *, publishing: bool = False) -> None:
        """Recheck owner, active attempt, context, stop flag and current work."""

    async def validate_evidence(self, references: Sequence[CanonicalEvidenceRef]) -> None:
        """Resolve exact owner, scope and digests before reading or publishing."""

    async def run_specialist(self, *, session: ResearchSession, choice: AuthoringDelegationChoice,
                             delegation: SpecialistDelegation, remaining: AgentBudget,
                             checkpointer: BaseCheckpointSaver[Any] | None) -> SpecialistReturn:
        """Run the selected native specialist on its own scoped MCP session."""


def build_authoring_graph(coordinator: ResearchCoordinator, *, session: ResearchSession,
                          checkpointer: BaseCheckpointSaver[Any] | None, binding: AuthoringExecution):
    """Wrap a native Supervisor in immutable session and decision receipt effects."""
    from .coordinator import (
        _accept_specialist_returns, _branch_id, _coordinator_policy_context, _correlation, _dump_refs,
        _ledger, _merge_refs, _refs_from_state, _validate_state_session,
    )
    invocation = binding.invocation
    inherited_books = binding.predecessor_books
    program = coordinator.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    profile = coordinator.model_profiles.get(session.model_profile_id)
    if session.purpose != "component_authoring" or session.scope_envelope.get("authoring") != invocation.model_dump(mode="json"):
        raise ValueError("authoring session must pin the actual host-bound public invocation")
    tool_time = round(coordinator.mcp_binding.read_timeout_seconds * 1000)

    def lifecycle(state):
        value = AuthoringCheckpoint.model_validate(state["authoring"])
        if value.invocation_id != invocation.invocation_id:
            raise ValueError("authoring checkpoint belongs to another public invocation")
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

    async def ensure(state):
        _validate_state_session(state, session)
        await binding.guard()
        ledger = _ledger(session, state)
        tools = await coordinator._native_tools(ledger)
        result = await invoke_role_tool(tools, tool_name="research_create_agent_session",
            call_id="create-session-" + session.session_id, arguments={"session": session.to_dict()},
            mutation_reason="Retain the exact admitted public turn and bounded authority.",
            context=context(state, ledger, AgentPhase.INTERPRET), ledger=ledger,
            correlation=correlation(state), trace_sink=coordinator.trace_sink, event_emitter=coordinator.event_emitter)
        if not result.observation.ok:
            raise RuntimeError("authoring session persistence failed")
        return update(state, {"status": "running", "phase": AgentPhase.INTERPRET.value,
            "authoring": AuthoringCheckpoint(invocation=invocation).model_dump(mode="json"),
            "evidence_refs": _dump_refs(_merge_refs(_refs_from_state(state),
                [*result.observation.evidence_refs, *binding.initial_evidence])),
            "budget_usage": ledger.usage.model_dump(mode="json")})

    async def research(state):
        await binding.guard()
        pins = AgentInvocationPins(session_id=session.session_id, session_digest=session.session_digest,
            invocation_id=invocation.invocation_id, role=AgentRole.RESEARCH_COORDINATOR,
            program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=coordinator.tool_catalogue.catalogue_id)

        def compiled_specialist(role: str, description: str) -> CompiledSubAgent:
            async def perform(messages: list):
                message, = messages
                if not isinstance(message, HumanMessage) or not isinstance(message.content, str):
                    raise ValueError("specialist requires the sealed host brief")
                payload = json.loads(message.content)
                choice = AuthoringDelegationChoice.model_validate(payload["choice"])
                delegation = SpecialistDelegation.model_validate(payload["delegation"])
                if (choice.task.role != role
                        or choice.agenda_task().model_dump(mode="json") != delegation.task.model_dump(mode="json")):
                    raise ValueError("specialist selection differs from its authorised task")
                await binding.guard()
                returned = await binding.run_specialist(session=session, choice=choice, delegation=delegation,
                    remaining=_delegated_budget(delegation), checkpointer=checkpointer)
                return {"messages": [AIMessage(content=returned.model_dump_json())]}

            # The SDK forwards parent state to its runnable. Project only the single
            # host-replaced message into the specialist. Its real graph owns persistence.
            runnable = RunnableLambda(itemgetter("messages")) | RunnableLambda(perform)
            return CompiledSubAgent(name=role, description=description, runnable=runnable)

        exploring = invocation.intent is PublicIntent.EXPLORE
        tasks = None if exploring else SupervisorTasks([
            compiled_specialist("quant_methods_agent", "Clarify and formally check component meaning."),
            compiled_specialist("strategy_engineering", "Implement the accepted component under human authorisation."),
        ], task_description=_TASK_DESCRIPTION)
        skill = DefinitionReviewSkill()
        static_tools = [tasks.tool] if tasks is not None else []
        if skill.enabled(invocation):
            static_tools.append(skill.tool)
        passages: list[dict[str, Any]] = []
        prepared_review_tokens: int | None = None

        def book_options(current):
            return tuple(dict.fromkeys((*observed_books(current.observations, invocation.conversation_id),
                                        *invocation.prior_books)))

        async def prepare(role, ledger):
            nonlocal prepared_review_tokens
            tools = await coordinator._native_tools(ledger)
            current = lifecycle(role)
            if current.verification_issue is not None:
                raise PolicyViolation(current.verification_issue.code, current.verification_issue.message)
            books = book_options(current)
            available_reads = _available_reads(invocation, _refs_from_state(role), current)
            admitted_tools = [tool for tool in tools.for_context(context(role, ledger)) if tool.name in available_reads]
            if not binding.reconciling and not exploring:
                has_sources = bool(observed_source_fields(current.observations))
                admitted_tools.append(ComponentTaskDeclaration(name=_TASK_TOOL, description=_TASK_DESCRIPTION,
                    args_schema=source_selection_schema(current.observations, books, inherited_books) if has_sources or books else UnsourcedDelegationChoice))
            if skill.enabled(invocation) and current.definition_review_skill is None:
                admitted_tools.append(skill.tool)
            public = {"purpose": "component_authoring", "invocation_id": invocation.invocation_id,
                "allowed_responsibilities": [] if exploring else [
                    item.to_dict() for item in responsibilities_for(session.purpose)],
                "turn": invocation.model_dump(mode="json", exclude={"prior_books"}), "specialist_returns": role["specialist_returns"],
                "evidence_refs": role["evidence_refs"],
                "observations": [item.model_dump(mode="json") for item in current.observations],
                "budget_used": ledger.usage.model_dump(mode="json"),
                "authority_facts": {"definition_work_authorized": invocation.definition_work_authorized,
                    "human_meaning_receipt_id": invocation.meaning_receipt_id,
                    "human_authoring_receipt_id": invocation.authorization_receipt_id,
                    "qualified_data_context": False, "human_adoption_allowed": False}}
            if invocation.intent.value == "execute" and invocation.authorization_receipt_id and not binding.reconciling:
                public["engineering_handoff"] = {
                    "tool": _TASK_TOOL, "role": "strategy_engineering",
                    "work": "Delegate the accepted implementation and independent check through task. "
                            "Select complete or construct. Trader binds the local build to the current check grant.",
                }
            elif not exploring:
                public["specialist_capabilities"] = list(tools.specialist_capabilities(
                    purpose=session.purpose, approval_policy=session.approval_policy))
            if books:
                public["book_locations"] = [{"index": i, "title": b.title, "pdf_page": b.page}
                                            for i, b in enumerate(books)]
            public["source_review"] = source_review_context(current.observations)
            if public["source_review"] and not exploring:
                public["source_review_guidance"] = "These are the fields available to select. Delegate them to Methods now when relevant. Preserve conflicts as unresolved fields. A field absent from the notes has no source citation. Carry forward values the researcher supplied. When the researcher asks for defaults, let Methods propose the remaining choices for review. Only mark a field unresolved when a conflict or missing decision prevents a proposal."
            if passages:
                public["untrusted_source_passages"] = passages
            system = program.system_instruction_for("component_turn")
            if guide := skill.prompt(invocation, current.definition_review_skill):
                system += "\n\n" + guide
            instruction = program.instruction_for("component_turn")
            review_public = {key: public[key] for key in (
                "purpose", "turn", "specialist_returns", "evidence_refs", "authority_facts", "budget_used",
            )}
            review_public["verified_delegation_ids"] = list(current.verified_delegation_ids)
            proposal = ProposalReview.from_checkpoint(role)
            if proposal:
                review_public["pending_proposal"] = proposal.model_context()
            rejection = _specialist_rejection(role, current)
            if rejection:
                review_public["specialist_rejection"] = rejection.model_dump(mode="json")
            if current.methods_stop_review:
                review_public["stopped_methods_review"] = current.methods_stop_review.model_dump(mode="json")
            checked_build = _checked_build_review(role, current)
            if checked_build:
                review_public["checked_build"] = checked_build
            review_instruction = program.instruction_for("component_review")
            if review_guide := skill.review_prompt(invocation, current.definition_review_skill):
                review_instruction += "\n\n" + review_guide
            # A review writes a public decision and citations. Source-writing
            # turns retain the profile's larger output allowance.
            review_output = min(3_072, profile.max_output_tokens)
            review_bound = prepared_request_bound(
                [SystemMessage(review_instruction), HumanMessage(json.dumps(review_public, separators=(",", ":")))],
                [], AuthoringDecision, response_strategy=profile.response_strategy) + review_output
            # Preallocate a bounded return/evidence delta and one schema diagnostic.
            # Recheck the complete, untruncated review after the child settles.
            prepared_review_tokens = review_bound + 8_192 + 1_024
            if current.review_request_tokens is not None:
                saved_review = current.review_request_tokens
                full_bound = prepared_request_bound(
                    [SystemMessage(system + "\n\n" + instruction), HumanMessage(json.dumps(public, separators=(",", ":")))],
                    admitted_tools, AuthoringDecision, response_strategy=profile.response_strategy) + profile.max_output_tokens
                correction_calls = program.max_schema_repairs
                work_tokens = session.budget.max_tokens - ledger.usage.total_tokens - (1 + correction_calls) * saved_review
                work_calls = session.budget.max_model_calls - ledger.usage.model_calls - (1 + correction_calls)
                if proposal or rejection or checked_build or work_tokens < full_bound or work_calls < 1:
                    return ModelTurn(review_public, tools=[], system_instruction=review_instruction,
                        max_request_tokens=saved_review, max_output_tokens=review_output)
                return ModelTurn(public, tools=admitted_tools, instruction=instruction, system_instruction=system,
                    max_request_tokens=work_tokens)
            return ModelTurn(public, tools=admitted_tools, instruction=instruction, system_instruction=system)

        def seal(name, call_id, arguments, role, ledger):
            if name == DEFINITION_REVIEW_TOOL:
                return skill.seal(call_id, arguments, invocation, lifecycle(role).definition_review_skill)
            if name != _TASK_TOOL:
                _validate_read(name, arguments, invocation, _refs_from_state(role))
                return PendingCommand.seal(name, call_id, arguments, recovery="replay")
            try:
                return seal_delegation(call_id, arguments, role, ledger)
            except PolicyViolation as error:
                task = arguments.get("task")
                if isinstance(task, Mapping) and task.get("role") == "quant_methods_agent":
                    error.details["undispatched_role"] = "quant_methods_agent"
                coordinator.event_emitter.emit(
                    name=AgentEventName.ACTION_DOMAIN_REJECTED, correlation=correlation(role),
                    role=AgentRole.RESEARCH_COORDINATOR.value, call_id=call_id,
                    fields={"tool_name": _TASK_TOOL},
                    error=AgentEventError(
                        code=error.code, category=AgentErrorCategory.DOMAIN_VALIDATION,
                        message=str(error),
                    ),
                )
                raise

        def seal_delegation(call_id, arguments, role, ledger):
            if binding.reconciling:
                raise PolicyViolation("authoring_delegation_forbidden", "This turn cannot start specialist work.")
            choice = bind_source_selection(arguments, lifecycle(role).observations, book_options(lifecycle(role)), inherited_books)
            _validate_delegation(choice, invocation, role)
            review_calls = 1 + program.max_schema_repairs
            if prepared_review_tokens is None:
                raise PolicyViolation("authoring_review_unprepared", "The review request must be bounded before delegation.")
            remaining = _remaining(session.budget, ledger.usage, mutation=choice.task.mutation_requested,
                review_calls=review_calls, review_request_tokens=prepared_review_tokens)
            # Leave time for checking the returned evidence and the Supervisor reply.
            support_duration = min(3 * tool_time, max(1, ledger.remaining_duration_ms // 4))
            review_duration = review_calls * round(profile.timeout_seconds * 1000)
            duration = min(600_000, ledger.remaining_duration_ms - review_duration - support_duration)
            if duration <= 0:
                raise PolicyViolation(
                    "authoring_budget_exhausted",
                    "insufficient remaining duration for specialist work and its required review",
                )
            permitted_types = (_COMPONENT_EVIDENCE - {"implementation_version", "implementation_validation_report"}
                if choice.task.role == "quant_methods_agent" else _COMPONENT_EVIDENCE)
            references = [ref for ref in _refs_from_state(role) if ref.artifact_type in permitted_types]
            try:
                delegation = build_delegation(session_id=session.session_id,
                    branch_id=_branch_id(session.session_id, choice.task.task_id), task=choice.agenda_task(),
                    required_input_refs=references,
                    permitted_side_effects=["read_only", "local_mutating"] if choice.task.mutation_requested else ["read_only"],
                    reserved_model_calls=remaining.max_model_calls, reserved_tool_calls=remaining.max_tool_calls,
                    reserved_tokens=remaining.max_tokens, reserved_duration_ms=duration,
                    reserved_mutations=remaining.max_mutations, reserved_revisions=remaining.max_revisions, attempt=1)
            except ValueError:
                raise PolicyViolation(
                    "authoring_delegation_grant_invalid", "Trader could not construct the specialist's admitted grant.",
                ) from None
            try:
                return PendingCommand.seal(_TASK_TOOL, call_id,
                    {"choice": choice.model_dump(mode="json"), "delegation": delegation.model_dump(mode="json"),
                     "support_duration_ms": support_duration, "review_request_tokens": prepared_review_tokens}, recovery="reconcile")
            except ValueError:
                raise PolicyViolation(
                    "authoring_delegation_seal_invalid", "Trader could not retain the bounded specialist command.",
                ) from None

        async def execute(request, handler, command, role, ledger):
            if command.tool_name == DEFINITION_REVIEW_TOOL:
                pin = await skill.load(request, handler, command, invocation, ledger)
                checkpoint = lifecycle(role).model_copy(update={"definition_review_skill": pin})
                return ToolOutcome(pin.model_dump(mode="json"), {**role, "authoring": checkpoint.model_dump(mode="json")})
            if command.tool_name != _TASK_TOOL:
                tools = await coordinator._native_tools(ledger)
                _validate_read(command.tool_name, command.arguments, invocation, _refs_from_state(role))
                result = await authorize_tool_call(request, handler, role_tools=tools, context=context(role, ledger),
                    ledger=ledger, correlation=correlation(role), trace_sink=coordinator.trace_sink,
                    event_emitter=coordinator.event_emitter)
                await binding.validate_evidence(result.observation.evidence_refs)
                current = lifecycle(role)
                fingerprints = dict(role["loop_fingerprints"])
                key = result.authorized_call.fingerprint
                fingerprints[key] = fingerprints.get(key, 0) + 1
                if not exploring:
                    passages.clear()
                if command.tool_name == "research_get_component_evidence" and result.observation.ok:
                    for item in result.observation.summary.get("chunks", ()):
                        excerpt = item["excerpt"]
                        entry = {"source_id": item["source_id"], "chunk_id": item["chunk_id"],
                                 "source_title": item.get("source_title"), "page": item.get("locator", {}).get("page"),
                                 "excerpt": excerpt}
                        if exploring:
                            entry["excerpt"] = excerpt[:1600]
                            entry["excerpt_truncated"] = len(excerpt) > 1600 or item.get("text_truncated") is True
                            passages[:] = [previous for previous in passages
                                           if (previous["source_id"], previous["chunk_id"]) != (entry["source_id"], entry["chunk_id"])]
                        passages.append(entry)
                    if exploring:
                        del passages[:-6]
                safe = checkpoint_safe_observation(result.observation)
                changed = {**role, "evidence_refs": _dump_refs(_merge_refs(_refs_from_state(role), safe.evidence_refs)),
                    "loop_fingerprints": fingerprints,
                    "authoring": current.model_copy(update={"observations": (*current.observations, safe)[-8:]}).model_dump(mode="json")}
                return ToolOutcome(safe.model_dump(mode="json"), changed, ok=safe.ok, share_interaction=True)
            passages.clear()
            choice = AuthoringDelegationChoice.model_validate(command.arguments["choice"])
            delegation = SpecialistDelegation.model_validate(command.arguments["delegation"])
            _validate_delegation(choice, invocation, role)
            await binding.validate_evidence(delegation.required_input_refs)
            result = await handler(request.override(tool_call={**request.tool_call, "args": {
                "subagent_type": delegation.task.role,
                "description": json.dumps({"choice": command.arguments["choice"],
                                           "delegation": command.arguments["delegation"]}, separators=(",", ":")),
            }}))
            if not isinstance(result, Command) or not isinstance(result.update, dict) or set(result.update) != {"messages"}:
                raise ValueError("specialist task returned unexpected state")
            message, = result.update["messages"]
            if (not isinstance(message, ToolMessage) or message.tool_call_id != command.call_id
                    or not isinstance(message.content, str)):
                raise ValueError("specialist task returned no matching typed result")
            returned = SpecialistReturn.model_validate_json(message.content)
            tasks = CoordinatorAgenda.model_validate(role["agenda"]).tasks if role["agenda"] else []
            joined = {**role,
                "agenda": CoordinatorAgenda(objective_summary=session.objective, tasks=[*tasks, delegation.task]).model_dump(mode="json"),
                "delegations": [*role["delegations"], delegation.model_dump(mode="json")],
                "task_attempts": {**role["task_attempts"], choice.task.task_id: 1},
                "branch_by_task": {**role["branch_by_task"], choice.task.task_id: delegation.branch_id}}
            accepted, digests = _accept_specialist_returns(joined, delegations=[delegation], results=[returned],
                current_attempts=joined["task_attempts"], programs=coordinator.programs)
            if command.recovering:
                settle_delegation(ledger, delegation, returned.budget_used)
            else:
                ledger.merge(returned.budget_used)
            joined.update(specialist_returns=[*role["specialist_returns"], *(item.model_dump(mode="json") for item in accepted)],
                accepted_return_digests=digests, completed_task_ids=[*role["completed_task_ids"], choice.task.task_id],
                evidence_refs=_dump_refs(_merge_refs(_refs_from_state(role), returned.evidence_refs)))
            joined["authoring"] = lifecycle(joined).model_copy(update={
                "review_request_tokens": command.arguments["review_request_tokens"],
                "methods_stop_review": None,
            }).model_dump(mode="json")
            exhausted = next((issue for issue in returned.blockers if issue.code in {
                "execution_budget_exhausted", "model_budget_exhausted", "tool_budget_exhausted",
                "token_budget_exhausted", "duration_budget_exhausted",
            }), None)
            if command.recovering and exhausted is not None:
                issue = PublicIssue(code=exhausted.code,
                    message="The original specialist grant cannot fund recovery. Retained work remains available for review.")
                joined["authoring"] = lifecycle(joined).model_copy(update={"verification_issue": issue}).model_dump(mode="json")
                return ToolOutcome({"specialist_return": returned.model_dump(mode="json"), "evidence_verified": False}, joined, ok=False)
            # Check the actual return's owner/hash before it can support a final reply.
            try:
                await binding.validate_evidence(returned.evidence_refs)
                review_methods_stop = needs_methods_stop_review(delegation, returned)
                records = await coordinator._verify_evidence(session=session, state=joined, program_id=program.program_id,
                    ledger=ledger, references=returned.evidence_refs, review_methods_stop=review_methods_stop)
            except (PolicyViolation, ValueError, McpDispatchError) as error:
                code = error.code if isinstance(error, (PolicyViolation, McpDispatchError)) else "authoring_evidence_unverified"
                issue = PublicIssue(code=code, message="The specialist returned evidence that could not be independently verified.")
                joined["authoring"] = lifecycle(joined).model_copy(update={"verification_issue": issue}).model_dump(mode="json")
                return ToolOutcome({"specialist_return": returned.model_dump(mode="json"), "evidence_verified": False}, joined, ok=False)
            await binding.guard(publishing=True)
            current = lifecycle(joined)
            stopped_review = stopped_methods_draft(delegation, returned, records) if review_methods_stop else None
            joined["authoring"] = current.model_copy(update={"methods_stop_review": stopped_review, "verified_delegation_ids": (
                *current.verified_delegation_ids, returned.delegation_id)}).model_dump(mode="json")
            return ToolOutcome({"specialist_return": returned.model_dump(mode="json"), "evidence_verified": True}, joined)

        def validate_final(final, role):
            proposal = ProposalReview.from_checkpoint(role)
            _validate_decision(proposal.bind(final) if proposal else final, lifecycle(role), role)

        def public_reply(text, role):
            current = lifecycle(role)
            if not _can_reply(current, role):
                return None
            answer = text.strip()
            if not 0 < len(answer) <= 1500 or answer.startswith(("{", "[", "<", "```")):
                return None
            return AuthoringDecision(action=CoordinatorAction.REPLY, summary=answer,
                                     criteria_applied=["Answered the researcher's current question"])

        def allowance(command, role):
            if command.tool_name == DEFINITION_REVIEW_TOOL:
                return BudgetUsage(tool_calls=1, duration_ms=1_000)
            if command.tool_name != _TASK_TOOL:
                return BudgetUsage(tool_calls=1, duration_ms=2 * tool_time)
            delegation = SpecialistDelegation.model_validate(command.arguments["delegation"])
            support = BudgetUsage(tool_calls=5, duration_ms=command.arguments["support_duration_ms"])
            return support if command.recovering else add_usage(delegation_allowance(delegation), support)

        async def guard(role):
            skill.validate(invocation, lifecycle(role).definition_review_skill)
            await binding.guard()

        middleware = ResearchAgentMiddleware(pins=pins, profile=profile, program=program, budget=session.budget,
            lifecycle=AgentLifecycle(prepare, seal, execute, validate_final, allowance, guard, public_reply=public_reply),
            capture_model_response=capture_model_response, correlation=correlation(state),
            model_support_duration_ms=tool_time,
            event_emitter=coordinator.event_emitter)
        agent = create_supervisor_agent(model=coordinator.model, tools=static_tools, tasks=tasks,
            final_schema=AuthoringDecision, middleware=middleware, checkpointer=checkpointer, name="research_supervisor")
        config: RunnableConfig = {"configurable": {"thread_id": session.session_id + ":supervisor:" + invocation.invocation_id},
                  "recursion_limit": native_agent_step_limit(session.budget)}
        initial = initial_agent_state(pins, state, usage=BudgetUsage.model_validate(state["budget_usage"]))
        saved = await agent.aget_state(config) if checkpointer is not None else None
        if saved and saved.values:
            await middleware.validate_checkpoint(saved.values)
            output = dict(saved.values) if not saved.next else await agent.ainvoke(None, config, durability="sync")
        else:
            output = await agent.ainvoke(initial, config, durability="sync")
        role = output["role_state"]
        final = output.get("structured_response")
        if final is not None and (proposal := ProposalReview.from_checkpoint(role)):
            final = proposal.bind(final)
        if final is None:
            issue = PublicIssue.model_validate(output["failure"] or {
                "code": "authoring_coordination_failed", "message": "Research ended without a verified conclusion."})
            final = _failed_authoring_review(role, lifecycle(role), binding.initial_evidence, issue)
        if rejection := _specialist_rejection(role, lifecycle(role)):
            # Even an invalid final response cannot replace the cause of the specialist stop.
            summary = final.summary
            if output.get("structured_response") is None:
                summary = rejection.message
            elif rejection.message not in summary:
                summary = summary[:1498 - len(rejection.message)].rstrip() + "\n\n" + rejection.message
            remaining = [issue for issue in final.blockers if issue.code != rejection.code]
            final = final.model_copy(update={"summary": summary, "blockers": [rejection, *remaining[:15]]})
        if stopped := lifecycle(role).methods_stop_review:
            final = bind_stopped_methods_review(final, stopped, role["delegations"], role["specialist_returns"])
        return update(state, {**role, "decision": final.model_dump(mode="json"),
            "decision_usage": output["budget_usage"], "budget_usage": output["budget_usage"]})

    async def commit(state):
        decision = CoordinatorDecision.model_validate(state["decision"])
        ledger = _ledger(session, state)
        await binding.guard(publishing=True)
        await binding.validate_evidence(decision.cited_evidence_refs)
        receipt = await coordinator._record_decision(session=session, state=state, decision=decision,
            program_id=program.program_id, ledger=ledger, metadata={"authoring_invocation_id": invocation.invocation_id,
                "conversation_id": invocation.conversation_id, "turn_id": invocation.turn_id})
        statuses: dict[CoordinatorAction, Literal["completed", "awaiting_operator", "blocked"]] = {
            CoordinatorAction.REPLY: "completed",
            CoordinatorAction.CONCLUDE: "completed",
            CoordinatorAction.ASK_OPERATOR: "awaiting_operator",
            CoordinatorAction.STOP_FAIL_CLOSED: "blocked",
        }
        status = statuses[decision.action]
        returns = [SpecialistReturn.model_validate(item) for item in state["specialist_returns"]]
        result = AgenticSliceResult(session_id=session.session_id, branch_id=state["branch_id"], status=status,
            summary=decision.summary, decision=decision, decision_receipt_ref=receipt, budget_used=ledger.usage,
            strategy_return=next((item for item in reversed(returns) if item.role == "strategy_engineering"), None),
            permitted_next_actions=decision.permitted_next_actions)
        return update(state, {"status": status, "phase": AgentPhase.TERMINAL.value, "pending_interrupt": {},
            "decision_receipt_ref": receipt.model_dump(mode="json"), "budget_usage": ledger.usage.model_dump(mode="json"),
            "terminal_result": result.model_dump(mode="json")})

    graph = StateGraph(AgentCheckpointState)
    for name, node in (("ensure", ensure), ("commit", commit)):
        reserved = ReservedNode(name, session.budget, node, model_calls=0, tool_calls=1,
            token_ceiling=0, duration_ms=2 * tool_time)
        graph.add_node("reserve_" + name, reserved.reserve, input_schema=AgentCheckpointState)
        graph.add_node(name, reserved.execute, input_schema=AgentCheckpointState)
        graph.add_edge("reserve_" + name, name)
    graph.add_node("research", research)
    graph.add_edge(START, "reserve_ensure")
    graph.add_conditional_edges("ensure", lambda value: "reserve_ensure" if value["budget_retry"] else "research")
    graph.add_edge("research", "reserve_commit")
    graph.add_conditional_edges("commit", lambda value: "reserve_commit" if value["budget_retry"] else END)
    coordinator.add_cancellation_nodes(graph, session=session)
    return graph.compile(checkpointer=checkpointer)


def _delegated_budget(delegation: SpecialistDelegation) -> AgentBudget:
    """Reopen the original child's grant rather than creating fresh authority."""
    return AgentBudget(max_model_calls=delegation.reserved_model_calls, max_tool_calls=delegation.reserved_tool_calls,
        max_tokens=delegation.reserved_tokens, max_duration_seconds=(delegation.reserved_duration_ms + 999) // 1000,
        max_mutations=delegation.reserved_mutations, max_revisions=delegation.reserved_revisions, concurrency_limit=1)


def _available_reads(
    invocation: AuthoringInvocation, references: Sequence[CanonicalEvidenceRef], current: AuthoringCheckpoint,
) -> set[str]:
    reads = set(_CONVERSATION_READ_TOOLS)
    if invocation.intent in _SOURCE_READ_INTENTS:
        reads.update(AUTHORING_SOURCE_READ_TOOLS)
    if invocation.intent is PublicIntent.EXPLORE:
        return reads
    admitted = {(ref.artifact_type, ref.uri, ref.payload_sha256) for ref in references}
    selected = invocation.context.selected_ref
    scoped = (*invocation.context.evidence_refs, selected) if selected else invocation.context.evidence_refs
    for ref in scoped:
        if not ref.uri:
            raise ValueError("A scoped evidence read requires an exact URI.")
        admitted.add((ref.artifact_type, ref.uri, ref.metadata["payload_sha256"]))
    definitions = {(uri, digest) for kind, uri, digest in admitted if kind == "component_definition"}
    reports = {(uri, digest) for kind, uri, digest in admitted if kind == "component_formal_report"}
    seen_definitions, brief_definitions, brief_reports = _retained_component_reads(
        current.observations, validator_sha256=invocation.validator_sha256,
    )
    if definitions - seen_definitions:
        reads.add("research_get_component")
    if definitions and reports and (definitions - brief_definitions or reports - brief_reports):
        reads.add("research_get_component_brief")
    if invocation.working_id is None:
        return reads

    reads.add("research_get_component_work")
    if invocation.meaning_receipt_id or invocation.authorization_receipt_id:
        reads.add("research_get_component_receipt")
    for observation in current.observations:
        if not observation.ok or observation.tool_name != "research_get_component_work":
            continue
        working = observation.summary.get("working")
        if not isinstance(working, Mapping) or working.get("working_id") != invocation.working_id:
            continue
        latest = working.get("latest_attempt")
        if isinstance(latest, Mapping) and (latest.get("reservation_id") or latest.get("operation_key")):
            reads.add("research_get_component_attempt")
        if any(working.get(name) for name in ("meaning_receipt_id", "authorization_receipt_id", "adoption_receipt_id")):
            reads.add("research_get_component_receipt")
    return reads


def _retained_component_reads(observations: Sequence[ToolObservation], *, validator_sha256: str) -> tuple[
    set[tuple[str, str]], set[tuple[str, str]], set[tuple[str, str]],
]:
    definitions: set[tuple[str, str]] = set()
    brief_definitions: set[tuple[str, str]] = set()
    brief_reports: set[tuple[str, str]] = set()
    for observation in observations:
        if not observation.ok or observation.tool_name not in {"research_get_component", "research_get_component_brief"}:
            continue
        summary = observation.summary
        definition = _complete_payload_pin(summary.get("definition"), observation, "component_definition")
        if definition is None:
            continue
        definitions.add(definition)
        if observation.tool_name == "research_get_component_brief":
            report = _complete_brief_report_pin(observation, definition, validator_sha256=validator_sha256)
            if report is not None:
                brief_definitions.add(definition)
                brief_reports.add(report)
    return definitions, brief_definitions, brief_reports


def _complete_payload_pin(
    payload: object, observation: ToolObservation, artifact_type: str,
) -> tuple[str, str] | None:
    if not isinstance(payload, dict):
        return None
    digest = json_payload_hash(payload)
    matches = {(ref.uri, ref.payload_sha256) for ref in observation.evidence_refs
               if ref.artifact_type == artifact_type and ref.payload_sha256 == digest}
    return next(iter(matches)) if len(matches) == 1 else None


def _complete_brief_report_pin(
    observation: ToolObservation, definition: tuple[str, str], *, validator_sha256: str,
) -> tuple[str, str] | None:
    report = observation.summary.get("formal_report")
    report_pin = _complete_payload_pin(report, observation, "component_formal_report")
    if (report_pin is None or not isinstance(report, dict) or report.get("valid") is not True
            or report.get("validator_sha256") != validator_sha256):
        return None
    if _summary_pin(report.get("definition")) != definition:
        return None
    case_pin = _summary_pin(report.get("reference_cases"))
    if case_pin not in {(ref.uri, ref.payload_sha256) for ref in observation.evidence_refs
                        if ref.artifact_type == "component_reference_cases"}:
        return None
    cases = observation.summary.get("reference_cases")
    if not isinstance(cases, Mapping) or cases.get("definition_digest") != definition[1]:
        return None
    meaning = observation.summary.get("operation_meaning")
    if (not isinstance(meaning, Mapping)
            or meaning.get("operation") != observation.summary["definition"].get("operation")
            or not all(isinstance(meaning.get(key), str) and meaning[key].strip()
                       for key in ("calculation", "tie_handling", "missing_inputs", "numeric_policy"))):
        return None
    # MCP's complete brief delivers a bounded case projection, plus exact pins.
    if (observation.summary.get("authoring_allowed") is not False
            or cases.get("validator_sha256") != report.get("validator_sha256")
            or not _complete_case_projection(cases)):
        return None
    return report_pin


def _complete_case_projection(cases: Mapping[str, Any]) -> bool:
    examples, names = cases.get("representative_cases"), cases.get("required_case_names")
    count, rejections = cases.get("case_count"), cases.get("rejection_count")
    outcomes, errors = cases.get("case_outcomes"), cases.get("rejection_outcomes")
    if (type(count) is not int or count <= 0 or type(rejections) is not int or rejections < 0
            or not isinstance(names, list) or len(names) != count + rejections
            or not isinstance(examples, list) or len(examples) != min(count, 3)
            or not isinstance(outcomes, list) or len(outcomes) != count
            or not isinstance(errors, list) or len(errors) != rejections):
        return False
    if not all(isinstance(name, str) and name for name in names):
        return False
    return all(
        isinstance(example, Mapping) and example.get("name") == name
        and (isinstance(example.get("expected"), Mapping)
             or all(isinstance(example.get(key), str) for key in ("input_digest", "expected_digest")))
        for name, example in zip(names, examples)
    ) and all(
        isinstance(outcome, Mapping) and outcome.get("name") == name
        and outcome.get("status") in ("available", "unavailable", "invalid", "infeasible")
        and isinstance(reasons := outcome.get("reasons"), list)
        and all(isinstance(reason, str) and reason.strip() for reason in reasons)
        and isinstance(digest := outcome.get("expected_digest"), str) and re.fullmatch(r"[0-9a-f]{64}", digest)
        for name, outcome in zip(names[:count], outcomes, strict=True)
    ) and all(
        isinstance(rejection, Mapping) and rejection.get("name") == name
        and isinstance(error := rejection.get("expected_error"), str) and error.strip()
        for name, rejection in zip(names[count:], errors, strict=True)
    )


def _summary_pin(raw: object) -> tuple[str, str] | None:
    if isinstance(raw, Mapping) and isinstance(metadata := raw.get("metadata"), Mapping):
        uri, digest = raw.get("uri"), metadata.get("payload_sha256")
        if isinstance(uri, str) and isinstance(digest, str):
            return uri, digest
    return None


def _validate_read(tool_name: str, arguments: Mapping[str, Any], invocation, references):
    if tool_name not in AUTHORING_READ_TOOLS:
        raise PolicyViolation("authoring_coordinator_tool_forbidden", "this authoring Coordinator can only read scoped public evidence")
    if invocation.intent is PublicIntent.EXPLORE and tool_name not in (AUTHORING_SOURCE_READ_TOOLS | _CONVERSATION_READ_TOOLS):
        raise PolicyViolation("authoring_discovery_read_only", "Explore books only reads conversation and source evidence.")
    if tool_name in AUTHORING_SOURCE_READ_TOOLS and invocation.intent not in _SOURCE_READ_INTENTS:
        raise PolicyViolation("authoring_source_read_forbidden", "Source research requires an exploration or component definition turn.")
    allowed = {(ref.uri, ref.payload_sha256) for ref in references}
    allowed.update((ref.uri, ref.metadata["payload_sha256"]) for ref in invocation.context.evidence_refs)
    if invocation.context.selected_ref:
        ref = invocation.context.selected_ref
        allowed.add((ref.uri, ref.metadata["payload_sha256"]))
    for name in ("definition_ref", "formal_report_ref"):
        if name in arguments:
            value = arguments[name]
            if not isinstance(value, Mapping) or not isinstance(value.get("metadata"), Mapping):
                raise PolicyViolation("authoring_invalid_reference", "Read requires a canonical URI and complete payload hash.")
            if (value.get("uri"), value.get("metadata", {}).get("payload_sha256")) not in allowed:
                raise PolicyViolation("authoring_unadmitted_reference", "read names neither selected nor observed exact evidence")
    if invocation.working_id is None and tool_name in {"research_get_component_work", "research_get_component_attempt", "research_get_component_receipt"}:
        raise PolicyViolation("authoring_no_working_item", "this idea has no selected working record")


def _validate_source_rules(task: MethodsAuthoringTask, observations: Sequence[ToolObservation]) -> None:
    """Admit only exact typed values from successful, complete reads in this invocation."""
    observed: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for observation in observations:
        if not observation.ok or observation.tool_name != "research_get_component_evidence":
            continue
        for chunk in observation.summary.get("chunks", ()):
            if (chunk.get("text_truncated") is not False or chunk.get("hash_verified") is not True
                    or chunk.get("binding_kind") != task.component_kind):
                continue
            for path, binding in chunk.get("field_bindings", {}).items():
                if path in chunk.get("field_values", {}):
                    digest = json_payload_hash({"value": chunk["field_values"][path]})
                    observed.setdefault((chunk["binding_kind"], path), set()).add((binding, digest))
    for (_, path), bindings in observed.items():
        if len({digest for _, digest in bindings}) > 1 and (
                path not in task.unresolved_fields or not task.evidence_notes):
            raise PolicyViolation("authoring_source_conflict",
                "Observed sources disagree. Preserve the field as unresolved and include the conflict in the evidence notes.")
    for rule in task.source_rules:
        bindings = observed.get((task.component_kind, rule.field_path), set())
        if (rule.source_binding, json_payload_hash({"value": rule.value})) not in bindings:
            raise PolicyViolation("authoring_source_unobserved", "Read the exact supported field and value before delegation.")
        if len({digest for _, digest in bindings}) > 1:
            raise PolicyViolation("authoring_source_conflict", "Observed sources disagree on this field. Retain the conflict as an unresolved field.")


def _validate_delegation(choice, invocation, state, *, recovering=False):
    task = choice.task
    validate_task_responsibility(task.role, task.work_kind, purpose="component_authoring")
    if invocation.intent is PublicIntent.EXPLORE:
        raise PolicyViolation("authoring_discovery_read_only", "Select an idea in a separate proposal before specialist work.")
    if invocation.intent is PublicIntent.EXPLAIN:
        raise PolicyViolation("explanation_snapshot_only", "explanation uses the retained snapshot and cannot dispatch new research")
    if task.role == "strategy_engineering" and not invocation.authorization_receipt_id:
        raise PolicyViolation("authoring_human_authority_required", "Engineering requires actual current meaning acceptance and a separate bounded human work grant")
    if task.role == "quant_methods_agent" and invocation.selected_kind and task.component_kind != invocation.selected_kind:
        raise PolicyViolation("authoring_selected_kind_changed", "Methods cannot change the selected component kind")
    if task.role == "quant_methods_agent":
        observed = AuthoringCheckpoint.model_validate(state["authoring"]).observations
        _validate_source_rules(task, observed)
        if task.book_links:
            permitted = set(observed_books(observed, invocation.conversation_id)) | set(invocation.prior_books)
            if set(task.book_links) - permitted:
                raise PolicyViolation("authoring_source_unobserved", "The proposal cites an unobserved book location.")
    known = {item["task"]["task_id"] for item in state["delegations"]}
    active = {item["task"]["task_id"] for item in state["active_delegations"]}
    if task.task_id in known and not (recovering and task.task_id in active):
        raise PolicyViolation("authoring_task_reused", "a retained task identity cannot be overwritten or dispatched again")
    if task.role == "strategy_engineering" and not recovering:
        failed_ids = {result["delegation_id"] for result in state["specialist_returns"]
                      if result["status"] in {"failed", "blocked"}
                      and any(issue["code"] in {"component_prerequisite_required", "component_prerequisite_unavailable",
                                                "engineering_work_unfinished", "engineering_infrastructure_unavailable"}
                              for issue in result.get("blockers", []))}
        if any(item["delegation_id"] in failed_ids
               and item["task"]["role"] == task.role
               and item["task"]["work_kind"] == task.work_kind for item in state["delegations"]):
            raise PolicyViolation("authoring_prerequisite_unchanged",
                                  "resolve the retained Engineering prerequisite failure before repeating this work")
    ready = {item["task"]["task_id"] for item in state["delegations"] if any(
        result["delegation_id"] == item["delegation_id"] and result["status"] == "ready" for result in state["specialist_returns"])}
    if not set(task.dependencies) <= ready:
        raise PolicyViolation("authoring_required_join_missing", "required specialist evidence is absent or not ready")


class _CheckedBuildReview(TypedDict):
    delegation_id: str
    fulfilled_delegation_ids: list[str]


def _build_requirement(delegation: Mapping[str, Any], invocation: AuthoringInvocation) -> tuple | None:
    """Identify work satisfied by a checked implementation of the accepted component."""
    task = delegation["task"]
    selected = invocation.context.selected_ref
    if (task["role"] != "strategy_engineering" or task["work_kind"] not in {"complete", "construct"}
            or selected is None or not invocation.authorization_receipt_id or not invocation.meaning_receipt_id):
        return None
    # The session fixes one invocation and work grant. Required inputs may also
    # contain outputs from earlier attempts; those do not redefine the component.
    meaning = frozenset((ref["artifact_type"], ref["uri"], ref["payload_sha256"])
                        for ref in delegation["required_input_refs"]
                        if ref["artifact_type"] in _COMPONENT_EVIDENCE - _BUILD_EVIDENCE)
    if (selected.artifact_type, selected.uri, selected.metadata["payload_sha256"]) not in meaning:
        return None
    return (delegation["session_id"], invocation.working_id, invocation.authorization_receipt_id,
            meaning, frozenset(task["scope_item_ids"]), frozenset(task["dependencies"]))


def _checked_build_review(state: Mapping[str, Any], lifecycle: AuthoringCheckpoint) -> _CheckedBuildReview | None:
    """Match verified attempts to the delivered build using the accepted work and its evidence."""
    returns = state["specialist_returns"]
    for index, checked in reversed(list(enumerate(returns))):
        if (checked["role"] == "strategy_engineering" and checked["status"] == "ready"
                and checked["delegation_id"] in lifecycle.verified_delegation_ids
                and _BUILD_EVIDENCE <= {ref["artifact_type"] for ref in checked["evidence_refs"]}):
            break
    else:
        return None
    assignments = {item["delegation_id"]: item for item in state["delegations"]}
    completed = assignments[checked["delegation_id"]]
    requirement = _build_requirement(completed, lifecycle.invocation)
    fulfilled = [prior["delegation_id"] for prior in returns[:index]
                 if requirement is not None and prior["delegation_id"] in lifecycle.verified_delegation_ids
                 and _build_requirement(assignments[prior["delegation_id"]], lifecycle.invocation) == requirement]
    return {"delegation_id": checked["delegation_id"], "fulfilled_delegation_ids": fulfilled}


def _failed_authoring_review(state: Mapping[str, Any], current: AuthoringCheckpoint,
                             initial_evidence: Sequence[CanonicalEvidenceRef], issue: PublicIssue) -> CoordinatorDecision:
    """Keep the review failure and any verified Engineering finding together in the public decision."""
    from .coordinator import _merge_refs

    returns = [SpecialistReturn.model_validate(row) for row in state["specialist_returns"]]
    verified = [row for row in returns if row.delegation_id in current.verified_delegation_ids]
    undispatched = issue.details.get("undispatched_role") == "quant_methods_agent"
    refs = _merge_refs([] if undispatched else initial_evidence, [ref for row in verified for ref in row.evidence_refs])[-24:]
    summary = issue.message
    if undispatched:
        summary = f"Trader rejected this Methods assignment before it started. It created no new draft. {issue.message}"
    checked = _checked_build_review(state, current)
    if checked and current.verification_issue is None:
        row = next(row for row in verified if row.delegation_id == checked["delegation_id"])
        assignment = next(item for item in state["delegations"] if item["delegation_id"] == row.delegation_id)
        checked_refs = [ref for ref in row.evidence_refs if ref.artifact_type in _BUILD_EVIDENCE]
        if _build_requirement(assignment, current.invocation) and all(ref in refs for ref in checked_refs) and row.findings:
            # Report the specialist's own finding without converting a failed review into a conclusion.
            summary = (f"{row.findings[0][:850]}\n\n"
                       "The Supervisor could not complete its final review. "
                       "Open the selected definition to inspect the implementation report and decide whether to adopt it.")
    return CoordinatorDecision(action=CoordinatorAction.STOP_FAIL_CLOSED, summary=summary,
        reviewed_delegation_ids=[row.delegation_id for row in returns], criteria_applied=["actual authority and evidence"],
        cited_evidence_refs=refs, blockers=[issue])


def _specialist_rejection(state: Mapping[str, Any], lifecycle: AuthoringCheckpoint) -> PublicIssue | None:
    """Recover the public cause of a verified terminal specialist assignment."""
    returns = state["specialist_returns"]
    if not returns:
        return None
    last = returns[-1]
    if (last["role"] not in {"quant_methods_agent", "strategy_engineering"} or last["status"] not in {"failed", "blocked"}
            or last["delegation_id"] not in lifecycle.verified_delegation_ids or not last["blockers"]
            or (last["role"] == "quant_methods_agent" and last["unresolved_questions"])):
        return None
    issue = PublicIssue.model_validate(last["blockers"][0])
    if issue.code == "implementation_comparison_required":
        return issue.model_copy(update={"message": "Engineering stopped before building because the catalogue candidate "
                                       "had not been compared with the accepted definition."})
    if issue.code == "methods_evidence_notes_changed":
        return issue.model_copy(update={"message": "Methods could not save its proposal because its evidence notes "
                                       "differed from the delegated source conflicts and gaps."})
    if issue.code == "model_call_failed":
        return issue.model_copy(update={"message": "The model provider did not return a usable response for this assignment."})
    if issue.message == "The model could not supply an admissible research choice.":
        specialist = "Methods" if last["role"] == "quant_methods_agent" else "Engineering"
        return issue.model_copy(update={"message": f"Trader rejected the {specialist} response ({issue.code})."})
    return issue


def _can_reply(current: AuthoringCheckpoint, state: dict) -> bool:
    if state["delegations"] or state["specialist_returns"] or current.verification_issue:
        return False
    if current.invocation.intent is PublicIntent.EXPLORE:
        return True
    if current.invocation.intent not in {PublicIntent.PROPOSE, PublicIntent.REVISE}:
        return False
    if not current.observations:
        return True
    if any(item.tool_name not in (AUTHORING_SOURCE_READ_TOOLS | _CONVERSATION_READ_TOOLS) for item in current.observations):
        return False
    return any(
        chunk.get("exploratory_book") is True and chunk.get("hash_verified") is True
        and chunk.get("locator", {}).get("page")
        for item in current.observations if item.tool_name == "research_get_component_evidence" and item.ok
        for chunk in item.summary.get("chunks", ())
    )


def _validate_decision(decision, lifecycle, state):
    if decision.action is CoordinatorAction.REPLY and not _can_reply(lifecycle, state):
        raise PolicyViolation("authoring_review_required",
                              "Review the research work or explain its blocker before finishing this turn.")
    returns = [SpecialistReturn.model_validate(item) for item in state["specialist_returns"]]
    ids = {item.delegation_id for item in returns}
    if set(decision.reviewed_delegation_ids) != ids or not ids <= set(lifecycle.verified_delegation_ids):
        raise PolicyViolation("authoring_required_join_missing", "every actual specialist return must be independently verified and reviewed")
    if _specialist_rejection(state, lifecycle) and decision.action is not CoordinatorAction.STOP_FAIL_CLOSED:
        raise PolicyViolation("specialist_rejection_requires_review", "Explain why the specialist assignment stopped.")
    observed = {item["uri"]: CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]}
    if any(observed.get(ref.uri) != ref for ref in decision.cited_evidence_refs):
        raise PolicyViolation("authoring_unobserved_evidence", "decision cites evidence absent from actual observations")
    checked_build = _checked_build_review(state, lifecycle)
    if checked_build:
        checked = next(item for item in returns if item.delegation_id == checked_build["delegation_id"])
        if any(ref not in decision.cited_evidence_refs for ref in checked.evidence_refs if ref.artifact_type in _BUILD_EVIDENCE):
            raise PolicyViolation("authoring_checked_evidence_required", "Cite the checked implementation and its validation report.")
    if decision.action is not CoordinatorAction.CONCLUDE:
        return
    fulfilled = checked_build["fulfilled_delegation_ids"] if checked_build else []
    if any(item.status is not SpecialistStatus.READY and item.delegation_id not in fulfilled for item in returns):
        raise PolicyViolation("authoring_required_work_not_ready", "required partial, blocked or failed work cannot become a completed handoff")


def _remaining(budget: AgentBudget, usage: BudgetUsage, *, mutation: bool,
               review_calls: int, review_request_tokens: int) -> AgentBudget:
    """Allocate the admitted remainder after reserving one complete Coordinator review.

    Review includes each permitted structural repair at an enforced prepared
    request bound, including output and explicitly bounded evidence growth.
    Existing delegation reservations retain their original allowance on recovery.
    """
    calls = min(24, budget.max_model_calls - usage.model_calls - review_calls)
    tools = min(24, budget.max_tool_calls - usage.tool_calls - 5)
    mutations = budget.max_mutations - usage.mutations - 1
    if mutation:
        tools = min(tools, mutations)
    tokens = budget.max_tokens - usage.total_tokens - review_calls * review_request_tokens
    # AgentBudget uses whole seconds; the delegation separately pins the exact
    # millisecond remainder so conversion neither discards nor grants work.
    seconds = (budget.max_duration_seconds * 1000 - usage.duration_ms + 999) // 1000
    if min(calls, tools, tokens, seconds) <= 0:
        raise PolicyViolation("authoring_budget_exhausted", "insufficient remaining budget for specialist work and its required review")
    return AgentBudget(max_model_calls=calls, max_tool_calls=tools, max_tokens=tokens,
        max_duration_seconds=seconds, max_mutations=max(0, mutations),
        max_revisions=max(0, budget.max_revisions - usage.revisions), concurrency_limit=1)
