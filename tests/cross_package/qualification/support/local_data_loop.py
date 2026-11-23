"""Real isolated storage and SDK channels for a local Supervisor/Data proof.

The fixture seeds labelled synthetic bars only. It supplies no agenda, tool
choice, specialist finding, canonical snapshot or model answer. This is a
development qualification composition, not a frozen release environment.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any
from uuid import uuid4

from mcp.shared.memory import create_connected_server_and_client_session
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.event_store import PostgresEventStore
from trader_agents import (
    AgentRole,
    ResearchCoordinator,
    DataResearchAgent,
    StrategyEngineeringAgent,
)
from trader_agents import (
    AgenticResearchRuntime,
    AgentEventEmitter,
    StructuredModelRunner,
    first_slice_tool_catalogue,
)
from trader_agents.mcp.client import (
    McpToolClient,
    McpToolDescription,
    SessionMcpToolClient,
)
from trader_agents.model_runtime.profiles import (
    AgentProgramRegistry,
    ModelProfileRegistry,
)
from langgraph.checkpoint.base import BaseCheckpointSaver
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.governance import ResearchSession
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.support.development_postgres import (
    assert_selected_development_connection,
)
from tests.trader_agents.application_runtime.support.agentic_fixture import (
    seed_initial_market_data,
)
from tests.trader_agents.contracts_state.support.agentic_scenarios import (
    build_agentic_scenario_sessions,
    load_agentic_scenario_inputs,
)


@dataclass
class DataLoopFixture:
    """Owned stores and public call observations for one disposable scenario.

    Attributes:
        dsn: Private connection configuration; never part of public evidence.
        session: Actual typed research boundary with an implementation
            specification, not a fabricated implementation reference.
        tool_calls: Role/name observations, without raw tool payloads.
    """

    dsn: str = field(repr=False)
    session: ResearchSession
    events: PostgresEventStore = field(repr=False)
    artifacts: PostgresResearchArtifactStore = field(repr=False)
    schema: str
    tool_calls: list[tuple[str, str]] = field(default_factory=list)
    artifact_reads: list[tuple[str, str]] = field(default_factory=list)
    before_tool: Callable[[str, Mapping[str, Any]], Awaitable[None]] | None = field(
        default=None, repr=False
    )


def data_session(*, profile_id: str, revision: str) -> ResearchSession:
    """Declare a complete synthetic Data-only objective under a real scenario.

    The strategy specification remains solely to satisfy the explicit strategy
    session entry contract. The objective requests no implementation work.
    """
    original = build_agentic_scenario_sessions(
        "exact_reuse",
        repetition=1,
        freeze_revision=revision,
        execution_namespace="campaign",
    )[0]
    return replace(
        original,
        model_profile_id=profile_id,
        objective=(
            "Assess whether every item in the approved BTC/USD and ETH/USD "
            "hourly Data scope is ready for later research. Return only exact "
            "dataset-manifest and quality evidence; implementation work is "
            "outside this request."
        ),
        success_definition=(
            "Conclude only with canonical manifest and quality evidence for "
            "the complete approved Data scope; no implementation evidence is requested."
        ),
    )


@contextmanager
def provision_data_loop(
    settings: Mapping[str, Any], session: ResearchSession
) -> Iterator[DataLoopFixture]:
    """Seed synthetic bars and isolate canonical evidence in an owned schema.

    The development server guard runs before creating or dropping anything.
    No ordinary operator database credentials or unowned schemas are accepted.
    Core storage owns public-schema relations, so the caller must select a
    disposable database dedicated to this fixture and stop it after the run.
    Canonical evidence and checkpoints use a fresh schema on every invocation.
    """
    schema = "local_data_loop_" + uuid4().hex
    with psycopg.connect(**settings, autocommit=True) as admin:
        assert_selected_development_connection(admin)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        events = artifacts = None
        try:
            dsn = make_conninfo(**settings, options=f"-c search_path={schema}")
            events = PostgresEventStore(dsn=make_conninfo(**settings))
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            seed_initial_market_data(
                events, load_agentic_scenario_inputs()["exact_reuse"], [session]
            )
            assert artifacts.list_artifacts() == ()
            yield DataLoopFixture(dsn, session, events, artifacts, schema)
        finally:
            if artifacts is not None:
                artifacts.close()
            if events is not None:
                events.close()
            assert_selected_development_connection(admin)
            admin.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


@asynccontextmanager
async def open_data_channel(
    fixture: DataLoopFixture, role: AgentRole
) -> AsyncIterator[McpToolClient]:
    """Carry ordinary initialized MCP requests to the actual registered tools."""
    environment = replace(
        load_local_environment("env.template"),
        allow_data_loading=False,
        allow_symbol_provider_discovery=False,
        allow_coding_workspace=False,
        allow_backtests=False,
        allow_optimization=False,
        allow_external_research_writes=False,
        allow_broker_mutation=False,
        allow_raw_sql=False,
    )
    server = create_server(
        environment,
        event_store_provider=lambda: fixture.events,
        research_artifact_store_provider=lambda: fixture.artifacts,
    )
    async with create_connected_server_and_client_session(
        server,
        read_timeout_seconds=timedelta(seconds=180),
    ) as session:
        client = SessionMcpToolClient(session, read_timeout_seconds=180)

        class RecordedClient:
            read_timeout_seconds = client.read_timeout_seconds

            async def list_tools(self) -> tuple[McpToolDescription, ...]:
                """Return genuine server schemas without altering capability choices."""
                return tuple(await client.list_tools())

            async def call_tool(
                self, name: str, arguments: Mapping[str, Any]
            ) -> Mapping[str, Any]:
                """Record only the public role/name, then execute the actual SDK call."""
                fixture.tool_calls.append((role.value, name))
                if name == "research_read_artifact":
                    fixture.artifact_reads.append(
                        (role.value, str(arguments["artifact_ref"]))
                    )
                if fixture.before_tool is not None:
                    await fixture.before_tool(name, arguments)
                return await client.call_tool(name, arguments)

        yield RecordedClient()


def compose_data_runtime(
    *,
    coordinator_client: McpToolClient,
    data_client: McpToolClient,
    strategy_client: McpToolClient,
    model_runner: StructuredModelRunner,
    programs: AgentProgramRegistry,
    profiles: ModelProfileRegistry,
    checkpointer: BaseCheckpointSaver[Any],
    emitter: AgentEventEmitter,
) -> AgenticResearchRuntime:
    """Wire the production graphs; every model and tool choice remains genuine."""
    catalogue = first_slice_tool_catalogue()
    coordinator = ResearchCoordinator(
        model_runner=model_runner,
        mcp_client=coordinator_client,
        data_agent=DataResearchAgent(
            model_runner=model_runner,
            mcp_client=data_client,
            tool_catalogue=catalogue,
            event_emitter=emitter,
        ),
        strategy_agent=StrategyEngineeringAgent(
            model_runner=model_runner,
            mcp_client=strategy_client,
            tool_catalogue=catalogue,
            event_emitter=emitter,
        ),
        tool_catalogue=catalogue,
        programs=programs,
        model_profiles=profiles,
        event_emitter=emitter,
    )
    return AgenticResearchRuntime(
        coordinator=coordinator,
        checkpointer=checkpointer,
        tool_catalogue=catalogue,
        programs=programs,
        model_profiles=profiles,
        event_emitter=emitter,
    )
