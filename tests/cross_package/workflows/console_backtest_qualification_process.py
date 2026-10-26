"""Actual API/worker processes and declared risk/failure seams for Console qualification."""

import asyncio
from contextlib import nullcontext
from dataclasses import replace
import os
import sys
from unittest.mock import patch

from trader.broker import InternalPaperBroker
from trader_console_api import create_app
from trader_console_api.backtest_executor import BacktestDefinitionExecutor
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.backtest_executions import BacktestExecutionRepository
from trader_console_api.repositories.database import ConsoleDatabase, create_connection_pool
from trader_console_api.worker import BacktestExecutionWorker, ExecutionOutcome
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings
from tests.cross_package.qualification.support.realistic_optimization_fixture import build_backtest_config


def settings():
    """Require an explicitly guarded disposable PostgreSQL database in every process."""
    postgres = load_test_settings()
    if postgres is None:
        raise RuntimeError("Backtest qualification requires guarded PG_TEST_* settings")
    assert_verification_database(postgres)
    api = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": postgres.conninfo(),
        "TRADER_CONSOLE_SCOPE_ID": os.environ["BACKTEST_QUALIFICATION_SCOPE"],
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    return postgres, api


class Authentication:
    """Fixed loopback qualification identity, independent of browser payloads."""

    async def authenticate(self, request):
        """Return the explicit human used by this bounded campaign."""
        return TraderPrincipal(principal_id="human:backtest-qualification")


class KnownOutcome:
    """Declared adapter failure seam; no producer execution or synthetic run is claimed."""

    def __init__(self, status):
        """Retain the explicit failure phase selected by the campaign."""
        self.status = status

    async def execute(self, definition, *, run_id, progress):
        """Let the actual durable worker retain a known partial/failed adapter outcome."""
        return ExecutionOutcome(status=self.status, processed_cycles=0, total_cycles=None,
            warnings=("Controlled adapter outcome; producer run evidence is unavailable",),
            error_code="qualification_adapter_outcome", error_message="Explicit qualification adapter failure")


async def worker(case):
    """Run the actual leased Console worker with a maintained producer or named fixture seam."""
    if case not in {"maintained", "no_trade", "risk_block", "broker_reject", "partial", "failed"}:
        raise ValueError(f"Unsupported maintained qualification case: {case}")
    postgres, api = settings()
    config = replace(build_backtest_config(postgres.connect_kwargs()), strategy_timeframe="1Min",
                     market_data_asset_class="crypto", market_data_source="fixture", broker_type="internal")
    executor = BacktestDefinitionExecutor.from_config(config)
    if case in {"partial", "failed"}:
        executor = KnownOutcome(case)
    pool = create_connection_pool(api)
    await pool.open(wait=True)
    try:
        repository = BacktestExecutionRepository(ConsoleDatabase(pool, api), api.scope.scope_id)
        broker_seam = (patch("trader.backtest.core._build_backtest_broker", return_value=InternalPaperBroker(reject_probability=1))
                       if case == "broker_reject" else nullcontext())
        with broker_seam:
            await BacktestExecutionWorker(repository, executor, worker_id="maintained-qualification").run_once()
    finally:
        await pool.close()


def main():
    """Start a fresh actual API or drain one worker command."""
    if sys.argv[1] == "api":
        import uvicorn
        _, api = settings()
        uvicorn.run(create_app(api, authentication_provider=Authentication()), host="127.0.0.1",
                    port=int(os.environ["BACKTEST_QUALIFICATION_API_PORT"]))
    else:
        asyncio.run(worker(sys.argv[1]))


if __name__ == "__main__":
    main()
