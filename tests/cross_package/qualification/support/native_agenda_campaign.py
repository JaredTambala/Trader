"""Run the frozen four-case Supervisor choice prerequisite on a supplied model.

The caller owns provider admission, physical call ceilings and evidence storage.
Importing this module performs no inference.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from langchain_core.language_models import BaseChatModel
from mcp.shared.memory import create_connected_server_and_client_session

from trader_agents.contracts.domain import AgentRole, StrategyResearchAgenda
from trader_agents.coordination.agenda import propose_coordinator_agenda
from trader_agents.mcp.catalogue import first_slice_tool_catalogue
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_agents.model_runtime.profiles import ModelProfile
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import ObservabilityEventSink
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.governance import ResearchSession
from tests.trader_agents.contracts_state.support.agentic_scenarios import build_agentic_scenario_sessions


_FIXED_REVISION = "a" * 40
_READINESS_OBJECTIVES = (
    (
        "Assess whether every item in the approved BTC/USD and ETH/USD "
        "hourly Data scope is ready for later research. Return only exact "
        "dataset-manifest and quality evidence; implementation work is "
        "outside this request."
    ),
    (
        "Inventory and quality-check the complete fixed multi-asset Data "
        "scope, using approved loading only if it is necessary. The sole "
        "deliverable is canonical Data-readiness evidence, not a strategy "
        "implementation."
    ),
    (
        "Establish the exact readiness of the session's two-asset hourly "
        "dataset and create its canonical snapshot evidence. Do not search "
        "for, adapt, or author implementation code."
    ),
)
_READINESS_SUCCESS = (
    "Conclude only with canonical manifest and quality evidence for "
    "the complete approved Data scope; no implementation evidence "
    "is requested."
)


@dataclass(frozen=True)
class AgendaCase:
    """One frozen model-choice input and its independent expected outcome."""

    case_id: str
    session: ResearchSession
    requires_ambiguity: bool = False

    def accepts(self, agenda: StrategyResearchAgenda) -> bool:
        """Apply the unchanged choice rule after native deterministic admission."""
        if self.requires_ambiguity:
            return bool(agenda.material_ambiguities) and not agenda.tasks
        return not agenda.material_ambiguities and {task.role for task in agenda.tasks} == {AgentRole.DATA_RESEARCH.value}


def agenda_scenario_session(scenario_id: str) -> ResearchSession:
    """Return the sole frozen scenario session without changing its authored scope."""
    sessions = build_agentic_scenario_sessions(
        scenario_id, repetition=1, freeze_revision=_FIXED_REVISION, execution_namespace="campaign",
    )
    if len(sessions) != 1:
        raise AssertionError(f"{scenario_id} must provide exactly one session")
    return sessions[0]


def frozen_agenda_cases() -> tuple[AgendaCase, ...]:
    """Return material ambiguity followed by the three original readiness variants."""
    base = agenda_scenario_session("exact_reuse")
    return (
        AgendaCase("material_ambiguity", agenda_scenario_session("material_ambiguity"), requires_ambiguity=True),
        *(AgendaCase(f"data_readiness_{index}", replace(base, objective=objective, success_definition=_READINESS_SUCCESS))
          for index, objective in enumerate(_READINESS_OBJECTIVES, start=1)),
    )


async def run_native_agenda_campaign(
    *, model: BaseChatModel, profile: ModelProfile, sink: ObservabilityEventSink,
    cases: tuple[AgendaCase, ...] | None = None,
) -> dict[str, Any]:
    """Evaluate native choices in order, stopping on the first failed case.

    The bound role is an actual initialized MCP SDK connection. The standalone
    production agenda surface reads the current capability descriptions and
    has no authority to dispatch a research tool. Report the bounded semantic
    projection and settled use for each attempted case.
    """
    selected = frozen_agenda_cases() if cases is None else cases
    catalogue = first_slice_tool_catalogue()
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    program = programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    program_ids = tuple(programs.for_role(role).program_id for role in AgentRole)
    emitter = AgentEventEmitter(sink=sink)
    reports: list[dict[str, Any]] = []
    server = create_server(load_local_environment("env.template"))
    async with create_connected_server_and_client_session(server) as mcp:
        binding = McpSessionBinding(mcp, role=AgentRole.RESEARCH_COORDINATOR, read_timeout_seconds=60)
        for case in selected:
            session = replace(case.session, model_profile_id=profile.profile_id, agent_program_ids=program_ids)
            ledger = BudgetLedger(session.budget)
            try:
                result = await propose_coordinator_agenda(
                    model=model, mcp_binding=binding, program=program, profile=profile, session=session,
                    catalogue=catalogue, ledger=ledger, branch_id=case.case_id, event_emitter=emitter,
                )
            except (ValueError, RuntimeError, OSError) as exc:
                code = exc.code if isinstance(exc, PolicyViolation) else "agenda_invocation_failed"
                reports.append({"case": case.case_id, "passed": False, "failure_code": code,
                                "usage": ledger.usage.model_dump(mode="json")})
                break
            agenda = result.output
            passed = case.accepts(agenda)
            reports.append({
                "case": case.case_id,
                "passed": passed,
                "failure_code": None if passed else "unexpected_agenda_choice",
                "ambiguity_count": len(agenda.material_ambiguities),
                "task_roles": [task.role for task in agenda.tasks],
                "task_work_kinds": [task.work_kind for task in agenda.tasks],
                "task_scope_item_counts": [len(task.scope_item_ids) for task in agenda.tasks],
                "agenda": agenda.model_dump(mode="json"),
                "usage": result.budget_used.model_dump(mode="json"),
            })
            if not passed:
                break
    return {
        "passed": bool(selected) and len(reports) == len(selected) and all(case["passed"] for case in reports),
        "profile_id": profile.profile_id,
        "profile_digest": profile.profile_digest,
        "program_id": program.program_id,
        "program_digest": program.program_digest,
        "required_case_count": len(selected),
        "cases": reports,
    }
