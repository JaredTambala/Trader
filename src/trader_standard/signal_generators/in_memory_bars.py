"""Pure in-memory bar signal evaluation for tests and research composition."""

from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from trader.signal_generators import SignalGenerator
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.bar_signals import compute_signal_evaluations


class InMemoryBarsSignalGenerator(SignalGenerator):
    """Evaluate signals over caller-provided bounded in-memory bars.

    Bars are supplied latest-first at evaluation time. The class retains the
    optional configured symbol order as metadata, but never reads or writes a
    store and never owns a replay clock.
    """

    def __init__(
        self,
        *,
        bars_by_symbol: Mapping[str, Sequence[Bar]] | None = None,
        signals: Sequence[Signal],
        symbols: Iterable[str] | None = None,
        timeframe: str | None = None,
    ) -> None:
        """Store optional fixture bars and signal definitions without authority."""
        if not signals:
            raise ValueError("At least one Signal must be provided")
        self._signals = tuple(signals)
        self._symbols = tuple(symbols) if symbols is not None else tuple((bars_by_symbol or {}).keys())
        self._timeframe = timeframe or "<unknown>"
        self._bars_by_symbol = {
            symbol: tuple(bars)
            for symbol, bars in (bars_by_symbol or {}).items()
        }

    @property
    def signals(self) -> Sequence[Signal]:
        """Return the ordered signal definitions."""
        return self._signals

    @property
    def symbols(self) -> Sequence[str]:
        """Return configured symbol metadata."""
        return self._symbols

    def evaluate(
        self,
        bars_by_symbol: Mapping[str, Sequence[Bar]] | None = None,
    ) -> Mapping[str, Mapping[str, SignalEvaluation]]:
        """Evaluate supplied windows, falling back to fixture bars when present."""
        source = bars_by_symbol if bars_by_symbol is not None else self._bars_by_symbol
        return {
            symbol: compute_signal_evaluations(signals=self._signals, bars=bars, symbol=symbol)
            for symbol, bars in source.items()
            if bars
        }
