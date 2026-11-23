"""Durable Methods pending meaning survives a fresh PostgreSQL writer.

Subject: The Methods operational checkpoint and immutable replay boundary.
Level: Integration with guarded disposable PostgreSQL.
Collaborators: Real PostgreSQL saver/writer and actual scoped MCP/formal services;
scripted model choices and an explicit process interruption after a committed write.
Guarantees: Exact pending content, usage and pins survive connection replacement;
recovery returns retained meaning without a new model-authored proposal.
Non-goals: Real model judgment or canonical artifact durability, which is covered
by Methodology's separate PostgreSQL tests.
"""

from uuid import uuid4

import anyio
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_agents import open_postgres_checkpointer
from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.methods import MethodsRequest
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_agents.specialists.support.methods import authoring, result, run, setup
from tests.trader_agents.specialists.test_methods_recovery import ProcessInterrupted


pytestmark = pytest.mark.postgres


@pytest.fixture
def methods_checkpoint_dsn(development_postgres_settings):
    """Confine all checkpoint tables to this verified disposable development schema."""
    schema = "methods_checkpoint_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            yield make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_methods_semantic_replay_survives_fresh_postgres_writer(methods_checkpoint_dsn):
    """A new writer resolves an actually committed proposal using the exact persisted command."""
    ctx = setup()
    # Fund recovery within the original grant after the first dispatch reservation remains charged.
    request = MethodsRequest.model_validate({**ctx[3].model_dump(mode="json"),
        "budget": {**ctx[3].budget.model_dump(mode="json"), "max_duration_seconds": 300}})
    ctx = (*ctx[:3], request, ctx[4])
    def crash(name):
        if name == "research_define_component":
            raise ProcessInterrupted()
    ctx[4].after_call = crash
    async def exercise():
        async with open_postgres_checkpointer(dsn=methods_checkpoint_dsn, setup=True) as saver:
            async with saver.session_writer(ctx[2].session_id):
                with pytest.raises(ProcessInterrupted):
                    await run(ctx, authoring(request), checkpointer=saver)
        ctx[4].after_call = None
        async with open_postgres_checkpointer(dsn=methods_checkpoint_dsn) as saver:
            async with saver.session_writer(ctx[2].session_id):
                config = specialist_thread_config(session_id=ctx[2].session_id,
                    delegation_id=request.delegation.delegation_id)
                retained = await saver.aget(config)
                pending = retained["channel_values"]["pending_command"]
                assert pending["tool_name"] == ctx[4].calls[0][0]
                assert {key: value for key, value in pending["arguments"].items()
                        if key != MUTATION_REASON_FIELD} == ctx[4].calls[0][1]
                outcome, script = await run(ctx, [*authoring(request)[1:], result()], checkpointer=saver)
                assert outcome.status.value == "partial", outcome
                assert len(script.requests) == 3 and outcome.budget_used.tool_calls == 4
                assert 60_000 <= outcome.budget_used.duration_ms <= 300_000
                assert ctx[4].results[0]["artifacts"] == ctx[4].results[1]["artifacts"]
                replay, empty = await run(ctx, [], checkpointer=saver)
                assert replay == outcome and not empty.requests
    anyio.run(exercise)
