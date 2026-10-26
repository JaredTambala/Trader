"""Exact retained inputs at the Console preflight and worker boundaries.

Subject: Frozen selection validation, coverage and concrete replay handoff.
Level: Adapter unit and in-process replay integration.
Collaborators: Real snapshot/core runner/DuckDB, controlled snapshot storage read,
and a mutable aggregate coverage double; no external provider or PostgreSQL.
Guarantees: Scope/source drift and missing snapshots fail before execution;
retained replay ignores changed ordinary bars and missing retained warmup.
Non-goals: Database retention durability, qualification findings, corporate action
application, strategy admission and scientific study acceptance.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from trader.backtest.invocation import execute_resolved_backtest
from trader.config import build_config
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord
from trader_console_api.backtest_executor import BacktestDefinitionExecutor
from trader_console_api.contracts import BacktestPreflightRequest
from trader_console_api.data_scope_contracts import DataScopeSourcePolicy, SavedDataScope
from trader_console_api.equity_snapshot_replay import (
    PostgresEquitySnapshotReplayReader, load_qualified_equity_snapshot,
)
from trader_console_api.services.catalogue import PreflightService
from trader_standard.catalogue import maintained_catalogue
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_console_api.services.test_backtest_executor import _definition
from tests.trader_console_api.support import implementation_lineage


@pytest.fixture(autouse=True)
def admitted_implementation_boundary(monkeypatch):
    """Isolate replay/runner contracts from separately tested Research admission."""
    monkeypatch.setattr(
        "trader_console_api.backtest_executor._revalidate_implementation_admission",
        lambda config, definition: None,
    )


def _inputs():
    definition = _definition()
    source = EquitySnapshotSource(
        provider="fixture", endpoint="https://example.test/bars", feed="declared-fixture",
        adjustment="raw", timestamp_convention="interval_end",
        extracted_at=definition.end + timedelta(days=1),
        security_ids=(("AAPL", "fixture-aapl"),), identity_observed_at=definition.start,
        symbol_mapping_asof="fixture-observation", corporate_action_policy="unqualified",
    )
    bars = tuple(BarRecord("AAPL", "1Min", definition.start + timedelta(minutes=i),
        100+i, 101+i, 99+i, 100+i, 100, None, None, "fixture") for i in (0, 30, 60))
    snapshot = EquitySnapshot(source, "1Min", definition.start, definition.end, bars)
    handoff = definition.data_scope.model_copy(update={"source_policy": DataScopeSourcePolicy(
        provider="fixture", source="fixture", equity_snapshot_id=snapshot.snapshot_id,
        equity_source=source.to_dict(), calendar_id="fixture-calendar",
        corporate_actions_status="unqualified",
    )})
    return definition.model_copy(update={"data_scope": handoff}), snapshot


def _storage(monkeypatch, snapshot):
    @contextmanager
    def connect(dsn):
        assert "default_transaction_read_only=on" in dsn
        yield object()

    monkeypatch.setattr("trader_console_api.equity_snapshot_replay.psycopg.connect", connect)
    def load(self, snapshot_id):
        if snapshot is None:
            raise ValueError("Equity snapshot not found")
        return snapshot
    monkeypatch.setattr("trader_console_api.equity_snapshot_replay.PostgresEquitySnapshotStore.load", load)


class _MutableCoverage:
    async def backtest_coverage(self, **kwargs):
        raise AssertionError("Frozen snapshot preflight must not query mutable bars")


class _SavedScope:
    def __init__(self, handoff):
        self.handoff = handoff

    async def get(self, saved_scope_id):
        return SavedDataScope(**self.handoff.model_dump(), scope_id="fixture", name="fixture",
            research_role="backtest_authoring", created_by="fixture", idempotency_key="fixture",
            created_at=self.handoff.start, updated_at=self.handoff.start)


def _preflight(definition, reader):
    service = PreflightService(_MutableCoverage(), maintained_catalogue(),
        _SavedScope(definition.data_scope), snapshot_replay_reader=reader)
    return asyncio.run(service.preflight(BacktestPreflightRequest.model_validate(definition.model_dump())))


def test_snapshot_preflight_uses_retained_completed_coverage(monkeypatch):
    """Changing ordinary bars cannot widen or replace selected retained coverage."""
    definition, snapshot = _inputs()
    _storage(monkeypatch, snapshot)
    result = _preflight(definition, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert result.valid
    assert result.coverage[0].bar_count == 3
    assert result.coverage[0].last_ts == definition.end
    assert result.coverage[0].warmup_satisfied


@pytest.mark.parametrize("configured", [False, True])
def test_missing_snapshot_blocks_preflight_without_mutable_fallback(monkeypatch, configured):
    """An unconfigured reader or absent retained capture cannot pass aggregate coverage."""
    definition, _ = _inputs()
    _storage(monkeypatch, None)
    reader = PostgresEquitySnapshotReplayReader("dbname=fixture") if configured else None
    result = _preflight(definition, reader)
    assert not result.valid
    assert "equity_snapshot_unavailable" in {issue.code for issue in result.issues}


def test_retained_warmup_cannot_be_satisfied_by_mutable_history(monkeypatch):
    """Requested warmup remains missing when it lies outside the exact saved capture."""
    definition, snapshot = _inputs()
    _storage(monkeypatch, snapshot)
    coverage = asyncio.run(PostgresEquitySnapshotReplayReader("dbname=fixture").coverage(
        definition.data_scope, lookback_bars=2))
    assert not coverage[0].warmup_satisfied
    assert coverage[0].bar_count == 3
    definition = definition.model_copy(update={
        "strategy_profile_id": "bollinger_band",
        "strategy_parameters": {"period": 2, "stddev_multiplier": 2, "target_qty_when_long": 1},
        "strategy_implementation_lineage": implementation_lineage("bollinger_band"),
    })
    result = _preflight(definition, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert not result.valid
    assert "warmup_unavailable" in {issue.code for issue in result.issues}


def test_parent_capture_supplies_only_required_warmup_without_widening_trading_scope(monkeypatch):
    """A nonzero-lookback strategy uses bounded retained history and excludes future rows."""
    definition, selected = _inputs()
    earlier = tuple(replace(selected.bars[0], ts=selected.start - timedelta(minutes=i))
        for i in range(1, 5))
    future = tuple(replace(selected.bars[-1], ts=selected.end + timedelta(minutes=i))
        for i in range(1, 3))
    parent = replace(selected, start=selected.start - timedelta(minutes=4),
        end=selected.end + timedelta(minutes=2), bars=(*earlier, *selected.bars, *future))
    policy = definition.data_scope.source_policy.model_copy(update={"equity_snapshot_id": parent.snapshot_id})
    definition = definition.model_copy(update={
        "data_scope": definition.data_scope.model_copy(update={"source_policy": policy}),
        "strategy_profile_id": "bollinger_band",
        "strategy_parameters": {"period": 2, "stddev_multiplier": 2, "target_qty_when_long": 1},
        "strategy_implementation_lineage": implementation_lineage("bollinger_band"),
    })
    _storage(monkeypatch, parent)
    result = _preflight(definition, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert result.valid
    assert result.normalized_definition.start == selected.start
    assert result.normalized_definition.end == selected.end
    assert result.coverage[0].warmup_bars == 3
    assert result.coverage[0].warmup_satisfied
    assert result.coverage[0].bar_count == 6
    assert result.coverage[0].first_ts == selected.start - timedelta(minutes=3)
    assert result.coverage[0].last_ts == selected.end


@pytest.mark.parametrize("change", ["identity", "source", "window", "symbols", "timeframe", "missing"])
def test_worker_rejects_missing_or_mismatched_snapshot_before_execution(monkeypatch, change):
    """No producer starts when retained capture identity or exact saved scope has drifted."""
    definition, snapshot = _inputs()
    policy = definition.data_scope.source_policy
    handoff = definition.data_scope
    if change == "identity":
        policy = policy.model_copy(update={"equity_snapshot_id": "equity-snapshot-v1:" + "a" * 64})
    elif change == "source":
        policy = policy.model_copy(update={"equity_source": replace(snapshot.source, feed="other").to_dict()})
    elif change == "window":
        handoff = handoff.model_copy(update={"end": handoff.end + timedelta(minutes=1)})
        definition = definition.model_copy(update={"end": handoff.end})
    elif change == "symbols":
        handoff = handoff.model_copy(update={"symbols": ("MSFT",)})
        definition = definition.model_copy(update={"symbols": handoff.symbols})
    elif change == "timeframe":
        handoff = handoff.model_copy(update={"timeframe": "5Min"})
        definition = definition.model_copy(update={"timeframe": handoff.timeframe})
    _storage(monkeypatch, None if change == "missing" else snapshot)
    definition = definition.model_copy(update={"data_scope": handoff.model_copy(update={"source_policy": policy})})
    def execute(*args, **kwargs):
        raise AssertionError("Producer started before snapshot verification")
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", execute)
    executor = BacktestDefinitionExecutor(SimpleNamespace(pg_dsn="dbname=fixture"), maintained_catalogue())
    async def progress(*args):
        pass
    with pytest.raises(ValueError):
        asyncio.run(executor.execute(definition, run_id="rejected", progress=progress))


def test_snapshot_worker_replays_retained_values_despite_mutated_ordinary_bars(monkeypatch, tmp_path):
    """The real runner values the retained prices and never loads changed ingestion rows."""
    definition, snapshot = _inputs()
    _storage(monkeypatch, snapshot)
    payload = definition.model_dump()
    payload["initial_positions"] = [{"symbol": "AAPL", "qty": 1, "avg_price": 100}]
    definition = type(definition).model_validate(payload)
    store = DuckDBEventStore(str(tmp_path / "snapshot-worker.duckdb"))
    for row in snapshot.bars:
        store.record_event("stock_bar_events", {
            "symbol": row.symbol, "timeframe": row.timeframe, "ts": row.ts,
            "ingested_at": row.ts, "open": 900, "high": 901, "low": 899,
            "close": 900, "volume": 100, "trade_count": None, "vwap": None,
            "source": "fixture",
        })
    results = []
    def execute(request, **kwargs):
        assert request.data_snapshot == snapshot
        result = execute_resolved_backtest(request, event_store=store, **kwargs)
        results.append(result)
        return result
    def mutable_load(*args, **kwargs):
        raise AssertionError("Frozen replay read mutable ingestion bars")
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", execute)
    monkeypatch.setattr("trader.backtest.core.load_bar_window", mutable_load)
    config = replace(build_config({"market_data": {"asset_class": "stocks", "symbols": ["AAPL"]}}),
        pg_dsn="dbname=fixture", event_store="noop")
    async def progress(*args):
        pass
    try:
        outcome = asyncio.run(BacktestDefinitionExecutor(config, maintained_catalogue()).execute(
            definition, run_id="retained-worker", progress=progress))
        assert outcome.status == "completed"
        assert results[0].review_scope.data_snapshot_id == snapshot.snapshot_id
        assert results[0].equity_curve[-1].equity == 100_160
    finally:
        store.close()


def test_incomplete_source_identity_rejected_before_database_read(monkeypatch):
    """A snapshot marker without complete provenance cannot create an execution request."""
    definition, snapshot = _inputs()
    policy = definition.data_scope.source_policy.model_copy(update={"equity_source": None})
    handoff = definition.data_scope.model_copy(update={"source_policy": policy})
    _storage(monkeypatch, snapshot)
    with pytest.raises(ValueError, match="complete source identity"):
        load_qualified_equity_snapshot("dbname=fixture", handoff)


def test_sparse_year_budget_counts_verified_rows_not_closed_hours(monkeypatch):
    """A long retained window fits an explicit small budget when few bars exist."""
    definition, snapshot = _inputs()
    end = definition.start + timedelta(days=366)
    snapshot = replace(snapshot, end=end)
    policy = definition.data_scope.source_policy.model_copy(update={"equity_snapshot_id": snapshot.snapshot_id})
    handoff = definition.data_scope.model_copy(update={"end": end, "source_policy": policy})
    definition = definition.model_copy(update={
        "end": end, "data_scope": handoff,
        "resource_limits": definition.resource_limits.model_copy(update={"max_cycles": 3, "max_bars": 3}),
        "assumptions": definition.assumptions.model_copy(update={"allow_price_carry_forward": True}),
    })
    _storage(monkeypatch, snapshot)
    result = _preflight(definition, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert result.valid
    assert result.normalized_definition.end == end
    assert result.coverage[0].bar_count == 3
    assert "retained_window_ends_after_last_bar" in {issue.code for issue in result.issues}
    smaller = definition.model_copy(update={
        "resource_limits": definition.resource_limits.model_copy(update={"max_cycles": 2, "max_bars": 2}),
    })
    denied = _preflight(smaller, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert not denied.valid
    assert {"cycle_budget_exceeded", "bar_budget_exceeded"} <= {issue.code for issue in denied.issues}


def test_retained_tail_requires_explicit_price_carry_policy(monkeypatch):
    """A verified source window cannot bypass a request forbidding prior-price marks."""
    definition, snapshot = _inputs()
    snapshot = replace(snapshot, end=snapshot.end + timedelta(minutes=5))
    handoff = definition.data_scope.model_copy(update={
        "end": snapshot.end,
        "source_policy": definition.data_scope.source_policy.model_copy(update={"equity_snapshot_id": snapshot.snapshot_id}),
    })
    definition = definition.model_copy(update={
        "end": snapshot.end, "data_scope": handoff,
        "assumptions": definition.assumptions.model_copy(update={"allow_price_carry_forward": False}),
    })
    _storage(monkeypatch, snapshot)
    result = _preflight(definition, PostgresEquitySnapshotReplayReader("dbname=fixture"))
    assert not result.valid
    assert "data_coverage_incomplete" in {issue.code for issue in result.issues}


@pytest.mark.parametrize("convention", ["interval_start", "interval_end"])
@pytest.mark.parametrize("lookback", [0, 2, 8])
def test_counted_coverage_matches_core_completion_and_warmup(monkeypatch, convention, lookback):
    """Coverage matches actual replay clocks without constructing duplicate replay objects."""
    from trader.market_data.availability import bar_available_at

    definition, selected = _inputs()
    rows = tuple(replace(selected.bars[0], ts=selected.start + timedelta(minutes=i)) for i in range(-4, 65))
    snapshot = replace(selected, source=replace(selected.source, timestamp_convention=convention),
        start=selected.start - timedelta(minutes=4), end=selected.end + timedelta(minutes=4), bars=rows)
    handoff = definition.data_scope.model_copy(update={"source_policy": definition.data_scope.source_policy.model_copy(
        update={"equity_snapshot_id": snapshot.snapshot_id, "equity_source": snapshot.source.to_dict()})})
    actual = snapshot.replay_bars(symbols=handoff.symbols, timeframe=handoff.timeframe,
        start=handoff.start, end=handoff.end, lookback_bars=lookback)["AAPL"]
    clocks = [bar_available_at(row) for row in actual]
    _storage(monkeypatch, snapshot)

    def forbidden(*args, **kwargs):
        raise AssertionError("Preflight must not materialize core replay bars")

    monkeypatch.setattr(EquitySnapshot, "replay_bars", forbidden)
    coverage = asyncio.run(PostgresEquitySnapshotReplayReader("dbname=fixture").coverage(handoff, lookback_bars=lookback))[0]
    assert coverage.bar_count == len(actual)
    assert coverage.first_ts == min(clocks)
    assert coverage.last_ts == max(clocks)
    assert coverage.warmup_satisfied == (sum(ts < handoff.start for ts in clocks) >= lookback)
