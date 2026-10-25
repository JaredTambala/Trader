"""Subject: canonical Data evidence from already-fetched stored records.

Level: Unit service contracts with real core calculations and DuckDB source reads.
Collaborators: Actual inventory, quality and snapshot services; in-memory artifact store.
Guarantees: Stored-record parity, exact scope rejection and truthful equity limitations.
Non-goals: PostgreSQL persistence, HTTP authentication, provider access or scientific suitability.
"""

from dataclasses import replace
from datetime import datetime, UTC
from pathlib import Path

from tests.support.duckdb_store import DuckDBEventStore
from trader.market_data.ingestion.sample import load_sample_market_data_csv
from trader.market_data.queries.stored import BarQuery, fetch_all_bars
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from trader_research.foundation import InMemoryResearchArtifactStore


def _inputs(tmp_path):
    store = DuckDBEventStore(str(tmp_path / "record-parity.duckdb"))
    load_sample_market_data_csv(store, Path("examples/data/demo_stock_1min.csv"))
    fields = dict(symbols=("DEMO",), asset_class="stocks", timeframe="1Min",
                  start=datetime(2026, 1, 20, 12, tzinfo=UTC), end=datetime(2026, 1, 20, 12, 11, tzinfo=UTC))
    return store, fields, fetch_all_bars(store, BarQuery(**fields))


def _produce(store, fields, **kwargs):
    return create_data_research_snapshot(event_store=store, inventory_request=DataInventoryRequest(**fields),
        quality_request=DataQualityRequest(**fields), requested_by="parity", actor="human:jared",
        artifact_store=InMemoryResearchArtifactStore(), **kwargs)


def test_fetched_records_preserve_inventory_digest_quality_and_warnings(tmp_path):
    """Transporting exact records changes neither selected content digest nor core quality findings."""
    store, fields, rows = _inputs(tmp_path)
    try:
        stored, fetched = _produce(store, fields), _produce(None, fields, records=rows)
        assert stored.ok and fetched.ok
        left, right = dict(stored.data["dataset_manifest"]), dict(fetched.data["dataset_manifest"])
        assert left.pop("replay_data_identity")["content_digest"] == right.pop("replay_data_identity")["content_digest"]
        assert left == right
        assert stored.data["data_quality_report"]["symbols_detail"] == fetched.data["data_quality_report"]["symbols_detail"]
        assert stored.warnings == fetched.warnings
    finally:
        store.close()


def test_cross_scope_fetched_records_fail_before_canonical_retention(tmp_path):
    """A fetched observation outside the requested cohort cannot produce canonical evidence."""
    store, fields, rows = _inputs(tmp_path)
    try:
        result = _produce(None, fields, records=(replace(rows[0], symbol="OTHER"), *rows[1:]))
        assert not result.ok and "exact requested scope" in result.errors[0]["message"]
    finally:
        store.close()


def test_unidentified_equity_source_is_retained_as_incomplete(tmp_path):
    """Complete timestamps cannot manufacture missing feed, adjustment or action provenance."""
    store, fields, rows = _inputs(tmp_path)
    try:
        result = _produce(None, fields, records=rows, require_equity_source=True)
        assert result.ok
        report = result.data["data_quality_report"]
        assert not report["complete"]
        assert any("source/feed/adjustment/calendar" in warning for warning in report["warnings"])
    finally:
        store.close()
