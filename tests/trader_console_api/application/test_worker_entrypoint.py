"""Local worker entrypoint contracts for Console durable execution.

Subject: Environment bounds and explicit configuration requirements for worker startup.
Level: In-process entrypoint unit tests.
Collaborators: Worker helper functions and process environment; no pool or PostgreSQL.
Guarantees: Poll/lease settings stay bounded and a core YAML path is required by the runner composition.
Non-goals: Worker transaction behavior, BacktestRunner replay, and process supervision.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from trader_console_api.worker_entrypoint import _positive_env, _run


def test_positive_environment_value_is_bounded(monkeypatch) -> None:
    """Accept a configured value inside the local worker safety bound."""
    monkeypatch.setenv("WORKER_TEST_VALUE", "30")
    assert _positive_env("WORKER_TEST_VALUE", 2, 60) == 30


def test_positive_environment_value_rejects_invalid_or_unbounded(monkeypatch) -> None:
    """Reject malformed and unbounded worker settings before opening a pool."""
    monkeypatch.setenv("WORKER_TEST_VALUE", "0")
    with pytest.raises(ValueError, match="between"):
        _positive_env("WORKER_TEST_VALUE", 2, 60)
    monkeypatch.setenv("WORKER_TEST_VALUE", "not-a-number")
    with pytest.raises(ValueError, match="integer"):
        _positive_env("WORKER_TEST_VALUE", 2, 60)


@pytest.mark.parametrize("once", [False, True])
def test_idle_worker_waits_and_closes_pool_on_cancellation(monkeypatch, once) -> None:
    """Continuous idle polling waits; one-claim mode exits; both close the pool."""
    from trader_console_api import worker_entrypoint as entrypoint

    pool = SimpleNamespace(open=AsyncMock(), close=AsyncMock())
    worker = SimpleNamespace(run_once=AsyncMock(return_value=False))
    settings = SimpleNamespace(scope=SimpleNamespace(scope_id="test"),
                               pool_open_timeout_seconds=5, pool_close_timeout_seconds=5)
    monkeypatch.setenv("TRADER_CONSOLE_BACKTEST_CONFIG_PATH", "explicit.yaml")
    monkeypatch.setattr(entrypoint.ConsoleApiSettings, "from_environment", lambda: settings)
    monkeypatch.setattr(entrypoint, "load_yaml_config", lambda path: {})
    monkeypatch.setattr(entrypoint, "build_config", lambda values: object())
    monkeypatch.setattr(entrypoint, "create_connection_pool", lambda settings: pool)
    monkeypatch.setattr(entrypoint, "ConsoleDatabase", lambda *args: object())
    monkeypatch.setattr(entrypoint, "BacktestExecutionRepository", lambda *args: object())
    monkeypatch.setattr(entrypoint.BacktestDefinitionExecutor, "from_config", lambda config: object())
    monkeypatch.setattr(entrypoint, "BacktestExecutionWorker", lambda *args, **kwargs: worker)
    sleep = AsyncMock(side_effect=asyncio.CancelledError)
    monkeypatch.setattr(entrypoint.asyncio, "sleep", sleep)
    call = _run(once=once, worker_id="test", lease_seconds=60, poll_seconds=7)
    if once:
        asyncio.run(call)
        sleep.assert_not_awaited()
    else:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(call)
        sleep.assert_awaited_once_with(7)
    worker.run_once.assert_awaited_once()
    pool.close.assert_awaited_once_with(timeout=5)
