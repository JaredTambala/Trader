"""Native Quantitative Methods authoring over scoped MCP tools and public evidence."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel

from trader_agents.checkpointing import checkpoint_safe_observation, specialist_thread_config
from trader_agents.checkpointing.session_writer import check_session_writer
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, BudgetUsage, CanonicalEvidenceRef, PublicIssue, SpecialistConclusion,
    SpecialistReturn, SpecialistStatus, ToolObservation, build_specialist_return,
)
from trader_agents.contracts.methods import METHODS_ARTIFACT_TYPES, BarProposal, MethodsFinal, MethodsQuestion, MethodsRequest, NumericalProposal
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation, ToolRequest
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD, McpDispatchError, RoleTools, authorize_tool_call, load_role_tools
from trader_agents.model_runtime.middleware import (
    AgentLifecycle, ModelTurn, NativeEffectUncertain, ResearchAgentMiddleware, create_research_agent,
)
from trader_agents.model_runtime.native_state import (
    AgentInvocationPins, PendingCommand, ToolOutcome, initial_agent_state, native_agent_step_limit,
)
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.model_runtime.providers import capture_model_response
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName
from trader_agents.observability.projections import project_delegation, project_specialist_return
from trader_agents.observability.tracing import NoOpTraceSink, TraceCorrelation, TraceSink
from trader_research.governance import AgentBudget, ResearchSession

from .methods_policy import MethodsToolPolicy, corpus_search_tool, request_references, tool_reference
from .numerical_proposal import bind_numerical_proposal


MethodsRequestGuard = Callable[[MethodsRequest], Awaitable[None]]
_DEFINITION = "research_define_component"
_FORMAL = "research_validate_component"
_READ_DEFINITION = "research_get_component"
_BRIEF = "research_get_component_brief"
_WORKING_READS = frozenset({"research_get_component_work", "research_get_component_receipt"})
_METHODS_PHASES = (AgentPhase.INVESTIGATE, AgentPhase.CONSTRUCT, AgentPhase.REVIEW)


def _phase(tool: str) -> AgentPhase:
    if tool == _DEFINITION:
        return AgentPhase.CONSTRUCT
    if tool == _READ_DEFINITION:
        return AgentPhase.INVESTIGATE
    return AgentPhase.REVIEW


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


def _refs(state: Mapping[str, Any]) -> list[CanonicalEvidenceRef]:
    return [CanonicalEvidenceRef.model_validate(value) for value in state["evidence_refs"]]


def _checkpoint_observation(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return _safe_observation(ToolObservation.model_validate(value)).model_dump(mode="json")


def _model_observations(
    observations: list[dict[str, Any]], transient: Mapping[str, ToolObservation],
) -> list[dict[str, Any]]:
    """Keep the latest result for each operation and each distinct set of source passages."""
    selected = []
    seen: set[tuple[str, bool, tuple]] = set()
    definitions: set[str] = set()
    for item in reversed(observations):
        # A second exact read can add evidence to compare with the first.
        passages = tuple(
            (chunk["source_id"], chunk["chunk_id"], chunk["text_hash"])
            for chunk in item["summary"].get("chunks", ())
        ) if item["ok"] and item["tool_name"] == "research_get_component_evidence" else ()
        identity_key = (item["tool_name"], item["ok"], passages)
        if identity_key in seen:
            continue
        seen.add(identity_key)
        value = transient.get(item["call_id"])
        projected = value.model_dump(mode="json") if value is not None else item
        if isinstance(definition := projected["summary"].get("definition"), Mapping):
            identity = json.dumps(definition, sort_keys=True, separators=(",", ":"))
            if identity in definitions:
                projected = _safe_observation(ToolObservation.model_validate(projected)).model_dump(mode="json")
            definitions.add(identity)
        selected.append(projected)
    return list(reversed(selected))


@dataclass
class QuantitativeMethodsAgent:
    """Run one exact Methods delegation over native research tools.

    Attributes:
        model: Admitted native model for the request's pinned profile.
        mcp_binding: Initialized SDK connection bound by the embedding host.
        tool_catalogue: Code-owned role grants pinned by the research session.
        request_guard: Live owner, writer, request and accepted-ingredient check.
    """

    model: BaseChatModel
    mcp_binding: McpSessionBinding
    tool_catalogue: ToolCatalogue
    request_guard: MethodsRequestGuard
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)

    async def run(self, *, session: ResearchSession, request: MethodsRequest, program: AgentProgram,
                  profile: ModelProfile, checkpointer: BaseCheckpointSaver[Any] | None = None) -> SpecialistReturn:
        """Execute or reopen the exact request under its admitted authority and budget.

        Only admitted tool intents and bounded role state enter native checkpoint
        channels. A terminal reopen validates the original pins before returning
        the measured public outcome without rediscovering or dispatching tools.
        """
        self._entry(session, request, program, profile)
        await self._guard(request)
        delegation = request.delegation
        pins = AgentInvocationPins(
            session_id=session.session_id, session_digest=session.session_digest, invocation_id=request.request_id,
            role=AgentRole.QUANTITATIVE_METHODS, program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        correlation = TraceCorrelation(
            session_id=session.session_id, branch_id=delegation.branch_id, delegation_id=delegation.delegation_id,
            attempt_id=delegation.attempt_id, program_id=program.program_id, model_profile_id=profile.profile_id,
            tool_catalog_id=pins.tool_catalog_id,
        )
        budget = self._budget(session, request)
        invocation = _MethodsInvocation(self, session, request, pins, correlation, program)
        middleware = ResearchAgentMiddleware(
            pins=pins, profile=profile, program=program, budget=budget, lifecycle=invocation.lifecycle(),
            duration_limit_ms=delegation.reserved_duration_ms,
            model_support_duration_ms=invocation.transport_ms,
            capture_model_response=capture_model_response, correlation=correlation, event_emitter=self.event_emitter,
        )
        config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
        config["recursion_limit"] = native_agent_step_limit(budget)
        saved = await checkpointer.aget_tuple(config) if checkpointer is not None else None
        checkpoint = saved.checkpoint["channel_values"] if saved is not None else None
        if checkpoint is not None:
            await middleware.validate_checkpoint(checkpoint)
            if checkpoint.get("structured_response") is not None or checkpoint.get("failure") is not None:
                return self._emit_return(invocation.result(checkpoint), correlation)

        graph = create_research_agent(
            model=self.model, tools=(), final_schema=MethodsFinal,
            middleware=middleware, checkpointer=checkpointer, name="quantitative_methods",
        )
        initial = initial_agent_state(pins, invocation.initial_state())
        self.event_emitter.emit(
            name=AgentEventName.DELEGATION_STARTED, correlation=correlation,
            role=program.role.value, fields=project_delegation(delegation),
        )
        if checkpointer is None:
            output = await graph.ainvoke(initial, config)
        else:
            output = await graph.ainvoke(None if checkpoint is not None else initial, config, durability="sync")
        return self._emit_return(invocation.result(output), correlation)

    def _emit_return(self, returned: SpecialistReturn, correlation: TraceCorrelation) -> SpecialistReturn:
        self.event_emitter.emit(
            name=AgentEventName.SPECIALIST_RETURNED, correlation=correlation,
            role=AgentRole.QUANTITATIVE_METHODS.value, fields=project_specialist_return(returned),
        )
        return returned

    async def _guard(self, request: MethodsRequest) -> None:
        await check_session_writer(request.delegation.session_id)
        await self.request_guard(request)
        await check_session_writer(request.delegation.session_id)

    def _entry(self, session: ResearchSession, request: MethodsRequest, program: AgentProgram, profile: ModelProfile) -> None:
        if (session.purpose != "component_authoring" or request.authority.requested_by != session.operator_id
                or request.delegation.session_id != session.session_id or program.role is not AgentRole.QUANTITATIVE_METHODS
                or self.mcp_binding.role is not program.role or program.program_id not in session.agent_program_ids
                or profile.profile_id != session.model_profile_id or session.tool_catalog_id != self.tool_catalogue.catalogue_id):
            raise ValueError("Methods invocation has mismatched session purpose, owner, program, model or catalogue pins")
        if any(reference.artifact_type not in METHODS_ARTIFACT_TYPES for reference in request_references(request)):
            raise ValueError("Methods input contains outcome, source or executable evidence outside its resource boundary")

    @staticmethod
    def _budget(session: ResearchSession, request: MethodsRequest) -> AgentBudget:
        delegated = request.delegation
        return AgentBudget(
            max_model_calls=min(session.budget.max_model_calls, delegated.reserved_model_calls),
            max_tool_calls=min(session.budget.max_tool_calls, delegated.reserved_tool_calls),
            max_tokens=min(session.budget.max_tokens, delegated.reserved_tokens),
            max_duration_seconds=min(session.budget.max_duration_seconds, request.budget.max_duration_seconds),
            max_mutations=min(session.budget.max_mutations, delegated.reserved_mutations),
            max_revisions=min(session.budget.max_revisions, request.budget.max_revisions, delegated.reserved_revisions),
            concurrency_limit=1,
        )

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


@dataclass
class _MethodsInvocation:
    agent: QuantitativeMethodsAgent
    session: ResearchSession
    request: MethodsRequest
    pins: AgentInvocationPins
    correlation: TraceCorrelation
    program: AgentProgram
    tools: RoleTools | None = None
    transient: dict[str, ToolObservation] = field(default_factory=dict)

    @property
    def transport_ms(self) -> int:
        return round(self.agent.mcp_binding.read_timeout_seconds * 1000)

    def lifecycle(self) -> AgentLifecycle:
        return AgentLifecycle(
            prepare_model=self.prepare_model, seal_tool=self.seal_tool, execute_tool=self.execute_tool,
            validate_final=self.validate_final, tool_allowance=self.tool_allowance, guard=self.guard,
            prepare_tool=self.prerequisite,
        )

    def initial_state(self) -> dict[str, Any]:
        return {"methods_request_id": self.pins.invocation_id, "evidence_refs": [], "observations": [],
                "loop_fingerprints": {}, "methods_failure": None}

    def _context(self, state: Mapping[str, Any], ledger: BudgetLedger, phase: AgentPhase) -> PolicyContext:
        available_refs = (*request_references(self.request), *_refs(state))
        return PolicyContext(
            session=self.session, role=self.pins.role, phase=phase, program_id=self.pins.program_id,
            tool_catalogue=self.agent.tool_catalogue, usage=ledger.usage,
            runtime_state={"methods_request_id": self.pins.invocation_id,
                           "methods_allowed_refs": [tool_reference(ref) for ref in available_refs]},
            loop_fingerprints=state["loop_fingerprints"], delegation=self.request.delegation,
        )

    async def guard(self, state: Mapping[str, Any]) -> None:
        if self.request.request_id != self.pins.invocation_id or state["methods_request_id"] != self.pins.invocation_id:
            raise PolicyViolation("methods_request_changed", "The exact attributed Methods request changed.")
        await self.agent._guard(self.request)

    async def _discover(self, ledger: BudgetLedger) -> RoleTools:
        if self.tools is None:
            try:
                self.tools = await load_role_tools(
                    self.agent.mcp_binding, catalogue=self.agent.tool_catalogue, ledger=ledger,
                )
            except RuntimeError:
                raise PolicyViolation("methods_mcp_discovery_failed", "Methods could not discover its admitted MCP tools.") from None
        return self.tools

    def prerequisite(self, state: Mapping[str, Any]) -> tuple[str, dict[str, Any]] | None:
        """Restore the exact current meaning behind a source-free recovery projection."""
        for value in reversed(state["observations"]):
            if not value["ok"] or "definition_summary" not in value["summary"]:
                continue
            if value["call_id"] in self.transient:
                return None
            observation = ToolObservation.model_validate(value)
            references = {ref.artifact_type: tool_reference(ref) for ref in observation.evidence_refs}
            if "component_definition" not in references:
                raise PolicyViolation("methods_required_context_unavailable",
                                      "The retained definition has no exact reference to restore.")
            arguments = {"definition_ref": references["component_definition"]}
            if observation.tool_name == _BRIEF and "component_formal_report" in references:
                return _BRIEF, {**arguments, "formal_report_ref": references["component_formal_report"]}
            return _READ_DEFINITION, arguments
        return None

    async def prepare_model(self, state: Mapping[str, Any], ledger: BudgetLedger) -> ModelTurn:
        if state["methods_failure"] is not None:
            issue = PublicIssue.model_validate(state["methods_failure"])
            raise PolicyViolation(issue.code, issue.message)
        entry = self.request.entry
        tools = await self._discover(ledger)
        authority = self.request.authority
        unavailable: set[str] = set()
        if not authority.definition_work_authorized:
            unavailable.update((_DEFINITION, _FORMAL))
        if authority.working_id is None:
            unavailable.update(_WORKING_READS)
        available_types = {ref.artifact_type for ref in (*request_references(self.request), *_refs(state))}
        if "component_definition" not in available_types:
            unavailable.update((_READ_DEFINITION, _FORMAL, _BRIEF))
        if "component_formal_report" not in available_types:
            unavailable.add(_BRIEF)
        source_ids = tuple(dict.fromkeys(
            entry["source_id"]
            for observation in state["observations"]
            if observation["ok"] and observation["tool_name"] == "research_browse_component_evidence"
            for entry in observation["summary"]["directory"]["entries"]
        ))
        visible = {}
        for phase in _METHODS_PHASES:
            for tool in tools.for_context(self._context(state, ledger, phase)):
                if tool.name not in unavailable:
                    visible[tool.name] = corpus_search_tool(tool, source_ids)
        if self.request.interface_contract.input_kind == "named_observations" and _DEFINITION in visible:
            visible[_DEFINITION] = visible[_DEFINITION].model_copy(update={
                "args_schema": NumericalProposal.model_json_schema(), "description": (
                    "Save the proposed name, purpose, observation descriptions, calculation variants and illustrative "
                    "inputs. Return ratios as decimal strings in examples. Supply raw and score as arithmetic strings; "
                    "use sign(raw) for direction. Use null for missing values. Supply both session counts. Trader binds the clock, scope and origins."
                )})
        if self.request.interface_contract.input_kind == "ohlcv_bars" and _DEFINITION in visible:
            visible[_DEFINITION] = visible[_DEFINITION].model_copy(update={
                "args_schema": BarProposal.model_json_schema(),
                "description": "Define the original calculation over completed OHLCV bars. Supply at least two independent worked examples before Engineering sees the task. Use decimal strings for the expected score and each OHLCV field. Use a literal [open, high, low, close, volume] row or {repeat: N, row: [...]} for identical consecutive synthetic rows. Rows are chronological in the examples and arrive latest first in Signal.evaluate.",
            })
        public_context = {
            "assignment": self.request.delegation.handoff(),
            "request_id": self.pins.invocation_id,
            "delegation_id": self.request.delegation.delegation_id,
            "request": self.request.model_dump(mode="json", exclude={"delegation"}),
            "observations": [],
            "evidence_refs": state["evidence_refs"],
            "budget_used": ledger.usage.model_dump(mode="json"),
            "definition_origin_policy": {
                "trader_proposed": {"origin": "trader_proposed", "reference": self.pins.invocation_id},
                "operator_specified": {rule.field_path: {
                    "value": rule.value, "origin": "operator_specified", "reference": rule.public_event_id,
                } for rule in entry.known_rules if rule.origin == "operator_specified"},
                "free_text_interpretation_is_proposed": True,
                "host_attributed_fields": [rule.field_path for rule in entry.known_rules
                                           if rule.origin == "source_supported"],
            },
        }
        public_context["observations"] = _model_observations(state["observations"], self.transient)
        if len(json.dumps(public_context).encode()) > 88_000:
            raise PolicyViolation("methods_required_context_exceeded",
                                  "The exact request, definition and current evidence exceed model context capacity.")
        instruction = self.program.instruction_for("methods_turn")
        if self.request.interface_contract.input_kind == "named_observations":
            instruction += (" For this numerical form, submit name, purpose, history_sessions, horizon_sessions, "
                "parameters and _trader_mutation_reason directly. Trader attaches origins, the interface and predecessor. "
                "Both session counts are integers from 1 to 4096. History counts the completed sessions "
                "used as inputs. Horizon is forward-looking: for next-session use propose 1, even if the "
                "score is calculated at today's close. Never read future prices. Respect explicit timing, "
                "label proposals, and ask if a requested convention cannot be represented. "
                "Parameters contain observations (name to description), variants (key, label, raw, score), selected and "
                "examples (label and values). Each example value is a decimal string or null; sign(0) is zero. "
                "For price inputs simple_return(a,b) is b/a-1. acf1(a,b,c,d,...) takes 4 to 16 distinct "
                "named closes oldest first, computes simple returns, subtracts their common mean, then divides "
                "the sum of adjacent centered products by the sum of ALL centered squares. Missing or nonpositive "
                "prices or zero variance make that function unavailable. State the window and cutoff. "
                "Offer proposed conventions for review and mark only unanswered choices unresolved.")
        if self.request.interface_contract.input_kind == "ohlcv_bars":
            instruction += (" For an executable Trader signal supply the window length, horizon, a precise "
                "calculation including initialization and warm-up, and distinct OHLCV examples of exactly that length "
                "with independent expected scores. Keep the complete saved definition including metadata within 16,000 serialized bytes. "
                "Use explicit repeats of identical rows. Count the full expansion against the declared history length; never pad or drop observations. Derive every intermediate from the bar window. Ask about "
                "unresolved inputs. The core interface supports original calculations.")
        return ModelTurn(public_context, tuple(visible.values()), instruction,
                         checkpoint_observation=_checkpoint_observation,
                         system_instruction=self.program.system_instruction_for("methods_turn"))

    def seal_tool(self, name: str, call_id: str, arguments: Mapping[str, Any],
                  state: Mapping[str, Any], ledger: BudgetLedger) -> PendingCommand:
        if name == _DEFINITION and ledger.usage.revisions >= ledger.budget.max_revisions:
            raise PolicyViolation("session_budget_exceeded", "No delegated semantic revisions remain.")
        if name == _DEFINITION:
            if self.request.interface_contract.input_kind in {"named_observations", "ohlcv_bars"}:
                arguments = bind_numerical_proposal(arguments, self.request)
            # Source attribution comes from the sealed assignment. Policy still checks each exact value.
            origins = dict(arguments["definition"].get("field_origins", {}))
            for rule in self.request.entry.known_rules:
                if rule.origin == "source_supported":
                    origins[rule.field_path] = {"origin": rule.origin, "reference": rule.source_binding}
            arguments = {**arguments, "definition": {
                **arguments["definition"], "field_origins": origins, "evidence_notes": list(self.request.entry.evidence_notes),
                **({"book_links": self.request.entry.model_dump(mode="json")["book_links"]} if self.request.entry.book_links else {}),
            }}
        proposal = ToolRequest(
            tool_name=name, call_id=call_id, mutation_reason=arguments.get(MUTATION_REASON_FIELD),
            arguments={key: value for key, value in arguments.items() if key != MUTATION_REASON_FIELD},
        )
        MethodsToolPolicy(self.request).authorize(proposal, self._context(state, ledger, _phase(name)))
        # The definition and formal validation services retain immutable
        # content-addressed records. Recovery can replay only this exact command.
        return PendingCommand.seal(name, call_id, arguments, recovery="replay")

    def tool_allowance(self, command: PendingCommand, _state: Mapping[str, Any]) -> BudgetUsage:
        definition = self.agent.tool_catalogue.resolve(self.pins.role, command.tool_name)
        return BudgetUsage(tool_calls=1, duration_ms=self.transport_ms * (2 if self.tools is None else 1),
                           mutations=int(definition.side_effect.value != "read_only"),
                           revisions=int(command.tool_name == _DEFINITION and not command.recovering))

    async def execute_tool(self, request, handler, command, state, ledger) -> ToolOutcome:
        tools = await self._discover(ledger)
        if command.tool_name == _DEFINITION and not command.recovering:
            ledger.record_revision()
        try:
            execution = await authorize_tool_call(
                request, handler, context=self._context(state, ledger, _phase(command.tool_name)), ledger=ledger,
                correlation=self.correlation, role_tools=tools, policy=MethodsToolPolicy(self.request),
                trace_sink=self.agent.trace_sink, event_emitter=self.agent.event_emitter,
            )
        except McpDispatchError as error:
            if error.uncertain_effect:
                raise NativeEffectUncertain() from None
            raise PolicyViolation(error.code, str(error)) from None
        actual = execution.observation
        if (not command.model_arguments_match and command.tool_name in {_READ_DEFINITION, _BRIEF}
                and (not actual.ok or not isinstance(actual.summary.get("definition"), Mapping))):
            raise PolicyViolation("methods_required_context_unavailable",
                                  "Methods could not restore the exact retained definition.")
        if execution.message is None or not isinstance(execution.message.content, str):
            raise ValueError("The tool response must contain a JSON observation.")
        projected_issues = json.loads(execution.message.content)
        sanitized = checkpoint_safe_observation(actual).model_copy(update={
            "warnings": [PublicIssue.model_validate(value) for value in projected_issues["warnings"]],
            "errors": [PublicIssue.model_validate(value) for value in projected_issues["errors"]],
        })
        refs = {ref.uri: ref for ref in _refs(state)}
        for reference in actual.evidence_refs:
            if reference.artifact_type not in METHODS_ARTIFACT_TYPES:
                raise PolicyViolation("methods_outcome_evidence_forbidden", "The result contains evidence outside Methods authority.")
            if reference.uri in refs and refs[reference.uri] != reference:
                raise PolicyViolation("methods_evidence_pin_changed", "The exact observed evidence pin changed.")
            refs[reference.uri] = reference
        retained = _safe_observation(sanitized).model_dump(mode="json")
        fingerprints = dict(state["loop_fingerprints"])
        fingerprint = execution.authorized_call.fingerprint
        fingerprints[fingerprint] = fingerprints.get(fingerprint, 0) + 1
        self.transient[actual.call_id] = (sanitized.model_copy(update={"summary": actual.summary})
                                          if actual.tool_name == "research_get_component_evidence" else sanitized)
        observations = [*state["observations"], retained][-12:]
        while len(observations) > 1 and len(json.dumps(observations).encode()) > 72_000:
            observations = observations[1:]
        updated = {
            **state, "observations": observations, "loop_fingerprints": fingerprints,
            "evidence_refs": [ref.model_dump(mode="json") for ref in refs.values()],
        }
        if actual.ok and command.tool_name in {_FORMAL, _BRIEF}:
            report = actual.summary.get("formal_report", {})
            interface = self.request.interface_contract
            expected_digests: tuple[str, ...] = (interface.validator_sha256,)
            if interface.input_kind == "named_observations" and report.get("validator") == NumericalProposal.case_validator:
                expected_digests = interface.case_validator_sha256s
            if report.get("validator_sha256") not in expected_digests:
                issue = PublicIssue(code="methods_validator_changed", message="Formal evidence uses a different pinned validator.")
                updated["methods_failure"] = issue.model_dump(mode="json")
                return ToolOutcome({"failure": updated["methods_failure"]}, updated, ok=False)
        return ToolOutcome(retained, updated, ok=actual.ok,
                           share_interaction=command.tool_name not in {_DEFINITION, _FORMAL})

    def validate_final(self, final: BaseModel, state: Mapping[str, Any]) -> None:
        if not isinstance(final, MethodsFinal):
            raise ValueError("native Methods requires its exact final response contract")
        self._return(self._conclusion(final, state), state, BudgetUsage())

    def result(self, state: Mapping[str, Any]) -> SpecialistReturn:
        usage = BudgetUsage.model_validate(state["budget_usage"])
        role_state = state["role_state"]
        if state.get("failure") is not None:
            return self.blocked(PublicIssue.model_validate(state["failure"]), role_state, usage)
        final = MethodsFinal.model_validate(state["structured_response"])
        return self._return(self._conclusion(final, role_state), role_state, usage)

    def blocked(self, issue: PublicIssue, state: Mapping[str, Any], usage: BudgetUsage) -> SpecialistReturn:
        conclusion = SpecialistConclusion(status=SpecialistStatus.BLOCKED, blockers=[issue], evidence_refs=_refs(state))
        return self._return(conclusion, state, usage)

    def _conclusion(self, final: MethodsFinal, state: Mapping[str, Any]) -> SpecialistConclusion:
        if final.question is None:
            assert final.conclusion is not None
            return self.agent._conclusion(final.conclusion, state, self.request)
        question = MethodsQuestion(
            **final.question.model_dump(mode="json"), request_id=self.pins.invocation_id,
            delegation_id=self.request.delegation.delegation_id, asked_against_revision=self.request.working_revision,
        )
        return SpecialistConclusion(
            status=SpecialistStatus.BLOCKED, evidence_refs=_refs(state), unresolved_questions=[question.question],
            blockers=[PublicIssue(code="methods_needs_human", message=question.reason,
                                  details={"question": question.model_dump(mode="json")})],
        )

    def _return(self, conclusion: SpecialistConclusion, state: Mapping[str, Any], usage: BudgetUsage) -> SpecialistReturn:
        return build_specialist_return(
            delegation=self.request.delegation, role="quant_methods_agent",
            program_id=self.pins.program_id, model_profile_id=self.pins.model_profile_id,
            tool_catalog_id=self.pins.tool_catalog_id, conclusion=conclusion, budget_used=usage,
            available_evidence_refs=_refs(state),
        )
