"""Contracts for market-data query normalization, SQL parameters, and row mapping.

Subject: Canonical query values, predicate construction, positional parameters, and typed result records.
Level: Pure persistence-boundary unit contracts.
Collaborators: Real query-domain and SQL helpers supplied with fixed values and database-shaped rows.
Guarantees: Equivalent requests normalize identically and SQL or row ordering matches the declared contracts.
Non-goals: Executing queries, validating database schemas, provider access, ingestion, or quality analysis.
"""

from __future__ import annotations

from datetime import datetime, timezone

from trader.market_data.queries.domain import (
    BarQuery,
    BarSymbolDiscoveryQuery,
    _bar_record_from_row,
    _discovered_bar_symbol_from_row,
    normalize_bar_query,
    normalize_bar_symbol_discovery_query,
)
from trader.market_data.queries.sql import (
    _symbol_discovery_where_clause,
    _symbol_discovery_where_params,
    _where_clause,
    _where_params,
)


def test_normalize_bar_query_canonicalizes_symbols_and_defaults_limit() -> None:
    """Ensure equivalent symbols, aliases, times, and empty filters normalize canonically."""
    query = normalize_bar_query(
        BarQuery(
            symbols=(" demo ", "DEMO"),
            asset_class="stock",
            timeframe="1min",
            start=datetime(2026, 1, 20, 12, 0),
            end=datetime(2026, 1, 20, 12, 1, tzinfo=timezone.utc),
            source=" ",
        ),
        default_limit=100,
    )

    assert query.symbols == ("DEMO",)
    assert query.asset_class == "stocks"
    assert query.timeframe == "1Min"
    assert query.start == datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc)
    assert query.source is None
    assert query.limit == 100


def test_bar_query_sql_predicate_and_params_include_optional_source() -> None:
    """Ensure optional source filtering extends SQL and parameters in matching order."""
    query = normalize_bar_query(
        BarQuery(
            symbols=("DEMO", "OTHER"),
            asset_class="stocks",
            timeframe="1Min",
            start=datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc),
            end=datetime(2026, 1, 20, 12, 5, tzinfo=timezone.utc),
            source="sample",
        )
    )

    assert _where_clause(query) == (
        "symbol IN (%s, %s) AND COALESCE(timeframe, '1Min') = %s "
        "AND ts >= %s AND ts <= %s AND source = %s"
    )
    assert _where_params(query) == [
        "DEMO",
        "OTHER",
        "1Min",
        datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc),
        datetime(2026, 1, 20, 12, 5, tzinfo=timezone.utc),
        "sample",
    ]


def test_symbol_discovery_normalization_and_sql_params_are_deterministic() -> None:
    """Ensure discovery inputs normalize into reproducible predicates and positional values."""
    query = normalize_bar_symbol_discovery_query(
        BarSymbolDiscoveryQuery(
            asset_class="stocks",
            timeframe="1min",
            source="sample",
            symbols=("demo",),
            query=" em ",
            limit=10,
            include_coverage=True,
        )
    )

    assert query.symbols == ("DEMO",)
    assert query.query == "EM"
    assert _symbol_discovery_where_clause(query) == (
        "1 = 1 AND symbol IN (%s) AND UPPER(symbol) LIKE %s "
        "AND COALESCE(timeframe, '1Min') = %s AND source = %s"
    )
    assert _symbol_discovery_where_params(query) == ["DEMO", "%EM%", "1Min", "sample"]


def test_row_mappers_return_typed_market_data_records() -> None:
    """Ensure database-shaped rows become typed bars and coverage-aware symbol records."""
    bar = _bar_record_from_row(
        (
            "DEMO",
            "1Min",
            "2026-01-20T12:00:00Z",
            1,
            2,
            0.5,
            1.5,
            100,
            None,
            1.25,
            "sample",
        )
    )
    discovered = _discovered_bar_symbol_from_row(
        ("DEMO", 12, "2026-01-20T12:00:00Z", "2026-01-20T12:11:00Z", "1Min", "sample"),
        include_coverage=True,
    )

    assert bar.ts == datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc)
    assert bar.open == 1.0
    assert bar.trade_count is None
    assert discovered.first_ts == datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc)
    assert discovered.timeframes == ("1Min",)
    assert discovered.sources == ("sample",)


def test_retired_asset_class_is_refused_by_stored_bar_queries_and_replay() -> None:
    """Stored queries and replay refuse crypto before choosing a table."""
    import pytest
    from trader.market_data.ingestion.replay import _table_name
    from trader.market_data.recent_bars import normalize_asset_class

    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="Unsupported"):
        normalize_bar_query(BarQuery(("BTC/USD",), "crypto", "1Min", now, now))
    for select in (_table_name, normalize_asset_class):
        with pytest.raises(ValueError, match="equities only"):
            select("crypto")
    assert _table_name("stocks") == "stock_bar_events"
