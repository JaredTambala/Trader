"""Contracts for the Postgres event-store schema declaration.

Subject: Generic insert allowlists, bar-table identity, and table coverage in schema statements.
Level: Static persistence-schema unit contracts.
Collaborators: Real event-table constants and immutable schema-bootstrap SQL statements.
Guarantees: Every supported generic insert table is declared and bootstrapped, with bars identified explicitly.
Non-goals: Executing DDL, validating columns or indexes, schema migration, or database permissions.
"""

from trader.event_store.schema import (
    BAR_EVENT_TABLES,
    CONSOLE_INDICATOR_INDEX_SQL,
    POSTGRES_EVENT_TABLES,
    POSTGRES_SCHEMA_STATEMENTS,
)


def test_postgres_event_tables_cover_runtime_insert_paths() -> None:
    """Ensure generic event insertion accepts the expected runtime tables."""
    assert POSTGRES_EVENT_TABLES == frozenset(
        {
            "runs",
            "trading_sessions",
            "run_events",
            "stock_bar_events",
            "signal_events",
        "rebalance_plans",
        "cash_financing_policies",
        "cash_accrual_events",
    "backtest_account_boundaries",
    "daily_account_series",
    "matched_account_comparisons",
    "rebalance_executions",
    "short_borrow_policies",
    "borrow_charge_events",
            "indicator_events",
            "prediction_events",
            "order_events",
            "fill_events",
            "position_snapshots",
        "portfolio_snapshots",
        "account_action_events",
            "config_kv",
            "metrics_snapshots",
                "experiments",
                "experiment_runs",
                "risk_compositions",
                "risk_decisions",
            }
    )
    assert BAR_EVENT_TABLES == frozenset({"stock_bar_events"})
    assert "crypto_bar_events" not in POSTGRES_EVENT_TABLES
    assert BAR_EVENT_TABLES < POSTGRES_EVENT_TABLES


def test_postgres_schema_statements_include_runtime_tables() -> None:
    """Ensure schema bootstrap DDL contains every generic event table."""
    schema_sql = "\n".join(POSTGRES_SCHEMA_STATEMENTS)

    for table in POSTGRES_EVENT_TABLES:
        assert table in schema_sql


def test_postgres_schema_statements_include_lifecycle_identity_columns() -> None:
    """Keep signal, order, and fill correlation fields in the producer schema."""
    schema_sql = "\n".join(POSTGRES_SCHEMA_STATEMENTS)

    assert "signal_event_id TEXT" in schema_sql
    assert "fill_event_id TEXT" in schema_sql
    assert "order_events_signal_event_id_idx" in schema_sql


def test_indicator_clock_index_follows_the_installers_table_namespace() -> None:
    """A scoped event store stays local while Console explicitly reads public tables."""
    (index,) = [sql for sql in POSTGRES_SCHEMA_STATEMENTS if "indicator_events_run_clock_idx" in sql]
    assert "ON indicator_events(run_id, bar_ts)" in index
    assert "ON public.indicator_events(run_id, bar_ts)" in CONSOLE_INDICATOR_INDEX_SQL
