"""Backtest market-data replay sources and bar storage helpers."""

from __future__ import annotations

from trader.symbols import require_equity_asset_class

from trader.operational import operational_event

from datetime import datetime
from typing import Mapping, Sequence

from ..market_data import MarketDataEvent, MarketDataSource
from ..signals import Bar
from ..market_data.availability import completed_bar, bar_available_at
from .replay import (
    _BacktestBarSelection,
    _build_market_event,
    _normalize_timestamp,
    _select_backtest_bar,
)


class BacktestMarketDataSource(MarketDataSource):
    """Market data source that serves historical bars at a controlled timestamp.

    The runner calls `set_as_of()` before each cycle. Fetching then returns one
    bar per configured symbol for that decision timestamp, optionally falling
    back to the latest earlier bar and recording a warning when exact alignment
    is unavailable.
    """

    def __init__(
        self,
        *,
        bars_by_symbol: Mapping[str, Sequence[Bar]],
        asset_class: str,
        timeframe: str,
        source: str = "backtest",
        symbols: Sequence[str] | None = None,
        allow_latest_prior_bar: bool = True,
        latest_prior_max_age_seconds: float | None = None,
        warnings: list[str] | None = None,
    ) -> None:
        """Prepare symbol-indexed bars for deterministic timestamp lookups.

        Args:
            bars_by_symbol: Historical bars keyed by canonical symbol.
            asset_class: Equity asset class for historical events.
            timeframe: Timeframe attached to generated market-data events.
            source: Source label persisted with generated events.
            symbols: Optional ordered universe; missing symbols are represented
                by empty bar lists.
            allow_latest_prior_bar: Whether fetch may fall back to older bars.
            latest_prior_max_age_seconds: Maximum permitted age of a fallback bar.
            warnings: Mutable warning list shared with the runner result.
        """
        if symbols is not None:
            bars_by_symbol = {symbol: bars_by_symbol.get(symbol, []) for symbol in symbols}
        self._bars_by_symbol = {symbol: [completed_bar(bar, timeframe) for bar in bars]
                                for symbol, bars in bars_by_symbol.items()}
        self._timestamps_by_symbol = {
            symbol: [bar_available_at(bar) for bar in bars]
            for symbol, bars in self._bars_by_symbol.items()
        }
        self._asset_class = require_equity_asset_class(asset_class)
        self._timeframe = timeframe
        self._source = source
        self._as_of_ts: datetime | None = None
        self._allow_latest_prior_bar = allow_latest_prior_bar
        self._latest_prior_max_age_seconds = latest_prior_max_age_seconds
        self._warnings = warnings if warnings is not None else []

    def set_as_of(self, as_of_ts: datetime) -> None:
        """Set the normalized decision timestamp used by subsequent `fetch()` calls.

        Backtest cycles call this before ingestion so the market-data source emits
        bars for the current simulated decision time, or applies the configured
        latest-prior fallback when exact bars are unavailable.
        """
        self._as_of_ts = _normalize_timestamp(as_of_ts)

    def fetch(self) -> Sequence[MarketDataEvent]:
        """Return historical market-data events for the current decision time.

        Returns:
            Stock bar events built from the exact timestamp when
            available. If configured, the latest earlier bar is used with a
            warning; otherwise symbols with missing exact bars are skipped.
        """
        if self._as_of_ts is None:
            return []
        events: list[MarketDataEvent] = []
        for symbol, bars in self._bars_by_symbol.items():
            timestamps = self._timestamps_by_symbol.get(symbol, [])
            selection = _select_backtest_bar(
                symbol=symbol,
                bars=bars,
                timestamps=timestamps,
                target=self._as_of_ts,
                allow_latest_prior_bar=self._allow_latest_prior_bar,
                latest_prior_max_age_seconds=self._latest_prior_max_age_seconds,
            )
            if selection.warning:
                self._log_bar_selection_warning(symbol, selection)
                self._append_warning(selection.warning)
            if selection.bar is None:
                continue
            events.append(
                _build_market_event(
                    asset_class=self._asset_class,
                    symbol=symbol,
                    timeframe=self._timeframe,
                    bar=selection.bar,
                    source=self._source,
                    ingested_at=self._as_of_ts,
                )
            )
        return events

    def _append_warning(self, message: str) -> None:
        """Add a warning once while preserving insertion order."""
        if message not in self._warnings:
            self._warnings.append(message)

    def _log_bar_selection_warning(self, symbol: str, selection: _BacktestBarSelection) -> None:
        """Log a market-data alignment warning selected by the pure lookup helper."""
        if self._as_of_ts is None:
            return
        if selection.warning_kind == "missing_exact":
            operational_event(
                'trader.backtest.data.backtest_exact_bar_requirement_failed',
                'Backtest exact-bar requirement failed',
                level='WARNING',
                fields={
                    'symbol': symbol,
                    'decision_ts': self._as_of_ts.isoformat(),
                },
            )
            return
        if selection.warning_kind == "no_prior":
            operational_event(
                'trader.backtest.data.backtest_price_misalignment',
                'Backtest price misalignment',
                level='WARNING',
                fields={
                    'symbol': symbol,
                    'decision_ts': self._as_of_ts.isoformat(),
                },
            )
            return
        if selection.warning_kind == "latest_prior":
            operational_event(
                'trader.backtest.data.backtest_price_misalignment',
                'Backtest price misalignment',
                level='WARNING',
                fields={
                    'symbol': symbol,
                    'decision_ts': self._as_of_ts.isoformat(),
                    'latest_ts': selection.latest_ts.isoformat() if selection.latest_ts else '<none>',
                },
            )
            return
        if selection.warning_kind == "stale_prior":
            operational_event(
                'trader.backtest.data.backtest_stale_prior_bar',
                'Backtest stale-prior bar',
                level='WARNING',
                fields={
                    'symbol': symbol,
                    'decision_ts': self._as_of_ts.isoformat(),
                    'latest_ts': selection.latest_ts.isoformat() if selection.latest_ts else '<none>',
                },
            )


def _build_data_sources(
    *,
    bars_by_symbol: Mapping[str, Sequence[Bar]],
    asset_class: str,
    timeframe: str,
    symbols: Sequence[str],
    allow_latest_prior_bar: bool,
    latest_prior_max_age_seconds: float | None,
    warnings: list[str],
) -> dict[str, BacktestMarketDataSource]:
    """Build per-symbol market-data sources sharing the same historical bars."""
    sources: dict[str, BacktestMarketDataSource] = {}
    for symbol in symbols:
        sources[symbol] = BacktestMarketDataSource(
            bars_by_symbol=bars_by_symbol,
            asset_class=asset_class,
            timeframe=timeframe,
            symbols=(symbol,),
            allow_latest_prior_bar=allow_latest_prior_bar,
            latest_prior_max_age_seconds=latest_prior_max_age_seconds,
            warnings=warnings,
        )
    return sources
