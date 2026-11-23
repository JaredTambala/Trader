"""Native Coordinator lifecycle fixtures with real MCP and canonical artifacts.

Only the model and, where explicit, specialist responses are scripted. The
Supervisor still runs the real graph, verifies exact evidence through MCP, and
commits receipts through the existing immutable artifact service.
"""

from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from mcp.shared.memory import create_connected_server_and_client_session

from trader_agents import (
    AgentEventEmitter, AgentRole, AgenticResearchRuntime, ResearchCoordinator,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.observability.tracing import NoOpTraceSink
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.foundation import InMemoryResearchArtifactStore, ResearchArtifactStore
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final
from tests.trader_agents.support.runtime_contracts import _session


class _UnexpectedSpecialist:
    async def run(self, **_):
        raise AssertionError("the clarification session should not execute a specialist")


@dataclass
class CoordinatorTools:
    """Record actual SDK calls and optionally interrupt a committed reply."""

    artifacts: ResearchArtifactStore = field(default_factory=InMemoryResearchArtifactStore)
    after_decision: Callable[[Mapping[str, Any]], None] | None = None
    decision_payloads: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)

    @asynccontextmanager
    async def connect(self):
        """Open one real SDK connection with the supplied canonical store."""
        server = create_server(
            load_local_environment("env.template"), research_artifact_store_provider=lambda: self.artifacts,
        )
        async with create_connected_server_and_client_session(server, read_timeout_seconds=timedelta(seconds=30)) as session:
            sdk_call = session.call_tool

            async def observe(name, arguments=None, **kwargs):
                self.tool_calls.append(name)
                result = await sdk_call(name, arguments, **kwargs)
                if name == "research_record_agent_decision":
                    receipt = dict(arguments["receipt"])
                    self.decision_payloads.append(receipt)
                    if self.after_decision and result.structuredContent["ok"]:
                        self.after_decision(receipt)
                return result

            session.call_tool = observe
            yield McpSessionBinding(session, AgentRole.RESEARCH_COORDINATOR, 30)

    @asynccontextmanager
    async def runtime(self, session, steps, *, checkpointer=None, trace_sink=None, emitter=None, data=None, strategy=None):
        """Borrow the real graph and inject explicit provider and specialist choices."""
        catalogue = first_slice_tool_catalogue()
        programs = first_slice_programs(model_profile_id=session.model_profile_id)
        profiles = development_model_profiles()
        model = ScriptedChatModel(model_name=profiles.get(session.model_profile_id).model, steps=list(steps))
        traces = NoOpTraceSink() if trace_sink is None else trace_sink
        events = AgentEventEmitter() if emitter is None else emitter
        saver = InMemorySaver() if checkpointer is None else checkpointer
        async with self.connect() as binding:
            coordinator = ResearchCoordinator(
                model=model, mcp_binding=binding, data_agent=data or _UnexpectedSpecialist(),
                strategy_agent=strategy or _UnexpectedSpecialist(), tool_catalogue=catalogue,
                programs=programs, model_profiles=profiles, trace_sink=traces, event_emitter=events,
            )
            yield AgenticResearchRuntime(
                coordinator=coordinator, checkpointer=saver, tool_catalogue=catalogue,
                programs=programs, model_profiles=profiles, trace_sink=traces, event_emitter=events,
            )


def clarification_steps():
    """Supply native agenda and review choices for one missing material rule."""
    return (
        native_final("StrategyResearchAgenda", {
            "objective_summary": "A material strategy rule is unspecified.",
            "material_ambiguities": ["Define the missing material rule."], "tasks": [],
        }),
        native_final("CoordinatorDecision", {
            "action": "ask_operator", "summary": "The session requires operator clarification.",
            "reviewed_delegation_ids": [], "cited_evidence_refs": [],
            "criteria_applied": ["do not invent material semantics"], "affected_task_ids": [],
            "operator_question": "Provide or decline the missing material rule.",
            "permitted_next_actions": ["answer or cancel"],
        }),
    )


def lifecycle_session(session_id):
    """Fund review and one admitted schema correction for the selected profile."""
    return _session(session_id=session_id, max_tokens=180_000)
