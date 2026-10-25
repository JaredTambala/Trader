"""Typed indicator metadata survives bounded Console evidence reads.

Subject: Producer-owned indicator-series projection and metadata normalization.
Level: PostgreSQL integration contract.
Collaborators: Guarded database, retained event payloads and installed SQL views.
Guarantees: Multiple events retain source identity, numeric values, display labels,
units and implementation lineage; missing display metadata stays explicit. Bounded
ordered pages read bounded source rows even when a run retains many events.
Non-goals: Browser chart rendering, indicator calculation or wall-clock benchmarking.
"""

from datetime import UTC, datetime, timedelta
import json

import pytest
from psycopg.types.json import Jsonb

from trader.event_store import PostgresEventStore
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


def test_indicator_projection_preserves_metadata_values_and_unknowns(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Typed labels, units and lineage survive alongside null and empty metadata."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
        "VALUES ('indicator-review','backtest',%s,'success',%s,ARRAY['SELECTED'])",
        [start, Jsonb({"strategy": {"id": "selected-strategy", "version": "v1"}})],
    )
    connection.execute(
        "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) "
        "VALUES ('indicator-review','indicator-review',%s,%s)",
        [start, json.dumps({
            "review_scope": {"scope_fingerprint": "scope:indicator", "data_scope_id": "data:indicator"},
            "variant": {"variant_fingerprint": "variant:indicator", "parameters_fingerprint": "parameters:indicator"},
        })],
    )
    complete = {
        "metadata": {
            "series_id": "series:indicator",
            "series_label": "Selected moving average",
            "display": {"pane": "price", "scale_group": "prices", "unit": "USD", "series_kind": "line"},
            "signal_name": "selected-signal",
            "signal_event_id": "signal:selected",
        },
    }
    empty_metadata = {"metadata": {"series_id": "", "series_label": None, "display": {"pane": "", "unit": None}}}
    payloads = [json.dumps(complete), "{}", None, "", json.dumps(empty_metadata)]
    for index, payload in enumerate(payloads):
        connection.execute(
            "INSERT INTO indicator_events "
            "(run_id,session_id,cycle_id,symbol,indicator_name,value,bar_ts,payload) VALUES "
            "('indicator-review','indicator-session',%s,'SELECTED','moving-average',%s,%s,%s)",
            [f"indicator-cycle:{index}", 100 + index, start + timedelta(minutes=index), payload],
        )
    rows = connection.execute(
        "SELECT run_id,session_id,cycle_id,symbol,indicator_name,series_id,series_label,"
        "pane,scale_group,unit,series_kind,value,bar_ts,signal_name,signal_event_id,"
        "strategy_id,strategy_version,variant_fingerprint,data_scope_id,parameters_fingerprint "
        "FROM console_read.indicator_series WHERE run_id='indicator-review' "
        "ORDER BY bar_ts,series_id LIMIT 5"
    ).fetchall()
    assert len(rows) == 5
    for index, row in enumerate(rows):
        assert row[:5] == (
            "indicator-review", "indicator-session", f"indicator-cycle:{index}", "SELECTED", "moving-average",
        )
        assert row[5:11] == (
            ("series:indicator", "Selected moving average", "price", "prices", "USD", "line")
            if index == 0 else
            ("moving-average", "moving-average", "unknown", "unknown", "unknown", "unknown")
        )
        assert row[11:15] == (
            100 + index,
            start + timedelta(minutes=index),
            "selected-signal" if index == 0 else None,
            "signal:selected" if index == 0 else None,
        )
        assert row[15:] == (
            "selected-strategy", "v1", "variant:indicator", "data:indicator", "parameters:indicator",
        )


def test_bounded_indicator_page_reads_only_its_source_prefix(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """An ordered ten-point page preserves series order without scanning ten thousand events."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
        "VALUES ('bounded-indicator-review','backtest',%s,'success',%s,ARRAY['SELECTED'])",
        [start, Jsonb({})],
    )
    connection.execute(
        "INSERT INTO indicator_events "
        "(run_id,session_id,cycle_id,symbol,indicator_name,value,bar_ts,payload) "
        "SELECT 'bounded-indicator-review','indicator-session','cycle:' || point::text,"
        "'SELECTED',CASE WHEN point %% 2 = 0 THEN 'z-series' ELSE 'a-series' END,point,"
        "%s::timestamptz + (point / 2) * interval '1 minute',NULL "
        "FROM generate_series(0,9999) point",
        [start],
    )
    connection.execute("ANALYZE public.indicator_events")
    query = (
        "SELECT bar_ts,series_id,value FROM console_read.indicator_series "
        "WHERE run_id='bounded-indicator-review' ORDER BY bar_ts,series_id LIMIT 10"
    )
    assert connection.execute(query).fetchall() == [
        (start + timedelta(minutes=minute), series, value)
        for minute in range(5)
        for series, value in (("a-series", minute * 2 + 1), ("z-series", minute * 2))
    ]
    plan = connection.execute(
        "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + query
    ).fetchone()[0][0]["Plan"]
    source_rows = 0
    nodes = [plan]
    while nodes:
        node = nodes.pop()
        if node.get("Relation Name") == "indicator_events":
            source_rows += node["Actual Rows"] * node["Actual Loops"]
        nodes.extend(node.get("Plans", []))
    assert 10 <= source_rows <= 32, (
        f"A ten-point page must bound indicator source work; observed {source_rows} source rows"
    )
