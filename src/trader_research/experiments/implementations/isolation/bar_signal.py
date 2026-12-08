"""Value-only wire format for the core bar Signal and its audit observations."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import datetime
from math import isfinite

from trader.indicators import IndicatorObservation
from trader.signals import Bar, BarTiming, Signal, SignalEvaluation
from trader_standard.bar_signals import compute_signal_evaluations


SHORT_HISTORY = "Core caller returned no signal for insufficient history"


def require_signal(instance: object, window: int) -> Signal:
    """Verify the submitted factory against the installed base class and reviewed window."""
    if not isinstance(instance, Signal) or Signal not in type(instance).__mro__:
        raise ValueError("Factory must return a concrete subclass of trader.signals.Signal")
    if type(instance.window) is not int or instance.window != window:
        raise ValueError("Signal.window must match the accepted number of bars")
    if not isinstance(instance.name, str) or not instance.name.strip():
        raise ValueError("Signal.name must be a nonempty stable name")
    return instance


def encode_bars(bars: Sequence[Bar]) -> list[dict]:
    """Send explicit bar values and availability times to the isolated worker."""
    serialized = []
    for bar in bars:
        fields = asdict(bar)
        fields["ts"] = bar.ts.isoformat()
        if bar.timing:
            fields["timing"] = {key: value.isoformat() for key, value in asdict(bar.timing).items()}
        serialized.append(fields)
    return serialized


def decode_bars(sample: object, window: int = 0) -> tuple[Bar, ...]:
    """Reconstruct latest-first OHLCV rows, optionally enforcing the fixture length."""
    if not isinstance(sample, list) or not window <= len(sample) <= 4096:
        raise ValueError("Supply at least the accepted number of completed bars")
    bars: list[Bar] = []
    for row in sample:
        if not isinstance(row, dict):
            raise ValueError("Each input must be an OHLCV bar")
        values = dict(row)
        try:
            values["ts"] = datetime.fromisoformat(values["ts"])
            if values.get("timing") is not None:
                values["timing"] = BarTiming(**{k: datetime.fromisoformat(v) for k, v in values["timing"].items()})
            bar = Bar(**values)
            valid = (bar.ts.utcoffset() is not None and all(type(x) in (float, int) and isfinite(x)
                     for x in (bar.open, bar.high, bar.low, bar.close, bar.volume))
                     and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
                     and bar.volume >= 0)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid OHLCV bar") from exc
        if not valid or bars and bar.ts >= bars[-1].ts:
            raise ValueError("OHLCV bars must be finite and ordered latest first")
        bars.append(bar)
    return tuple(bars)


def call_bar_signal(instance: Signal, bars: Sequence[Bar]) -> dict:
    """Exercise the actual caller, retaining its decision on a short input window."""
    evaluations = compute_signal_evaluations(signals=[instance], bars=bars)
    if instance.name not in evaluations:
        if len(bars) < instance.window:
            raise ValueError(SHORT_HISTORY)
        raise ValueError("Core bar caller received no valid SignalEvaluation")
    return encode_evaluation(evaluations[instance.name])


def encode_evaluation(evaluation: SignalEvaluation) -> dict:
    """Preserve the scalar decision and its typed observations across the worker boundary."""
    if type(evaluation.value) not in (int, float) or not isfinite(evaluation.value):
        raise ValueError("SignalEvaluation.value must be finite")
    if any(not isinstance(item, IndicatorObservation) for item in evaluation.observations):
        raise ValueError("SignalEvaluation must contain typed indicator observations")
    return {"value": float(evaluation.value), "observations": [item.to_payload() for item in evaluation.observations]}


def decode_evaluation(payload: Mapping) -> SignalEvaluation:
    """Reconstitute the real return type for the host's ordinary bar caller."""
    observations = tuple(IndicatorObservation(item["indicator_name"], datetime.fromisoformat(item["ts"]),
                                              item["value"], item["metadata"]) for item in payload["observations"])
    return SignalEvaluation(payload["value"], observations)
