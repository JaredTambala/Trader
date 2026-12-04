"""Read stored market data for human-authored research without schema writes."""

from collections.abc import Mapping

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from trader.event_store import EventStore
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.market_data.queries.stored import BarSymbolDiscoveryQuery, discover_bar_symbols
from trader.market_data.queries.domain import DiscoveredBarSymbol


def read_only_research_dsn(dsn: str) -> str:
    """Preserve connection options while enforcing read-only, bounded queries.

    Args:
        dsn: Explicit PostgreSQL connection string, including an optional search_path.

    Returns:
        Connection string with a five-second connection timeout and 30-second
        statement timeout. The returned string contains credentials; do not log it.

    Raises:
        ValueError: No connection string was supplied.
    """
    if not dsn.strip():
        raise ValueError("Supply a research database DSN, for example from TRADER_RESEARCH_DSN.")
    options = conninfo_to_dict(dsn).get("options", "")
    return make_conninfo(
        dsn, connect_timeout=5,
        options=f"{options} -c default_transaction_read_only=on -c statement_timeout=30000",
    )


class _StoredBarReader(EventStore):
    """Supply a caller-owned read connection to core's stored-bar queries."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def connection(self) -> psycopg.Connection:
        return self._connection

    def record_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        raise RuntimeError("Research market-data readers cannot write events.")


def inspect_stored_bars(dsn: str, query: BarSymbolDiscoveryQuery) -> tuple[DiscoveredBarSymbol, ...]:
    """Read stored symbol coverage using core's normalized discovery query.

    Args:
        dsn: Explicit PostgreSQL connection string.
        query: Asset, symbol, timeframe and coverage filters; no study defaults.

    Returns:
        Core discovery records suitable for conversion to a DataFrame by the caller.

    Raises:
        ValueError: The connection string or query is invalid.
        psycopg.Error: The database is unavailable or the required tables are absent.
    """
    with psycopg.connect(read_only_research_dsn(dsn)) as connection:
        return discover_bar_symbols(_StoredBarReader(connection), query)


def load_equity_snapshot(dsn: str, snapshot_id: str) -> EquitySnapshot:
    """Read and verify an explicitly selected retained equity snapshot.

    Args:
        dsn: Explicit PostgreSQL connection string.
        snapshot_id: Content identity returned by Trader's snapshot retention service.

    Returns:
        Raw snapshot with its source metadata; no DataFrame or return transformation.

    Raises:
        ValueError: Identity is empty, absent or fails the core content checks.
        psycopg.Error: The database read fails. The connection closes on every exit.
    """
    if not snapshot_id.strip():
        raise ValueError("Select a snapshot_id; no dataset is selected automatically.")
    with psycopg.connect(read_only_research_dsn(dsn)) as connection:
        return PostgresEquitySnapshotStore(connection).load(snapshot_id)
