"""Workflow availability checks over a recording database collaborator.

Subject: existing schema shapes and execution lease observations.
Level: repository unit tests; SQL is recorded, PostgreSQL is not running.
Collaborators: Recording database double with exact installer column contracts.
Guarantees: optional storage does not imply execution readiness; idle workers remain unknown.
Non-goals: actual schema installation, broker reachability or worker process monitoring.
"""
import asyncio
from contextlib import asynccontextmanager

import pytest

from trader_console_api.repositories import workflow_readiness as module


class Database:
    """Return exact installer catalog shapes without a database side effect."""

    def __init__(self, *, missing=(), leases=(0, 0, 0)):
        self.missing, self.leases, self.queries = missing, leases, []
        self.modules = [getattr(module, name) for name in (
            "definitions", "executions", "qualifications", "qualification_jobs", "hypotheses", "admissions", "experiments",
            "reviews", "observations", "scopes", "candidates", "proposals", "research_commands", "paper",
        )]

    @asynccontextmanager
    async def transaction(self):
        yield self

    async def execute(self, sql, parameters=None):
        self.queries.append((sql, parameters))
        self.sql = sql
        return self

    async def fetchall(self):
        if self.sql == module.agents.CATALOG_SQL:
            return []
        owner = next(item for item in self.modules if item.CATALOG_SQL == self.sql)
        return [] if owner.__name__.split(".")[-1] in self.missing else list(owner.COLUMNS.items())

    async def fetchone(self):
        if "to_regclass" in self.sql:
            return ("research_artifacts", "research_jobs")
        return self.leases


def test_missing_optional_storage_does_not_disable_ordinary_queue():
    """An unavailable formal protocol is separate from a usable backtest command table."""
    database = Database(missing=("protocol_reviews_schema",))
    result = {item.key: item for item in asyncio.run(module.WorkflowReadinessRepository(database, "local").inspect())}
    assert result["protocol_reviews"].status == "unavailable"
    assert result["executions"].status == "available"
    assert result["backtest_worker"].status == "unknown"
    assert "idle worker" in result["backtest_worker"].detail
    assert all(sql.lstrip().startswith("SELECT") for sql, _ in database.queries)
    assert database.queries[-1][1] == ["local"]


@pytest.mark.parametrize("leases,status", [((1, 0, 2), "available"), ((0, 1, 2), "unknown")])
def test_worker_status_uses_actual_lease_evidence(leases, status):
    """A live command lease proves activity; expired work never proves an absent idle worker."""
    result = asyncio.run(module.WorkflowReadinessRepository(Database(leases=leases), "local").inspect())
    worker = next(item for item in result if item.key == "backtest_worker")
    assert worker.status == status
    assert "queued command(s)" in worker.detail


def test_missing_queue_never_queries_absent_command_table():
    """Missing command storage returns an actionable blocker without a failing table read."""
    database = Database(missing=("backtest_executions_schema",))
    result = asyncio.run(module.WorkflowReadinessRepository(database, "local").inspect())
    assert next(item for item in result if item.key == "backtest_worker").status == "unavailable"
    assert not any("FROM console_app.backtest_executions" in sql for sql, _ in database.queries)
