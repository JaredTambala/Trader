"""Durable pending component commands reopen through a fresh graph and saver.

Subject: New Engineering invocation/pending-command checkpoint shapes and recovery.
Level: Integration against guarded disposable PostgreSQL with actual writer ownership.
Collaborators: Real canonical meaning/grant, real LangGraph saver and fresh graph;
    static model outputs and explicit retained MCP source-outcome double.
Guarantees: Exact command/authority survives reopen, source is absent, a changed
    invocation is rejected and no acknowledged source operation is dispatched twice.
Non-goals: Real model judgment and worker admission; the separate managed graph
    integration checks actual MCP/worker evidence, and Research checks durable artifacts.
"""

from uuid import uuid4

import anyio
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_agents import StaticJsonLlmClient, StrategyEngineeringAgent, StructuredModelRunner, open_postgres_checkpointer
from trader_agents.checkpointing import specialist_thread_config
from trader_agents.specialists.component_engineering import ComponentSubmissionUncertain
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_agents.specialists.support.component_engineering import (
    ComponentClient, conclusion, construction, context, investigation,
)
from tests.trader_agents.specialists.test_component_engineering import agent_run


pytestmark = pytest.mark.postgres


@pytest.fixture
def component_checkpoint_dsn(development_postgres_settings):
    """Confine checkpoint tables to one verified disposable development schema."""
    schema = "component_checkpoint_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            yield make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_pending_component_command_recovers_with_fresh_postgres_saver(component_checkpoint_dsn):
    """Fresh writer ownership reopens exact pending source state and rejects a changed work request."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, lose_reply=True)
    choices = [*investigation(request), {"action": "choose_build", "public_rationale": "Author the accepted meaning.",
        "build_decision": "author"}, *construction(request, delegation, 1)]
    first = StrategyEngineeringAgent(StructuredModelRunner(StaticJsonLlmClient(choices)), client, catalogue)
    second = StrategyEngineeringAgent(StructuredModelRunner(StaticJsonLlmClient([conclusion(client)])), client, catalogue)

    async def run():
        async with open_postgres_checkpointer(dsn=component_checkpoint_dsn, setup=True) as saver:
            async with saver.session_writer(session.session_id):
                with pytest.raises(ComponentSubmissionUncertain):
                    await agent_run(first, session, delegation, request, checkpointer=saver)
        async with open_postgres_checkpointer(dsn=component_checkpoint_dsn) as saver:
            async with saver.session_writer(session.session_id):
                config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
                retained = await saver.aget_tuple(config)
                lifecycle = retained.checkpoint["channel_values"]["lifecycle"]
                assert lifecycle["pending_submission"]["candidate_package_id"] == "package-1"
                assert lifecycle["pending_submission"]["definition_ref"] == request.pins.definition_ref.to_dict()
                assert "candidate_source_1" not in str(retained.checkpoint)
                with pytest.raises(ValueError, match="differs from its retained invocation"):
                    await agent_run(second, session, delegation,
                        request.model_copy(update={"authorization_receipt_id": "different-grant"}), checkpointer=saver)
                return await agent_run(second, session, delegation, request, checkpointer=saver)

    result = anyio.run(run)
    assert result.status.value == "ready", result.blockers
    assert client.submissions == 1 and client.calls[-1][0] == "coding_destroy_workspace"
