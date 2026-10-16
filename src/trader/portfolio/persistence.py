"""Side-effecting portfolio snapshot persistence helpers."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Protocol, Sequence
from uuid import uuid4

from ..event_store import EventStore
from .models import PortfolioState, Position
from .reconstruction import position_from_snapshot_row
from .snapshots import PositionSnapshotInput, build_portfolio_snapshot_events, latest_portfolio_snapshot_query_plan


logger = logging.getLogger(__name__)


class PortfolioSnapshotInput(Protocol):
    """Minimal snapshot shape needed to persist portfolio state."""

    asof_ts: datetime
    positions: Sequence[PositionSnapshotInput]
    cash_balance: float
    run_id: str | None
    cycle_id: str | None
    session_id: str | None


def persist_portfolio_snapshot(snapshot: PortfolioSnapshotInput, event_store: EventStore) -> None:
    """Append a portfolio snapshot to the event store.

    Position rows share a fresh identity. A counted completion header containing
    cash is published last in the same transaction; its database sequence orders
    multiple accounts at the same timestamp.
    """
    events = build_portfolio_snapshot_events(
        snapshot_id="portfolio-snapshot:" + uuid4().hex,
        asof_ts=snapshot.asof_ts, positions=snapshot.positions, cash_balance=snapshot.cash_balance,
        run_id=snapshot.run_id, cycle_id=snapshot.cycle_id, session_id=snapshot.session_id,
    )
    with event_store.transaction():
        for event in events:
            event_store.record_event(event.event_type, event.payload)


def _load_complete_snapshot(event_store: EventStore, asof_ts: datetime | None) -> PortfolioState | None:
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None or not hasattr(connection, "cursor"):
        return None
    with connection.cursor() as cursor:
        plan = latest_portfolio_snapshot_query_plan(connection, asof_ts=asof_ts)
        _execute_query_plan(cursor, plan.query, plan.parameters)
        rows = cursor.fetchall()
        if not rows:
            bound = "AND asof_ts <= %s" if asof_ts is not None else ""
            _execute_query_plan(cursor, "SELECT COUNT(*) FROM position_snapshots "
                                f"WHERE snapshot_id IS NULL {bound}",
                                (asof_ts,) if asof_ts is not None else ())
            if cursor.fetchone()[0]:
                raise ValueError("Portfolio history lacks complete snapshot identity; publish a new complete account snapshot")
            return None
    snapshot_id, cash, count = rows[0][:3]
    positions = [position_from_snapshot_row(row[3:]) for row in rows if row[3] is not None]
    if len(positions) != count or len({position.symbol for position in positions}) != count:
        raise ValueError(f"Incomplete portfolio snapshot: {snapshot_id}")
    return PortfolioState({position.symbol: position for position in positions}, float(cash))


def load_latest_positions(event_store: EventStore, *, asof_ts: datetime | None = None) -> list[Position]:
    """Load holdings from one complete snapshot, including an explicitly empty account."""
    state = _load_complete_snapshot(event_store, asof_ts)
    return list(state.positions.values()) if state is not None else []


def load_latest_cash(event_store: EventStore, *, asof_ts: datetime | None = None) -> float | None:
    """Load cash from the latest complete account header, or None before any snapshot."""
    state = _load_complete_snapshot(event_store, asof_ts)
    return state.cash_balance if state is not None else None


def load_latest_portfolio_state(event_store: EventStore, *, asof_ts: datetime | None = None) -> PortfolioState:
    """Read cash and holdings together from one identified, counted snapshot."""
    return _load_complete_snapshot(event_store, asof_ts) or PortfolioState({}, 0.0)


def _execute_query_plan(cursor: object, query: str, parameters: Sequence[object]) -> None:
    """Execute a query plan with DB-API-compatible optional parameters."""
    if parameters:
        cursor.execute(query, list(parameters))
        return
    cursor.execute(query)


__all__ = [
    "PortfolioSnapshotInput",
    "load_latest_cash",
    "load_latest_portfolio_state",
    "load_latest_positions",
    "persist_portfolio_snapshot",
]
