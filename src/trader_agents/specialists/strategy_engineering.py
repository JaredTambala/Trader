"""Native Strategy Engineering over scoped Coding and admission MCP tools."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
from pathlib import PurePosixPath
from typing import Any, Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from pydantic import create_model

from langchain_core.tools import StructuredTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from trader_agents.checkpointing import checkpoint_safe_observation, specialist_thread_config
from trader_agents.checkpointing.budget import ExecutionReservation, add_usage, reserve_execution
from trader_agents.checkpointing.session_writer import SessionWriterLostError, check_session_writer
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest, COMPONENT_SUBMISSION_MODEL_FIELDS
from trader_agents.contracts.domain import (
    AgentPhase, AgentRole, BudgetUsage, CanonicalEvidenceRef, PublicIssue, SpecialistConclusion,
    SpecialistDelegation, SpecialistReturn, SpecialistStatus, StrategyBuildContract, ToolObservation, build_specialist_return,
)
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation, execution_budget_limit
from trader_agents.mcp.runtime import (
    MUTATION_REASON_FIELD, McpDispatchError, McpSessionBinding, RoleTools, authorize_tool_call,
    invoke_role_tool, load_role_tools, preflight_native_tool,
)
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
from trader_research.coding import CODING_GET_CANDIDATE_WRITE_STATUS, CODING_WRITE_CANDIDATE_FILE
from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance import AgentBudget, ResearchSession

from .component_engineering import (
    component_operation_key, execute_pending_component, initial_component_lifecycle, prepare_submission,
    update_component_lifecycle, validate_component_conclusion, validate_component_request,
)


BuildContract = StrategyBuildContract | ComponentEngineeringRequest
_BUILD = "choose_build"
_PHASE = "change_phase"
_READY = "ready_to_check"
_COMPONENT_CHECK_TOOLS = frozenset({"coding_run_check", "coding_package_candidate", "research_submit_python_revision"})
_SUBMISSION = "research_submit_python_revision"
_CHECKS = frozenset({"coding_run_check", "research_validate_strategy_implementation", "research_validate_risk_manager_implementation"})
_DESTROY = "coding_destroy_workspace"
_WRITE_REASON = "Retain the proposed candidate file in the exact isolated workspace."
_REPOSITORY_READ = "coding_read_repository_file"
_CANDIDATE_CONTEXT = frozenset({"coding_read_candidate_file", "coding_run_check", "coding_package_candidate"})
# The host-only status read is observed here only after it proves the exact lost write.
_CANDIDATE_CHANGES = frozenset({
    CODING_WRITE_CANDIDATE_FILE, CODING_GET_CANDIDATE_WRITE_STATUS, "coding_create_workspace", _DESTROY,
})
_MODEL_OBSERVATION_COUNT = 12
_MODEL_CONTEXT_BYTES = 90_000


async def _unrestricted_request(_request: BuildContract) -> None:
    """Leave service-owned guards in force for ordinary strategy sessions."""


def engineering_invocation_id(delegation: SpecialistDelegation, build_contract: BuildContract) -> str:
    """Bind the original delegation and exact build or component authority contract."""
    return "engineering_invocation_" + json_payload_hash({
        "delegation": delegation.model_dump(mode="json"), "build_contract": build_contract.model_dump(mode="json"),
    })


@dataclass
class StrategyEngineeringAgent:
    """Investigate, construct and independently admit one scoped candidate."""

    model: BaseChatModel
    mcp_binding: McpSessionBinding
    tool_catalogue: ToolCatalogue
    trace_sink: TraceSink = NoOpTraceSink()
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)
    request_guard: Callable[[BuildContract], Awaitable[None]] = _unrestricted_request

    async def run(
        self, *, session: ResearchSession, delegation: SpecialistDelegation, build_contract: BuildContract,
        program: AgentProgram, profile: ModelProfile, checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> SpecialistReturn:
        """Run a native role, then verify and release its exact candidate workspace."""
        _validate_entry(session, delegation, build_contract, program, profile)
        if self.mcp_binding.role is not program.role or session.tool_catalog_id != self.tool_catalogue.catalogue_id:
            raise ValueError("Engineering invocation has mismatched MCP role or catalogue")
        pins = AgentInvocationPins(
            session_id=session.session_id, session_digest=session.session_digest,
            invocation_id=engineering_invocation_id(delegation, build_contract), role=program.role,
            program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        correlation = _specialist_correlation(session=session, delegation=delegation, program=program,
                                              profile=profile, catalogue=self.tool_catalogue)
        operation = "component_turn" if isinstance(build_contract, ComponentEngineeringRequest) else "strategy_turn"
        instruction = program.instruction_for(operation)
        invocation = _EngineeringInvocation(self, session, delegation, build_contract, pins, correlation, instruction,
                                            program.system_instruction_for(operation))
        budget = _delegation_budget(session, delegation)
        closing_ms = min(invocation.transport_ms * 3, max(1, delegation.reserved_duration_ms // 4))
        reserve_tools = min(3 if invocation.component else 2, budget.max_tool_calls - 1)
        active_budget = replace(budget, max_tool_calls=budget.max_tool_calls - reserve_tools,
                                max_mutations=max(0, budget.max_mutations - 1))
        lifecycle = AgentLifecycle(invocation.prepare, invocation.seal, invocation.execute,
                                   invocation.validate_final, invocation.allowance, invocation.guard,
                                   prepare_tool=invocation.prerequisite, prepare_final=invocation.checked_conclusion,
                                   host_only_tools=frozenset({'coding_create_workspace'}) if invocation.component else frozenset())
        middleware = ResearchAgentMiddleware(
            pins=pins, profile=profile, program=program, budget=active_budget, lifecycle=lifecycle,
            duration_limit_ms=max(1, delegation.reserved_duration_ms - closing_ms),
            model_support_duration_ms=invocation.transport_ms, capture_model_response=capture_model_response,
            correlation=correlation, event_emitter=self.event_emitter,
        )
        config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
        config["recursion_limit"] = native_agent_step_limit(active_budget)
        graph = create_research_agent(model=self.model, tools=invocation.transitions, final_schema=SpecialistConclusion,
                                      middleware=middleware, checkpointer=checkpointer, name="strategy_engineering")
        retained = await checkpointer.aget_tuple(config) if checkpointer is not None else None
        if retained is not None:
            await middleware.validate_checkpoint(retained.checkpoint["channel_values"])
        else:
            await invocation.guard(invocation.initial_state())
        snapshot = await graph.aget_state(config) if retained is not None else None
        if snapshot is not None and not snapshot.next:
            output = snapshot.values
        else:
            self.event_emitter.emit(
                name=AgentEventName.DELEGATION_STARTED, correlation=correlation,
                role=program.role.value, fields=project_delegation(delegation),
            )
            initial = None if retained is not None else initial_agent_state(pins, invocation.initial_state())
            if checkpointer is None:
                output = await graph.ainvoke(initial, config)
            else:
                output = await graph.ainvoke(initial, config, durability="sync")
        returned = await invocation.finish(output, config, checkpointer, budget)
        self.event_emitter.emit(name=AgentEventName.SPECIALIST_RETURNED, correlation=correlation,
                                role=program.role.value, fields=project_specialist_return(returned))
        return returned


class _EngineeringClosure(TypedDict, total=False):
    invocation_id: str
    role_state: dict[str, Any]
    budget_usage: dict[str, Any]
    conclusion: dict[str, Any]
    grant: dict[str, Any] | None
    renew: bool


@dataclass
class _EngineeringInvocation:
    agent: StrategyEngineeringAgent
    session: ResearchSession
    delegation: SpecialistDelegation
    contract: BuildContract
    pins: AgentInvocationPins
    correlation: TraceCorrelation
    instruction: str
    system_instruction: str
    tools: RoleTools | None = None
    source_candidate: tuple[str, str] | None = None
    transient: dict[str, ToolObservation] = field(default_factory=dict)
    transitions: tuple[StructuredTool, ...] = field(init=False)

    def __post_init__(self) -> None:
        async def choose_build(build_decision: Literal["reuse", "adapt", "author"]) -> str:
            return build_decision

        async def change_phase(next_phase: Literal["construct", "admit"]) -> str:
            return next_phase

        async def ready_to_check(implementation_path: Literal["implementation.py"], version: str,
                                 factory_name: str, timeout_seconds: int) -> str:
            return implementation_path

        self.transitions = (
            StructuredTool.from_function(coroutine=choose_build, name=_BUILD,
                description=("Finish catalogue investigation and open the next implementation stage. "
                    "Choose author if the unfiltered component-kind search found no implementations, "
                    "adapt for an inspected candidate needing changes, or reuse for an inspected exact match. "
                    "Workspace tools become available only after choosing author or adapt.")),
            StructuredTool.from_function(coroutine=change_phase, name=_PHASE,
                description="Move to admission for an existing exact package, or consume one authorized repair."),
            StructuredTool.from_function(coroutine=ready_to_check, name=_READY,
                description="Hand this completed implementation to Trader for compilation, packaging and independent checking. timeout_seconds is an upper bound within the work grant."),
        )

    @property
    def component(self) -> bool:
        return isinstance(self.contract, ComponentEngineeringRequest)

    @property
    def transport_ms(self) -> int:
        return max(1, round(self.agent.mcp_binding.read_timeout_seconds * 1000))

    def initial_state(self) -> dict[str, Any]:
        return {"invocation_id": self.pins.invocation_id, "phase": AgentPhase.INVESTIGATE.value,
                "lifecycle": _initial_lifecycle_state(self.delegation, self.contract), "observations": [],
                "evidence_refs": [], "loop_fingerprints": {}}

    async def guard(self, state: Mapping[str, Any]) -> None:
        if state["invocation_id"] != self.pins.invocation_id:
            raise ValueError("Engineering checkpoint does not belong to this exact build invocation")
        if isinstance(self.contract, ComponentEngineeringRequest):
            validate_component_request(self.contract, state["lifecycle"])
        await check_session_writer(self.pins.session_id)
        await self.agent.request_guard(self.contract)
        await check_session_writer(self.pins.session_id)

    def context(self, state: Mapping[str, Any], ledger: BudgetLedger, *, phase: AgentPhase | None = None,
                runtime: Mapping[str, Any] | None = None) -> PolicyContext:
        return _policy_context(session=self.session, delegation=self.delegation, build_contract=self.contract,
                               program_id=self.pins.program_id, catalogue=self.agent.tool_catalogue,
                               phase=phase or AgentPhase(state["phase"]), usage=ledger.usage,
                               loop_fingerprints=state["loop_fingerprints"], state={**state["lifecycle"], **(runtime or {})})

    async def discover(self, ledger: BudgetLedger) -> RoleTools:
        if self.tools is None:
            self.tools = await load_role_tools(self.agent.mcp_binding, catalogue=self.agent.tool_catalogue, ledger=ledger)
        return self.tools

    def prerequisite(self, state: Mapping[str, Any]) -> tuple[str, dict[str, Any]] | None:
        """Resolve the exact known work and meaning through accounted MCP reads."""
        if not isinstance(self.contract, ComponentEngineeringRequest):
            return None
        life = state["lifecycle"]
        for name, fact, arguments in (
            ("research_get_component_work", "component_authority_verified", {}),
            ("research_get_component_brief", "component_brief_verified", {
                "definition_ref": self.contract.pins.definition_ref.to_dict(),
                "formal_report_ref": self.contract.pins.formal_report_ref.to_dict(),
            }),
            ("research_search_implementations", "catalogue_searched", {"implementation_kinds": [life["component_kind"]]}),
        ):
            if not state["lifecycle"].get(fact):
                if any(item["tool_name"] == name and not item["ok"] for item in state["observations"]):
                    raise PolicyViolation("component_prerequisite_unavailable",
                                          "Trader could not verify the current accepted brief or work permission.")
                return name, arguments
        if life.get("prior_failure") and not life.get("repair_predecessor"):
            if any(item["tool_name"] == "research_get_component_attempt" and not item["ok"]
                   for item in state["observations"]):
                raise PolicyViolation("component_repair_unavailable", "Trader could not verify the failed check.")
            return "research_get_component_attempt", {"reservation_id": life["prior_failure"]["reservation_id"]}
        candidate_uri = (life["prior_failure"]["implementation_ref"]["uri"] if life.get("prior_failure")
                         else life.get("single_candidate_uri"))
        if candidate_uri and not life["comparison_completed"]:
            if any(item["tool_name"] == "research_compare_implementation" and not item["ok"]
                   for item in state["observations"]):
                raise PolicyViolation("component_comparison_unavailable",
                                      "Trader could not compare the catalogue candidate with the accepted definition.")
            return "research_compare_implementation", {"implementation_ref": candidate_uri}
        if (state["phase"] == AgentPhase.INVESTIGATE.value and life.get("numerical_assignment")
                and life["build_decision"] is None and life.get("comparison_completed")
                and life.get("component_disposition") == "adapt_or_author"):
            # The compared source cannot be reused for this definition. Engineering authors the accepted formula.
            return _BUILD, {"build_decision": "author"}
        if (state["phase"] == AgentPhase.CONSTRUCT.value and life["build_decision"] in {"author", "adapt"}
                and life["workspace_id"] is None):
            if any(item["tool_name"] == "coding_create_workspace" and not item["ok"] for item in state["observations"]):
                raise PolicyViolation("component_prerequisite_unavailable", "The authorized workspace could not be opened.")
            return "coding_create_workspace", {MUTATION_REASON_FIELD: "Open the workspace for the chosen build approach."}
        handoff = life.get("check_handoff")
        if handoff and not (life["admission_passed"] or life["admission_failed"]):
            reason = {MUTATION_REASON_FIELD: "Check the exact candidate handed off by Engineering."}
            if not life["checks_passed"]:
                return "coding_run_check", {"workspace_id": handoff["workspace_id"], "check_name": "compile", **reason}
            if not life["package_id"]:
                return "coding_package_candidate", {"workspace_id": handoff["workspace_id"],
                    "implementation_path": handoff["implementation_path"], **reason}
            return _SUBMISSION, {**{key: handoff[key] for key in COMPONENT_SUBMISSION_MODEL_FIELDS}, **reason}
        return None

    def checked_conclusion(self, state: Mapping[str, Any]) -> SpecialistConclusion | None:
        """Return the observed result of this candidate's independently completed source check."""
        life = state["lifecycle"]
        if not self.component or not life["admission_passed"]:
            return None
        observed = {pin.uri: pin for pin in _observed_refs(state)}
        pins = [observed[life[key]["uri"]] for key in ("checked_implementation", "checked_report")]
        return SpecialistConclusion(status=SpecialistStatus.READY, evidence_refs=pins,
            findings=["The candidate passed the independent checks for the accepted component definition."],
            advisory_next_actions=["Review the checked implementation and validation report."])

    async def prepare(self, state: Mapping[str, Any], ledger: BudgetLedger) -> ModelTurn:
        if any(not item["ok"] and any(error["code"] == "coding_check_unavailable"
                                     for error in item.get("errors", []))
               for item in state["observations"]):
            raise PolicyViolation("engineering_infrastructure_unavailable",
                                  "Restore the isolated check runner before continuing this implementation.")
        tools = await self.discover(ledger)
        phase = AgentPhase(state["phase"])
        life = state["lifecycle"]
        visible = [t for t in tools.for_context(self.context(state, ledger)) if t.name != CODING_GET_CANDIDATE_WRITE_STATUS]
        continuation = "Inspect candidates and choose a build approach. For author or adapt, Trader opens the workspace for your source."
        if self.component:
            if phase is AgentPhase.INVESTIGATE and life["catalogue_result_count"] == 0:
                continuation = ("The catalogue contains no implementation of this component kind. Choose author to "
                                "open a workspace.")
            if phase is AgentPhase.INVESTIGATE and life["component_kind"] == "composite":
                continuation += " Implement the combination over the ordered child score snapshots."
            if phase is AgentPhase.CONSTRUCT:
                continuation = ("Your build approach is recorded and your workspace is open. Read any interface "
                                "you still need, then call coding_write_candidate_file with the complete "
                                "implementation.py in that workspace.")
            visible = [tool for tool in visible if tool.name not in _COMPONENT_CHECK_TOOLS and tool.name != "coding_create_workspace"]
            if life.get("numerical_assignment"):
                # The verified brief already supplies the complete scalar interface and chosen formula.
                visible = [tool for tool in visible if tool.name != "research_get_component"]
                if phase is AgentPhase.INVESTIGATE and (life["catalogue_result_count"] == 0 or life["comparison_completed"]):
                    visible = []
                if phase is AgentPhase.CONSTRUCT:
                    visible = [tool for tool in visible if tool.name == CODING_WRITE_CANDIDATE_FILE or
                               (tool.name == "coding_read_candidate_file" and life.get("candidate_files", {}).get("implementation.py"))]
                    continuation = ("Write implementation.py using coding_write_candidate_file. Trader binds this write "
                                    "to the current authorized workspace. Implement the selected expression and the "
                                    "candidate_interface and precision rule in lifecycle.numerical_assignment. "
                                    "simple_return(a,b)=b/a-1. acf1 takes ordered closes, forms consecutive "
                                    "simple returns and centers all on their common mean. Divide the sum of "
                                    "adjacent centered products by the full sum of squares. Missing or nonpositive "
                                    "prices and zero variance make that function unavailable. Preserve a known "
                                    "raw value if the score is unavailable. Round only final outputs. "
                                    "For a repair, correct the failed cases while preserving the accepted meaning.")
            if (phase is AgentPhase.CONSTRUCT and life.get("candidate_files", {}).get("implementation.py")
                    not in {None, sha256(b"").hexdigest()} and not life["workspace_destroyed"]):
                visible = [tool for tool in visible if tool.name in {"coding_read_candidate_file", CODING_WRITE_CANDIDATE_FILE}]
                visible.append(self.transitions[2])
                continuation = ("Trader recorded a nonempty implementation.py in this workspace. Choose ready_to_check "
                                "to test this revision. Inspect or edit the candidate if a specific defect remains.")
        if (phase is AgentPhase.INVESTIGATE and life["build_decision"] is None
                and (not self.component or life["catalogue_result_count"] == 0 or life["comparison_completed"])):
            visible.append(self.transitions[0])
        elif self.component and phase is AgentPhase.INVESTIGATE and life["build_decision"] is None:
            continuation = ("Select a plausible catalogue version and call research_compare_implementation "
                            "with its implementation URI. The comparison unlocks the build choice.")
        if (not self.component and phase in {AgentPhase.CONSTRUCT, AgentPhase.ADMIT}) or life["admission_failed"]:
            target = "construct" if phase is AgentPhase.ADMIT else "admit"
            transition = self.transitions[1].model_copy(update={"args_schema": create_model(
                "EngineeringPhaseTransition", next_phase=(Literal[target], ...))})
            if life.get("numerical_assignment") and phase is AgentPhase.ADMIT:
                visible = []
            visible.append(transition)
            if phase is AgentPhase.ADMIT and life["admission_failed"]:
                continuation = ("The independent check rejected this candidate. The latest research_get_component_attempt "
                                "observation supplies its validation report, failed cases and actual outputs. "
                                "Compare those with the accepted brief. Implementation metadata is not a validation report. "
                                "When the defect is in the source, call change_phase with next_phase=construct "
                                "to use one authorized repair; Trader has released the old workspace and opens a fresh one. "
                                "Then write the corrected implementation and call ready_to_check. "
                                "If accepted meaning must change or evidence is insufficient, return that concrete blocker.")

        public = {"delegation": self.delegation.model_dump(mode="json"),
                  "build_contract": self.contract.model_dump(mode="json"), "phase": phase.value,
                  "lifecycle": {k: v for k, v in life.items() if k not in {"submission_history", "candidate_files", "check_handoff"}},
                  "observations": [], "budget_used": ledger.usage.model_dump(mode="json"),
                  "evidence_refs": state["evidence_refs"]}
        observations = [ToolObservation.model_validate(o) for o in state["observations"]]
        projected = _model_observations(observations, self.transient, component=self.component, phase=phase)
        public["observations"] = _fit_model_observations(public, projected, component=self.component)
        if self.component:
            public["assignment"] = {
                "outcome": "Produce an implementation of the accepted definition and return its independent checking result.",
                "prepared": "Trader has verified the accepted brief, current permission and initial catalogue search.",
                "continuation": continuation,
                "stop": "Hand the written candidate to ready_to_check. Diagnose failed checks or identify a concrete blocker.",
            }
        return ModelTurn(public, tuple(visible), self.instruction, system_instruction=self.system_instruction)

    def seal(self, name, call_id, arguments, state, ledger) -> PendingCommand:
        life = dict(state["lifecycle"])
        if name == _READY:
            digest = life.get("candidate_files", {}).get(arguments["implementation_path"])
            if (not self.component or state["phase"] != AgentPhase.CONSTRUCT.value
                    or arguments["implementation_path"] != "implementation.py"
                    or not digest or digest == sha256(b"").hexdigest() or life["workspace_destroyed"]
                    or life["remaining_attempts"] < 1):
                raise PolicyViolation("candidate_handoff_invalid", "A completed candidate write and current permission are required.")
            if type(arguments["timeout_seconds"]) is not int or not 1 <= arguments["timeout_seconds"] <= life["max_wall_time_seconds"]:
                raise PolicyViolation("component_deadline_exceeded", "The check must fit the authorized deadline.")
            for key in ("version", "factory_name"):
                if not arguments[key].strip() or len(arguments[key]) > 200:
                    raise PolicyViolation("candidate_handoff_invalid", "Bounded version and factory name are required.")
            return PendingCommand.seal(name, call_id, {**arguments, "workspace_id": life["workspace_id"],
                "candidate_revision": life["repair_count"], "files": dict(life["candidate_files"])}, recovery="replay")
        if name == _BUILD:
            _accept_build_decision(arguments["build_decision"], life)
        elif name == _PHASE:
            _next_strategy_phase(AgentPhase(state["phase"]), arguments["next_phase"], state=life,
                                 contract=self.contract, ledger=None, delegation=self.delegation)
        else:
            runtime: dict[str, Any] = {"tool_operation_id": call_id}
            if name == _SUBMISSION:
                assert isinstance(self.contract, ComponentEngineeringRequest)
                bare = {k: v for k, v in arguments.items() if k != MUTATION_REASON_FIELD}
                if life.get("check_handoff"):
                    # Seal the effective deadline once, after compilation and packaging have settled.
                    support_ms = (2 + int(self.tools is None)) * min(5_000, self.transport_ms)
                    available = min(self.transport_ms, ledger.remaining_duration_ms - support_ms) // 1000
                    if available < 1:
                        raise PolicyViolation("component_deadline_unavailable", "No time remains for the independent check.")
                    bare["timeout_seconds"] = min(bare["timeout_seconds"], available)
                    arguments = {**arguments, "timeout_seconds": bare["timeout_seconds"]}
                runtime["pending_submission"] = prepare_submission(bare, self.contract, life)
            proposal = preflight_native_tool(name, call_id, arguments, self.context(state, ledger, runtime=runtime))
            if name == "coding_create_workspace":
                return PendingCommand.seal(name, call_id, {"attempt_id": life["candidate_attempt_id"],
                    "build_contract_id": self.contract.contract_id, "candidate_revision": life["repair_count"],
                    MUTATION_REASON_FIELD: "Create the exact isolated candidate workspace."}, recovery="replay")
            if name == "research_search_implementations" and state["loop_fingerprints"].get(
                json_payload_hash({"role": self.pins.role.value, "phase": state["phase"], "tool_name": name,
                                   "arguments": proposal.arguments}),
            ):
                raise PolicyViolation("implementation_search_repeated", "An identical implementation search cannot be repeated.")
            if name == CODING_WRITE_CANDIDATE_FILE:
                path = PurePosixPath(arguments["relative_path"])
                if path.is_absolute() or ".." in path.parts or not path.name:
                    raise PolicyViolation("candidate_path_invalid", "Candidate write requires a workspace-relative path.")
                source = arguments["content"]
                descriptor = {"workspace_id": proposal.arguments["workspace_id"], "operation_id": call_id,
                              "relative_path": path.as_posix(), "content_sha256": sha256(source.encode()).hexdigest()}
                command = PendingCommand.seal(name, call_id, descriptor, recovery="reconcile")
                self.source_candidate = (call_id, source)
                return command
            if name == _SUBMISSION:
                return PendingCommand.seal(name, call_id, {**proposal.arguments,
                    MUTATION_REASON_FIELD: "Submit the exact retained package under the bounded human source grant."}, recovery="reconcile")
        return PendingCommand.seal(name, call_id, arguments, recovery="reconcile" if name in _CHECKS else "replay")

    def allowance(self, command: PendingCommand, state: Mapping[str, Any]) -> BudgetUsage:
        name = command.tool_name
        support = int(self.tools is None)
        if name in {_BUILD, _PHASE, _READY}:
            return BudgetUsage(duration_ms=1, revisions=int(name == _PHASE and command.arguments["next_phase"] == "construct"))
        if command.recovering and name in _CHECKS:
            return BudgetUsage(duration_ms=1)
        if command.recovering and name == CODING_WRITE_CANDIDATE_FILE:
            return BudgetUsage(tool_calls=1, duration_ms=(1+support)*min(5_000, self.transport_ms))
        definition = self.agent.tool_catalogue.resolve(self.pins.role, name)
        count = 4 if name == _SUBMISSION and command.recovering else 3 if name == _SUBMISSION else 2 if name.startswith("research_validate_") else 1
        duration = (count+support)*self.transport_ms
        if name == _SUBMISSION:
            duration = command.arguments["timeout_seconds"] * 1000 + (count-1+support)*min(5_000, self.transport_ms)
        elif name == CODING_WRITE_CANDIDATE_FILE:
            duration = (1+support)*min(5_000, self.transport_ms)
        return BudgetUsage(tool_calls=count, duration_ms=duration,
                           mutations=min(count, 2 if name == _SUBMISSION or name.startswith("research_validate_") else
                                         int(definition.side_effect.value != "read_only")),
                           revisions=int(state["loop_fingerprints"] != {}))

    async def host_tool(self, name, arguments, call_id, state, ledger, *, phase=None, reason=None, runtime=None):
        return await invoke_role_tool(await self.discover(ledger), tool_name=name, arguments=arguments,
            call_id=call_id, context=self.context(state, ledger, phase=phase, runtime=runtime), ledger=ledger,
            correlation=self.correlation, mutation_reason=reason, trace_sink=self.agent.trace_sink,
            event_emitter=self.agent.event_emitter)

    async def execute(self, request, handler, command, state, ledger) -> ToolOutcome:
        changed = {**state, "lifecycle": dict(state["lifecycle"]), "loop_fingerprints": dict(state["loop_fingerprints"])}
        life = changed["lifecycle"]
        name = command.tool_name
        if name == _READY:
            life["check_handoff"] = dict(command.arguments)
            return ToolOutcome({"ready_to_check": True}, changed)
        if name in {_BUILD, _PHASE}:
            choice = (await handler(request)).content
            phase = (_accept_build_decision(choice, life) if name == _BUILD else
                     _next_strategy_phase(AgentPhase(state["phase"]), choice, state=life, contract=self.contract,
                                          ledger=ledger, delegation=self.delegation))
            changed["phase"] = phase.value
            self.emit_phase(state["phase"], phase.value, ledger, name)
            return ToolOutcome({"phase": phase.value}, changed)
        if command.recovering and name in _CHECKS:
            raise PolicyViolation("engineering_check_unobserved", "The earlier check may have run and cannot be repeated.")
        try:
            if name == CODING_WRITE_CANDIDATE_FILE:
                execution = await self.write_candidate(request, handler, command, changed, ledger)
                return self.observe(execution, changed, ledger)
            if name == _SUBMISSION:
                return await self.submit_component(request, handler, command, changed, ledger)
            if name == "coding_create_workspace":
                if (command.arguments["attempt_id"] != life["candidate_attempt_id"]
                        or command.arguments["build_contract_id"] != self.contract.contract_id
                        or command.arguments["candidate_revision"] != life["repair_count"]):
                    raise PolicyViolation("engineering_candidate_revision_changed", "Candidate custody changed before workspace creation.")
                request = request.override(tool_call={**request.tool_call,
                    "args": {MUTATION_REASON_FIELD: command.arguments[MUTATION_REASON_FIELD]}})
            execution = await authorize_tool_call(request, handler, context=self.context(changed, ledger), ledger=ledger,
                correlation=self.correlation, role_tools=await self.discover(ledger), trace_sink=self.agent.trace_sink,
                event_emitter=self.agent.event_emitter)
            if self.component and execution.observation.ok and name == "coding_run_check":
                check = execution.observation.summary.get("check", {})
                if (check.get("workspace_id") != life["check_handoff"]["workspace_id"]
                        or check.get("check_name") != "compile" or check.get("status") != "passed"):
                    raise PolicyViolation("component_check_mismatch", "A passed compile of the handed-off workspace is required.")
            if execution.observation.ok and name == "coding_package_candidate":
                if self.component:
                    package = execution.observation.summary.get("candidate_package", {})
                    locked = life["check_handoff"]
                    files = {item["relative_path"]: item["content_sha256"] for item in package.get("files", [])}
                    if (package.get("workspace_id") != locked["workspace_id"] or files != locked["files"]
                            or package.get("implementation_path") != locked["implementation_path"]
                            or package.get("source_hash") != files.get(locked["implementation_path"])):
                        raise PolicyViolation("component_source_mismatch", "The package differs from the handed-off revision.")
                changed["phase"] = AgentPhase.ADMIT.value
                self.emit_phase(state["phase"], changed["phase"], ledger, "candidate_packaged")
            if self.component and name in _COMPONENT_CHECK_TOOLS and not execution.observation.ok:
                life["check_handoff"] = None
                life["checks_passed"] = []
            outcome = self.observe(execution, changed, ledger)
            if life.get("admission_failed"):
                await self.cleanup(changed, ledger, command.call_id)
            return outcome
        except McpDispatchError as error:
            if error.uncertain_effect:
                raise NativeEffectUncertain(requires_source_reconciliation=name == _SUBMISSION) from None
            raise PolicyViolation(error.code, str(error)) from None

    async def write_candidate(self, request, handler, command, state, ledger):
        if command.recovering:
            result = await self.host_tool(CODING_GET_CANDIDATE_WRITE_STATUS, command.arguments,
                                          command.call_id, state, ledger)
            if (not result.observation.ok or result.observation.summary.get("status") not in {"accepted", "materialized"}
                    or any(result.observation.summary.get(key) != value for key, value in command.arguments.items())):
                raise PolicyViolation("engineering_candidate_write_unresolved", "The exact candidate write could not be proved from its journal.")
            return result
        source, self.source_candidate = self.source_candidate, None
        if source is None or source[0] != command.call_id or sha256(source[1].encode()).hexdigest() != command.arguments["content_sha256"]:
            raise PolicyViolation("engineering_candidate_source_missing", "The exact transient candidate source is unavailable.")
        args = {key: command.arguments[key] for key in ("workspace_id", "relative_path")}
        if state["lifecycle"].get("numerical_assignment"):
            if args.pop("workspace_id") != state["lifecycle"].get("workspace_id"):
                raise PolicyViolation("engineering_candidate_revision_changed", "The sealed write belongs to a different workspace.")
        hydrated = request.override(tool_call={**request.tool_call,
            "args": {**args, "content": source[1], MUTATION_REASON_FIELD: _WRITE_REASON}})
        result = await authorize_tool_call(hydrated, handler,
            context=self.context(state, ledger, runtime={"tool_operation_id": command.arguments["operation_id"]}),
            ledger=ledger, correlation=self.correlation, role_tools=await self.discover(ledger),
            trace_sink=self.agent.trace_sink, event_emitter=self.agent.event_emitter)
        if any(error.code == "candidate_write_failed" for error in result.observation.errors):
            raise NativeEffectUncertain()
        if result.observation.ok and any(result.observation.summary.get(key) != value for key, value in command.arguments.items()):
            raise PolicyViolation("engineering_candidate_write_mismatch", "The candidate write receipt changed identity.")
        return result

    async def submit_component(self, request, handler, command, state, ledger):
        assert isinstance(self.contract, ComponentEngineeringRequest)
        life = state["lifecycle"]
        pending = {k: v for k, v in command.arguments.items() if k != MUTATION_REASON_FIELD}
        async def invoke(name, args):
            if name == _SUBMISSION:
                hydrated = request.override(tool_call={**request.tool_call, "args": {
                    **{k: pending[k] for k in COMPONENT_SUBMISSION_MODEL_FIELDS},
                    MUTATION_REASON_FIELD: command.arguments[MUTATION_REASON_FIELD]}})
                result = await authorize_tool_call(hydrated, handler,
                    context=self.context(state, ledger, runtime={"pending_submission": pending}), ledger=ledger,
                    correlation=self.correlation, role_tools=await self.discover(ledger),
                    trace_sink=self.agent.trace_sink, event_emitter=self.agent.event_emitter)
            else:
                result = await self.host_tool(name, args, f"{command.call_id}-{name}", state, ledger)
            self.observe(result, state, ledger)
            return result.observation

        observation = await execute_pending_component(invoke, self.contract, life, pending,
            recovering=command.recovering, actor="agent:" + self.delegation.attempt_id)
        if life["admission_failed"]:
            await self.cleanup(state, ledger, command.call_id)
        return ToolOutcome(_safe_observation(observation).model_dump(mode="json"), state, ok=not life["admission_failed"])

    def observe(self, execution, state: dict[str, Any], ledger: BudgetLedger) -> ToolOutcome:
        observation = execution.observation
        name = execution.authorized_call.proposal.tool_name
        life = state["lifecycle"]
        _update_lifecycle(life, name=name, observation=observation, component=self.component)
        if isinstance(self.contract, ComponentEngineeringRequest):
            update_component_lifecycle(life, request=self.contract, name=name, observation=observation)
        fingerprints = state["loop_fingerprints"]
        fingerprint = execution.authorized_call.fingerprint
        if fingerprints.get(fingerprint, 0):
            ledger.record_revision()
        fingerprints[fingerprint] = fingerprints.get(fingerprint, 0) + 1
        refs = {item.uri: item for item in _observed_refs(state)}
        for pin in observation.evidence_refs:
            if pin.uri in refs and refs[pin.uri] != pin:
                raise ValueError("Engineering evidence pin changed during the invocation")
            refs[pin.uri] = pin
        state["evidence_refs"] = [pin.model_dump(mode="json") for pin in refs.values()]
        safe = _safe_observation(observation)
        history = _retain_observation_history([*state["observations"], safe.model_dump(mode="json")],
                                              component=self.component)
        state["observations"] = history
        self.transient = _retain_model_observations(self.transient, history, observation, safe)
        return ToolOutcome(safe.model_dump(mode="json"), state, ok=safe.ok,
                           share_interaction=(not name.startswith("coding_")
                               and execution.authorized_call.definition.side_effect.value == "read_only"))

    def validate_final(self, conclusion, state) -> None:
        if not isinstance(conclusion, SpecialistConclusion):
            raise ValueError("Engineering requires its typed conclusion")
        _validate_strategy_conclusion(conclusion, state=state["lifecycle"])
        if self.component and conclusion.status.value != "ready":
            failed = state["lifecycle"].get("admission_failed") or any(
                not observation["ok"] for observation in state["observations"]
            )
            question = conclusion.unresolved_questions and any(
                issue.code == "definition_decision_required" for issue in conclusion.blockers
            )
            capabilities = self.agent.tool_catalogue.names_for_role(self.pins.role)
            missing = any(
                issue.code == "capability_unavailable"
                and isinstance(issue.details.get("operation"), str)
                and issue.details["operation"].strip()
                and issue.details["operation"] not in capabilities | {_BUILD, _PHASE, _READY}
                for issue in conclusion.blockers
            )
            if not (failed or question or missing):
                raise PolicyViolation("engineering_work_unfinished",
                                      "Authorised implementation steps remain; no supported stopping reason was supplied.")
        observed = {item.uri: item for item in _observed_refs(state)}
        if any(observed.get(pin.uri) != pin for pin in conclusion.evidence_refs):
            raise ValueError("Engineering conclusion cites evidence outside its actual observations")

    def emit_phase(self, previous: str, current: str, ledger: BudgetLedger, reason: str) -> None:
        if previous != current:
            self.agent.event_emitter.emit_phase_change(correlation=self.correlation, role=self.pins.role.value,
                previous_phase=previous, next_phase=current, transition_sequence=max(1, ledger.usage.model_calls),
                reason=reason)

    async def cleanup(self, state, ledger, call_id):
        life = state["lifecycle"]
        if not life.get("workspace_id") or life.get("workspace_destroyed"):
            return
        result = await self.host_tool(_DESTROY, {"workspace_id": life["workspace_id"]}, f"{call_id}-cleanup",
                                      state, ledger, phase=AgentPhase.TERMINAL,
                                      reason="Release the exact disposable candidate workspace after use.")
        if not result.observation.ok:
            raise PolicyViolation("engineering_workspace_cleanup_failed", "The exact candidate workspace could not be released.")
        life["workspace_destroyed"] = True

    async def finish(self, output, config, checkpointer, budget) -> SpecialistReturn:
        role_state = output["role_state"]
        conclusion = output.get("structured_response")
        failure = output.get("failure")
        if failure is not None or conclusion is None:
            issue = PublicIssue.model_validate(failure) if failure is not None else PublicIssue(
                code="engineering_conclusion_missing", message="Engineering did not return a typed admission verdict.")
            conclusion = _failure_conclusion(issue, self.delegation, _observed_refs(role_state))
        uncertain_write = failure is not None and (output.get("pending_command") or {}).get("tool_name") == CODING_WRITE_CANDIDATE_FILE
        life = role_state["lifecycle"]
        active_workspace = life.get("workspace_id") and not life.get("workspace_destroyed")
        if not uncertain_write and (active_workspace or self.component and conclusion.status is SpecialistStatus.READY):
            result = await self.close_graph(output, conclusion, config, checkpointer, budget)
            conclusion, role_state = SpecialistConclusion.model_validate(result["conclusion"]), result["role_state"]
            usage = BudgetUsage.model_validate(result["budget_usage"])
        else:
            usage = BudgetUsage.model_validate(output["budget_usage"])
        if self.pins.role is not AgentRole.STRATEGY_ENGINEERING:
            raise ValueError("The specialist return does not match the assigned role.")
        return build_specialist_return(delegation=self.delegation, role=self.pins.role.value,
            program_id=self.pins.program_id, model_profile_id=self.pins.model_profile_id, tool_catalog_id=self.pins.tool_catalog_id,
            conclusion=conclusion, budget_used=usage, available_evidence_refs=_observed_refs(role_state))

    async def close_graph(self, output, conclusion, config, checkpointer, budget):
        # One deterministic close has its own durable allowance. It cannot route back to model work.
        issued: str | None = None
        def reserve(state: _EngineeringClosure):
            nonlocal issued
            if state["invocation_id"] != self.pins.invocation_id:
                raise ValueError("Engineering close checkpoint changed invocation")
            try:
                grant = reserve_execution("engineering_close", budget, BudgetUsage.model_validate(state["budget_usage"]),
                    BudgetUsage(tool_calls=2 if self.component else 1, mutations=1, duration_ms=3*self.transport_ms),
                    duration_limit_ms=self.delegation.reserved_duration_ms)
            except PolicyViolation as error:
                failure = _failure_conclusion(PublicIssue(code=error.code, message="Engineering close exhausted its reserved resources."),
                                              self.delegation, _observed_refs(state["role_state"]))
                return {"grant": None, "conclusion": failure.model_dump(mode="json"), "renew": False}
            issued = grant.reservation_id
            return {"grant": grant.model_dump(mode="json"), "renew": False,
                    "budget_usage": add_usage(grant.base_usage, grant.allowance).model_dump(mode="json")}

        async def close(state: _EngineeringClosure):
            if state["invocation_id"] != self.pins.invocation_id:
                raise ValueError("Engineering close checkpoint changed invocation")
            grant = ExecutionReservation.model_validate(state["grant"])
            if grant.reservation_id != issued:
                return {"grant": None, "renew": True}
            changed = {**state["role_state"], "lifecycle": dict(state["role_state"]["lifecycle"])}
            final = SpecialistConclusion.model_validate(state["conclusion"])
            ledger = BudgetLedger(budget, grant.base_usage, duration_limit_ms=self.delegation.reserved_duration_ms)
            with execution_budget_limit(add_usage(grant.base_usage, grant.allowance)):
                try:
                    await self.guard(changed)
                    if isinstance(self.contract, ComponentEngineeringRequest) and final.status is SpecialistStatus.READY:
                        work = await self.host_tool("research_get_component_work", {}, f"{grant.reservation_id}-work",
                                                    changed, ledger, phase=AgentPhase.TERMINAL)
                        if not work.observation.ok:
                            raise PolicyViolation("component_final_read_failed", "Current component work could not be verified.")
                        update_component_lifecycle(changed["lifecycle"], request=self.contract,
                                                   name="research_get_component_work", observation=work.observation)
                    await self.cleanup(changed, ledger, grant.reservation_id)
                    await self.guard(changed)
                except SessionWriterLostError:
                    raise
                except (ValueError, RuntimeError, PolicyViolation) as error:
                    code = error.code if isinstance(error, PolicyViolation) else "engineering_close_failed"
                    close_failure = _failure_conclusion(PublicIssue(code=code, message="Engineering could not verify or release its exact candidate."),
                                                        self.delegation, _observed_refs(changed))
                    final = close_failure.model_copy(update={"blockers": [*final.blockers, *close_failure.blockers]})
            return {"role_state": changed, "conclusion": final.model_dump(mode="json"), "grant": None,
                    "budget_usage": ledger.usage.model_dump(mode="json")}

        builder = StateGraph(_EngineeringClosure)
        builder.add_node("reserve_close", reserve)
        builder.add_node("close", close)
        builder.add_edge(START, "reserve_close")
        builder.add_conditional_edges("reserve_close", lambda state: "close" if state["grant"] else END)
        builder.add_conditional_edges("close", lambda state: "reserve_close" if state["renew"] else END)
        graph = builder.compile(checkpointer=checkpointer)
        config = {**config, "configurable": {"thread_id": config["configurable"]["thread_id"]+":close"}}
        initial: _EngineeringClosure = {"invocation_id": self.pins.invocation_id, "role_state": output["role_state"],
                   "conclusion": conclusion.model_dump(mode="json"), "budget_usage": output["budget_usage"]}
        if checkpointer is None:
            return await graph.ainvoke(initial, config)
        saved = await graph.aget_state(config)
        if saved.values and saved.values["invocation_id"] != self.pins.invocation_id:
            raise ValueError("Engineering close checkpoint changed invocation")
        if saved.values and not saved.next:
            return saved.values
        return await graph.ainvoke(None if saved.values else initial, config, durability="sync")


def _observed_refs(state: Mapping[str, Any]) -> list[CanonicalEvidenceRef]:
    return [CanonicalEvidenceRef.model_validate(value) for value in state["evidence_refs"]]


def _safe_observation(observation: ToolObservation) -> ToolObservation:
    safe = checkpoint_safe_observation(observation)
    summary = dict(safe.summary)
    if isinstance(attempt := summary.get("attempt"), Mapping):
        summary["attempt"] = {key: value for key, value in attempt.items() if key != "reason"}
    if isinstance(report := summary.get("implementation_validation_report"), Mapping):
        projected = {key: report[key] for key in ("validation_id", "implementation_version_id", "status", "valid") if key in report}
        if isinstance(fixture := report.get("fixture"), Mapping):
            projected["cases"] = [{key: row[key] for key in
                                   ("name", "status", "blockers", "actual", "failure_receipts", "detail_omitted")
                                   if key in row}
                                  for row in fixture.get("case_results", []) if isinstance(row, Mapping)]
        projected.update({key: report[key] for key in ("blockers", "detail_omitted") if key in report})
        summary["implementation_validation_report"] = projected
    return safe.model_copy(update={"summary": summary,
                                   "errors": [PublicIssue(code=e.code, message="The bounded operation failed.") for e in safe.errors],
                                   "warnings": [PublicIssue(code=e.code, message="The bounded operation issued a warning.") for e in safe.warnings]})


def _model_observation(actual: ToolObservation, safe: ToolObservation) -> ToolObservation:
    summary = dict(safe.summary)
    if isinstance(actual.summary.get("content"), str):
        summary["bounded_file_text"] = actual.summary["content"]
    implementation = actual.summary.get("implementation")
    if isinstance(implementation, Mapping) and isinstance(implementation.get("source_code"), str):
        summary["bounded_implementation_source"] = {
            key: implementation[key] for key in ("implementation_uri", "source_hash", "source_code")
            if key in implementation
        }
    check = actual.summary.get("check")
    if isinstance(check, Mapping):
        summary["bounded_check_output"] = {name: text for name in ("stdout", "stderr")
                                           if isinstance(text := check.get(name), str)}
        summary["bounded_check_output"] = list(summary["bounded_check_output"].values())
    return safe.model_copy(update={"summary": summary})


def _retain_model_observations(
    previous: Mapping[str, ToolObservation],
    history: Sequence[Mapping[str, Any]],
    actual: ToolObservation,
    safe: ToolObservation,
) -> dict[str, ToolObservation]:
    """Retain useful reads and checks until a candidate mutation makes them stale."""
    available = dict(previous)
    if actual.ok and actual.tool_name in _CANDIDATE_CHANGES:
        available = {call_id: item for call_id, item in available.items() if item.tool_name == _REPOSITORY_READ}
    if ((actual.tool_name == _REPOSITORY_READ and actual.ok)
            or actual.tool_name in {"coding_read_candidate_file", "coding_run_check"}
            or (actual.ok and actual.tool_name == "research_get_implementation"
                and isinstance(actual.summary.get("implementation", {}).get("source_code"), str))):
        if actual.tool_name != _REPOSITORY_READ:
            available = {call_id: item for call_id, item in available.items() if item.tool_name != actual.tool_name}
        available[actual.call_id] = _model_observation(actual, safe)
    retained: dict[str, ToolObservation] = {}
    retained_paths: set[str] = set()
    retained_bytes = 0
    for observation in reversed(history[-_MODEL_OBSERVATION_COUNT:]):
        item = available.get(observation["call_id"])
        if item is None:
            continue
        path = item.summary.get("relative_path") if item.tool_name == _REPOSITORY_READ else None
        if isinstance(path, str) and path in retained_paths:
            continue
        size = len(item.model_dump_json().encode())
        if retained_bytes + size > _MODEL_CONTEXT_BYTES:
            continue
        retained[item.call_id] = item
        retained_bytes += size
        if isinstance(path, str):
            retained_paths.add(path)
    return retained


_REQUIRED_COMPONENT_READS = frozenset({"research_get_component_brief", "research_get_component_work",
                                       "research_get_component_attempt"})


def _required_observation_ids(observations: Sequence[Mapping[str, Any]]) -> set[str]:
    """Retain the latest exact meaning, authority and current actionable observation."""
    required = {observations[-1]["call_id"]} if observations else set()
    seen = set()
    for item in reversed(observations):
        name = item["tool_name"]
        if name in _REQUIRED_COMPONENT_READS and name not in seen and item["ok"]:
            required.add(item["call_id"])
            seen.add(name)
    return required


def _retain_observation_history(history: list[dict[str, Any]], *, component: bool) -> list[dict[str, Any]]:
    """Keep exact component prerequisites in durable state across bounded working history."""
    required = _required_observation_ids(history) if component else {history[-1]["call_id"]}
    retained = [item for item in history if item["call_id"] in required]
    if len(json.dumps(retained).encode()) > 64_000:
        raise PolicyViolation("engineering_required_context_exceeded", "Required meaning and current evidence exceed retained context capacity.")
    for item in reversed(history):
        if item["call_id"] in required:
            continue
        if len(retained) < 16 and len(json.dumps([*retained, item]).encode()) <= 64_000:
            retained.append(item)
    retained_ids = {item["call_id"] for item in retained}
    return [item for item in history if item["call_id"] in retained_ids]


def _fit_model_observations(
    public: Mapping[str, Any], observations: list[dict[str, Any]], *, component: bool,
) -> list[dict[str, Any]]:
    """Fit optional history around complete required meaning instead of dropping it."""
    required = _required_observation_ids(observations) if component else set()
    selected = [item for item in observations if item["call_id"] in required]

    def fits(items: list[dict[str, Any]]) -> bool:
        return len(json.dumps({**public, "observations": items}).encode()) < _MODEL_CONTEXT_BYTES

    if not fits(selected):
        raise PolicyViolation("engineering_required_context_exceeded", "Required meaning, authority and current work exceed model context capacity.")
    for item in reversed(observations):
        if item["call_id"] not in required and fits([*selected, item]):
            selected.append(item)
    selected_ids = {item["call_id"] for item in selected}
    return [item for item in observations if item["call_id"] in selected_ids]


def _failure_conclusion(issue: PublicIssue, delegation: SpecialistDelegation,
                        observed: list[CanonicalEvidenceRef]) -> SpecialistConclusion:
    blocked = issue.code in {"engineering_check_unobserved", "engineering_candidate_write_unresolved"}
    return SpecialistConclusion(status=SpecialistStatus.BLOCKED if blocked else SpecialistStatus.FAILED,
        unresolved_questions=[delegation.task.question],
        findings=["Engineering did not reach a verified admission verdict."], blockers=[issue],
        evidence_refs=observed[-24:])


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

def _model_observations(
    observations: list[ToolObservation],
    transient: Mapping[str, ToolObservation],
    *,
    component: bool = False,
    phase: AgentPhase = AgentPhase.INVESTIGATE,
) -> list[dict[str, Any]]:
    """Keep meaning visible and release older source after writing or packaging.

    The latest observation remains complete in this process, so an explicit
    candidate reread or failed check can still inform the next decision. Older
    admission observations use their source-free checkpoint projections.
    """
    recent = observations[-_MODEL_OBSERVATION_COUNT:]
    if component:
        candidate_change = max((index for index, item in enumerate(observations)
                                if item.ok and item.tool_name in _CANDIDATE_CHANGES), default=-1)
        required = _required_observation_ids([item.model_dump(mode="json") for item in observations])
        recent_ids = required | {item.call_id for item in recent}
        recent = [item for index, item in enumerate(observations) if item.call_id in recent_ids
                  and (index > candidate_change or item.tool_name not in _CANDIDATE_CONTEXT)]
        while len(recent) > _MODEL_OBSERVATION_COUNT:
            removable = next((item for item in recent if item.call_id not in required), None)
            if removable is None:
                break
            recent.remove(removable)
    projected = []
    written = any(item.ok and (
        (item.tool_name == CODING_WRITE_CANDIDATE_FILE and item.summary.get("content_bytes", 0) > 0)
        or (item.tool_name == CODING_GET_CANDIDATE_WRITE_STATUS
            and item.summary.get("content_sha256") != sha256(b"").hexdigest())
    ) for item in observations)
    for observation in recent:
        compact = (component and phase is AgentPhase.ADMIT and observation is not observations[-1]
                   and observation.tool_name not in {"coding_read_candidate_file", "coding_run_check", "research_get_implementation"})
        compact = compact or (component and written and observation.tool_name == _REPOSITORY_READ
                              and observation is not observations[-1])
        selected = observation if compact else transient.get(observation.call_id, observation)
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
    program_id: str,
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
        program_id=program_id,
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
    decision: str,
    state: dict[str, Any],
) -> AgentPhase:
    """Validate catalogue evidence before accepting reuse/adapt/author."""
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

def _next_strategy_phase(
    current: AgentPhase,
    proposed: str | None,
    *,
    state: dict[str, Any],
    contract: StrategyBuildContract | ComponentEngineeringRequest,
    ledger: BudgetLedger | None,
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
        if ledger is not None:
            ledger.record_revision()
        if isinstance(contract, ComponentEngineeringRequest):
            if state["remaining_attempts"] < 1:
                raise PolicyViolation("component_authoring_exhausted", "human source-check budget is exhausted")
            state.update(repair_predecessor=state.get("checked_implementation"),
                         submission_operation_key=component_operation_key(delegation, repair_count),
                         component_authority_verified=False, component_disposition=None,
                         checked_implementation=None, checked_report=None, check_handoff=None, candidate_files={})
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
    name: str,
    observation: ToolObservation,
    component: bool,
) -> None:
    """Project accepted MCP observations into bounded lifecycle facts."""
    summary = observation.summary
    if component and observation.ok and name in _CANDIDATE_CHANGES:
        state.update(checks_passed=[], package_id=None, package_source_hash=None, check_handoff=None)
        if name in {CODING_WRITE_CANDIDATE_FILE, CODING_GET_CANDIDATE_WRITE_STATUS}:
            state["candidate_files"] = {**state.get("candidate_files", {}),
                                        summary["relative_path"]: summary["content_sha256"]}
        else:
            state["candidate_files"] = {}
    if name == "research_search_implementations" and observation.ok:
        # A later filtered search cannot erase candidates found by the required
        # full-kind search and release the comparison requirement.
        if not component or not state.get("catalogue_searched"):
            state["catalogue_result_count"] = _optional_integer(summary.get("result_count"))
            rows = summary.get("implementations", [])
            if component and state["catalogue_result_count"] == 1 and len(rows) == 1:
                state["single_candidate_uri"] = rows[0].get("implementation_uri")
        state["catalogue_searched"] = True
    elif name == "research_compare_implementation" and observation.ok:
        state["comparison_completed"] = True
        state["direct_reuse_eligible"] = bool(summary.get("direct_reuse_eligible"))
    elif name == "coding_create_workspace" and observation.ok:
        workspace = _mapping(summary.get("workspace"))
        state["workspace_id"] = str(workspace.get("workspace_id") or "")
        state["workspace_destroyed"] = False
        if component and workspace.get("implementation_seed"):
            state["candidate_files"] = {"implementation.py": workspace["implementation_seed"]}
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
