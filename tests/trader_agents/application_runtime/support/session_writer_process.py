"""Separate-process fixture for real Postgres session-writer qualification.

Real runtime graphs and checkpoint SQL use static models and an MCP double whose
accepted calls are appended to SQL without uniqueness constraints. This exposes
duplicate dispatch rather than concealing it with fixture idempotency.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import replace
import json
import os
import sys
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from tests.trader_agents.application_runtime.test_interrupt import _runtime
from tests.trader_agents.application_runtime.test_session_lifecycle_qualification import (
    _cancellation,
    _interruption,
    _response,
)
from trader_agents import OperatorInterrupt, open_postgres_checkpointer
from trader_agents.checkpointing.session_writer import current_session_writer


class RecordedMcpClient:
    """Append every accepted test mutation to SQL, with no deduplication."""

    read_timeout_seconds = 60.0

    def __init__(self, client: Any, dsn: str, session_id: str) -> None:
        self.client = client
        self.dsn = dsn
        self.session_id = session_id

    async def list_tools(self):
        """Retain the deterministic fixture's real role catalogue."""
        return await self.client.list_tools()

    async def call_tool(self, name: str, arguments: Mapping[str, Any]):
        """Record every accepted call for cross-process count assertions."""
        result = await self.client.call_tool(name, arguments)
        with psycopg.connect(self.dsn, autocommit=True) as connection:
            connection.execute(
                "INSERT INTO writer_test_calls (session_id, tool, payload) VALUES (%s,%s,%s)",
                (self.session_id, name, Jsonb(dict(arguments))),
            )
        return result


class HeldModel:
    """Suspend a real runtime invocation after its initial checkpoint commits."""

    def __init__(self, client: Any, runtime: Any, session: Any) -> None:
        self.client = client
        self.runtime = runtime
        self.session = session
        self.waited = False

    async def complete_json(self, request):
        """Expose the owning backend, then wait for explicit parent release."""
        if not self.waited:
            self.waited = True
            graph = self.runtime.coordinator.build_graph(
                session=self.session, checkpointer=self.runtime.checkpointer
            )
            config = {"configurable": {"thread_id": f"agent-session:{self.session.session_id}:coordinator"}}
            # LangGraph saves asynchronously; prove the preceding node has
            # actually committed before advertising a recoverable crash point.
            async with asyncio.timeout(10):
                while True:
                    snapshot = await graph.aget_state(config)
                    if snapshot.values.get("evidence_refs"):
                        break
            await barrier()
        return await self.client.complete_json(request)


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
    async with open_postgres_checkpointer(dsn=dsn) as saver:
        runtime, session = _runtime(session_id)
        runtime.checkpointer = saver
        runtime.coordinator.mcp_client = RecordedMcpClient(
            runtime.coordinator.mcp_client, dsn, session_id
        )
        if operation == "hold":
            runtime.coordinator.model_runner = replace(
                runtime.coordinator.model_runner,
                client=HeldModel(runtime.coordinator.model_runner.client, runtime, session),
            )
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
