"""Execute approved canonical ResearchJobs in a separate backtest-only worker process."""

from __future__ import annotations

from .diagnostics import run_worker_command

import argparse
import asyncio
import os

import psycopg
from psycopg.rows import dict_row

from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresResearchJobStore

from .configuration import ConsoleApiSettings
from .research_job_executor import ApprovedExperimentBacktestExecutor, BacktestRunnerResearchProducer
from .worker import ResearchJobWorker
from .worker_entrypoint import _positive_env


async def run_worker(*, once: bool, worker_id: str, lease_seconds: int = 60, poll_seconds: int = 2) -> None:
    """Execute real approved backtests with deployment pins shared by the API.

    Args:
        once: Claim at most one job and exit, including when the queue is empty.
        worker_id: Deployment-owned lease identity, never a research-agent actor.
        lease_seconds: Renewable lease duration while the canonical runner executes.
        poll_seconds: Idle polling interval for the continuously running worker.

    Raises:
        ValueError: Required trusted code/environment identities are absent.
    """
    settings = ConsoleApiSettings.from_environment()
    if not settings.research_code_identity or not settings.research_environment_identity:
        raise ValueError("Set TRADER_CONSOLE_RESEARCH_CODE_IDENTITY and TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY to this deployed worker's immutable pins")
    dsn = settings.database_url.get_secret_value()
    # Every executable strategy, Data window, cost and portfolio choice comes
    # from the approved protocol. This composition has no external broker/feed.
    config = build_config({"database": {"event_store": "postgres", "pg_dsn": dsn},
                           "market_data": {"source": "noop"}, "broker": {"type": "noop"}})
    artifacts = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
    events = PostgresEventStore(dsn=dsn)
    try:
        with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as connection:
            worker = ResearchJobWorker(PostgresResearchJobStore(connection), ApprovedExperimentBacktestExecutor(
                artifacts, BacktestRunnerResearchProducer(artifacts, config, events),
                code_identity=settings.research_code_identity, environment_identity=settings.research_environment_identity),
                worker_id=worker_id, lease_seconds=lease_seconds,
                max_attempts=_positive_env("TRADER_CONSOLE_WORKER_MAX_ATTEMPTS", 3, 20))
            while True:
                claimed = await worker.run_once()
                if once:
                    return
                if not claimed:
                    await asyncio.sleep(poll_seconds)
    finally:
        artifacts.close()
        events.close()


def main(arguments: list[str] | None = None) -> None:
    """Run the separately deployed canonical ResearchJob worker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="claim at most one approved job")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
    parser.add_argument("--log-format", choices=("human", "json"))
    options = parser.parse_args(arguments)
    worker_id = os.environ.get("TRADER_CONSOLE_WORKER_ID", "local-research-worker").strip()
    if not worker_id:
        parser.error("TRADER_CONSOLE_WORKER_ID must not be blank")
    run_worker_command(lambda: run_worker(
        once=options.once, worker_id=worker_id,
        lease_seconds=_positive_env("TRADER_CONSOLE_WORKER_LEASE_SECONDS", 60, 86_400),
        poll_seconds=_positive_env("TRADER_CONSOLE_WORKER_POLL_SECONDS", 2, 300)),
        level=options.log_level, format=options.log_format)


if __name__ == "__main__":
    main()
