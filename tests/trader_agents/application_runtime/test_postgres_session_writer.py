"""Cross-process ownership of research-session checkpoint writers.

Subject: Runtime start/resume/interrupt/cancel process exclusion and stale fencing.
Level: PostgreSQL integration with independent operating-system processes.
Collaborators: Real runtime graphs, PG advisory locks and LangGraph savers;
scripted native models and actual SDK MCP, recording accepted calls in real SQL.
Guarantees: Competing commands cannot advance one session, unrelated sessions
progress, dead writers release ownership, and a live obsolete process cannot
write checkpoints or dispatch further tools after its backend is terminated.
Non-goals: Exactly-once remote effects already in flight, actual provider/model
qualification, Console command leasing, or canonical research-store admission.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
import select
import subprocess
import sys
from uuid import uuid4

import anyio
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_agents import open_postgres_checkpointer


pytestmark = pytest.mark.postgres
_PROCESS = "tests.trader_agents.application_runtime.support.session_writer_process"


@pytest.fixture
def writer_dsn(development_postgres_settings) -> Iterator[str]:
    """Isolate all checkpoints and accepted-call evidence in a disposable schema."""
    schema = f"writer_{uuid4().hex}"
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    dsn = make_conninfo(**development_postgres_settings, options=f"-csearch_path={schema}")

    async def setup() -> None:
        from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
        artifacts = PostgresResearchArtifactStore(dsn=dsn)
        artifacts.close()
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass

    try:
        anyio.run(setup)
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute(
                "CREATE TABLE writer_test_calls (session_id text, tool text, payload jsonb)"
            )
        yield dsn
    finally:
        with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _run(dsn: str, session_id: str, operation: str) -> dict:
    child = subprocess.run(
        [sys.executable, "-m", _PROCESS, session_id, operation],
        env={**os.environ, "TRADER_AGENTS_CHECKPOINT_DSN": dsn},
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(child.stdout)


@contextmanager
def _held(dsn: str, session_id: str, operation: str = "hold"):
    child = subprocess.Popen(
        [sys.executable, "-m", _PROCESS, session_id, operation],
        env={**os.environ, "TRADER_AGENTS_CHECKPOINT_DSN": dsn},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert select.select([child.stdout], [], [], 30)[0], "child did not reach checkpoint barrier"
        line = child.stdout.readline()
        assert line, child.stderr.read()
        message = json.loads(line)
        assert message["held"]
        yield child, message["backend_pid"]
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=10)


def _release(child) -> dict:
    output, errors = child.communicate(input="continue\n", timeout=30)
    assert child.returncode == 0, errors
    return json.loads(output)


def _counts(dsn: str, session_id: str) -> dict[str, int]:
    with psycopg.connect(dsn) as connection:
        return dict(connection.execute(
            "SELECT tool, count(*) FROM writer_test_calls WHERE session_id=%s GROUP BY tool",
            (session_id,),
        ).fetchall())


def test_competing_lifecycle_processes_cannot_advance_one_session(writer_dsn) -> None:
    """All mutation commands reject a held writer while other sessions progress."""
    session_id = f"writer-contention-{uuid4().hex}"
    with _held(writer_dsn, session_id) as (child, _):
        assert _run(writer_dsn, session_id, "inspect")["status"] == "running"
        for operation in ("start", "resume", "interrupt", "cancel"):
            result = _run(writer_dsn, session_id, operation)
            assert result["error"] == "SessionWriterBusyError"
        assert _counts(writer_dsn, session_id) == {"research_create_agent_session": 1}
        # A different first search-path schema must not create a second lock
        # namespace when both connections resolve the same checkpoint table.
        shadow_schema = f"shadow_{uuid4().hex}"
        with psycopg.connect(writer_dsn, autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(shadow_schema)))
            actual_schema = connection.execute("SELECT current_schema()").fetchone()[0]
            try:
                alternate_dsn = make_conninfo(
                    writer_dsn, options=f"-csearch_path={shadow_schema},{actual_schema}"
                )
                assert _run(alternate_dsn, session_id, "start")["error"] == "SessionWriterBusyError"
            finally:
                connection.execute(sql.SQL("DROP SCHEMA {}").format(sql.Identifier(shadow_schema)))
        independent = f"independent-{uuid4().hex}"
        assert _run(writer_dsn, independent, "start")["status"] == "awaiting_operator"
        assert _run(writer_dsn, independent, "cancel")["status"] == "cancelled"
        assert _release(child)["status"] == "awaiting_operator"
    assert _run(writer_dsn, session_id, "cancel")["status"] == "cancelled"
    expected = {"research_create_agent_session": 1, "research_record_agent_decision": 2}
    assert _counts(writer_dsn, session_id) == expected
    assert _run(writer_dsn, session_id, "start")["status"] == "cancelled"
    assert _run(writer_dsn, session_id, "cancel")["status"] == "cancelled"
    assert _counts(writer_dsn, session_id) == expected


def test_crashed_writer_releases_backend_and_recovers_without_recreating_session(writer_dsn) -> None:
    """A killed process releases ownership and recovery uses its last checkpoint."""
    session_id = f"writer-crash-{uuid4().hex}"
    with _held(writer_dsn, session_id) as (child, _):
        child.kill()
        child.wait(timeout=10)
    assert _run(writer_dsn, session_id, "start")["status"] == "awaiting_operator"
    assert _run(writer_dsn, session_id, "cancel")["status"] == "cancelled"
    assert _counts(writer_dsn, session_id) == {
        "research_create_agent_session": 1, "research_record_agent_decision": 2,
    }


def test_live_obsolete_process_cannot_write_or_dispatch_after_backend_recovery(writer_dsn) -> None:
    """Loss of the actual lock backend fences a still-running obsolete process."""
    session_id = f"writer-obsolete-{uuid4().hex}"
    assert _run(writer_dsn, session_id, "start")["status"] == "awaiting_operator"
    with _held(writer_dsn, session_id, "obsolete") as (child, backend_pid):
        with psycopg.connect(writer_dsn, autocommit=True) as connection:
            assert connection.execute("SELECT pg_terminate_backend(%s)", (backend_pid,)).fetchone()[0]
        assert _run(writer_dsn, session_id, "cancel")["status"] == "cancelled"
        assert _release(child) == {"fenced": ["SessionWriterLostError"] * 3}
    assert _run(writer_dsn, session_id, "start")["status"] == "cancelled"
    assert _counts(writer_dsn, session_id) == {
        "research_create_agent_session": 1, "research_record_agent_decision": 2,
    }


def test_runtime_stopped_in_model_cannot_resume_after_writer_backend_loss(writer_dsn) -> None:
    """A delayed model result cannot advance the checkpoint after another owner recovers."""
    session_id = f"writer-delayed-model-{uuid4().hex}"
    with _held(writer_dsn, session_id) as (child, backend_pid):
        with psycopg.connect(writer_dsn, autocommit=True) as connection:
            assert connection.execute("SELECT pg_terminate_backend(%s)", (backend_pid,)).fetchone()[0]
        assert _run(writer_dsn, session_id, "start")["status"] == "awaiting_operator"
        assert _run(writer_dsn, session_id, "cancel")["status"] == "cancelled"
        assert _release(child)["error"] == "SessionWriterLostError"
    assert _run(writer_dsn, session_id, "start")["status"] == "cancelled"
    assert _counts(writer_dsn, session_id) == {
        "research_create_agent_session": 1, "research_record_agent_decision": 2,
    }


def test_runtime_rejects_an_unfenced_postgres_saver(writer_dsn) -> None:
    """A raw third-party saver cannot silently bypass runtime process ownership."""
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session

    async def run() -> None:
        async with AsyncPostgresSaver.from_conn_string(writer_dsn) as saver:
            session = lifecycle_session(f"writer-unguarded-{uuid4().hex}")
            tools = CoordinatorTools()
            async with tools.runtime(session, clarification_steps(), checkpointer=saver) as runtime:
                with pytest.raises(RuntimeError, match="requires open_postgres_checkpointer"):
                    await runtime.start(session)
                assert tools.decision_payloads == []
                assert runtime.coordinator.model.requests == []

    anyio.run(run)
