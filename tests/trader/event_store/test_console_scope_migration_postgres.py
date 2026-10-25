"""Guarded PostgreSQL qualification of the bounded Console scope migration.

Subject: Producer-owned version 9 to 11 view replacement and current reinstall.
Level: Database integration.
Collaborators: Real guarded PostgreSQL, historical producer SQL, current installer.
Guarantees: Canonical column order, retained rows and authority, dependency refusal,
    and atomic rollback on any failed upgrade.
Non-goals: Production IAM provisioning, API transport, or query performance.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from trader.event_store.console_read_contract import (
    CONSOLE_READ_COLUMNS,
    inspect_console_read_contract,
    install_console_read_contract,
)
from trader.event_store.console_read_migration import _view_access
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as _installed_console_read_contract,
)

installed_console_read_contract = _installed_console_read_contract

pytestmark = pytest.mark.postgres
_REBUILT = (
    "backtest_scope",
    "indicator_series",
    "backtest_comparison_curves",
    "backtest_comparison_runs",
)


@pytest.fixture
def old_scope_contract(installed_console_read_contract):
    """Replace only the changed view set with independent historical version 9 SQL."""
    connection = installed_console_read_contract.connection()
    for name in reversed(_REBUILT):
        connection.execute(
            sql.SQL("DROP VIEW console_read.{} RESTRICT").format(sql.Identifier(name))
        )
    historical = (
        Path(__file__)
        .with_name("support")
        .joinpath("console_scope_version9.sql")
        .read_text()
    )
    connection.execute(historical)
    connection.execute("UPDATE console_read.contract_versions SET contract_version = 9")
    yield connection
    # The shared fixture's guarded teardown expects current version metadata.
    connection.execute(
        "UPDATE console_read.contract_versions SET contract_version = 11"
    )


def _catalog(connection):
    return connection.execute(
        """SELECT c.oid, c.relname, c.relowner, c.reloptions, c.relacl::text, pg_get_viewdef(c.oid)
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'console_read' AND c.relkind = 'v' ORDER BY c.relname"""
    ).fetchall()


def _seed_run(connection):
    config = {
        "backtest": {
            "asset_class": "stock",
            "initial_cash": 1000,
            "data_scope": {
                "fingerprint": "exact-scope",
                "saved_scope_id": "saved-scope",
            },
            "benchmark": {
                "id": "SPY",
                "method": "buy_hold",
                "allocation": "equal_weight",
            },
        },
        "market_data": {"asset_class": "stock"},
    }
    connection.execute(
        """INSERT INTO runs (run_id, run_type, started_at, finished_at, status, config_snapshot,
                             symbols, timeframe, start_ts, end_ts)
        VALUES ('migration-run', 'backtest', '2026-01-01', '2026-01-02', 'success', %s,
                ARRAY['AAPL'], '1Min', '2026-01-01', '2026-01-02')""",
        [Jsonb(config)],
    )
    connection.execute(
        "INSERT INTO indicator_events (run_id, symbol, indicator_name, value, bar_ts) "
        "VALUES ('migration-run', 'AAPL', 'sma', 123.5, '2026-01-01')"
    )


def test_version9_upgrade_retains_source_and_dependent_projection_semantics(
    old_scope_contract,
):
    """Upgrade independent historical SQL to the canonical current layout with real rows."""
    connection = old_scope_contract
    _seed_run(connection)
    source = connection.execute("SELECT row_to_json(r) FROM public.runs r").fetchall()
    scope_before = connection.execute(
        "SELECT * FROM console_read.backtest_scope"
    ).fetchall()
    # Release 11 deliberately recovers benchmark evidence from producer config;
    # the historical direct projection left those three fields unknown.
    scope_before = [row[:11] + row[14:] for row in scope_before]
    dependent_before = {
        name: connection.execute(
            sql.SQL("SELECT * FROM console_read.{}").format(sql.Identifier(name))
        ).fetchall()
        for name in _REBUILT[1:]
    }

    install_console_read_contract(connection)

    assert inspect_console_read_contract(connection).ready
    assert (
        connection.execute("SELECT row_to_json(r) FROM public.runs r").fetchall()
        == source
    )
    old_columns = [
        name
        for name in CONSOLE_READ_COLUMNS["backtest_scope"]
        if name
        not in {
            "data_scope_fingerprint",
            "saved_scope_id",
            "benchmark_id",
            "benchmark_method",
            "benchmark_allocation",
        }
    ]
    assert (
        connection.execute(
            sql.SQL("SELECT {} FROM console_read.backtest_scope").format(
                sql.SQL(", ").join(sql.Identifier(name) for name in old_columns),
            )
        ).fetchall()
        == scope_before
    )
    assert connection.execute(
        "SELECT data_scope_fingerprint, saved_scope_id, benchmark_id FROM console_read.backtest_scope"
    ).fetchone() == ("exact-scope", "saved-scope", "SPY")
    for name, rows in dependent_before.items():
        assert (
            connection.execute(
                sql.SQL("SELECT * FROM console_read.{}").format(sql.Identifier(name))
            ).fetchall()
            == rows
        )


@pytest.mark.parametrize("target", ["backtest_scope", "backtest_comparison_runs"])
def test_external_dependent_refuses_upgrade_with_full_catalog_rollback(
    old_scope_contract, target
):
    """Refuse direct and transitive external consumers without dropping their evidence."""
    connection = old_scope_contract
    connection.execute(
        sql.SQL(
            "CREATE VIEW public.external_console_consumer AS SELECT run_id FROM console_read.{}"
        ).format(sql.Identifier(target))
    )
    before = _catalog(connection)
    try:
        with pytest.raises(
            RuntimeError,
            match="external or unexpected dependent.*external_console_consumer",
        ):
            install_console_read_contract(connection)
        assert _catalog(connection) == before
        assert connection.execute(
            "SELECT contract_version FROM console_read.contract_versions"
        ).fetchone() == (9,)
        assert (
            connection.execute(
                "SELECT * FROM public.external_console_consumer"
            ).fetchall()
            == []
        )
    finally:
        connection.execute("DROP VIEW public.external_console_consumer")


def test_unexpected_old_layout_refuses_upgrade(old_scope_contract):
    """Version metadata alone never authorizes replacement of an unrecognized layout."""
    connection = old_scope_contract
    connection.execute(
        "ALTER VIEW console_read.backtest_scope RENAME COLUMN benchmark_id TO changed_benchmark"
    )
    before = _catalog(connection)
    with pytest.raises(RuntimeError, match="unsupported version 9 layout"):
        install_console_read_contract(connection)
    assert _catalog(connection) == before
    assert connection.execute(
        "SELECT contract_version FROM console_read.contract_versions"
    ).fetchone() == (9,)


def test_late_install_failure_rolls_back_replaced_views(old_scope_contract):
    """A failure after replacement restores old OIDs, definitions, rows and version."""
    connection = old_scope_contract
    connection.execute(
        "ALTER VIEW console_read.risk_summary RENAME COLUMN run_id TO unexpected_run_id"
    )
    before = _catalog(connection)
    with pytest.raises(Exception, match="cannot change name of view column"):
        install_console_read_contract(connection)
    assert _catalog(connection) == before
    assert connection.execute(
        "SELECT contract_version FROM console_read.contract_versions"
    ).fetchone() == (9,)


def test_current_reinstall_retains_view_identity_and_access(
    installed_console_read_contract,
):
    """Current-layout reinstallation performs no replacement or authorization mutation."""
    connection = installed_console_read_contract.connection()
    before = _catalog(connection)
    install_console_read_contract(connection)
    assert _catalog(connection) == before
    assert inspect_console_read_contract(connection).ready


def test_upgrade_preserves_owners_security_and_grant_chains(old_scope_contract):
    """Replay existing relation and column grants without adding default authority."""
    connection = old_scope_contract
    if not connection.execute(
        "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
    ).fetchone()[0]:
        pytest.skip(
            "grantor/owner qualification needs a disposable superuser test profile"
        )
    with connection.transaction(force_rollback=True):
        owner, reader, delegate = [f"scope_{uuid4().hex[:16]}" for _ in range(3)]
        for role in (owner, reader, delegate):
            connection.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
        connection.execute(
            sql.SQL("GRANT USAGE ON SCHEMA console_read TO {}, {}, {}").format(
                *(sql.Identifier(r) for r in (owner, reader, delegate))
            )
        )
        connection.execute(
            sql.SQL(
                "GRANT SELECT ON ALL TABLES IN SCHEMA public, console_read TO {}"
            ).format(sql.Identifier(owner))
        )
        for name in _REBUILT:
            relation = sql.Identifier("console_read", name)
            connection.execute(
                sql.SQL("ALTER VIEW {} OWNER TO {}").format(
                    relation, sql.Identifier(owner)
                )
            )
            connection.execute(
                sql.SQL(
                    "ALTER VIEW {} SET (security_barrier=false, security_invoker=false)"
                ).format(relation)
            )
            connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(owner)))
            connection.execute(
                sql.SQL("GRANT SELECT ON {} TO {} WITH GRANT OPTION").format(
                    relation, sql.Identifier(reader)
                )
            )
            connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(reader)))
            connection.execute(
                sql.SQL("GRANT SELECT (run_id) ON {} TO {}").format(
                    relation, sql.Identifier(delegate)
                )
            )
            connection.execute("RESET ROLE")
        connection.execute(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA console_read GRANT SELECT ON TABLES TO PUBLIC"
        )
        before = tuple(_view_access(connection, name) for name in _REBUILT)

        install_console_read_contract(connection)

        after = tuple(_view_access(connection, name) for name in _REBUILT)
        for previous, current in zip(before, after, strict=True):
            assert previous.owner == current.owner
            assert set(current.options) == {
                "security_barrier=false"
                if current.name == "backtest_scope"
                else "security_barrier=true",
                "security_invoker=false",
            }
            assert set(previous.grants) == set(current.grants)
        for name in _REBUILT:
            qualified_name = f"console_read.{name}"
            assert connection.execute(
                "SELECT has_table_privilege(%s, %s, 'SELECT WITH GRANT OPTION'), "
                "has_table_privilege(%s, %s, 'SELECT'), "
                "has_column_privilege(%s, %s, 'run_id', 'SELECT')",
                [
                    reader,
                    qualified_name,
                    delegate,
                    qualified_name,
                    delegate,
                    qualified_name,
                ],
            ).fetchone() == (True, False, True)
        catalog = _catalog(connection)
        install_console_read_contract(connection)
        assert _catalog(connection) == catalog


def test_row_type_dependent_refuses_with_full_rollback(old_scope_contract):
    """DROP RESTRICT catches non-view consumers of the replaced view's composite type."""
    connection = old_scope_contract
    connection.execute(
        "CREATE FUNCTION public.external_scope_row(console_read.backtest_scope) "
        "RETURNS text LANGUAGE sql AS 'SELECT $1.run_id'"
    )
    before = _catalog(connection)
    try:
        with pytest.raises(RuntimeError, match="unexpected dependency.*backtest_scope"):
            install_console_read_contract(connection)
        assert _catalog(connection) == before
        assert connection.execute(
            "SELECT contract_version FROM console_read.contract_versions"
        ).fetchone() == (9,)
    finally:
        connection.execute(
            "DROP FUNCTION public.external_scope_row(console_read.backtest_scope)"
        )
