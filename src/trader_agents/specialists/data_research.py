"""Native Data delegation with exact scope, evidence and acquisition lineage."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel

from trader_agents.checkpointing import checkpoint_safe_observation, specialist_thread_config
from trader_agents.checkpointing.session_writer import check_session_writer
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, BudgetUsage, CanonicalEvidenceRef, CompositeDataScope, DataScopeItem,
    PublicIssue, SpecialistConclusion, SpecialistDelegation, SpecialistReturn, SpecialistStatus,
    ToolObservation, build_specialist_return,
)
from trader_agents.contracts.inputs import composite_data_scope_from_session, scope_timestamps_equal, scope_timeframes_equal
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation, ToolPolicy
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.runtime import (
    McpDispatchError, RoleTools, _native_tool_request, authorize_tool_call, load_role_tools,
)
from trader_agents.model_runtime.middleware import (
    AgentLifecycle, ModelTurn, NativeEffectUncertain, ResearchAgentMiddleware, create_research_agent,
)
from trader_agents.model_runtime.native_state import (
    AgentInvocationPins, PendingCommand, ToolOutcome, initial_agent_state,
)
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.model_runtime.providers import capture_model_response
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName
from trader_agents.observability.projections import project_checkpoint, project_delegation, project_specialist_return
from trader_agents.observability.tracing import NoOpTraceSink, TraceCorrelation, TraceSink
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget, ResearchSession


_PHASE_TOOL = "data_change_phase"
_LOAD = "data_ensure_loaded"
_SNAPSHOT = "data_create_research_snapshot"
_INVENTORY = "data_get_inventory"
_QUALITY = "data_summarize_quality"
_CHECKS = frozenset({_INVENTORY, _QUALITY})
_SCOPE_TOOLS = _CHECKS | {_LOAD, _SNAPSHOT}
_SNAPSHOT_TYPES = frozenset({"dataset_manifest", "data_quality_report"})


def _phase_choice(next_phase: Literal["remediate", "review"]) -> str:
    """Enter remediation or review after inventory and quality cover every approved item."""
    return next_phase


_PHASE_CHANGE = StructuredTool.from_function(_phase_choice, name=_PHASE_TOOL)


@dataclass
class DataResearchAgent:
    """Run one bounded Data delegation using the pinned native model and MCP binding."""

    model: BaseChatModel
    mcp_binding: McpSessionBinding
    tool_catalogue: ToolCatalogue
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)

    async def run(self, *, session: ResearchSession, delegation: SpecialistDelegation,
                  scope: CompositeDataScope, program: AgentProgram, profile: ModelProfile,
                  checkpointer: BaseCheckpointSaver[Any] | None = None) -> SpecialistReturn:
        """Run or reopen this exact Data invocation and return observed readiness evidence."""
        self._validate_entry(session, delegation, scope, program, profile)
        role = AgentRole.DATA_RESEARCH
        pins = AgentInvocationPins(
            session_id=session.session_id, session_digest=session.session_digest,
            invocation_id=json_payload_hash({"scope": scope.model_dump(mode="json"),
                                             "delegation": delegation.model_dump(mode="json")}),
            role=role, program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        correlation = TraceCorrelation(
            session_id=session.session_id, branch_id=delegation.branch_id,
            delegation_id=delegation.delegation_id, attempt_id=delegation.attempt_id, program_id=program.program_id,
            model_profile_id=profile.profile_id, tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        invocation = _DataInvocation(self, session, delegation, scope, program, pins, correlation)
        middleware = ResearchAgentMiddleware(
            pins=pins, profile=profile, program=program, budget=_delegation_budget(session, delegation),
            lifecycle=AgentLifecycle(invocation.prepare_model, invocation.seal_tool, invocation.execute_tool,
                                     invocation.validate_final, invocation.tool_allowance, invocation.guard),
            duration_limit_ms=delegation.reserved_duration_ms, model_support_duration_ms=invocation.transport_ms,
            capture_model_response=capture_model_response, correlation=correlation, event_emitter=self.event_emitter,
        )
        config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
        # Each physical call expands to several native nodes and grant checkpoints.
        config["recursion_limit"] = 10 * delegation.reserved_model_calls + 10
        saved = await checkpointer.aget_tuple(config) if checkpointer is not None else None
        checkpoint = saved.checkpoint["channel_values"] if saved is not None else None
        if checkpoint is not None:
            await middleware.validate_checkpoint(checkpoint)
            self._emit_checkpoint(AgentEventName.CHECKPOINT_RECOVERED, checkpoint, correlation)
            if checkpoint.get("structured_response") is not None or checkpoint.get("failure") is not None:
                return self._emit_return(invocation.result(checkpoint), correlation)
        graph = create_research_agent(
            model=self.model, tools=(), final_schema=SpecialistConclusion,
            middleware=middleware, checkpointer=checkpointer, name="data_research",
        )
        initial = initial_agent_state(pins, invocation.initial_state())
        await invocation.guard(initial["role_state"])
        self.event_emitter.emit(
            name=AgentEventName.DELEGATION_STARTED, correlation=correlation,
            role=program.role.value, fields=project_delegation(delegation),
        )
        if checkpointer is None:
            output = await graph.ainvoke(initial, config)
        else:
            output = await graph.ainvoke(None if checkpoint is not None else initial, config, durability="sync")
            self._emit_checkpoint(AgentEventName.CHECKPOINT_SAVED, output, correlation)
        result = invocation.result(output)
        role_state = output["role_state"]
        self.event_emitter.emit_phase_change(
            correlation=correlation, role=role.value, previous_phase=role_state["phase"],
            next_phase=AgentPhase.TERMINAL.value, transition_sequence=role_state["step_sequence"] + 1,
            reason="specialist_returned",
        )
        return self._emit_return(result, correlation)

    def _validate_entry(self, session, delegation, scope, program, profile) -> None:
        role = AgentRole.DATA_RESEARCH
        if (delegation.task.role != role.value or delegation.session_id != session.session_id
                or session.purpose != "strategy_research"
                or scope.session_id != session.session_id or program.role is not role
                or self.mcp_binding.role is not role or program.program_id not in session.agent_program_ids
                or profile.profile_id != session.model_profile_id
                or session.tool_catalog_id != self.tool_catalogue.catalogue_id):
            raise ValueError("Data invocation has mismatched session, delegation, program, model or catalogue pins")
        approved = composite_data_scope_from_session(session)
        approved_items = {item.item_id: item for item in approved.items}
        selected = set(delegation.task.scope_item_ids) or set(approved_items)
        if delegation.task.work_kind in {"complete", "reconcile"}:
            selected = set(approved_items)
        if ({item.item_id for item in scope.items} != selected
                or any(approved_items.get(item.item_id) != item for item in scope.items)
                or scope.loading_approved != approved.loading_approved
                or scope.max_loading_cost != approved.max_loading_cost):
            raise ValueError("Data delegation does not match the exact approved session scope")

    def _emit_checkpoint(self, name, state, correlation) -> None:
        role = state["role_state"]
        sequence = role["step_sequence"]
        terminal = state.get("structured_response") is not None or state.get("failure") is not None
        self.event_emitter.emit(
            name=name, correlation=correlation, role=AgentRole.DATA_RESEARCH.value,
            transition_sequence=sequence,
            fields=project_checkpoint(
                checkpoint_digest=json_payload_hash({
                    "pins": state["pins"], "role_state": role,
                    "budget_usage": state["budget_usage"], "pending_command": state["pending_command"],
                }),
                transition_sequence=sequence, status="completed" if terminal else "running", phase=role["phase"],
            ),
        )

    def _emit_return(self, result: SpecialistReturn, correlation: TraceCorrelation) -> SpecialistReturn:
        self.event_emitter.emit(name=AgentEventName.SPECIALIST_RETURNED, correlation=correlation,
                                role=AgentRole.DATA_RESEARCH.value, fields=project_specialist_return(result))
        return result


@dataclass
class _DataInvocation:
    agent: DataResearchAgent
    session: ResearchSession
    delegation: SpecialistDelegation
    scope: CompositeDataScope
    program: AgentProgram
    pins: AgentInvocationPins
    correlation: TraceCorrelation
    tools: RoleTools | None = None

    @property
    def transport_ms(self) -> int:
        return round(self.agent.mcp_binding.read_timeout_seconds * 1000)

    def initial_state(self) -> dict[str, Any]:
        return {
            "invocation_id": self.pins.invocation_id, "phase": AgentPhase.INVESTIGATE.value, "step_sequence": 1,
            "observations": [], "evidence_refs": [ref.model_dump(mode="json") for ref in
                (self.delegation.previous_result.evidence_refs if self.delegation.previous_result else ())],
            "loop_fingerprints": {}, "checks": {},
            "snapshots": {}, "acquisition_plan": None, "load_issue": None,
        }

    async def guard(self, state: Mapping[str, Any]) -> None:
        if state["invocation_id"] != self.pins.invocation_id:
            raise PolicyViolation("data_invocation_changed", "The exact Data invocation changed.")
        await check_session_writer(self.session.session_id)
        if self.agent.mcp_binding.guard is not None:
            await self.agent.mcp_binding.guard()

    def _context(self, state: Mapping[str, Any], ledger: BudgetLedger) -> PolicyContext:
        return PolicyContext(
            session=self.session, role=self.pins.role, phase=AgentPhase(state["phase"]), program_id=self.pins.program_id,
            tool_catalogue=self.agent.tool_catalogue, usage=ledger.usage, delegation=self.delegation,
            data_scope=self.scope, loop_fingerprints=state["loop_fingerprints"],
            runtime_state={"step_sequence": state["step_sequence"], "acquisition_plan": state["acquisition_plan"]},
        )

    async def _discover(self, ledger: BudgetLedger) -> RoleTools:
        if self.tools is None:
            self.tools = await load_role_tools(self.agent.mcp_binding, catalogue=self.agent.tool_catalogue, ledger=ledger)
        return self.tools

    async def prepare_model(self, state: Mapping[str, Any], ledger: BudgetLedger) -> ModelTurn:
        if state["load_issue"] is not None:
            issue = PublicIssue.model_validate(state["load_issue"])
            raise PolicyViolation(issue.code, issue.message)
        tools = await self._discover(ledger)
        visible = [
            tool for tool in tools.for_context(self._context(state, ledger))
            if tool.name != _LOAD or self.scope.loading_approved
        ]
        if state["phase"] != AgentPhase.REVIEW.value and self._full_checks(state):
            visible.append(_PHASE_CHANGE)
        public = {
            "assignment": self.delegation.handoff(),
            "delegation": self.delegation.model_dump(mode="json"), "composite_data_scope": self.scope.model_dump(mode="json"),
            "phase": state["phase"], "observations": state["observations"], "evidence_refs": state["evidence_refs"],
            "scope_checks": state["checks"], "retained_snapshots": state["snapshots"],
            "acquisition_plan": state["acquisition_plan"], "budget_used": ledger.usage.model_dump(mode="json"),
        }
        return ModelTurn(public, visible, self.program.instruction_for("data_turn"))

    def _full_checks(self, state: Mapping[str, Any]) -> bool:
        return all(_CHECKS <= set(state["checks"].get(item.item_id, ())) for item in self.scope.items)

    def seal_tool(self, name: str, call_id: str, arguments: Mapping[str, Any], state: Mapping[str, Any],
                  ledger: BudgetLedger) -> PendingCommand:
        if name == _PHASE_TOOL:
            _next_data_phase(AgentPhase(state["phase"]), arguments.get("next_phase"))
            if not self._full_checks(state):
                raise PolicyViolation("data_review_evidence_required",
                                      "Data requires exact inventory and quality for every approved item before changing phase.")
        else:
            if name in _SCOPE_TOOLS and not any(_arguments_within_item(arguments, item) for item in self.scope.items):
                raise PolicyViolation("data_scope_mismatch", "Data arguments must remain inside one approved scope item.")
            if name == _SNAPSHOT and not self._full_checks(state):
                raise PolicyViolation("data_review_evidence_required", "Recheck exact inventory and quality before retention.")
            context = self._context(state, ledger)
            request = _native_tool_request({"name": name, "id": call_id, "args": dict(arguments)},
                                           context=context, mutation_reason=None)
            ToolPolicy().authorize(request, context)
        # Snapshot writes are content addressed. Loads use the unchanged step
        # identity and consult the service journal before any provider mutation.
        return PendingCommand.seal(name, call_id, arguments, recovery="replay")

    def tool_allowance(self, command: PendingCommand, state: Mapping[str, Any]) -> BudgetUsage:
        if command.tool_name == _PHASE_TOOL:
            return BudgetUsage(duration_ms=1)
        definition = self.agent.tool_catalogue.resolve(self.pins.role, command.tool_name)
        return BudgetUsage(tool_calls=1, duration_ms=self.transport_ms * (2 if self.tools is None else 1),
                           mutations=int(definition.side_effect.value != "read_only"),
                           revisions=int(bool(state["loop_fingerprints"])))

    async def execute_tool(self, request, handler, command: PendingCommand, state: Mapping[str, Any],
                           ledger: BudgetLedger) -> ToolOutcome:
        sequence = state["step_sequence"] + 1
        if command.tool_name == _PHASE_TOOL:
            previous = AgentPhase(state["phase"])
            phase = _next_data_phase(previous, command.arguments.get("next_phase"))
            self.agent.event_emitter.emit_phase_change(
                correlation=self.correlation, role=self.pins.role.value, previous_phase=previous.value,
                next_phase=phase.value, transition_sequence=sequence, reason="model_phase_change",
            )
            return ToolOutcome({"phase": phase.value}, {**state, "phase": phase.value, "step_sequence": sequence})
        role_tools = await self._discover(ledger)
        context = self._context(state, ledger)
        proposal = _native_tool_request(request.tool_call, context=context, mutation_reason=None)
        admitted = ToolPolicy().authorize(proposal, context)
        fingerprint = admitted.fingerprint
        prior = state["loop_fingerprints"].get(fingerprint, 0)
        if prior and not command.recovering:
            ledger.record_revision()
        try:
            execution = await authorize_tool_call(
                request, handler, role_tools=role_tools, context=context, ledger=ledger,
                correlation=self.correlation, trace_sink=self.agent.trace_sink, event_emitter=self.agent.event_emitter,
            )
        except McpDispatchError as error:
            if error.uncertain_effect:
                raise NativeEffectUncertain() from None
            raise PolicyViolation(error.code, str(error)) from None
        observation = execution.observation
        refs = {ref.uri: ref for ref in _refs(state)}
        for ref in observation.evidence_refs:
            if ref.uri in refs and refs[ref.uri] != ref:
                raise PolicyViolation("data_evidence_pin_changed", "An observed Data evidence reference changed.")
            refs[ref.uri] = ref
        if execution.message is None or not isinstance(execution.message.content, str):
            raise ValueError("The tool response must contain a JSON observation.")
        issues = json.loads(execution.message.content)
        retained = checkpoint_safe_observation(observation).model_copy(update={
            "warnings": [PublicIssue.model_validate(item) for item in issues["warnings"]],
            "errors": [PublicIssue.model_validate(item) for item in issues["errors"]],
        }).model_dump(mode="json")
        next_state = {
            **state, "step_sequence": sequence,
            "loop_fingerprints": {**state["loop_fingerprints"], fingerprint: prior + 1},
            "observations": _bounded_observations(state["observations"], retained),
            "evidence_refs": [ref.model_dump(mode="json") for ref in refs.values()],
        }
        self._record_evidence(next_state, command, observation)
        _update_data_lifecycle(next_state, command=command, observation=observation)
        return ToolOutcome(next_state["observations"][-1], next_state, ok=observation.ok,
                           share_interaction=admitted.definition.side_effect.value == "read_only")

    def _record_evidence(self, state, command, observation) -> None:
        name, arguments = command.tool_name, command.arguments
        if name == _LOAD and (arguments.get("mode") == "sample" or arguments.get("dry_run") is False):
            state.update(checks={}, snapshots={}, acquisition_plan=None)
            for issue in observation.errors:
                if issue.code in {"data_load_reconciliation_required", "data_load_journal_conflict",
                                  "data_load_journal_failed", "data_load_evidence_persistence_failed"}:
                    state["load_issue"] = PublicIssue(
                        code=issue.code, message="The exact Data load requires reconciliation before new work.",
                    ).model_dump(mode="json")
                    break
        if not observation.ok:
            return
        for item in self.scope.items:
            if not _arguments_cover_item(arguments, item):
                continue
            if name in _CHECKS:
                state["checks"] = {**state["checks"], item.item_id: sorted(
                    set(state["checks"].get(item.item_id, ())) | {name})}
            if name == _SNAPSHOT:
                pair = _snapshot_pair(observation, item, self.session.session_id)
                state["snapshots"] = {**state["snapshots"], item.item_id: pair}

    def validate_final(self, final: BaseModel, state: Mapping[str, Any]) -> None:
        if not isinstance(final, SpecialistConclusion):
            raise ValueError("Data requires the typed specialist conclusion")
        if state["load_issue"] is not None:
            raise ValueError("Data cannot complete while load reconciliation is required")
        if final.status is SpecialistStatus.READY:
            cited = set(ref.uri for ref in final.evidence_refs)
            if not self._full_checks(state) or any(
                not (pair := state["snapshots"].get(item.item_id))
                or not pair["complete"] or not set(pair["uris"]) <= cited for item in self.scope.items
            ):
                raise PolicyViolation("data_ready_evidence_required",
                                      "Ready requires exact post-load checks and matching complete snapshot evidence for every item.")
        self._return(final, state, BudgetUsage())

    def result(self, output: Mapping[str, Any]) -> SpecialistReturn:
        state, usage = output["role_state"], BudgetUsage.model_validate(output["budget_usage"])
        if output.get("failure") is not None:
            final = SpecialistConclusion(status=SpecialistStatus.BLOCKED,
                                         blockers=[PublicIssue.model_validate(output["failure"])], evidence_refs=_refs(state)[-24:])
        else:
            final = SpecialistConclusion.model_validate(output["structured_response"])
        return self._return(final, state, usage)

    def _return(self, final: SpecialistConclusion, state: Mapping[str, Any], usage: BudgetUsage) -> SpecialistReturn:
        if self.pins.role is not AgentRole.DATA_RESEARCH:
            raise ValueError("The specialist return does not match the assigned role.")
        return build_specialist_return(
            delegation=self.delegation, role=self.pins.role.value, program_id=self.pins.program_id,
            model_profile_id=self.pins.model_profile_id, tool_catalog_id=self.pins.tool_catalog_id,
            conclusion=final, budget_used=usage, available_evidence_refs=_refs(state),
        )


def _refs(state: Mapping[str, Any]) -> list[CanonicalEvidenceRef]:
    return [CanonicalEvidenceRef.model_validate(item) for item in state["evidence_refs"]]


def _bounded_observations(existing: list[dict], retained: dict) -> list[dict]:
    # Preserve evidence IDs and public errors if an unusually large service
    # explanation would otherwise prevent checkpointing the acknowledged work.
    if len(json.dumps(retained).encode()) > 20_000:
        retained = {**retained, "summary": {"details_omitted": True}}
    recent = [*existing, retained][-12:]
    while len(recent) > 1 and len(json.dumps(recent).encode()) > 36_000:
        recent.pop(0)
    return recent


def _snapshot_pair(observation: ToolObservation, item: DataScopeItem, session_id: str) -> dict[str, Any] | None:
    refs = {ref.artifact_type: ref for ref in observation.evidence_refs}
    if len(observation.evidence_refs) != 2 or set(refs) != _SNAPSHOT_TYPES:
        return None
    manifest = observation.summary.get("dataset_manifest")
    quality = observation.summary.get("data_quality_report")
    if not isinstance(manifest, Mapping) or not isinstance(quality, Mapping):
        return None
    for artifact_type, payload in (("dataset_manifest", manifest), ("data_quality_report", quality)):
        window = payload.get("requested_window")
        timeframe = payload.get("timeframe")
        if (not isinstance(window, Mapping) or not isinstance(timeframe, str)
                or not scope_timeframes_equal(timeframe, item.timeframe)
                or not _arguments_cover_item({**payload, **window, "timeframe": item.timeframe}, item)
                or payload.get("snapshot_request_id") != session_id or payload.get("snapshot_actor") != "Data Research Agent"
                or json_payload_hash(dict(payload)) != refs[artifact_type].payload_sha256):
            return None
    provider = manifest.get("resolved_provider")
    fields = manifest.get("fields")
    if (not manifest.get("dataset_id") or manifest["dataset_id"] != quality.get("dataset_id")
            or not isinstance(fields, list) or not set(item.fields) <= set(fields)
            or provider not in item.permitted_providers or provider != quality.get("resolved_provider")):
        return None
    return {"uris": sorted(ref.uri for ref in refs.values()),
            "complete": manifest.get("complete") is True and quality.get("complete") is True}


def _arguments_within_item(arguments: Mapping[str, Any], item: DataScopeItem) -> bool:
    symbols = set(arguments.get("symbols") or ())
    if symbols and not symbols.issubset(item.symbols):
        return False
    if arguments.get("provider") is not None and arguments["provider"] not in item.permitted_providers:
        return False
    for key in ("asset_class", "timeframe", "start", "end"):
        value = arguments.get(key)
        if value is None:
            continue
        if key in {"start", "end"}:
            if not scope_timestamps_equal(value, getattr(item, key)):
                return False
        elif str(value) != getattr(item, key):
            return False
    return True


def _arguments_cover_item(arguments: Mapping[str, Any], item: DataScopeItem) -> bool:
    return bool(item.symbols) and set(arguments.get("symbols") or ()) == set(item.symbols) and (
        str(arguments.get("asset_class") or "") == item.asset_class
        and str(arguments.get("timeframe") or "") == item.timeframe
        and scope_timestamps_equal(arguments.get("start"), item.start)
        and scope_timestamps_equal(arguments.get("end"), item.end)
    )


def _next_data_phase(
    current: AgentPhase,
    proposed: str | None,
) -> AgentPhase:
    """Validate forward-only model-owned Data phase transitions."""
    if proposed is None:
        raise ValueError("change_phase requires next_phase")
    target = AgentPhase(proposed)
    allowed = {
        AgentPhase.INVESTIGATE: {AgentPhase.REMEDIATE, AgentPhase.REVIEW},
        AgentPhase.REMEDIATE: {AgentPhase.REVIEW},
        AgentPhase.REVIEW: set(),
    }
    if target not in allowed.get(current, set()):
        raise PolicyViolation(
            "invalid_data_phase_transition",
            f"Data phase cannot move from {current.value} to {target.value}",
        )
    return target


def _delegation_budget(
    session: ResearchSession,
    delegation: SpecialistDelegation,
) -> AgentBudget:
    """Build hard local ceilings from a prior scheduler reservation."""
    return AgentBudget(
        max_model_calls=min(session.budget.max_model_calls, delegation.reserved_model_calls),
        max_tool_calls=min(session.budget.max_tool_calls, delegation.reserved_tool_calls),
        max_tokens=min(session.budget.max_tokens, delegation.reserved_tokens),
        max_duration_seconds=min(session.budget.max_duration_seconds, (delegation.reserved_duration_ms + 999) // 1000),
        max_mutations=min(
            session.budget.max_mutations,
            delegation.reserved_mutations,
        ),
        max_revisions=min(session.budget.max_revisions, delegation.reserved_revisions),
        concurrency_limit=1,
    )


def _update_data_lifecycle(
    state: dict[str, Any],
    *,
    command: PendingCommand,
    observation: ToolObservation,
) -> None:
    """Retain bounded acquisition-plan and execution lineage."""
    if command.tool_name != "data_ensure_loaded" or not observation.ok:
        return
    load_result = observation.summary.get("load_result")
    if not isinstance(load_result, Mapping):
        return
    plan = load_result.get("backfill_plan")
    if not isinstance(plan, Mapping):
        return
    plan_id = str(plan.get("plan_id") or "")
    request_hash = str(plan.get("request_hash") or "")
    estimated_cost = plan.get("estimated_cost")
    if (
        not plan_id
        or not request_hash
        or isinstance(estimated_cost, bool)
        or not isinstance(estimated_cost, (int, float))
    ):
        return
    bounded_plan = {
        "plan_id": plan_id,
        "request_hash": request_hash,
        "estimated_cost": float(estimated_cost),
        "cost_currency": str(plan.get("cost_currency") or ""),
        "estimated_network_calls": int(plan.get("estimated_network_calls") or 0),
    }
    if load_result.get("dry_run") is True:
        state["acquisition_plan"] = bounded_plan
    elif load_result.get("dry_run") is False:
        state["executed_acquisition_plan"] = bounded_plan
        state["data_operation_id"] = str(load_result.get("operation_id") or "")
