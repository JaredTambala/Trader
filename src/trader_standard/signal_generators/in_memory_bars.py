"""In-memory bar-based signal generator for backtests."""

from __future__ import annotations

from trader.operational import operational_event

from bisect import bisect_right
from datetime import datetime, timezone
from typing import Iterable, Mapping, Sequence

from trader.event_store import EventStore
from trader.signals import Bar, Signal
from trader.signal_generators import SignalGenerator

from trader_standard.bar_signals import compute_signal_map, max_window_for_signals


class InMemoryBarsSignalGenerator(SignalGenerator):
    """Compute bar-based signals from preloaded bars for backtests and tests.

    Bars are sorted chronologically during initialization, then sliced into
    latest-first windows at each requested decision timestamp.
    """

    def __init__(
        self,
        *,
        bars_by_symbol: Mapping[str, Sequence[Bar]],
        signals: Sequence[Signal],
        symbols: Iterable[str] | None = None,
        timeframe: str | None = None,
        event_store: EventStore | None = None,
    ) -> None:
        """Normalize bars, symbols, and signal definitions for deterministic reads."""
        if not signals:
            raise ValueError("At least one Signal must be provided")
        self._signals = tuple(signals)
        self._symbols = tuple(symbols) if symbols is not None else tuple(bars_by_symbol.keys())
        self._timeframe = timeframe or "<unknown>"
        self._event_store = event_store
        self._bars_by_symbol: dict[str, list[Bar]] = {}
        self._timestamps_by_symbol: dict[str, list[datetime]] = {}
        for symbol, bars in bars_by_symbol.items():
            ordered = sorted(bars, key=lambda bar: bar.ts)
            self._bars_by_symbol[symbol] = ordered
            self._timestamps_by_symbol[symbol] = [_normalize_timestamp(bar.ts) for bar in ordered]

    @property
    def signals(self) -> Sequence[Signal]:
        """Return the ordered signal definitions evaluated for every configured symbol in output maps."""
        return self._signals

    @property
    def symbols(self) -> Sequence[str]:
        """Return the configured symbol universe in caller-provided deterministic order for generation."""
        return self._symbols

    @property
    def supports_symbol_generation(self) -> bool:
        """Report that this generator can evaluate one requested symbol independently for streaming."""
        return True

    def generate(
        self,
        *,
        as_of_ts: datetime | None = None,
        run_id: str | None = None,
        cycle_id: str | None = None,
    ) -> Mapping[str, Mapping[str, float]]:
        """Generate per-symbol signal maps from preloaded bars at an optional cutoff.

        Bars are sliced chronologically up to `as_of_ts`, reversed into latest-first
        windows, skipped with warnings when insufficient, and passed to the shared
        signal-map helper with run/cycle IDs for telemetry.
        """
        max_window = max_window_for_signals(self._signals)
        cutoff = _normalize_timestamp(as_of_ts) if as_of_ts else None
        pass  # Host decision diagnostics own normal strategy narration.
        output: dict[str, dict[str, float]] = {}
        for symbol in self._symbols:
            bars = self._bars_by_symbol.get(symbol, [])
            timestamps = self._timestamps_by_symbol.get(symbol, [])
            if not bars:
                continue
            if cutoff is None:
                window_bars = bars[-max_window:]
            else:
                idx = bisect_right(timestamps, cutoff) - 1
                if idx < 0:
                    continue
                start = max(0, idx + 1 - max_window)
                window_bars = bars[start : idx + 1]
            if len(window_bars) < max_window:
                operational_event(
                    'trader_standard.signal_generators.in_memory_bars.skipping_signal_generation_due_to_insufficient_bars',
                    'Skipping signal generation due to insufficient bars',
                    level='WARNING',
                    fields={
                        'symbol': symbol,
                        'have': len(window_bars),
                        'need': max_window,
                    },
                )
                continue
            latest_first = list(reversed(window_bars))
            symbol_signals = compute_signal_map(
                signals=self._signals,
                bars=latest_first,
                event_store=self._event_store,
                run_id=run_id,
                cycle_id=cycle_id,
                symbol=symbol,
            )
            if symbol_signals:
                output[symbol] = symbol_signals
        return output

    def generate_for_symbol(
        self,
        symbol: str,
        *,
        as_of_ts: datetime | None = None,
        run_id: str | None = None,
        cycle_id: str | None = None,
    ) -> Mapping[str, float] | None:
        """Generate signals for one symbol or return `None` when no full window exists.

        The method applies the same cutoff, latest-first conversion, insufficient
        bar warning, and telemetry path as batch generation while avoiding work for
        unrelated symbols.
        """
        max_window = max(signal.window for signal in self._signals)
        cutoff = _normalize_timestamp(as_of_ts) if as_of_ts else None
        bars = self._bars_by_symbol.get(symbol, [])
        timestamps = self._timestamps_by_symbol.get(symbol, [])
        if not bars:
            return None
        if cutoff is None:
            window_bars = bars[-max_window:]
        else:
            idx = bisect_right(timestamps, cutoff) - 1
            if idx < 0:
                return None
            start = max(0, idx + 1 - max_window)
            window_bars = bars[start : idx + 1]
        if len(window_bars) < max_window:
            operational_event(
                'trader_standard.signal_generators.in_memory_bars.skipping_signal_generation_due_to_insufficient_bars',
                'Skipping signal generation due to insufficient bars',
                level='WARNING',
                fields={
                    'symbol': symbol,
                    'have': len(window_bars),
                    'need': max_window,
                },
            )
            return None
        latest_first = list(reversed(window_bars))
        symbol_signals = compute_signal_map(
            signals=self._signals,
            bars=latest_first,
            event_store=self._event_store,
            run_id=run_id,
            cycle_id=cycle_id,
            symbol=symbol,
        )
        return symbol_signals or None


def _normalize_timestamp(value: datetime) -> datetime:
    """Normalize timestamp values to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
