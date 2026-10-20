"""Pure signal evaluation over host-materialized bar windows."""

from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from trader.signal_generators import SignalGenerator
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.bar_signals import compute_signal_evaluations


class SimpleBarsSignalGenerator(SignalGenerator):
    """Evaluate configured signals over bounded latest-first bar windows.

    The historical name remains a catalogue label. Bars are now supplied by the
    host, so this class has no event-store, replay-reader, or persistence path.
    """

    def __init__(
        self,
        *,
        signals: Sequence[Signal],
        symbols: Iterable[str] = (),
        asset_class: str = "stocks",
        timeframe: str = "1Min",
    ) -> None:
        """Store signal definitions and descriptive scope metadata."""
        if not signals:
            raise ValueError("At least one Signal must be provided")
        self._signals = tuple(signals)
        self._symbols = tuple(symbols)
        self._asset_class = str(asset_class).lower()
        self._timeframe = str(timeframe)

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
        bars_by_symbol: Mapping[str, Sequence[Bar]],
    ) -> Mapping[str, Mapping[str, SignalEvaluation]]:
        """Evaluate every configured signal over the supplied windows."""
        return {
            symbol: compute_signal_evaluations(signals=self._signals, bars=bars, symbol=symbol)
            for symbol, bars in bars_by_symbol.items()
            if bars
        }
