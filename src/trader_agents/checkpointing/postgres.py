"""Postgres adapter for LangGraph operational checkpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
import os

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncCursor, InterfaceError, OperationalError
from psycopg.rows import DictRow

from .session_writer import (
    SessionWriter,
    SessionWriterLostError,
    current_session_writer,
    postgres_session_writer,
)


CHECKPOINT_DSN_ENV = "TRADER_AGENTS_CHECKPOINT_DSN"


class CheckpointConfigurationError(ValueError):
    """Raised when the operational checkpointer is not configured safely."""


def checkpoint_dsn_from_env(
    environ: Mapping[str, str] | None = None,
) -> str:
    """Load the explicit checkpoint DSN without falling back to artifact storage."""
    values = os.environ if environ is None else environ
    dsn = str(values.get(CHECKPOINT_DSN_ENV) or "").strip()
    if not dsn:
        raise CheckpointConfigurationError(
            f"{CHECKPOINT_DSN_ENV} is required for Postgres agent checkpoints"
        )
    return dsn


class SessionPostgresSaver(AsyncPostgresSaver):
    """Route runtime checkpoints through the connection that owns its session lock.

    Read-only inspection and standalone component tests use the base connection.
    During a runtime invocation every SQL cursor, including specialist writes,
    belongs to the non-reconnecting writer backend inherited through ContextVar.
    """

    writer_dsn: str

    def session_writer(self, session_id: str) -> AbstractAsyncContextManager[SessionWriter]:
        """Acquire exclusive process ownership for one runtime invocation."""
        return postgres_session_writer(dsn=self.writer_dsn, owner=self, session_id=session_id)

    @asynccontextmanager
    async def _cursor(self, *, pipeline: bool = False) -> AsyncIterator[AsyncCursor[DictRow]]:
        writer = current_session_writer()
        if writer is None:
            async with super()._cursor(pipeline=pipeline) as cursor:
                yield cursor
            return
        if writer.owner is not self:
            raise SessionWriterLostError("checkpoint store does not match session writer")
        await writer.check()
        try:
            async with writer.saver._cursor(pipeline=pipeline) as cursor:
                yield cursor
        except (InterfaceError, OperationalError) as exc:
            writer.active = False
            raise SessionWriterLostError(
                "research session checkpoint connection was lost; inspect before recovery"
            ) from exc


@asynccontextmanager
async def open_postgres_checkpointer(
    *,
    dsn: str | None = None,
    environ: Mapping[str, str] | None = None,
    setup: bool = False,
) -> AsyncIterator[SessionPostgresSaver]:
    """Open a LangGraph Postgres saver with runtime session-writer ownership.

    Args:
        dsn: Explicit Postgres connection string. When omitted, the dedicated
            checkpoint environment variable is required.
        environ: Optional environment mapping used only when `dsn` is omitted.
        setup: Whether to run the checkpointer's idempotent schema migrations.

    Yields:
        Connected asynchronous Postgres checkpointer. Runtime invocations use
        separate non-reconnecting writer connections; inspection uses the base
        connection. Database schema migration is unchanged.
    """
    resolved_dsn = str(dsn or "").strip() or checkpoint_dsn_from_env(environ)
    async with SessionPostgresSaver.from_conn_string(resolved_dsn) as saver:
        assert isinstance(saver, SessionPostgresSaver)
        saver.writer_dsn = resolved_dsn
        if setup:
            await saver.setup()
        yield saver


def checkpoint_runtime_summary(
    environ: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Return credential-free operational checkpointer configuration."""
    values = os.environ if environ is None else environ
    return {
        "backend": "postgres",
        "configured": bool(str(values.get(CHECKPOINT_DSN_ENV) or "").strip()),
        "persistent": True,
        "canonical_research_evidence": False,
    }
