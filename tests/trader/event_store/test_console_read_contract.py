"""Contracts for the versioned Trader Console PostgreSQL read interface.

Subject: Console view allowlists, stable names, and compatibility negotiation.
Level: Deterministic event-store contract tests.
Collaborators: Producer-owned Console contract metadata and pure compatibility logic.
Guarantees: Read relations expose only reviewed fields and fail closed on incompatible versions.
Non-goals: Executing PostgreSQL DDL or defining deployment authorization policy.
"""

from contextlib import nullcontext
import re

import pytest

from trader.event_store.console_read_contract import (
    CONSOLE_READ_CONTRACT_VERSION,
    CONSOLE_READ_COLUMNS,
    CONSOLE_READ_SOURCES,
    CONSOLE_READ_VIEW_SQL,
    assess_console_read_compatibility,
)


class _QueryResult:
    def fetchone(self) -> None:
        return None


class _RecordingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def transaction(self) -> nullcontext[None]:
        return nullcontext()

    def execute(
        self, statement: object, parameters: object | None = None
    ) -> _QueryResult:
        del parameters
        rendered = statement if isinstance(statement, str) else statement.as_string()
        self.statements.append(rendered)
        return _QueryResult()


def test_console_read_contract_uses_explicit_allowlisted_columns() -> None:
    """Keep unrestricted configuration and payload fields outside the contract."""
    exposed_columns = {
        column
        for view_columns in CONSOLE_READ_COLUMNS.values()
        for column in view_columns
    }

    assert set(CONSOLE_READ_COLUMNS) == set(CONSOLE_READ_SOURCES)
    assert {
        "config_snapshot",
        "payload",
        "parameters",
        "assumptions",
        "provenance",
        "data_quality",
        "result_summary",
        "metadata",
        "decision_evidence",
        "value_payload",
    }.isdisjoint(exposed_columns)


@pytest.mark.parametrize(
    ("installed", "minimum", "consumer", "compatible", "reason"),
    [
        (1, 1, 1, True, None),
        (2, 1, 1, True, None),
        (2, 2, 1, False, "console_consumer_too_old"),
        (1, 1, 2, False, "console_read_contract_too_old"),
        (1, 2, 1, False, "console_read_contract_invalid"),
        (None, None, 1, False, "console_read_contract_missing"),
    ],
)
def test_console_read_compatibility_fails_closed(
    installed: int | None,
    minimum: int | None,
    consumer: int,
    compatible: bool,
    reason: str | None,
) -> None:
    """Admit only consumer versions covered by the installed compatibility range."""
    result = assess_console_read_compatibility(
        installed_version=installed,
        minimum_consumer_version=minimum,
        consumer_version=consumer,
    )

    assert result.compatible is compatible
    assert result.reason == reason
    assert result.consumer_version == consumer


def test_console_read_contract_version_includes_standalone_backtest_runs() -> None:
    """Anchor standalone runs alongside lifecycle and typed chart evidence."""
    assert CONSOLE_READ_CONTRACT_VERSION == 13
    assert "crypto_bars" not in CONSOLE_READ_COLUMNS
    assert CONSOLE_READ_COLUMNS["signal_lifecycle"][0] == "signal_event_id"
    assert "signal_event_id" in CONSOLE_READ_COLUMNS["order_lifecycle"]
    assert CONSOLE_READ_COLUMNS["fill_lifecycle"][0] == "fill_event_id"
    assert CONSOLE_READ_COLUMNS["backtest_evidence_coverage"][-1] == "risk_evidence_status"
    assert "scope_fingerprint" in CONSOLE_READ_COLUMNS["backtest_scope"]
    assert "data_scope_fingerprint" in CONSOLE_READ_COLUMNS["backtest_scope"]
    assert "saved_scope_id" in CONSOLE_READ_COLUMNS["backtest_scope"]
    assert "variant_parameters_fingerprint" in CONSOLE_READ_COLUMNS["backtest_scope"]
    assert "strategy_normalized" in CONSOLE_READ_COLUMNS["backtest_comparison_curves"]
    assert "scope_fingerprint" in CONSOLE_READ_COLUMNS["backtest_comparison_runs"]
    assert CONSOLE_READ_COLUMNS["indicator_series"][0] == "run_id"
    assert "pane" in CONSOLE_READ_COLUMNS["indicator_series"]
    assert CONSOLE_READ_COLUMNS["signal_markers"][8] == "event_ts"
    assert "manager_parameters" in CONSOLE_READ_COLUMNS["risk_composition"]
    assert "blocked_count" in CONSOLE_READ_COLUMNS["risk_summary"]
    assert "before_order" in CONSOLE_READ_COLUMNS["risk_decisions"]
    assert "claim_scope" in CONSOLE_READ_COLUMNS["research_review_evidence"]
    standalone_view = CONSOLE_READ_VIEW_SQL["backtest_runs"]
    assert "standalone_backtests" in standalone_view
    assert "runs.run_type = 'backtest'" in standalone_view


def test_scoped_backtest_views_keep_snapshot_payload_column_unambiguous() -> None:
    """The optimized scoped views must not duplicate the metrics payload alias."""
    for name in ("backtest_scope", "backtest_performance", "backtest_trades"):
        definition = CONSOLE_READ_VIEW_SQL[name]
        assert "AS snapshot_metrics_document" in definition
        assert "SELECT meta.*, latest_snapshot.document AS metrics_document" not in definition


def test_console_read_relation_names_do_not_encode_contract_version() -> None:
    """Keep relation names stable while compatibility metadata carries version changes."""
    assert all(re.search(r"_v\d+$", name) is None for name in CONSOLE_READ_COLUMNS)


def test_install_plan_does_not_provision_database_authorization() -> None:
    """Keep roles, credentials, grants, and revocations outside contract installation."""
    from trader.event_store.console_read_contract import install_console_read_contract

    connection = _RecordingConnection()

    install_console_read_contract(connection)

    migration_sql = "\n".join(connection.statements).upper()
    assert "CREATE ROLE" not in migration_sql
    assert "ALTER ROLE" not in migration_sql
    assert "GRANT " not in migration_sql
    assert "REVOKE " not in migration_sql
