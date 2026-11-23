"""Run synchronous canonical services on a borrowed asynchronous pool transaction.

The worker thread never owns the connection or its lifetime. Every database call
returns to the owning event loop, and cancellation drains that thread before the
outer transaction can roll back or return its connection to the pool.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar

import anyio

T = TypeVar("T")


async def run_transaction_service(operation: Callable[[], T]) -> T:
    """Await a complete synchronous operation, including after caller cancellation.

    AnyIO cancellation is shielded by its worker option. The explicit task also
    protects against native asyncio cancellation, so transaction cleanup cannot
    race a still-running database call. Cancellation is re-raised after drain;
    the caller's outer transaction therefore rolls back before releasing its slot.
    """
    worker = asyncio.create_task(anyio.to_thread.run_sync(operation, abandon_on_cancel=False))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        while not worker.done():
            try:
                await asyncio.shield(worker)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not worker.cancelled():
            worker.exception()
        raise


class SynchronousCursorBridge:
    """Expose only cursor operations consumed by the canonical synchronous adapters."""

    def __init__(self, cursor: Any) -> None:
        """Retain the caller-owned async cursor without moving its execution thread."""
        self._cursor = cursor

    def __enter__(self) -> SynchronousCursorBridge:
        """Enter the underlying async cursor on its owning loop."""
        anyio.from_thread.run(self._cursor.__aenter__)
        return self

    def __exit__(self, kind: Any, value: Any, traceback: Any) -> bool | None:
        """Close the cursor before leaving its synchronous scope."""
        return anyio.from_thread.run(self._cursor.__aexit__, kind, value, traceback)

    def execute(self, query: Any, parameters: Any = None) -> SynchronousCursorBridge:
        """Execute parameterized canonical SQL on the loop, never on this worker thread."""
        anyio.from_thread.run(self._cursor.execute, query, parameters)
        return self

    def fetchone(self) -> Any:
        """Return the next actual driver row."""
        return anyio.from_thread.run(self._cursor.fetchone)

    def fetchall(self) -> list[Any]:
        """Return the actual result rows requested by the canonical adapter."""
        return anyio.from_thread.run(self._cursor.fetchall)

    @property
    def rowcount(self) -> int:
        """Expose actual affected-row evidence for immutable insert/replay handling."""
        return anyio.from_thread.run_sync(lambda: self._cursor.rowcount)


class _TransactionBridge:
    def __init__(self, transaction: Any) -> None:
        self._transaction = transaction

    def __enter__(self) -> None:
        anyio.from_thread.run(self._transaction.__aenter__)

    def __exit__(self, kind: Any, value: Any, traceback: Any) -> bool | None:
        return anyio.from_thread.run(self._transaction.__aexit__, kind, value, traceback)


class SynchronousConnectionBridge:
    """Borrow one async connection inside an already-open application transaction.

    This adapter has no connect, commit, rollback, close or schema-install policy.
    Nested canonical transactions become savepoints within the owning transaction.
    """

    def __init__(self, connection: Any) -> None:
        """Bind an existing connection; the repository retains all lifetime authority."""
        self._connection = connection

    def cursor(self, **options: Any) -> SynchronousCursorBridge:
        """Open a driver cursor with the canonical adapter's explicit row policy."""
        cursor = anyio.from_thread.run_sync(partial(self._connection.cursor, **options))
        return SynchronousCursorBridge(cursor)

    def execute(self, query: Any, parameters: Any = None) -> SynchronousCursorBridge:
        """Execute and expose actual result rows through the shared transaction."""
        cursor = anyio.from_thread.run(self._connection.execute, query, parameters)
        return SynchronousCursorBridge(cursor)

    def transaction(self) -> _TransactionBridge:
        """Retain canonical atomic blocks as nested savepoints, never early commits."""
        return _TransactionBridge(anyio.from_thread.run_sync(self._connection.transaction))
