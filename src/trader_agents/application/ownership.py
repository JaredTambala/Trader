"""Reuse the existing checkpoint writer across complete application operations."""

import asyncio
from contextlib import asynccontextmanager
from weakref import WeakKeyDictionary

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from trader_agents.checkpointing.postgres import SessionPostgresSaver


_memory_locks: WeakKeyDictionary = WeakKeyDictionary()


@asynccontextmanager
async def hold_execution_writer(checkpointer, identity):
    """Fence setup, graph execution and publication with one existing session writer.

    Production uses the non-reconnecting Postgres writer. Offline in-memory
    collaborators serialize only within their saver and running event loop.
    """
    if isinstance(checkpointer, AsyncPostgresSaver):
        if not isinstance(checkpointer, SessionPostgresSaver):
            raise ValueError("execution requires the existing session-writer-aware Postgres saver")
        async with checkpointer.session_writer(identity):
            yield
        return
    loop = asyncio.get_running_loop()
    loops = _memory_locks.setdefault(checkpointer, WeakKeyDictionary())
    locks = loops.setdefault(loop, {})
    async with locks.setdefault(identity, asyncio.Lock()):
        yield
