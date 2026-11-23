"""Separate-process fixture for real Postgres session-writer qualification.

Real runtime graphs and checkpoint SQL use scripted native models and SDK MCP.
Accepted calls are appended to SQL without uniqueness constraints. This exposes
duplicate dispatch rather than concealing it with fixture idempotency.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session
from tests.trader_agents.support.native_model import ScriptedChatModel
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from pydantic import Field
from tests.trader_agents.application_runtime.test_session_lifecycle_qualification import (
    _cancellation,
    _interruption,
    _response,
)
from trader_agents import OperatorInterrupt, open_postgres_checkpointer
from trader_agents.checkpointing.session_writer import current_session_writer


class HeldModel(ScriptedChatModel):
    """Suspend one native provider call after its durable reservation commits."""

    runtime: Any = Field(exclude=True)
    research_session: Any = Field(exclude=True)
    waited: bool = False

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        """Expose the lock backend and wait before returning the scripted result."""
        if not self.waited:
            self.waited = True
            graph = self.runtime.coordinator.build_graph(
                session=self.research_session, checkpointer=self.runtime.checkpointer)
            config = {"configurable": {"thread_id": f"agent-session:{self.research_session.session_id}:coordinator"}}
            async with asyncio.timeout(10):
                while True:
                    snapshot = await graph.aget_state(config)
                    if snapshot.values.get("evidence_refs"):
                        break
            await barrier()
        return await super()._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)


async def barrier() -> None:
    """Synchronize processes without a timing-dependent race or arbitrary sleep."""
    writer = current_session_writer()
    assert writer is not None
    print(json.dumps({"held": True, "backend_pid": writer.saver.conn.info.backend_pid}), flush=True)
    await asyncio.to_thread(sys.stdin.readline)


async def run() -> dict[str, Any]:
    """Run one genuine lifecycle operation or probe an explicitly obsolete context."""
    session_id, operation = sys.argv[1:]
    dsn = os.environ["TRADER_AGENTS_CHECKPOINT_DSN"]
    artifacts = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
    session = lifecycle_session(session_id)
    tools = CoordinatorTools(artifacts=artifacts)
    try:
        async with open_postgres_checkpointer(dsn=dsn) as saver, tools.runtime(
                session, clarification_steps(), checkpointer=saver) as runtime:
            sdk = runtime.coordinator.mcp_binding.session
            original_call = sdk.call_tool

            async def record(name, arguments=None, **kwargs):
                result = await original_call(name, arguments, **kwargs)
                if result.structuredContent.get("ok"):
                    with psycopg.connect(dsn, autocommit=True) as connection:
                        connection.execute(
                            "INSERT INTO writer_test_calls (session_id, tool, payload) VALUES (%s,%s,%s)",
                            (session_id, name, Jsonb(dict(arguments or {}))))
                return result

            sdk.call_tool = record
            if operation == "hold":
                model = runtime.coordinator.model
                runtime.coordinator.model = HeldModel(model_name=model.model_name, steps=model.steps,
                    runtime=runtime, research_session=session)
            try:
                if operation == "obsolete":
                    return await obsolete_probes(runtime, session, saver)
                if operation == "inspect":
                    return {"status": (await runtime.inspect(session))["status"]}
                if operation in {"start", "hold"}:
                    result = await runtime.start(session)
                elif operation == "resume":
                    result = await runtime.resume(session, _response(session.operator_id))
                elif operation == "interrupt":
                    result = await runtime.interrupt(session, _interruption(session.operator_id))
                elif operation == "cancel":
                    result = await runtime.cancel(session, _cancellation(session.operator_id))
                else:
                    raise AssertionError(operation)
                return {"status": "awaiting_operator" if isinstance(result, OperatorInterrupt) else result.status}
            except RuntimeError as exc:
                return {"error": type(exc).__name__, "message": str(exc)}
    finally:
        artifacts.close()


async def obsolete_probes(runtime, session, saver) -> dict[str, Any]:
    """Try real cancellation MCP and checkpoint writes after backend replacement."""
    failures = []
    try:
        async with saver.session_writer(session.session_id):
            graph = runtime.coordinator.build_graph(session=session, checkpointer=saver)
            config = {"configurable": {"thread_id": f"agent-session:{session.session_id}:coordinator"}}
            snapshot = await graph.aget_state(config)
            await barrier()
            try:
                await runtime.coordinator.cancel_state(
                    session=session,
                    state=snapshot.values,
                    cancellation=_cancellation(session.operator_id),
                    record_receipt=True,
                )
            except RuntimeError as exc:
                failures.append(type(exc).__name__)
            try:
                await graph.aupdate_state(config, {"status": "running"}, as_node="commit_decision")
            except RuntimeError as exc:
                failures.append(type(exc).__name__)
    except RuntimeError as exc:
        failures.append(type(exc).__name__)
    return {"fenced": failures}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run())), flush=True)
