"""Read-only retained-equity resolution shared by preflight and the worker.

The source-aware core store verifies retained rows before this adapter matches
them to the saved Console selection. Mutable ingestion tables are never read.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from contextlib import contextmanager
from contextvars import ContextVar
from collections.abc import Iterator
from collections import deque
from datetime import datetime, timedelta

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from trader.market_data.availability import fixed_bar_duration
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource

from .contracts import BacktestCoverageCheck
from .data_scope_contracts import BacktestDataScopeHandoff


_verified_request_snapshots: ContextVar[dict[str, EquitySnapshot] | None] = ContextVar("console_verified_request_snapshots", default=None)


@contextmanager
def request_snapshot_verification() -> Iterator[None]:
    """Reuse verified immutable inputs only within one preflight invocation.

    A fresh context is created for each call and discarded even on failure.
    Qualification still rereads and hashes the source on every request; coverage
    consumes that same verified capture rather than loading it a second time.
    """
    token = _verified_request_snapshots.set({})
    try:
        yield
    finally:
        _verified_request_snapshots.reset(token)


def remember_verified_snapshot(snapshot: EquitySnapshot) -> None:
    """Retain a fully verified capture only when a preflight request owns a context."""
    current = _verified_request_snapshots.get()
    if current is not None:
        current[snapshot.snapshot_id] = snapshot


def load_qualified_equity_snapshot(dsn: str, handoff: BacktestDataScopeHandoff) -> EquitySnapshot:
    """Load and verify the exact retained selection before any replay starts.

    Args:
        dsn: Worker- or API-owned database connection string; never logged.
        handoff: Retained snapshot, complete source identity and selected scope.

    Returns:
        The verified immutable core snapshot for this selection.

    Raises:
        ValueError: Retained data is missing, corrupt or differs from the handoff.
        psycopg.Error: The bounded read-only database operation fails.
    """
    policy = handoff.source_policy
    if not policy.equity_snapshot_id or policy.equity_source is None:
        raise ValueError("Frozen equity replay requires a snapshot ID and complete source identity")
    if handoff.asset_class != "stock" or policy.allow_fallback:
        raise ValueError("Frozen equity replay requires stock scope without source fallback")
    try:
        expected_source = EquitySnapshotSource.from_dict(policy.equity_source)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Frozen equity replay source identity is incomplete or invalid") from exc
    if policy.provider != expected_source.provider:
        raise ValueError("Frozen equity provider differs from the retained source identity")
    if not dsn.strip():
        raise ValueError("Frozen equity replay requires a configured database connection")
    current = _verified_request_snapshots.get()
    snapshot = current.get(policy.equity_snapshot_id) if current is not None else None
    if snapshot is not None:
        _validate_snapshot_selection(snapshot, handoff, expected_source)
        return snapshot
    options = conninfo_to_dict(dsn).get("options", "")
    read_dsn = make_conninfo(
        dsn, connect_timeout=5,
        options=f"{options} -c default_transaction_read_only=on -c statement_timeout=30000",
    )
    with psycopg.connect(read_dsn) as connection:
        snapshot = PostgresEquitySnapshotStore(connection).load(policy.equity_snapshot_id)
    _validate_snapshot_selection(snapshot, handoff, expected_source)
    return snapshot


def _validate_snapshot_selection(
    snapshot: EquitySnapshot,
    handoff: BacktestDataScopeHandoff,
    expected_source: EquitySnapshotSource,
) -> None:
    if snapshot.snapshot_id != handoff.source_policy.equity_snapshot_id:
        raise ValueError("Frozen equity snapshot identity differs from the saved selection")
    if snapshot.source != expected_source:
        raise ValueError("Frozen equity source identity differs from the saved selection")
    if (
        snapshot.timeframe != handoff.timeframe
        or not snapshot.start <= handoff.start <= handoff.end <= snapshot.end
        or not set(handoff.symbols) <= {symbol for symbol, _ in snapshot.source.security_ids}
    ):
        raise ValueError("Frozen equity snapshot window, symbols or timeframe differ from the saved selection")
    offset = fixed_bar_duration(snapshot.timeframe) if snapshot.source.timestamp_convention == "interval_start" else timedelta(0)
    observed = {row.symbol for row in snapshot.bars
                if row.symbol in handoff.symbols and handoff.start <= row.ts + offset <= handoff.end}
    if observed != set(handoff.symbols):
        raise ValueError("Retained equity snapshot has no replay observations for some selected symbols")


@dataclass(frozen=True)
class PostgresEquitySnapshotReplayReader:
    """Read retained replay coverage under the configured database authority.

    Attributes:
        dsn: Server-owned connection string, used only for bounded read-only access.
    """

    dsn: str

    async def coverage(
        self, handoff: BacktestDataScopeHandoff, *, lookback_bars: int,
    ) -> tuple[BacktestCoverageCheck, ...]:
        """Verify the selection and count completed replay/warmup observations.

        Warmup is counted from the retained capture itself, across session gaps.
        Missing/corrupt snapshots raise rather than falling back to ordinary bars.
        """
        return await asyncio.to_thread(self._coverage, handoff, lookback_bars)

    def _coverage(
        self, handoff: BacktestDataScopeHandoff, lookback_bars: int,
    ) -> tuple[BacktestCoverageCheck, ...]:
        if type(lookback_bars) is not int or lookback_bars < 0:
            raise ValueError("Replay lookback must be a nonnegative integer")
        snapshot = load_qualified_equity_snapshot(self.dsn, handoff)
        # Coverage needs completion clocks and counts, not hundreds of thousands of Bar objects.
        # Keep only the required prior timestamps; the core runner constructs actual replay bars.
        offset = fixed_bar_duration(snapshot.timeframe) if snapshot.source.timestamp_convention == "interval_start" else timedelta(0)
        prior = {symbol: deque[datetime](maxlen=lookback_bars) for symbol in handoff.symbols}
        counts = {symbol: 0 for symbol in handoff.symbols}
        first: dict[str, datetime] = {}
        last: dict[str, datetime] = {}
        for row in snapshot.bars:
            if row.symbol not in counts:
                continue
            available_at = row.ts + offset
            if available_at < handoff.start:
                prior[row.symbol].append(available_at)
            elif available_at <= handoff.end:
                counts[row.symbol] += 1
                first.setdefault(row.symbol, available_at)
                last[row.symbol] = available_at
        coverage = []
        for symbol in handoff.symbols:
            if not counts[symbol]:
                raise ValueError(f"Retained equity snapshot has no replay observations for {symbol}")
            coverage.append(BacktestCoverageCheck(
                symbol=symbol, asset_class="stock", timeframe=handoff.timeframe,
                first_ts=prior[symbol][0] if prior[symbol] else first[symbol],
                last_ts=last[symbol], bar_count=counts[symbol] + len(prior[symbol]),
                required_start=handoff.start - fixed_bar_duration(handoff.timeframe) * lookback_bars,
                requested_end=handoff.end, warmup_bars=lookback_bars,
                available=True, warmup_satisfied=len(prior[symbol]) >= lookback_bars,
            ))
        return tuple(coverage)
