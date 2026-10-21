"""Typed signal evidence and producer-declared plotting semantics.

Subject: Maintained signal observations and event boundary validation.
Level: Deterministic producer integration.
Collaborators: Real signal math/event writer; recording no-op store.
Guarantees: Typed values preserve numeric evidence, IDs and explicit display meaning.
Non-goals: Database projection, execution returns or historical payload migration.
"""
from datetime import datetime, timedelta, timezone
import json

import pytest

from trader.indicators import IndicatorObservation
from trader.signals import Bar, BarTiming
from trader_standard.indicators import RsiIndicator, SmaIndicator
from trader_standard.signals import RsiThresholdSignal, SmaStretchSignal, BollingerBwmaActionSignal
from trader.strategies import SignalObservation, Strategy, StrategyContext, StrategyHost, StrategyOutput
from trader.portfolio import Portfolio
from trader.market_data import RecentBarRequest


def _bars():
    return [Bar(datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(minutes=i),
                10+i, 10+i, 10+i, 10+i, 0, None, None,
                BarTiming(datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(minutes=i-1),
                          datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(minutes=i),
                          datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(minutes=i)))
            for i in reversed(range(25))]


@pytest.mark.parametrize('signal', [RsiThresholdSignal(RsiIndicator(5)), SmaStretchSignal(SmaIndicator(5)),
                                   BollingerBwmaActionSignal(period=5)])
def test_maintained_observations_preserve_values_and_explicit_units(signal):
    """RSI, SMA stretch and band components retain typed numeric evidence and identities."""
    bars = _bars()
    observations = signal.evaluate(bars).observations
    assert all(isinstance(value, IndicatorObservation) for value in observations)
    assert all(value.ts == bars[0].ts for value in observations)
    if isinstance(signal, RsiThresholdSignal):
        assert observations[0].value == 100
        assert observations[0].payload['display']['unit'] == 'index'
    elif isinstance(signal, SmaStretchSignal):
        assert observations[0].value == 32
        assert observations[1].value == pytest.approx(2/32)
        assert observations[1].payload['display']['pane'] == 'secondary'
        assert observations[1].payload['display']['unit'] == 'ratio'
    else:
        assert observations[0].value == 32
        assert observations[1].value > 32 > observations[2].value
        assert observations[3].payload['display']['unit'] == 'ratio'


class _Store:
    def __init__(self):
        self.events = []

    def record_event(self, event_type, payload):
        """Capture the actual event payload for semantic assertions."""
        self.events.append((event_type, payload))


class _Reader:
    """Return the finite latest-first bars supplied to the host."""

    def __init__(self, bars):
        self.bars = tuple(bars)

    def read(self, request: RecentBarRequest):
        """Serve only the requested bounded window."""
        return self.bars[: request.limit]


class _EvidenceStrategy(Strategy):
    """Emit one maintained signal so the host owns its indicator evidence."""

    strategy_id = "indicator-evidence"
    required_lookback = 5

    def evaluate(self, context: StrategyContext):
        """Convert a pure signal evaluation into bounded host evidence."""
        evaluation = SmaStretchSignal(SmaIndicator(5)).evaluate(context.windows["X"])
        return StrategyOutput(signals=(SignalObservation(
            signal_name="sma_stretch",
            symbol="X",
            evaluation_scope="per_symbol",
            value=evaluation.value,
            indicators=evaluation.observations,
        ),))


def test_unknown_display_is_not_inferred_from_series_name():
    """The host persists explicit display metadata from a bounded signal observation."""
    store = _Store()
    host = StrategyHost(_EvidenceStrategy(), symbols=("X",), asset_class="stocks", timeframe="1Min")
    host.generate_orders_with_recent_bar_reader(
        run_id="run", cycle_id="cycle", decision_ts=_bars()[0].ts,
        event_store=store, portfolio=Portfolio.empty(), recent_bar_reader=_Reader(_bars()),
    )
    indicator = next(
        payload
        for kind, payload in store.events
        if kind == "indicator_events" and payload["indicator_name"] == "sma_stretch_pct_5"
    )
    metadata = json.loads(indicator["payload"])["metadata"]
    assert metadata["display"]["pane"] == "secondary"
    assert metadata["series_id"] == "sma_stretch_pct_5"
    assert indicator["value"] == pytest.approx(2 / 32)


def test_tuple_observations_are_rejected_before_any_event_write():
    """The canonical signal observation rejects malformed indicator evidence before host writes."""
    store = _Store()
    observations = [IndicatorObservation('valid', _bars()[0].ts, 1), ('old', 1, _bars()[0].ts)]
    with pytest.raises(TypeError, match='IndicatorObservation'):
        SignalObservation("custom", "X", "per_symbol", 0, indicators=tuple(observations))
    assert store.events == []
