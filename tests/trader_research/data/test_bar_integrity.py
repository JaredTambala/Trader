"""Subject: explicit integrity evidence for stored-bar readiness.

Level: Unit service contracts with deterministic bars and real research services.
Collaborators: Supplied BarRecords and an in-memory canonical artifact store.
Guarantees: Coverage cannot conceal duplicate timestamps or malformed OHLCV;
    exact saved snapshots preserve measured checks and never invent warmup scope.
Non-goals: Provider ingestion, calendar correctness, Postgres and model judgment.
"""

from dataclasses import replace
from datetime import datetime, UTC

import pytest

from trader.market_data.queries.domain import BarRecord
from trader_research.data import (
    DataInventoryRequest, DataQualityRequest, create_data_research_snapshot,
    data_summarize_quality,
)
from trader_research.foundation import InMemoryResearchArtifactStore


def _inputs(symbol='AAPL', asset_class='stocks'):
    timestamp = datetime(2026, 1, 20, 12, tzinfo=UTC)
    fields = dict(symbols=(symbol,), asset_class=asset_class, timeframe="1h",
                  start=timestamp, end=timestamp)
    row = BarRecord(symbol, "1Hour", timestamp, 10., 12., 9., 11., 5., None, None, "test")
    return fields, row


def test_crypto_bars_remain_outside_stock_provider_scope():
    """Valid crypto prices must never bypass the provider check or create research evidence."""
    fields, row = _inputs("BTC/USD", "crypto")
    store = InMemoryResearchArtifactStore()
    snapshot = create_data_research_snapshot(event_store=None, records=[row],
        inventory_request=DataInventoryRequest(**fields), quality_request=DataQualityRequest(**fields),
        requested_by="integrity-test", actor="Data Research Agent", artifact_store=store)
    quality = data_summarize_quality(None, DataQualityRequest(**fields), records=[row])
    for result in (snapshot, quality):
        assert not result.ok
        assert result.errors[0]["code"] == "unsupported_instrument_type"
    assert not store.list_artifacts()


def test_exact_snapshot_retains_integrity_and_declared_fields():
    """Saved coverage includes measured valid fields and zero duplicates for the same rows."""
    fields, row = _inputs()
    store = InMemoryResearchArtifactStore()
    result = create_data_research_snapshot(event_store=None, records=[row],
        inventory_request=DataInventoryRequest(**fields), quality_request=DataQualityRequest(**fields),
        requested_by="integrity-test", actor="Data Research Agent", artifact_store=store)
    assert result.ok, result.errors
    quality = result.data["data_quality_report"]
    assert quality["complete"] and quality["integrity_valid"]
    checks = quality["symbols_detail"][0]["integrity"]
    assert checks["row_count"] == checks["unique_timestamp_count"] == 1
    assert checks["duplicate_row_count"] == checks["invalid_row_count"] == 0
    assert result.data["dataset_manifest"]["fields"] == checks["checked_fields"]
    retained = next(record for record in store.list_artifacts() if record.artifact_type == "data_quality_report")
    assert retained.payload["symbols_detail"][0]["integrity"] == checks


@pytest.mark.parametrize("change, expected", [
    ({"open": float("nan")}, "open"),
    ({"close": float("inf")}, "close"),
    ({"high": None}, "high"),
    ({"volume": True}, "volume"),
    ({"volume": -1}, "negative_volume_count"),
    ({"close": 13}, "invalid_price_order_count"),
    ({"low": 13}, "invalid_price_order_count"),
])
def test_bad_values_cannot_pass_complete_timestamp_coverage(change, expected):
    """Missing, nonfinite, boolean, negative-volume and inconsistent prices block readiness."""
    fields, row = _inputs()
    result = data_summarize_quality(None, DataQualityRequest(**fields), records=[replace(row, **change)])
    assert result.ok, result.errors
    report = result.data["data_quality_report"]
    assert report["missing_gap_count"] == 0
    assert not report["complete"] and not report["integrity_valid"]
    checks = report["symbols_detail"][0]["integrity"]
    assert checks["invalid_row_count"] == 1
    assert checks.get(expected, checks["invalid_field_counts"].get(expected)) == 1


def test_conflicting_sources_count_duplicate_rows_before_coverage_deduplication():
    """Three records at one timestamp count two excess rows and one duplicate instant."""
    fields, row = _inputs()
    result = data_summarize_quality(None, DataQualityRequest(**fields),
        records=[row, replace(row, source="other", close=10), row])
    report = result.data["data_quality_report"]
    assert report["total_bars"] == 1 and report["missing_gap_count"] == 0
    assert not report["complete"]
    checks = report["symbols_detail"][0]["integrity"]
    assert checks["duplicate_timestamp_count"] == 1
    assert checks["duplicate_row_count"] == 2
    assert checks["row_count"] == 3


def test_empty_scope_has_no_positive_integrity_claim():
    """No observations cannot count as a successful field-validation result."""
    fields, _ = _inputs()
    result = data_summarize_quality(None, DataQualityRequest(**fields), records=[])
    report = result.data["data_quality_report"]
    assert not report["integrity_valid"] and not report["complete"]
