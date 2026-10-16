"""Research qualification binding and retained replay selection.

Subject: Qualified manifest identity versus immutable observations.
Level: Service-boundary unit tests.
Collaborators: Real identity builders and captures; mutable SQL access forbidden.
Guarantees: Only matching qualified observations bind; retained replay fails closed.
Non-goals: Strategy construction, PostgreSQL adapter and quality methodology.
"""

from dataclasses import asdict, replace

import pytest

from trader_research.data import bind_retained_equity_snapshot, build_replay_data_identity
from trader_research.experiments.backtests.execution import _validate_replay_data_identity
from tests.trader.market_data.test_snapshots import capture
from tests.support.duckdb_store import DuckDBEventStore
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from trader_research.foundation import InMemoryResearchArtifactStore


def test_qualified_capture_ignores_later_mutable_data(monkeypatch):
    """Retained inputs validate without consulting mutable ingestion tables."""
    snapshot = capture()
    manifest = {
        "asset_class": "stocks", "symbols": ["SPY"], "timeframe": "1Min",
        "requested_window": {"start": snapshot.start, "end": snapshot.end},
        "replay_data_identity": build_replay_data_identity(
            snapshot.bars, provider="alpaca", source_policy="observed",
            asset_class="stocks", symbols=["SPY"], timeframe="1Min",
        ).to_dict(),
    }
    bound = bind_retained_equity_snapshot(manifest, snapshot)
    assert bound["equity_snapshot_id"] == snapshot.snapshot_id
    assert bound["dataset_id"].startswith("retained_equity_dataset_")
    assert "equity_snapshot_id" not in manifest

    def reject_read(*args, **kwargs):
        raise AssertionError("Mutable ingestion must not substitute for retained inputs")

    monkeypatch.setattr("trader_research.experiments.backtests.execution.fetch_all_bars", reject_read)
    _, receipt = _validate_replay_data_identity(None, bound, retained_snapshot=snapshot)
    assert receipt["status"] == "passed"
    with pytest.raises(ValueError, match="required"):
        _validate_replay_data_identity(None, bound)
    with pytest.raises(ValueError, match="source"):
        _validate_replay_data_identity(None, {**bound, "equity_snapshot_source": {}},
                                       retained_snapshot=snapshot)
    corrected = replace(snapshot, bars=(replace(snapshot.bars[0], close=101), *snapshot.bars[1:]))
    with pytest.raises(ValueError):
        bind_retained_equity_snapshot(manifest, corrected)


def test_evidence_creation_retains_only_matching_qualified_inputs(tmp_path):
    """Real inventory/quality evidence binds both artifacts to the retained dataset."""
    snapshot = capture()
    saved = []

    class RetentionRecorder:
        def save(self, value):
            saved.append(value)
            return value.snapshot_id

    events = DuckDBEventStore(str(tmp_path / "inputs.duckdb"))
    try:
        for row in snapshot.bars:
            events.record_event("stock_bar_events", {**asdict(row), "ingested_at": row.ts})
        scope = dict(symbols=("SPY",), asset_class="stocks", timeframe="1Min",
                     start=snapshot.start, end=snapshot.end)
        artifacts = InMemoryResearchArtifactStore()
        result = create_data_research_snapshot(
            event_store=events, inventory_request=DataInventoryRequest(**scope),
            quality_request=DataQualityRequest(**scope), requested_by="fixture", actor="Data",
            artifact_store=artifacts, retained_snapshot=snapshot, snapshot_store=RetentionRecorder(),
        )
        assert result.ok, result.errors
        assert saved == [snapshot]
        manifest = result.data["dataset_manifest"]
        report = result.data["data_quality_report"]
        assert manifest["equity_snapshot_id"] == snapshot.snapshot_id
        assert report["dataset_id"] == manifest["dataset_id"]
        changed = replace(snapshot, bars=(replace(snapshot.bars[0], close=101), *snapshot.bars[1:]))
        rejected = create_data_research_snapshot(
            event_store=events, inventory_request=DataInventoryRequest(**scope),
            quality_request=DataQualityRequest(**scope), requested_by="fixture", actor="Data",
            artifact_store=artifacts, retained_snapshot=changed, snapshot_store=RetentionRecorder(),
        )
        assert not rejected.ok
        assert saved == [snapshot]
    finally:
        events.close()
