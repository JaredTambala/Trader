"""Native strategy planning and evidence judgment for the Supervisor."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NoReturn

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from trader_agents.contracts.domain import AgentRole, BudgetUsage, CoordinatorDecision, PublicIssue, StrategyResearchAgenda
from trader_agents.contracts.inputs import composite_data_scope_from_session
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_agents.mcp.runtime import load_role_tools
from trader_agents.model_runtime.middleware import AgentLifecycle, ModelTurn, ResearchAgentMiddleware
from trader_agents.model_runtime.supervisor_harness import create_supervisor_agent
from trader_agents.model_runtime.native_state import AgentInvocationPins, initial_agent_state
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.model_runtime.providers import capture_model_response
from trader_agents.observability.emitter import AgentEventEmitter
from trader_research.foundation import stable_research_id
from trader_research.governance import ResearchSession


@dataclass(frozen=True)
class SupervisorJudgment[Final: BaseModel]:
    """Validated strategy agenda and additional usage charged to its caller."""

    output: Final
    budget_used: BudgetUsage


async def propose_coordinator_agenda(
    *,
    model: BaseChatModel,
    mcp_binding: McpSessionBinding,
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
) -> SupervisorJudgment[StrategyResearchAgenda]:
    """Judge the exact strategy agenda without executing specialist tools.

    The native model grant covers actual MCP capability discovery and one
    typed agenda choice. The agenda is subject to the same deterministic
    scope and decomposition rules used by the Supervisor. Charge measured or
    conservative usage to the supplied ledger before reporting success or failure.
    """
    from .coordinator import _coordinator_authority_facts, _public_session, _validate_first_slice_agenda

    if session.purpose != "strategy_research":
        raise ValueError("strategy agenda invocation requires strategy_research purpose")
    if (
        program.role is not AgentRole.RESEARCH_COORDINATOR
        or mcp_binding.role is not AgentRole.RESEARCH_COORDINATOR
        or program.program_id not in session.agent_program_ids
        or session.model_profile_id != profile.profile_id
        or session.tool_catalog_id != catalogue.catalogue_id
        or ledger.budget != session.budget
    ):
        raise ValueError("strategy agenda invocation does not match its admitted session and role")
    data_scope = composite_data_scope_from_session(session)
    responsibilities = responsibilities_for(session.purpose)
    public_context = {
        "session": _public_session(session),
        "authority_facts": _coordinator_authority_facts(session, catalogue=catalogue),
        "allowed_responsibilities": [item.to_dict() for item in responsibilities],
        "prior_agenda": dict(prior_agenda or {}),
        "accepted_specialist_returns": list(accepted_specialist_returns),
        "operator_response": dict(operator_response or {}),
        "scope_contracts": {
            "data_scope": data_scope.model_dump(mode="json"),
            "implementation_specification_present": session.implementation_specification is not None,
        },
    }
    def validate_final(final: BaseModel, _state: Mapping[str, Any]) -> None:
        if not isinstance(final, StrategyResearchAgenda):
            raise ValueError("Supervisor requires a typed strategy agenda")
        try:
            _validate_first_slice_agenda(final, data_scope=data_scope)
        except ValueError:
            raise PolicyViolation(
                "coordinator_agenda_rejected", "The Supervisor agenda violated its task or scope requirements.",
            ) from None

    return await judge_coordinator_evidence(
        model=model, mcp_binding=mcp_binding, program=program, profile=profile,
        session=session, catalogue=catalogue, ledger=ledger, branch_id=branch_id,
        operation="strategy_agenda", public_context=public_context,
        final_schema=StrategyResearchAgenda, validate_final=validate_final,
        event_emitter=event_emitter,
    )


async def judge_coordinator_evidence[Final: BaseModel](
    *, model: BaseChatModel, mcp_binding: McpSessionBinding, program: AgentProgram,
    profile: ModelProfile, session: ResearchSession, catalogue: ToolCatalogue,
    ledger: BudgetLedger, branch_id: str, operation: str,
    public_context: Mapping[str, Any], final_schema: type[Final],
    validate_final: Callable[[BaseModel, Mapping[str, Any]], None],
    event_emitter: AgentEventEmitter | None = None,
) -> SupervisorJudgment[Final]:
    """Run one native planning or review decision under the caller's grant.

    The surrounding durable node reserves this complete judgment before calling.
    Capability discovery is real MCP; executable tools are absent. Native
    structured output and role validation decide whether the result is admissible.
    Measured and conservative failed usage is merged before returning or raising.
    """
    from .coordinator import _correlation

    if operation not in {"strategy_agenda", "strategy_review"} or session.purpose != "strategy_research":
        raise ValueError("Supervisor strategy judgment requires an admitted strategy operation")
    if (program.role is not AgentRole.RESEARCH_COORDINATOR
            or mcp_binding.role is not AgentRole.RESEARCH_COORDINATOR
            or program.program_id not in session.agent_program_ids
            or session.model_profile_id != profile.profile_id
            or session.tool_catalog_id != catalogue.catalogue_id or ledger.budget != session.budget):
        raise ValueError("Supervisor judgment does not match its admitted session and role")
    expected_schema = StrategyResearchAgenda if operation == "strategy_agenda" else CoordinatorDecision
    if final_schema is not expected_schema:
        raise ValueError("Supervisor judgment schema does not match its operation")
    instruction = program.instruction_for(operation)
    pins = AgentInvocationPins(
        session_id=session.session_id,
        session_digest=session.session_digest,
        invocation_id=stable_research_id(operation, {
            "session_id": session.session_id, "branch_id": branch_id, "context": public_context,
        }),
        role=AgentRole.RESEARCH_COORDINATOR,
        program_id=program.program_id,
        program_digest=program.program_digest,
        model_profile_id=profile.profile_id,
        model_profile_digest=profile.profile_digest,
        tool_catalog_id=catalogue.catalogue_id,
    )
    correlation = _correlation(
        session=session, branch_id=branch_id, program_id=program.program_id, tool_catalog_id=catalogue.catalogue_id,
    )

    async def prepare(_state: Mapping[str, Any], admitted: BudgetLedger) -> ModelTurn:
        discovered = await load_role_tools(mcp_binding, catalogue=catalogue, ledger=admitted)
        capabilities = discovered.specialist_capabilities(
            purpose=session.purpose, approval_policy=session.approval_policy,
        )
        return ModelTurn(
            public_context={**public_context, "specialist_capabilities": list(capabilities)},
            instruction=instruction,
        )

    async def guard(state: Mapping[str, Any]) -> None:
        if state:
            raise ValueError("isolated Supervisor judgment requires no mutable role state")

    middleware = ResearchAgentMiddleware(
        pins=pins, profile=profile, program=program, budget=ledger.budget,
        duration_limit_ms=ledger.usage.duration_ms + ledger.remaining_duration_ms,
        model_support_duration_ms=round(mcp_binding.read_timeout_seconds * 1_000),
        lifecycle=AgentLifecycle(
            prepare_model=prepare, guard=guard, validate_final=validate_final, seal_tool=_deny_tool,
            execute_tool=_deny_tool_execution, tool_allowance=_deny_tool,
        ),
        capture_model_response=capture_model_response, correlation=correlation, event_emitter=event_emitter,
    )
    agent = create_supervisor_agent(
        model=model, tools=(), final_schema=final_schema, middleware=middleware,
        checkpointer=None, name=operation,
    )
    original_usage = ledger.usage
    state = await agent.ainvoke(initial_agent_state(pins, {}, usage=original_usage))
    current_usage = BudgetUsage.model_validate(state["budget_usage"])
    previous = original_usage.model_dump()
    used = BudgetUsage(**{field: value - previous[field] for field, value in current_usage.model_dump().items()})
    ledger.merge(used)
    if (failure := state.get("failure")) is not None:
        issue = PublicIssue.model_validate(failure)
        raise PolicyViolation(issue.code, issue.message)
    result = state.get("structured_response")
    if not isinstance(result, final_schema):
        raise PolicyViolation("coordinator_judgment_unavailable", "The Supervisor produced no admitted strategy judgment.")
    return SupervisorJudgment(output=result, budget_used=used)


def _deny_tool(*_args: object) -> NoReturn:
    raise PolicyViolation("agenda_tool_denied", "Strategy agenda judgment cannot execute a research tool.")


async def _deny_tool_execution(*args: object) -> NoReturn:
    _deny_tool(*args)
