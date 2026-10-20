"""Shared helpers for standard bar-backed signal computation."""

from __future__ import annotations

from trader.operational import operational_event

import json
from datetime import datetime, timezone
from typing import Sequence

from trader.event_store import EventStore
from trader.indicators import IndicatorObservation
from trader.identifiers import deterministic_signal_event_id
from trader.market_data import RecentBarReader, RecentBarRequest, StoredRecentBarReader
from trader.signals import Bar, Signal, SignalEvaluation


def max_window_for_signals(signals: Sequence[Signal]) -> int:
    """Return the largest bar lookback required by a non-empty signal set."""
    if not signals:
        raise ValueError("At least one Signal must be provided")
    return max(signal.window for signal in signals)


def fetch_recent_bars(
    event_store: EventStore,
    *,
    asset_class: str,
    symbol: str,
    timeframe: str,
    limit: int,
    as_of_ts: datetime | None = None,
    recent_bar_reader: RecentBarReader | None = None,
) -> list[Bar]:
    """Fetch recent OHLCV bars for a symbol/timeframe in latest-first order.

    Stored/provider bars are interval-start labelled. Only intervals completed by
    `as_of_ts` (or the current UTC clock when omitted) are returned. A supplied
    reader owns explicit interval timing, including retained end-labelled data.
    """
    if recent_bar_reader is not None and as_of_ts is None:
        raise ValueError("recent-bar reader calls require an as_of_ts")
    reader = recent_bar_reader or StoredRecentBarReader(event_store)
    request = RecentBarRequest(
        symbol=symbol, asset_class=asset_class,
        timeframe=timeframe, as_of_ts=as_of_ts or datetime.now(timezone.utc), limit=limit,
    )
    return list(reader.read(request))


def compute_signal_map(
    *,
    signals: Sequence[Signal],
    bars: Sequence[Bar],
    event_store: EventStore | None = None,
    run_id: str | None = None,
    cycle_id: str | None = None,
    symbol: str | None = None,
) -> dict[str, float]:
    """Compute signal values and persist indicator audit events when possible.

    Individual signal failures are logged and skipped so one bad signal does not
    prevent the strategy from using other available signals.
    """
    evaluations = compute_signal_evaluations(signals=signals, bars=bars, symbol=symbol)
    output = {name: float(evaluation.value) for name, evaluation in evaluations.items()}
    for signal in signals:
        evaluation = evaluations.get(signal.name)
        if evaluation is None:
            continue
        try:
            record_indicator_events(
                event_store,
                run_id=run_id,
                cycle_id=cycle_id,
                symbol=symbol,
                signal=signal,
                observations=evaluation.observations,
            )
        except Exception:
            operational_event(
                'trader_standard.bar_signals.indicator_values_failed',
                'Indicator values failed',
                level='WARNING',
                fields={
                    'signal': signal.name,
                    'symbol': symbol or '<unknown>',
                },
            )
    return output


def compute_signal_evaluations(
    *,
    signals: Sequence[Signal],
    bars: Sequence[Bar],
    symbol: str | None = None,
) -> dict[str, SignalEvaluation]:
    """Evaluate signals without persistence or runtime authority.

    The returned evaluations contain the scalar and typed indicator observations
    from the same bounded latest-first bar window. Hosts decide whether and where
    to persist those values.
    """
    output: dict[str, SignalEvaluation] = {}
    for signal in signals:
        try:
            evaluation = signal.evaluate(bars[: signal.window])
            if not isinstance(evaluation, SignalEvaluation):
                raise TypeError("Signal.evaluate must return SignalEvaluation")
            output[signal.name] = evaluation
        except Exception:
            operational_event(
                'trader_standard.bar_signals.signal_compute_failed',
                'Signal compute failed',
                level='WARNING',
                fields={'signal': signal.name, 'symbol': symbol or '<unknown>'},
            )
    return output


def record_indicator_events(
    event_store: EventStore | None,
    *,
    run_id: str | None,
    cycle_id: str | None,
    symbol: str | None,
    signal: Signal,
    observations: Sequence[IndicatorObservation],
) -> None:
    """Persist normalized indicator telemetry for one signal evaluation.

    Missing event-store or correlation identifiers make telemetry optional; the
    function returns without writing so signal computation can still proceed.
    """
    if event_store is None or not run_id or not cycle_id or not symbol:
        return
    indicators = tuple(observations)
    if any(not isinstance(indicator, IndicatorObservation) for indicator in indicators):
        raise TypeError("SignalEvaluation.observations must contain IndicatorObservation values")
    for indicator in indicators:
        indicator_name, value, bar_ts = indicator.indicator_name, indicator.scalar_value, indicator.ts
        payload_document = indicator.to_payload()
        metadata = dict(payload_document.get("metadata", {})) if payload_document else {}
        metadata.setdefault("series_id", indicator_name)
        metadata.setdefault("series_label", indicator_name)
        metadata.setdefault("display", {"pane": "unknown", "scale_group": "unknown", "unit": "unknown", "series_kind": "line"})
        metadata["signal_name"] = signal.name
        metadata["signal_event_id"] = deterministic_signal_event_id(run_id, cycle_id, symbol, signal.name)
        payload = json.dumps(
            {
                "indicator_name": indicator_name,
                "ts": bar_ts,
                "value": payload_document.get("value") if payload_document else value,
                "metadata": metadata,
            },
            default=str,
            sort_keys=True,
        )
        event_store.record_event(
            "indicator_events",
            {
                "run_id": run_id,
                "session_id": run_id,
                "cycle_id": cycle_id,
                "symbol": symbol,
                "indicator_name": indicator_name,
                "value": value,
                "bar_ts": bar_ts,
                "payload": payload,
            },
        )
