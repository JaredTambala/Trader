"""Test-only execution doubles for exercising host lifecycle seams.

Production strategies implement ``trader.strategies.Strategy`` and are evaluated
by ``StrategyHost``. These doubles intentionally model the old orchestration
port for cycle and broker tests that isolate admission, replay, or cancellation
without making the test's callback the subject under test. They are not a
public strategy API and are never imported by ``src``.
"""

from __future__ import annotations

from datetime import datetime
from typing import AsyncIterator, Mapping, Sequence

from trader.event_store import EventStore
from trader.market_data import RecentBarReader
from trader.portfolio import Portfolio


class ExecutionHarness:
    """Test-owned lifecycle double accepted by host-owned cycle orchestration."""

    @property
    def decision_scope(self) -> str:
        """Return the default independent-symbol scope for the test double."""
        return "per_symbol"

    @property
    def evaluation_scope(self) -> str:
        """Expose the scope consumed by current cycle orchestration."""
        return self.decision_scope

    @property
    def required_lookback(self) -> int:
        """Return the default test warmup requirement."""
        return 0

    @property
    def strategy_id(self) -> str:
        """Return the test strategy identity."""
        raise NotImplementedError

    def generate_orders(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Generate test order intents for a complete cycle."""
        raise NotImplementedError

    def generate_orders_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Filter a complete test proposal to one symbol."""
        return [
            order
            for order in self.generate_orders(
                run_id=run_id,
                cycle_id=cycle_id,
                decision_ts=decision_ts,
                event_store=event_store,
                portfolio=portfolio,
            )
            if str(order.get("symbol", "")).strip().upper() == symbol.strip().upper()
        ]

    def generate_orders_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Generate test orders with an optional bounded replay reader."""
        del recent_bar_reader
        return self.generate_orders(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        )

    def generate_orders_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Generate one-symbol test orders with an optional replay reader."""
        del recent_bar_reader
        return self.generate_orders_for_symbol(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        )

    async def order_stream(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield complete-cycle test orders."""
        for order in self.generate_orders(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield complete-cycle test orders through the replay path."""
        for order in self.generate_orders_with_recent_bar_reader(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order

    async def order_stream_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield one-symbol test orders."""
        for order in self.generate_orders_for_symbol(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield one-symbol test orders through the replay path."""
        for order in self.generate_orders_for_symbol_with_recent_bar_reader(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order
