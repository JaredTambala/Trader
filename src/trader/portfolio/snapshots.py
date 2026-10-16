"""Snapshot value objects, records, and query plans for portfolio state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Mapping, Protocol, Sequence

if TYPE_CHECKING:
    from ..event_store import EventStore

__all__ = [
    "PortfolioQueryPlan",
    "PortfolioSnapshot",
    "PortfolioSnapshotState",
    "PositionSnapshotEvent",
    "build_cash_neutral_snapshot",
    "build_portfolio_snapshot",
    "build_portfolio_snapshot_events",
    "latest_portfolio_snapshot_query_plan",
]


class PositionSnapshotInput(Protocol):
    """Minimal position shape needed for snapshot event payloads."""

    symbol: str
    qty: float
    avg_price: float | None


@dataclass(frozen=True)
class PortfolioSnapshot:
    """Complete account state persisted as identified position rows and one header.

    The header records cash, membership count and ordering, including an empty
    account. A cash-only position sentinel remains part of the audit projection.
    """

    asof_ts: datetime
    positions: Sequence[PositionSnapshotInput]
    cash_balance: float
    run_id: str | None = None
    cycle_id: str | None = None
    session_id: str | None = None

    def persist(self, event_store: EventStore) -> None:
        """Append this snapshot to the event store.

        Prefer `persist_portfolio_snapshot(snapshot, event_store)` in new code
        so the side effect remains explicit at the shell boundary.
        """
        from .persistence import persist_portfolio_snapshot

        persist_portfolio_snapshot(self, event_store)


@dataclass(frozen=True)
class PortfolioSnapshotState:
    """Pure input state for constructing an ordered portfolio snapshot."""

    positions: Mapping[str, PositionSnapshotInput]
    cash_balance: float


@dataclass(frozen=True)
class PositionSnapshotEvent:
    """Event-store record for one portfolio position snapshot row."""

    event_type: str
    payload: Mapping[str, object]


@dataclass(frozen=True)
class PortfolioQueryPlan:
    """Parameterized query plan for portfolio snapshot reads."""

    query: str
    parameters: tuple[object, ...] = ()


def build_portfolio_snapshot(
    *,
    state: PortfolioSnapshotState,
    asof_ts: datetime,
    run_id: str | None = None,
    cycle_id: str | None = None,
    session_id: str | None = None,
) -> PortfolioSnapshot:
    """Return a deterministic snapshot from explicit portfolio state."""
    positions = tuple(state.positions[symbol] for symbol in sorted(state.positions))
    return PortfolioSnapshot(
        asof_ts=asof_ts,
        positions=positions,
        cash_balance=state.cash_balance,
        run_id=run_id,
        cycle_id=cycle_id,
        session_id=session_id or run_id,
    )


def build_cash_neutral_snapshot(
    *,
    positions: Sequence[PositionSnapshotInput],
    asof_ts: datetime,
) -> PortfolioSnapshot:
    """Return a cash-neutral snapshot for explicit position inputs."""
    return PortfolioSnapshot(
        asof_ts=asof_ts,
        positions=tuple(positions),
        cash_balance=0.0,
    )


def build_portfolio_snapshot_events(
    *, snapshot_id: str, asof_ts: datetime, positions: Sequence[PositionSnapshotInput],
    cash_balance: float, run_id: str | None, cycle_id: str | None, session_id: str | None,
) -> tuple[PositionSnapshotEvent, ...]:
    """Build one complete snapshot group, publishing its counted header last.

    The identity is supplied by the persistence boundary. A cash-only sentinel
    remains in position history, while the header explicitly records zero holdings.
    Readers never assemble holdings from independently selected historical rows.
    """
    if not snapshot_id or len({position.symbol for position in positions}) != len(positions):
        raise ValueError("Portfolio snapshots require an identity and unique position symbols")
    resolved_session_id = session_id or run_id
    payloads = [
        _position_snapshot_payload(asof_ts=asof_ts, symbol=position.symbol, qty=position.qty,
                                   avg_price=position.avg_price, cash_balance=cash_balance,
                                   run_id=run_id, cycle_id=cycle_id, session_id=resolved_session_id)
        for position in positions
    ]
    if not payloads:
        payloads = [_position_snapshot_payload(asof_ts=asof_ts, symbol=None, qty=0.0,
                    avg_price=None, cash_balance=cash_balance, run_id=run_id,
                    cycle_id=cycle_id, session_id=resolved_session_id)]
    events = [PositionSnapshotEvent("position_snapshots", {**payload, "snapshot_id": snapshot_id})
              for payload in payloads]
    events.append(PositionSnapshotEvent("portfolio_snapshots", {
        "snapshot_id": snapshot_id, "asof_ts": asof_ts, "position_count": len(positions),
        "cash_balance": cash_balance, "run_id": run_id, "cycle_id": cycle_id,
        "session_id": resolved_session_id,
    }))
    return tuple(events)


def latest_portfolio_snapshot_query_plan(
    connection: object, *, asof_ts: datetime | None = None,
) -> PortfolioQueryPlan:
    """Select one complete account with a deterministic same-time publication order."""
    bound = f"WHERE asof_ts <= {_param_placeholder(connection)}" if asof_ts is not None else ""
    return PortfolioQueryPlan(
        f"""WITH latest AS (
            SELECT snapshot_id, cash_balance, position_count
            FROM portfolio_snapshots {bound}
            ORDER BY asof_ts DESC, snapshot_sequence DESC LIMIT 1
        )
        SELECT latest.snapshot_id, latest.cash_balance, latest.position_count,
               positions.symbol, positions.qty, positions.avg_price
        FROM latest LEFT JOIN position_snapshots AS positions
          ON positions.snapshot_id = latest.snapshot_id AND positions.symbol IS NOT NULL
        ORDER BY positions.symbol""",
        (asof_ts,) if asof_ts is not None else (),
    )


def _position_snapshot_payload(
    *,
    asof_ts: datetime,
    symbol: str | None,
    qty: float,
    avg_price: float | None,
    cash_balance: float,
    run_id: str | None,
    cycle_id: str | None,
    session_id: str | None,
) -> dict[str, object]:
    return {
        "asof_ts": asof_ts,
        "symbol": symbol,
        "qty": qty,
        "avg_price": avg_price,
        "cash_balance": cash_balance,
        "run_id": run_id,
        "cycle_id": cycle_id,
        "session_id": session_id,
    }


def _param_placeholder(connection: object) -> str:
    module = connection.__class__.__module__
    if module.startswith("duckdb"):
        return "?"
    return "%s"
