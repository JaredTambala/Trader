"""Subject: request-scoped verified frozen capture reuse for preflight coverage.

Level: Adapter unit contracts with real immutable equity snapshot and coverage.
Collaborators: In-memory capture; read-only database loader replaced by a counter.
Guarantees: Verified qualification input is reused only within its request, exact
source/scope checks remain active, and later requests reread current source.
Non-goals: PostgreSQL hash verification and cross-request result caching.
"""

import asyncio

import pytest

from trader_console_api.equity_snapshot_replay import (
    PostgresEquitySnapshotReplayReader, load_qualified_equity_snapshot,
    remember_verified_snapshot, request_snapshot_verification,
)
from tests.trader_console_api.services.test_equity_snapshot_replay import _inputs


def test_verified_capture_reused_only_within_current_request(monkeypatch):
    """Coverage consumes already verified inputs while subsequent requests read again."""
    definition, snapshot = _inputs()
    calls = []
    class Connection:
        def __enter__(self):
            calls.append(True)
            return self
        def __exit__(self, *args):
            pass
    monkeypatch.setattr("trader_console_api.equity_snapshot_replay.psycopg.connect", lambda *args, **kwargs: Connection())
    class Store:
        def __init__(self, connection):
            pass
        def load(self, identity):
            return snapshot
    monkeypatch.setattr("trader_console_api.equity_snapshot_replay.PostgresEquitySnapshotStore", Store)
    async def check():
        with request_snapshot_verification():
            remember_verified_snapshot(snapshot)
            coverage = await PostgresEquitySnapshotReplayReader("dbname=test").coverage(definition.data_scope, lookback_bars=0)
            assert coverage[0].available
            assert not calls
        load_qualified_equity_snapshot("dbname=test", definition.data_scope)
        assert len(calls) == 1
    asyncio.run(check())


def test_reused_capture_still_rejects_changed_source_identity():
    """Reusing a capture does not bypass complete source/scope checks."""
    definition, snapshot = _inputs()
    handoff = definition.data_scope
    policy = handoff.source_policy.model_copy(update={"provider": "changed"})
    with request_snapshot_verification():
        remember_verified_snapshot(snapshot)
        with pytest.raises(ValueError, match="provider differs"):
            load_qualified_equity_snapshot("dbname=test", handoff.model_copy(update={"source_policy": policy}))
