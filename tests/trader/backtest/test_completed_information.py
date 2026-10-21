"""Prove decision chronology through actual replay and independent timing oracles.

Subject: Completed information, bounded feature access and valuation clocks.
Level: Unit and in-process execution integration.
Collaborators: Real runner, retained source inputs, SQL events and internal broker.
Guarantees: A future close cannot change an earlier decision, fill or valuation;
source labels survive; delayed publication and explicit cutoff violations are handled.
Non-goals: Later executable-price selection, account financing or research profitability.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, InMemoryRecentBarReader
from trader.backtest.replay import _PriceState
from trader.config import build_config
from trader.market_data import RecentBarRequest
from trader.market_data.availability import completed_bar
from trader.portfolio import Position
from trader.signals import Bar, BarTiming
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.market_data.test_snapshots import capture


MINUTE = timedelta(minutes=1)
BOUNDARY = datetime(2026, 1, 2, 15, 0, tzinfo=timezone.utc)  # 10:00 New York


class ObservingRuntimeStrategy(ExecutionHarness):
    """Record actual inputs and emit orders through the public reader extension."""

    def __init__(self):
        self.observations = []

    @property
    def strategy_id(self):
        """Identify the known-answer engineering consumer."""
        return "completed-information-oracle"

    def generate_orders(self, **kwargs):
        """Refuse accidental use of a database-only strategy path."""
        raise AssertionError("The runtime must inject its bounded reader")

    def generate_orders_for_symbol_with_recent_bar_reader(
        self, symbol, *, decision_ts, recent_bar_reader, **kwargs
    ):
        """Use the latest completed close and reject future history requests."""
        request = RecentBarRequest(symbol, "stocks", "1Min", decision_ts, 2)
        bars = recent_bar_reader.read(request)
        with pytest.raises(ValueError, match="decision cutoff"):
            recent_bar_reader.read(replace(request, as_of_ts=decision_ts + MINUTE))
        self.observations.append((decision_ts, bars[0].ts, bars[0].close, bars[0].timing))
        return [{"symbol": symbol, "side": "buy", "qty": bars[0].close / 100,
                 "order_type": "market"}]


def _snapshot(future_close, convention):
    original = capture()
    rows = tuple(replace(row, ts=BOUNDARY + (index - 1) * MINUTE,
                         open=price, high=price, low=price, close=price)
                 for index, (row, price) in enumerate(zip(original.bars, (100, future_close, 120))))
    if convention == "interval_end":
        rows = tuple(replace(row, ts=row.ts + MINUTE) for row in rows)
    return replace(original, bars=rows, start=rows[0].ts, end=rows[-1].ts,
                   source=replace(original.source, timestamp_convention=convention))


def _run(store, snapshot, *, initial_positions=()):
    strategy = ObservingRuntimeStrategy()
    config = build_config({"runtime": {"mode": "backtest"},
                           "market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    result = BacktestRunner(config, BacktestSpec(BOUNDARY, BOUNDARY + MINUTE, "1Min"),
                            strategy=strategy, risk_manager=NoOpRiskManager(),
                            event_store=store, data_snapshot=snapshot,
                            initial_cash=10000, initial_positions=initial_positions).run()
    return strategy.observations, result


@pytest.mark.parametrize("convention", ["interval_start", "interval_end"])
def test_future_close_cannot_change_earlier_real_decision_fill_or_equity(tmp_path, convention):
    """Mutate the 10:00 interval and independently reconcile the unchanged 10:00 account."""
    results = []
    for future_close in (110, 900):
        with_store = DuckDBEventStore(str(tmp_path / f"{convention}-{future_close}.duckdb"))
        try:
            observations, result = _run(with_store, _snapshot(future_close, convention))
            assert result.failed_runs == 0
            assert result.total_runs == 2
            assert observations[0][0] == BOUNDARY
            assert observations[0][2] == 100
            assert observations[0][3] == BarTiming(BOUNDARY - MINUTE, BOUNDARY, BOUNDARY)
            assert observations[1][2] == future_close
            assert result.positions[0].last_price == future_close
            assert result.equity_curve[0].ts == BOUNDARY
            assert result.equity_curve[0].equity == 10000  # 9,900 cash + one share at 100.
            fills = with_store.connection().execute(
                "SELECT fill_ts, fill_qty, fill_price FROM fill_events ORDER BY fill_ts"
            ).fetchall()
            assert fills[0][1:] == (1, 100)
            results.append((observations[0], fills[0], result.equity_curve[0]))
        finally:
            with_store.close()
    assert results[0] == results[1]


def test_delayed_information_is_unavailable_even_after_interval_end():
    """A late publication remains invisible to history and valuation until arrival."""
    bar = Bar(BOUNDARY - MINUTE, 100, 100, 100, 100, 1, None, None,
              BarTiming(BOUNDARY - MINUTE, BOUNDARY, BOUNDARY + MINUTE))
    reader = InMemoryRecentBarReader(bars_by_symbol={"SPY": [bar]}, asset_class="stocks", timeframe="1Min")
    request = RecentBarRequest("SPY", "stocks", "1Min", BOUNDARY, 1)
    state = _PriceState({"SPY": [bar]})
    assert reader.read(request) == ()
    assert state.advance(BOUNDARY) == {}
    assert reader.read(replace(request, as_of_ts=BOUNDARY + MINUTE)) == (bar,)
    assert state.advance(BOUNDARY + MINUTE) == {"SPY": 100}


def test_source_label_and_availability_remain_distinct():
    """The 10:00-start minute cannot supply its close until 10:01."""
    bar = completed_bar(Bar(BOUNDARY, 100, 200, 1, 150, 1, None, None), "1Min")
    assert bar.ts == BOUNDARY
    assert bar.timing == BarTiming(BOUNDARY, BOUNDARY + MINUTE, BOUNDARY + MINUTE)
    with pytest.raises(ValueError, match="interval_start"):
        BarTiming(BOUNDARY, BOUNDARY + MINUTE, BOUNDARY)
    with pytest.raises(ValueError, match="Calendar-dependent"):
        completed_bar(replace(bar, timing=None), "1Month")


def test_missing_opening_cost_basis_cannot_borrow_future_close(tmp_path):
    """Seeded positions cannot obtain a cost basis from after the starting decision."""
    store = DuckDBEventStore(str(tmp_path / "initial.duckdb"))
    snapshot = _snapshot(110, "interval_start")
    # No bar has completed at the replay's opening boundary.
    snapshot = replace(snapshot, bars=snapshot.bars[1:], start=BOUNDARY)
    try:
        with pytest.raises(ValueError, match="explicit average prices"):
            _run(store, snapshot, initial_positions=[Position("SPY", 1, None)])
    finally:
        store.close()


def test_feature_rows_report_completion_and_publication_clocks():
    """Feature provenance uses the completed interval and actual availability, not its label."""
    from trader.strategies import materialize_strategy_context
    from trader_standard.predictions.features import BarFeatureProvider

    timing = BarTiming(BOUNDARY - MINUTE, BOUNDARY, BOUNDARY + MINUTE)
    bar = Bar(BOUNDARY - MINUTE, 100, 100, 100, 100, 1, None, None, timing)
    reader = InMemoryRecentBarReader(bars_by_symbol={"SPY": [bar]}, asset_class="stocks", timeframe="1Min")
    provider = BarFeatureProvider(feature_set={
        "feature_set_id": "clock-oracle", "feature_set_digest": "clock-oracle-v1",
        "schema": [{"name": "close", "transform": {"kind": "bar_field", "field": "close"}}],
    }, decision_scope="per_symbol")
    batch = provider.build(context=materialize_strategy_context(
        decision_ts=BOUNDARY + MINUTE, symbols=["SPY"], asset_class="stocks", timeframe="1Min",
        lookback=provider.required_lookback, reader=reader.at_cutoff(BOUNDARY + MINUTE)))
    assert batch.rows[0].as_of_ts == BOUNDARY
    assert batch.rows[0].availability_ts == BOUNDARY + MINUTE
    assert batch.rows[0].values == {"close": 100}


def test_nonstandard_event_timing_cannot_be_silently_lost_in_mutable_storage():
    """A persistence adapter cannot discard an explicit publication delay or end label."""
    from trader.market_data import StockBarEvent

    event = StockBarEvent("SPY", "1Min", BOUNDARY, BOUNDARY + MINUTE,
                          100, 100, 100, 100, 1, None, None, "fixture",
                          BarTiming(BOUNDARY, BOUNDARY + MINUTE, BOUNDARY + 2 * MINUTE))
    with pytest.raises(ValueError, match="Nonstandard event timing"):
        event.to_payload()
    standard = replace(event, timing=BarTiming(BOUNDARY, BOUNDARY + MINUTE, BOUNDARY + MINUTE))
    assert standard.to_payload()["ts"] == BOUNDARY
