"""Model-directed semantic clarification over the scoped Methods MCP boundary.

A model chooses questions, proposals and tools. The host validates exact request
authority, provenance, resources and observed evidence. A separate checkpointed
dispatch node records a bounded public semantic command before its immutable
effect; neither a generated answer nor a checkpoint grants human acceptance.
"""

from __future__ import annotations

from trader_agents.checkpointing.budget import ReservedNode

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
import json
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget, ResearchSession

from trader_agents.checkpointing import (
    SpecialistCheckpointState, build_specialist_checkpoint_state, checkpoint_safe_observation,
    specialist_thread_config, validate_specialist_checkpoint_state,
)
from trader_agents.checkpointing.session_writer import check_session_writer
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, BudgetUsage, CanonicalEvidenceRef, PublicIssue,
    SpecialistConclusion, SpecialistReturn, SpecialistStatus, ToolCallProposal, ToolObservation,
    build_specialist_return,
)
from trader_agents.contracts.methods import (
    METHODS_ARTIFACT_TYPES, MethodsQuestion, MethodsRequest, MethodsTurn, SourcedMethodsEntry,
)
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.client import McpToolClient
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation
from trader_agents.mcp.runtime import RoleScopedMcpRuntime
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.model_runtime.structured import StructuredModelRunner, StructuredOutputError
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.tracing import NoOpTraceSink, TraceCorrelation, TraceSink

from .methods_policy import MethodsToolPolicy, request_references, tool_reference


MethodsRequestGuard = Callable[[MethodsRequest], Awaitable[None]]


def _phase(tool: str) -> AgentPhase:
    return AgentPhase.CONSTRUCT if tool == "research_define_component" else (
        AgentPhase.INVESTIGATE if tool == "research_get_component" else AgentPhase.REVIEW)


def _safe_observation(observation: ToolObservation) -> ToolObservation:
    safe = checkpoint_safe_observation(observation)
    summary = dict(safe.summary)
    definition = summary.pop("definition", None)
    if isinstance(definition, Mapping):
        summary["definition_summary"] = {key: definition[key] for key in (
            "definition_id", "name", "kind", "unresolved_fields") if key in definition}
    cases = summary.get("reference_cases")
    if isinstance(cases, Mapping):
        summary["reference_cases"] = {key: value for key, value in cases.items()
                                      if key not in {"representative_cases", "cases", "rejections"}}
    return safe.model_copy(update={"summary": summary})


@dataclass
class QuantitativeMethodsAgent:
    """Run one bounded Methods delegation behind a mandatory trusted request guard.

    Attributes:
        request_guard: Host check of current owner, request revision, writer,
            validator and explicitly claimed accepted ingredients. It raises
            on cancellation or stale authority; it is not a model callback.
    """

    model_runner: StructuredModelRunner
    mcp_client: McpToolClient
    tool_catalogue: ToolCatalogue
    request_guard: MethodsRequestGuard
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)

    async def run(self, *, session: ResearchSession, request: MethodsRequest, program: AgentProgram,
                  profile: ModelProfile, checkpointer: BaseCheckpointSaver[Any] | None = None) -> SpecialistReturn:
        """Execute or reopen the exact public invocation without replacing its meaning."""
        self._entry(session, request, program, profile)
        await self._guard(request)
        graph = self._graph(session, request, program, profile, checkpointer)
        initial = build_specialist_checkpoint_state(
            session_id=session.session_id, session_digest=session.session_digest, delegation=request.delegation,
            role=AgentRole.QUANTITATIVE_METHODS, phase=AgentPhase.INVESTIGATE.value, program_id=program.program_id,
            model_profile_id=profile.profile_id, tool_catalog_id=self.tool_catalogue.catalogue_id,
            lifecycle={"methods_request_id": request.request_id, "pending": None},
        )
        if checkpointer is None:
            output = await graph.ainvoke(initial, {"recursion_limit": 100})
        else:
            config = specialist_thread_config(session_id=session.session_id, delegation_id=request.delegation.delegation_id)
            config["recursion_limit"] = 100
            snapshot = await graph.aget_state(config)
            if snapshot.values:
                state = dict(snapshot.values)
                validate_specialist_checkpoint_state(state)
                for key in ("session_id", "session_digest", "delegation_id", "delegation_digest", "branch_id",
                            "attempt_id", "role", "program_id", "model_profile_id", "tool_catalog_id"):
                    if state[key] != initial[key]:
                        raise ValueError(f"recovered Methods {key} differs from its exact invocation")
                if state["lifecycle"]["methods_request_id"] != request.request_id:
                    raise ValueError("recovered Methods request revision differs")
                if state.get("terminal_return"):
                    return SpecialistReturn.model_validate(state["terminal_return"])
                if state["lifecycle"].get("pending"):
                    pending = state["lifecycle"]["pending"]
                    operation = self.tool_catalogue.resolve(AgentRole.QUANTITATIVE_METHODS, pending["proposal"]["tool_name"])
                    if operation.side_effect.value != pending["side_effect"]:
                        raise ValueError("pending semantic effect differs from the pinned catalogue")
                output = await graph.ainvoke(None, config, durability="sync")
            else:
                output = await graph.ainvoke(initial, config, durability="sync")
        return SpecialistReturn.model_validate(output["terminal_return"])

    async def _guard(self, request: MethodsRequest) -> None:
        await check_session_writer(request.delegation.session_id)
        await self.request_guard(request)
        await check_session_writer(request.delegation.session_id)

    def _entry(self, session, request, program, profile) -> None:
        if (session.purpose != "component_authoring" or request.authority.requested_by != session.operator_id or
                request.delegation.session_id != session.session_id or program.role is not AgentRole.QUANTITATIVE_METHODS
                or program.program_id not in session.agent_program_ids or profile.profile_id != session.model_profile_id
                or session.tool_catalog_id != self.tool_catalogue.catalogue_id):
            raise ValueError("Methods invocation has mismatched session purpose, owner, program, model or catalogue pins")
        refs = (*request.delegation.required_input_refs, *request_references(request))
        if any(reference.artifact_type not in METHODS_ARTIFACT_TYPES for reference in refs):
            raise ValueError("Methods input contains outcome, source or executable evidence outside its resource boundary")

    def _ledger(self, session, request, state) -> BudgetLedger:
        delegated = request.delegation
        budget = AgentBudget(
            max_model_calls=min(session.budget.max_model_calls, delegated.reserved_model_calls),
            max_tool_calls=min(session.budget.max_tool_calls, delegated.reserved_tool_calls),
            max_tokens=min(session.budget.max_tokens, delegated.reserved_tokens),
            max_duration_seconds=min(session.budget.max_duration_seconds, request.budget.max_duration_seconds),
            max_mutations=min(session.budget.max_mutations, delegated.reserved_mutations),
            max_revisions=min(session.budget.max_revisions, request.budget.max_revisions, delegated.reserved_revisions), concurrency_limit=1,
        )
        return BudgetLedger(budget, BudgetUsage.model_validate(state["budget_usage"]),
                            duration_limit_ms=delegated.reserved_duration_ms)

    def _graph(self, session, request, program, profile, checkpointer):
        transient: dict[str, ToolObservation] = {}
        request_id = request.request_id
        correlation = TraceCorrelation(session_id=session.session_id, branch_id=request.delegation.branch_id,
            delegation_id=request.delegation.delegation_id, attempt_id=request.delegation.attempt_id,
            program_id=program.program_id, model_profile_id=profile.profile_id, tool_catalog_id=self.tool_catalogue.catalogue_id)

        def runtime(ledger):
            return RoleScopedMcpRuntime(client=self.mcp_client, catalogue=self.tool_catalogue, ledger=ledger,
                policy=MethodsToolPolicy(request), trace_sink=self.trace_sink, event_emitter=self.event_emitter)

        def context(state, ledger, phase):
            if request.request_id != request_id or state["lifecycle"]["methods_request_id"] != request_id:
                raise PolicyViolation("methods_request_changed", "active semantic request changed after delegation")
            refs = [*request_references(request), *(CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"])]
            return PolicyContext(session=session, role=AgentRole.QUANTITATIVE_METHODS, phase=phase,
                program_id=program.program_id, tool_catalogue=self.tool_catalogue, usage=ledger.usage,
                runtime_state={"methods_request_id": request.request_id, "methods_allowed_refs": [tool_reference(ref) for ref in refs]},
                loop_fingerprints=state["loop_fingerprints"], delegation=request.delegation)

        def finish(state, ledger, conclusion):
            result = build_specialist_return(delegation=request.delegation, role="quant_methods_agent",
                program_id=program.program_id, model_profile_id=profile.profile_id, tool_catalog_id=self.tool_catalogue.catalogue_id,
                conclusion=conclusion, budget_used=ledger.usage,
                available_evidence_refs=[CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]])
            return self._update(state, {"status": "completed", "phase": AgentPhase.TERMINAL.value,
                "terminal_return": result.model_dump(mode="json"), "budget_usage": ledger.usage.model_dump(mode="json")})

        def blocked(state, ledger, error):
            code = error.code if isinstance(error, PolicyViolation) else "methods_runtime_failed"
            return finish(state, ledger, SpecialistConclusion(status=SpecialistStatus.BLOCKED,
                blockers=[PublicIssue(code=code, message=str(error)[:1000])],
                evidence_refs=[CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]]))

        async def choose(state):
            ledger = self._ledger(session, request, state)
            try:
                await self._guard(request)
                if isinstance(request.entry, SourcedMethodsEntry):
                    raise PolicyViolation("methods_source_capability_unavailable",
                        "This runtime has no admitted passed-dossier resolver; source investigation must return through Coordinator")
                tools = {}
                active = runtime(ledger)
                for phase in (AgentPhase.INVESTIGATE, AgentPhase.CONSTRUCT, AgentPhase.REVIEW):
                    for tool in await active.available_tools(context(state, ledger, phase)):
                        tools[tool["name"]] = tool
                public_request = request.model_dump(mode="json", exclude={"delegation"})
                public_context = {"request_id": request_id, "delegation_id": request.delegation.delegation_id,
                    "request": public_request, "available_tools": list(tools.values()), "observations": [],
                    "definition_origin_policy": {
                        "trader_proposed": {"origin": "trader_proposed", "reference": request_id},
                        "operator_specified": {rule.field_path: {
                            "value": rule.value, "origin": "operator_specified", "reference": rule.public_event_id}
                            for rule in request.entry.known_rules if rule.origin == "operator_specified"},
                        "free_text_interpretation_is_proposed": True,
                        "source_supported_available": False,
                    },
                    "evidence_refs": state["evidence_refs"], "budget_used": ledger.usage.model_dump(mode="json")}
                # The newest real observations take precedence over history.
                # Older details remain retrievable through their exact refs.
                for item in reversed(state["observations"][-3:]):
                    candidate = transient.get(item["call_id"], ToolObservation.model_validate(item)).model_dump(mode="json")
                    proposed = [candidate, *public_context["observations"]]
                    if len(json.dumps({**public_context, "observations": proposed}).encode()) <= 88_000:
                        public_context["observations"] = proposed
                invocation = await self.model_runner.invoke(program=program, profile=profile, output_type=MethodsTurn,
                    instruction="Choose one exact Methods action. Ask about missing meaning, propose labelled original rules, "
                        "or use an available formal tool. A valid proposal without human acceptance is not ready. "
                        "summary.definition is complete canonical content; definition_summary alone is a recovered "
                        "projection requiring a pinned reread. Do not reread complete content as if it were missing.",
                    public_context=public_context, ledger=ledger, correlation=correlation)
                turn = invocation.output
                if (turn.request_id != request.request_id or turn.delegation_id != request.delegation.delegation_id
                        or turn.working_revision != request.working_revision):
                    raise PolicyViolation("methods_stale_turn", "model action does not match the exact request revision")
                await self._guard(request)
                if turn.action == "ask_question":
                    question = MethodsQuestion(**turn.question.model_dump(mode="json"),
                        request_id=request.request_id, delegation_id=request.delegation.delegation_id,
                        asked_against_revision=request.working_revision)
                    return finish(state, ledger, SpecialistConclusion(status=SpecialistStatus.BLOCKED,
                        evidence_refs=[CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]],
                        unresolved_questions=[question.question], blockers=[PublicIssue(code="methods_needs_human",
                            message=question.reason, details={"question": question.model_dump(mode="json")})]))
                if turn.action == "return_result":
                    conclusion = self._conclusion(turn.conclusion, state, request)
                    return finish(state, ledger, conclusion)
                proposal = turn.tool_call
                if turn.action == "propose_definition":
                    proposal = ToolCallProposal(call_id="methods_define_" + json_payload_hash(turn.definition)[:24],
                        tool_name="research_define_component", arguments={"definition": turn.definition},
                        purpose=turn.explanation, expected_evidence=["component_definition"], mutation_reason=turn.explanation)
                if proposal.tool_name == "research_define_component":
                    ledger.record_revision()
                phase = _phase(proposal.tool_name)
                authorized = active.policy.authorize(proposal, context(state, ledger, phase))
                pending = {"proposal": proposal.model_dump(mode="json"), "argument_hash": json_payload_hash(proposal.arguments),
                           "side_effect": authorized.definition.side_effect.value}
                return self._update(state, {"phase": phase.value, "lifecycle": {**state["lifecycle"], "pending": pending},
                                           "budget_usage": ledger.usage.model_dump(mode="json")})
            except (PolicyViolation, StructuredOutputError, RuntimeError, ValueError) as exc:
                return blocked(state, ledger, exc)

        async def dispatch(state):
            ledger = self._ledger(session, request, state)
            pending = state["lifecycle"]["pending"]
            retained_state = state
            try:
                await self._guard(request)
                proposal = ToolCallProposal.model_validate(pending["proposal"])
                if json_payload_hash(proposal.arguments) != pending["argument_hash"]:
                    raise ValueError("pending semantic command content changed")
                execution = await runtime(ledger).execute(proposal, context=context(state, ledger, _phase(proposal.tool_name)),
                                                         correlation=correlation)
                observation = execution.observation
                transient[observation.call_id] = observation
                refs = {item["uri"]: item for item in state["evidence_refs"]}
                for reference in observation.evidence_refs:
                    if reference.artifact_type not in METHODS_ARTIFACT_TYPES:
                        raise PolicyViolation("methods_outcome_evidence_forbidden", "tool returned evidence outside the formal Methods boundary")
                    refs[reference.uri] = reference.model_dump(mode="json")
                fingerprints = dict(state["loop_fingerprints"])
                fingerprints[execution.authorized_call.fingerprint] = fingerprints.get(execution.authorized_call.fingerprint, 0) + 1
                updated = {**state, "evidence_refs": list(refs.values()),
                           "observations": [*state["observations"], _safe_observation(observation).model_dump(mode="json")][-12:]}
                retained_state = updated
                if observation.ok and proposal.tool_name in {"research_validate_component", "research_get_component_brief"}:
                    formal = observation.summary.get("formal_report", {})
                    if formal.get("validator_sha256") != request.interface_contract.validator_sha256:
                        raise PolicyViolation("methods_validator_changed", "formal evidence belongs to a different pinned validator")
                await self._guard(request)
                return self._update(state, {"phase": AgentPhase.INVESTIGATE.value,
                    "evidence_refs": updated["evidence_refs"], "observations": updated["observations"],
                    "loop_fingerprints": fingerprints, "lifecycle": {**state["lifecycle"], "pending": None},
                    "budget_usage": ledger.usage.model_dump(mode="json")})
            except (PolicyViolation, RuntimeError, ValueError) as exc:
                return blocked(retained_state, ledger, exc)

        graph = StateGraph(SpecialistCheckpointState)
        budget = self._ledger(session, request, {"budget_usage": BudgetUsage().model_dump()}).budget
        choose_budget = ReservedNode("methods_choice", budget, choose,
            model_calls=program.max_schema_repairs + 1, tool_calls=0,
            token_ceiling=profile.context_window_tokens * (program.max_schema_repairs + 1),
            duration_ms=round((profile.timeout_seconds + self.mcp_client.read_timeout_seconds) * 1000),
            duration_limit_ms=request.delegation.reserved_duration_ms)
        dispatch_budget = ReservedNode("methods_dispatch", budget, dispatch,
            model_calls=0, tool_calls=1, token_ceiling=0,
            duration_ms=round(2 * self.mcp_client.read_timeout_seconds * 1000),
            duration_limit_ms=request.delegation.reserved_duration_ms)
        graph.add_node("reserve_choice", choose_budget.reserve)
        graph.add_node("choose", choose_budget.execute)
        graph.add_node("reserve_dispatch", dispatch_budget.reserve)
        graph.add_node("dispatch", dispatch_budget.execute)
        graph.add_edge(START, "reserve_choice")
        graph.add_edge("reserve_choice", "choose")
        graph.add_edge("reserve_dispatch", "dispatch")
        graph.add_conditional_edges("choose", lambda state: "reserve_choice" if state["budget_retry"] else
                                    (END if state.get("terminal_return") else "reserve_dispatch"))
        graph.add_conditional_edges("dispatch", lambda state: "reserve_dispatch" if state["budget_retry"] else
                                    (END if state.get("terminal_return") else "reserve_choice"))
        return graph.compile(checkpointer=checkpointer)

    @staticmethod
    def _update(state, update):
        update = {**update, "step_sequence": state["step_sequence"] + 1}
        validate_specialist_checkpoint_state({**state, **update})
        return update

    @staticmethod
    def _conclusion(conclusion, state, request):
        observations = [ToolObservation.model_validate(item) for item in state["observations"]]
        briefs = [item for item in observations if item.ok and item.tool_name == "research_get_component_brief"]
        if conclusion.status is not SpecialistStatus.READY:
            if (briefs and not QuantitativeMethodsAgent._accepted_brief(briefs[-1], observations, request)
                    and conclusion.status in {SpecialistStatus.PARTIAL, SpecialistStatus.CONDITIONAL}):
                return conclusion.model_copy(update={"blockers": [*conclusion.blockers, PublicIssue(
                    code="methods_awaiting_acceptance", message="The formally validated proposal still needs explicit human meaning acceptance",
                    details={"request_id": request.request_id, "working_revision": request.working_revision,
                             "brief_refs": [tool_reference(ref) for ref in briefs[-1].evidence_refs]},
                )]})
            return conclusion
        if not briefs:
            raise PolicyViolation("methods_brief_not_verified", "ready handoff requires an actual exact implementation brief")
        brief = briefs[-1]
        pins = {item.artifact_type: tool_reference(item) for item in brief.evidence_refs}
        if set(pins) != METHODS_ARTIFACT_TYPES:
            raise PolicyViolation("methods_brief_incomplete", "definition, formal report and case manifest must all be verified")
        if not set(item.uri for item in brief.evidence_refs) <= set(item.uri for item in conclusion.evidence_refs):
            raise PolicyViolation("methods_brief_not_cited", "ready handoff must cite the exact verified meaning and independent cases")
        if not QuantitativeMethodsAgent._accepted_brief(brief, observations, request):
            raise PolicyViolation("methods_acceptance_required", "ready handoff requires actual current human meaning acceptance of this exact brief")
        return conclusion

    @staticmethod
    def _accepted_brief(brief, observations, request) -> bool:
        """Match actual current human acceptance to the exact observed brief pins."""
        pins = {item.artifact_type: tool_reference(item) for item in brief.evidence_refs}
        if set(pins) != METHODS_ARTIFACT_TYPES:
            return False
        receipt_id = request.authority.meaning_receipt_id
        receipts = [item.summary.get("receipt", {}) for item in observations
                    if item.ok and item.tool_name == "research_get_component_receipt"]
        works = [item.summary.get("working", {}) for item in observations
                 if item.ok and item.tool_name == "research_get_component_work"]
        receipt = next((item for item in receipts if item.get("receipt_id") == receipt_id), None)
        if not works or receipt is None or works[-1].get("meaning_receipt_id") != receipt_id:
            return False
        expected = {"definition_ref": pins["component_definition"], "formal_report_ref": pins["component_formal_report"],
                    "case_set_ref": pins["component_reference_cases"]}
        return receipt.get("pins") == expected and receipt.get("command", {}).get("action") == "accept_meaning"
