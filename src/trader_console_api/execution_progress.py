"""Bridge synchronous backtest progress to an owning asynchronous worker loop."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime


AsyncProgress = Callable[[int, int | None, datetime | None], Awaitable[None]]


def thread_progress_sink(progress: AsyncProgress) -> Callable[[int, int, datetime | None], None]:
    """Bind the active loop and propagate lease/progress failures to the runner thread.

    Construct this adapter on the worker loop, then call it only from its producer
    thread. Waiting for the update prevents execution continuing after lease loss.
    """
    loop = asyncio.get_running_loop()

    def emit(processed: int, total: int, last_ts: datetime | None) -> None:
        async def notify() -> None:
            await progress(processed, total, last_ts)
        asyncio.run_coroutine_threadsafe(notify(), loop).result()

    return emit
