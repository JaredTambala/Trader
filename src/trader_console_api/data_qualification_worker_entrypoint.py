"""Run durable existing-data qualification outside the HTTP process."""

import argparse
import asyncio
import os

from .configuration import ConsoleApiSettings
from .data_qualification_composition import read_configured_calendar
from .data_qualification_worker import DataQualificationWorker
from .diagnostics import run_worker_command
from .repositories.data_qualifications import DataQualificationRepository
from .repositories.database import ConsoleDatabase, create_connection_pool
from .services.data_qualifications import DataQualificationService
from .worker_entrypoint import _positive_env


async def run_worker(*, once: bool, worker_id: str, lease_seconds: int, poll_seconds: int) -> None:
    """Compose an independent bounded pool and the configured retained exchange calendar."""
    settings = ConsoleApiSettings.from_environment()
    if settings.pool_max_size < 2:
        raise ValueError("TRADER_CONSOLE_POOL_MAX_SIZE must be at least 2 for qualification source reads and independent heartbeats")
    calendar = read_configured_calendar(settings.equity_calendar_path) if settings.equity_calendar_path else None
    pool = create_connection_pool(settings)
    service = DataQualificationService(DataQualificationRepository(
        ConsoleDatabase(pool, settings), settings.scope.scope_id, calendar))
    worker = DataQualificationWorker(service, worker_id=worker_id, lease_seconds=lease_seconds,
        max_attempts=_positive_env("TRADER_CONSOLE_QUALIFICATION_MAX_ATTEMPTS", 3, 20))
    await pool.open(wait=True, timeout=settings.pool_open_timeout_seconds)
    try:
        while True:
            claimed = await worker.run_once()
            if once:
                return
            if not claimed:
                await asyncio.sleep(poll_seconds)
    finally:
        await pool.close(timeout=settings.pool_close_timeout_seconds)


def main(arguments: list[str] | None = None) -> None:
    """Consume persisted qualification commands continuously or claim one with --once."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
    parser.add_argument("--log-format", choices=("human", "json"))
    options = parser.parse_args(arguments)
    identity = os.environ.get("TRADER_CONSOLE_QUALIFICATION_WORKER_ID", "local-qualification-worker").strip()
    if not identity:
        parser.error("TRADER_CONSOLE_QUALIFICATION_WORKER_ID must not be blank")
    run_worker_command(lambda: run_worker(once=options.once, worker_id=identity,
        lease_seconds=_positive_env("TRADER_CONSOLE_QUALIFICATION_LEASE_SECONDS", 60, 86400),
        poll_seconds=_positive_env("TRADER_CONSOLE_QUALIFICATION_POLL_SECONDS", 2, 300)),
        level=options.log_level, format=options.log_format)


if __name__ == "__main__":
    main()
