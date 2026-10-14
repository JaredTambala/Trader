"""Process-safe runtime ownership tied to a live PostgreSQL checkpoint connection.

A writer never reconnects or takes over an expired lease. PostgreSQL releases its
session advisory lock when the owning backend ends; the old connection and every
checkpoint write using it are then unusable. Already dispatched remote mutations
remain subject to their owning service's operation journal and reconciliation.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
import psycopg


class SessionWriterBusyError(RuntimeError):
    """Another process owns this session; inspect it before retrying a command."""


class SessionWriterLostError(RuntimeError):
    """This invocation lost ownership and must never reconnect or continue."""


@dataclass
class SessionWriter:
    """One invocation's irrevocable ownership and its checkpoint SQL connection.

    Attributes:
        owner: Adapter identity whose operations may use this connection.
        session_id: Exact session covered by the advisory lock.
        saver: Non-reconnecting saver sharing the lock's database backend.
        active: Irrevocably false after connection loss or context exit.
    """

    owner: object
    session_id: str
    saver: AsyncPostgresSaver
    active: bool = True

    async def check(self) -> None:
        """Fail closed after context exit or loss of the owning database backend."""
        if not self.active:
            raise SessionWriterLostError("research session writer ownership was lost")
        try:
            async with self.saver._cursor() as cursor:
                await cursor.execute("SELECT 1")
        except psycopg.Error as exc:
            self.active = False
            raise SessionWriterLostError(
                "research session writer connection was lost; inspect before recovery"
            ) from exc
        if not self.active:
            raise SessionWriterLostError("research session writer ownership was lost")


_current_writer: ContextVar[SessionWriter | None] = ContextVar(
    "research_session_writer", default=None
)


def current_session_writer() -> SessionWriter | None:
    """Return ownership inherited by graph and specialist tasks, if any."""
    return _current_writer.get()


async def check_session_writer(session_id: str | None = None) -> None:
    """Fence subsequent tool admission and returned evidence after ownership loss.

    Standalone components and offline in-memory runtimes have no durable writer.
    A PostgreSQL application-runtime invocation always installs this context.
    """
    writer = _current_writer.get()
    if writer is not None:
        if session_id is not None and writer.session_id != session_id:
            raise SessionWriterLostError("tool session does not match writer ownership")
        await writer.check()


@asynccontextmanager
async def postgres_session_writer(
    *, dsn: str, owner: object, session_id: str
) -> AsyncIterator[SessionWriter]:
    """Acquire a non-expiring, fail-fast lock and release it by closing its backend.

    The resolved checkpoint table and session identify the lock within the database.
    The dedicated saver also executes all checkpoint SQL for this invocation;
    a replacement writer cannot make the old saver usable again.
    """
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        async with saver._cursor() as cursor:
            await cursor.execute("SELECT 'checkpoints'::regclass::oid AS relation_id")
            row = await cursor.fetchone()
            if row is None:
                raise SessionWriterLostError("checkpoint relation identity is unavailable")
            namespace = str(row["relation_id"])
            key = int.from_bytes(
                hashlib.sha256(
                    f"trader:session-writer:{namespace}:{session_id}".encode()
                ).digest()[:8],
                byteorder="big",
                signed=True,
            )
            await cursor.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (key,))
            row = await cursor.fetchone()
            if row is None or not row["acquired"]:
                raise SessionWriterBusyError(
                    "research session already has an active process writer; inspect before retrying"
                )
        writer = SessionWriter(owner=owner, session_id=session_id, saver=saver)
        token = _current_writer.set(writer)
        try:
            yield writer
            await writer.check()
        finally:
            writer.active = False
            _current_writer.reset(token)
