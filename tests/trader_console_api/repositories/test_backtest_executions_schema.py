"""Explicit installation boundary for durable Console execution commands.

Subject: Additive execution-storage installation and catalog validation.
Level: Repository unit tests.
Collaborators: Synchronous connection double and schema installer constants.
Guarantees: Installation is explicit, additive, and fails closed on shape drift.
Non-goals: Worker leases, PostgreSQL planner behavior, and HTTP routing.
"""

from __future__ import annotations

import pytest

from trader_console_api.repositories.backtest_executions_schema import CATALOG_SQL, COLUMNS, INSTALL_SQL, install_backtest_execution_schema
from trader_console_api.candidate_execution_contracts import BacktestExecutionStorageUnavailable


class _Cursor:
    """Tiny synchronous cursor result for catalog inspection."""

    def __init__(self, rows: list[tuple[str, str]]) -> None:
        self.rows = rows

    def fetchall(self) -> list[tuple[str, str]]:
        """Return configured catalog rows."""
        return self.rows


class _Connection:
    """Connection double recording installer SQL."""

    def __init__(self, rows: list[tuple[str, str]]) -> None:
        self.rows = rows
        self.statements: list[str] = []

    def execute(self, statement: str) -> _Cursor:
        """Record statement and return configured catalog data."""
        self.statements.append(statement)
        if "table_name = 'named_experiments'" in statement:
            from trader_console_api.repositories.named_experiments_schema import COLUMNS as NAMED_COLUMNS
            return _Cursor(list(NAMED_COLUMNS.items()))
        return _Cursor(self.rows)


def test_install_is_explicit_and_catalog_checked() -> None:
    """Installer creates only execution storage and leaves commit ownership outside."""
    connection = _Connection(list(COLUMNS.items()))
    install_backtest_execution_schema(connection)  # type: ignore[arg-type]
    assert connection.statements[0] == "CREATE SCHEMA IF NOT EXISTS console_app"
    assert INSTALL_SQL in connection.statements
    assert any("ADD COLUMN IF NOT EXISTS experiment_id" in sql for sql in connection.statements)
    assert connection.statements[-1] == CATALOG_SQL


def test_install_rejects_incompatible_existing_shape() -> None:
    """An incompatible execution relation is reported instead of repaired silently."""
    connection = _Connection([("scope_id", "integer")])
    with pytest.raises(BacktestExecutionStorageUnavailable, match="incompatible"):
        install_backtest_execution_schema(connection)  # type: ignore[arg-type]
