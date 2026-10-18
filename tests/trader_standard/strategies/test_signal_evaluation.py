"""Single evaluation, exact reference mathematics and optional evidence failure.

Subject: Maintained finite-window SignalEvaluation and its strategy helper boundary.
Level: Contract and real producer integration.
Collaborators: All seven maintained signals/indicators, a recording store and log sink.
Guarantees: Frozen pre-refactor values/evidence/errors match exactly; series compute once.
Non-goals: Incremental lifetime indicators, concurrency or PostgreSQL throughput.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
import io
import json
import math
from pathlib import Path

import pytest

from trader.signals import Bar, Signal, SignalEvaluation
from trader_standard import indicators, signals
from trader_standard.bar_signals import compute_signal_map
from tests.trader_standard.strategies.test_indicator_evidence import _Store


def maintained():
    """Construct the exact parameters captured from clean commit 0da86ec."""
    return [signals.SmaCrossoverSignal(indicators.SmaIndicator(3), indicators.SmaIndicator(8)),
        signals.EmaCrossoverSignal(indicators.EmaIndicator(3), indicators.EmaIndicator(8)),
        signals.RsiThresholdSignal(indicators.RsiIndicator(8)),
        signals.SmaStretchSignal(indicators.SmaIndicator(8)),
        signals.MacdCrossoverSignal(indicators.MacdIndicator(3, 8, 3)),
        signals.BollingerBandSignal(indicators.BollingerBandsIndicator(8)),
        signals.BollingerBwmaActionSignal(8)]


def case_bars(shape, count):
    """Rebuild declared inputs without deriving expected signal output."""
    values = [{"flat": 100., "zero": 0., "rising": 100. + i, "falling": 100. - i,
        "oscillating": 100 + 10 * math.sin(i / 2),
        "nan": float("nan") if i == count - 1 else 100. + i}[shape] for i in range(count)]
    return [Bar(datetime(2026, 1, 5, tzinfo=timezone.utc) + timedelta(minutes=i), p, p, p, p, 1, None, None)
            for i, p in reversed(list(enumerate(values)))]


REFERENCE = json.loads((Path(__file__).parent / "fixtures/signal_evaluation_reference.json").read_text())


@pytest.mark.parametrize("case", REFERENCE["cases"], ids=lambda c: f'{c["class"]}-{c["shape"]}-{c["count"]}')
def test_reference_values_evidence_and_warmup_errors_are_exact(case):
    """All original scalar, metadata and numerical edge behaviour survives the hard cutover."""
    signal = next(s for s in maintained() if type(s).__name__ == case["class"])
    bars = case_bars(case["shape"], case["count"])
    if "error" in case:
        with pytest.raises(Exception) as raised:
            signal.evaluate(bars)
        assert type(raised.value).__name__ == case["error"]["type"]
        assert str(raised.value) == case["error"]["message"]
    else:
        result = signal.evaluate(bars)
        actual = {"value": result.value, "observations": [o.to_payload() for o in result.observations]}
        # JSON comparison preserves exact float encodings and handles retained NaNs.
        assert json.dumps(actual, sort_keys=True) == json.dumps(case["expected"], sort_keys=True)


@pytest.mark.parametrize("signal", maintained(), ids=lambda s: type(s).__name__)
@pytest.mark.parametrize("record", [False, True])
def test_each_indicator_series_is_calculated_once_per_evaluation(monkeypatch, signal, record):
    """Turning evidence on never triggers a second calculation of a component series."""
    calls = Counter()
    observed_instances = []
    for cls in (indicators.SmaIndicator, indicators.EmaIndicator, indicators.RsiIndicator,
                indicators.BollingerBandsIndicator, indicators.MacdIndicator):
        original = cls.compute_series

        def counted(self, bars, original=original):
            observed_instances.append(self)  # Retain temporary MACD components against ID reuse.
            calls[id(self)] += 1
            return original(self, bars)

        monkeypatch.setattr(cls, "compute_series", counted)
    store = _Store() if record else None
    result = compute_signal_map(signals=[signal], bars=case_bars("oscillating", 40),
        event_store=store, run_id="run", cycle_id="cycle", symbol="X")
    assert signal.name in result and calls
    assert all(count == 1 for count in calls.values())
    if record:
        assert store.events


def test_optional_evidence_failure_retains_value_and_useful_diagnostics():
    """A broken signal is skipped; invalid optional evidence cannot erase a valid scalar."""
    from trader_logging import RuntimeLogger, LogConfig
    from trader.operational import operational_logging

    class BrokenSignal(Signal):
        name, window = "broken", 1

        def evaluate(self, bars):
            """Fail the scalar calculation before producing an evaluation."""
            raise ValueError("private source")

    class BrokenEvidence(Signal):
        name, window = "evidence", 1

        def evaluate(self, bars):
            """Supply a valid scalar with deliberately invalid optional evidence."""
            return SignalEvaluation(1.0, ("invalid",))

    stream = io.StringIO()
    with operational_logging(RuntimeLogger("signal", LogConfig(format="json"), stream)):
        result = compute_signal_map(signals=[BrokenSignal(), BrokenEvidence()], bars=case_bars("flat", 1),
            event_store=_Store(), run_id="run", cycle_id="cycle", symbol="X")
    assert result == {"evidence": 1.0}
    assert "signal_compute_failed" in stream.getvalue()
    assert "indicator_values_failed" in stream.getvalue()
    assert "private source" not in stream.getvalue()
