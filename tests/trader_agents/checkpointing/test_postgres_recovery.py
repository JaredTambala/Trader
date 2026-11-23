"""PostgreSQL integration tests for fresh-process-equivalent Agent recovery.

Subject: Agent checkpoint durability and idempotent Data and Coordinator continuation across independent connections.
Level: PostgreSQL adapter integration.
Collaborators: Real LangGraph PostgreSQL savers with scripted models. Data uses
    actual MCP and a canonical Postgres journal with controlled provider input.
Guarantees: Accepted loading and checkpointed coordinator decisions survive
    connection replacement without duplicate mutation.
Non-goals: Live models, network providers, operating-system process crashes or scale."""

from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4
import anyio
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest
from trader_agents import OperatorCancellation, open_postgres_checkpointer
from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from trader_agents import specialist_thread_config
from trader_agents.model_runtime.middleware import NativeEffectUncertain
from trader_research.data import DataEnsureLoadedPolicy
from trader_research.foundation import ResearchArtifactStoreError
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.native_data import (
    INVENTORY, LOAD, QUALITY, SNAPSHOT, conclusion, data_agent, data_request, dry_run, execute_load,
    inventory, phase, quality, seed_bars, snapshot,
)


@pytest.fixture
def checkpoint_dsn(development_postgres_settings):
    """Create one private checkpoint schema only on the verified disposable server."""
    schema = "recovery_checkpoint_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        assert_selected_development_connection(connection)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            yield make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@asynccontextmanager
async def _checkpoint_writer(dsn, session_id, *, setup=False):
    """Hold the ordinary production writer while exercising a graph directly."""
    async with open_postgres_checkpointer(dsn=dsn, setup=setup) as saver:
        async with saver.session_writer(session_id):
            yield saver


class _InterruptedTerminalStore:
    """Fail terminal receipt persistence once while retaining the prepared operation."""

    def __init__(self, artifacts):
        self.artifacts = artifacts

    def save_artifact(self, **kwargs):
        """Persist normally except at the selected terminal receipt boundary."""
        if kwargs["artifact_type"] == "data_load_evidence":
            raise ResearchArtifactStoreError("controlled lost terminal receipt")
        return self.artifacts.save_artifact(**kwargs)

    def save_immutable_artifact(self, record):
        """Keep the production atomic preparation before the injected failure."""
        return self.artifacts.save_immutable_artifact(record)

    def load_artifact_record(self, artifact_type, artifact_id):
        """Resolve the exact durable record through the real artifact store."""
        return self.artifacts.load_artifact_record(artifact_type, artifact_id)


@pytest.mark.postgres
@pytest.mark.parametrize("outcome", ["terminal", "prepared", "exhausted"])
def test_data_specialist_recovers_across_fresh_postgres_connections(checkpoint_dsn, tmp_path, outcome):
    """Recover the identical operation with its journal or stop under the original grant."""
    dsn = checkpoint_dsn
    payload = data_request(loading=True)
    session_id = payload["session"].session_id
    if outcome == "exhausted":
        payload["delegation"] = payload["delegation"].model_copy(update={"reserved_tool_calls": 4})
    config = specialist_thread_config(session_id=session_id, delegation_id=payload["delegation"].delegation_id)
    events = DuckDBEventStore(str(tmp_path / "recovery.duckdb"))
    provider = []
    calls, recovered_calls = [], []
    first_steps = [inventory(), quality(), phase("remediate"), dry_run(), execute_load]
    after_recovery = {
        "terminal": [inventory("after-inventory"), quality("after-quality"), phase("review"), snapshot(), conclusion("ready")],
        "prepared": [], "exhausted": [],
    }[outcome]

    def load(request, event_store):
        provider.append(request.operation_id)
        if outcome != "prepared":
            seed_bars(event_store)
        return {"rows_loaded": 0 if outcome == "prepared" else 6}

    def lose_ack(name, arguments, envelope):
        if name == LOAD and arguments["dry_run"] is False:
            assert envelope["ok"] is (outcome != "prepared")
            raise TimeoutError("controlled missing acknowledgement")

    policy = DataEnsureLoadedPolicy(allow_data_loading=True, backfill_runner=load, backfill_cost_per_request=.5)

    async def exercise():
        first_artifacts = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=True)
        try:
            write_store = _InterruptedTerminalStore(first_artifacts) if outcome == "prepared" else first_artifacts
            async with _checkpoint_writer(dsn, session_id, setup=True) as first_saver:
                with pytest.raises(BaseExceptionGroup) as caught:
                    async with data_agent(events, write_store, payload, first_steps, calls,
                                          policy=policy, after_call=lose_ack) as (agent, model):
                        await agent.run(**payload, checkpointer=first_saver)
                assert caught.value.subgroup(NativeEffectUncertain) is not None
                assert len(model.requests) == len(first_steps)
                saved = (await first_saver.aget_tuple(config)).checkpoint["channel_values"]
                assert saved["pending_command"]["tool_name"] == LOAD
                assert saved["budget_reservation"]["allowance"]["tool_calls"] == 1
                encoded = repr(saved)
                assert "controlled missing acknowledgement" not in encoded
                assert "research.data.load" not in encoded
        finally:
            first_artifacts.close()

        second_artifacts = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
        try:
            async with _checkpoint_writer(dsn, session_id) as second_saver:
                async with data_agent(events, second_artifacts, payload, after_recovery, recovered_calls,
                                      policy=policy) as (agent, model):
                    result = await agent.run(**payload, checkpointer=second_saver)
                    assert len(model.requests) == len(after_recovery)
            second_artifacts.load_artifact_record("data_load_operation", provider[0])
            if outcome != "prepared":
                second_artifacts.load_artifact_record("data_load_evidence", provider[0])

            terminal_calls = []
            async with _checkpoint_writer(dsn, session_id) as final_saver:
                async with data_agent(events, second_artifacts, payload, [], terminal_calls,
                                      policy=policy) as (agent, model):
                    assert await agent.run(**payload, checkpointer=final_saver) == result
                    assert not model.requests and not terminal_calls
            return result
        finally:
            second_artifacts.close()

    try:
        result = anyio.run(exercise)
    finally:
        events.close()
    assert [name for name, _, _ in calls] == [INVENTORY, QUALITY, LOAD, LOAD]
    operation, = provider
    assert calls[-1][1]["operation_id"] == operation
    if outcome != "exhausted":
        assert recovered_calls[0][1]["operation_id"] == operation
    if outcome == "terminal":
        assert result.status.value == "ready", result.blockers
        assert [name for name, _, _ in recovered_calls] == [LOAD, INVENTORY, QUALITY, SNAPSHOT]
        assert recovered_calls[0][2]["data"]["load_result"]["idempotent_replay"] is True
    elif outcome == "prepared":
        assert result.status.value == "blocked"
        assert [name for name, _, _ in recovered_calls] == [LOAD]
        assert result.blockers[0].code == "data_load_reconciliation_required"
    else:
        assert result.status.value == "blocked"
        assert not recovered_calls
        assert result.blockers[0].code == "execution_budget_exhausted"
    assert result.budget_used.tool_calls <= payload["delegation"].reserved_tool_calls


@pytest.mark.postgres
@pytest.mark.parametrize("cancel", [False, True], ids=["clarification", "terminal_cancellation"])
def test_coordinator_recovers_checkpointed_decision_across_postgres_connections(checkpoint_dsn, cancel) -> None:
    """Reopen the committed exact receipt through fresh native SDK and Postgres connections."""
    dsn = checkpoint_dsn
    session = lifecycle_session(f"session-pg-coordinator-{uuid4().hex}")
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    tools = CoordinatorTools(artifacts=artifacts)
    status = "cancelled" if cancel else "awaiting_operator"
    command = OperatorCancellation(operator_id=session.operator_id, reason="Stop with the original receipt.")
    lost = False

    def lose_reply(receipt):
        nonlocal lost
        if not lost and receipt["status"] == status:
            lost = True
            raise asyncio.CancelledError()

    async def exercise():
        tools.after_decision = lose_reply
        async with (
            open_postgres_checkpointer(dsn=dsn, setup=True) as saver,
            tools.runtime(session, clarification_steps(), checkpointer=saver) as runtime,
        ):
            if cancel:
                assert (await runtime.start(session)).kind == "operator_clarification_required"
                with pytest.raises(asyncio.CancelledError):
                    await runtime.cancel(session, command)
            else:
                with pytest.raises(asyncio.CancelledError):
                    await runtime.start(session)
            assert len(runtime.coordinator.model.requests) == 2
        async with (
            open_postgres_checkpointer(dsn=dsn, setup=False) as saver,
            tools.runtime(session, (), checkpointer=saver) as recovered,
        ):
            if cancel:
                stopped = await recovered.cancel(session, command)
                assert stopped.status == "cancelled" and stopped.decision_receipt_ref
                assert await recovered.start(session) == stopped
            else:
                assert (await recovered.start(session)).kind == "operator_clarification_required"
            assert not recovered.coordinator.model.requests

    try:
        anyio.run(exercise)
        assert len(artifacts.list_artifacts(artifact_type="agent_decision_receipt")) == (2 if cancel else 1)
    finally:
        artifacts.close()
    first, replayed = [item for item in tools.decision_payloads if item["status"] == status]
    assert first == replayed
