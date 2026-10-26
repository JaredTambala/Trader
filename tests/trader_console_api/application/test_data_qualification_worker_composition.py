"""Subject: qualification worker process configuration and resource admission.

Level: In-process application composition contract.
Collaborators: Real normalized Console settings; pool construction is a rejecting spy.
Guarantees: A single-connection pool fails before opening resources, preventing heartbeat starvation.
Non-goals: PostgreSQL claims, Data assessment and deployed process supervision.
"""

import asyncio

import pytest

from trader_console_api import data_qualification_worker_entrypoint as module
from trader_console_api.configuration import ConsoleApiSettings


def test_single_connection_worker_fails_before_pool_construction(monkeypatch):
    """Reject insufficient heartbeat capacity before source work can monopolize the only connection."""
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL":"postgresql://unused.invalid/worker-test",
        "TRADER_CONSOLE_SCOPE_ID":"worker-test", "TRADER_CONSOLE_SCOPE_ENVIRONMENT":"backtest",
        "TRADER_CONSOLE_POOL_MAX_SIZE":"1",
    })
    monkeypatch.setattr(module.ConsoleApiSettings, "from_environment", classmethod(lambda cls:settings))

    def forbidden_pool(*args):
        raise AssertionError("Configuration admission must precede resource construction")

    monkeypatch.setattr(module, "create_connection_pool", forbidden_pool)
    with pytest.raises(ValueError, match="TRADER_CONSOLE_POOL_MAX_SIZE must be at least 2"):
        asyncio.run(module.run_worker(once=True, worker_id="worker", lease_seconds=60, poll_seconds=2))
