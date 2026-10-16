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

from trader.event_store import NoOpEventStore
from trader.indicators import IndicatorObservation
from trader.signals import Bar, Signal
from trader_standard.bar_signals import record_indicator_events
from trader_standard.indicators import RsiIndicator, SmaIndicator
from trader_standard.signals import RsiThresholdSignal, SmaStretchSignal, BollingerBwmaActionSignal


def _bars():
    return [Bar(datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(minutes=i),
                10+i, 10+i, 10+i, 10+i, 0, None, None) for i in reversed(range(25))]


@pytest.mark.parametrize('signal', [RsiThresholdSignal(RsiIndicator(5)), SmaStretchSignal(SmaIndicator(5)),
                                   BollingerBwmaActionSignal(period=5)])
def test_maintained_observations_preserve_values_and_explicit_units(signal):
    """RSI, SMA stretch and band components retain typed numeric evidence and identities."""
    bars = _bars()
    observations = signal.indicator_values(bars)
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


class _Store(NoOpEventStore):
    def __init__(self):
        self.events = []

    def record_event(self, event_type, payload):
        """Capture the actual event payload for semantic assertions."""
        self.events.append((event_type, payload))


class _Signal(Signal):
    name = 'custom'
    window = 1

    def __init__(self, observations):
        self.observations = observations

    def compute(self, bars):
        """Return a neutral custom signal."""
        return 0

    def indicator_values(self, bars):
        """Supply explicit evidence for boundary validation."""
        return self.observations


def test_unknown_display_is_not_inferred_from_series_name():
    """A custom SMA-like name cannot manufacture price-chart meaning."""
    store = _Store()
    observation = IndicatorObservation('sma_custom', _bars()[0].ts, 1.5)
    record_indicator_events(store, run_id='run', cycle_id='cycle', symbol='X',
                            signal=_Signal([observation]), bars=_bars())
    payload = json.loads(store.events[0][1]['payload'])
    assert payload['metadata']['display']['pane'] == 'unknown'
    assert payload['metadata']['series_id'] == 'sma_custom'
    assert payload['value'] == 1.5


def test_tuple_observations_are_rejected_before_any_event_write():
    """Mixed old/new observations cannot leave a partially written evidence batch."""
    store = _Store()
    observations = [IndicatorObservation('valid', _bars()[0].ts, 1), ('old', 1, _bars()[0].ts)]
    with pytest.raises(TypeError, match='IndicatorObservation'):
        record_indicator_events(store, run_id='run', cycle_id='cycle', symbol='X',
                                signal=_Signal(observations), bars=_bars())
    assert store.events == []
