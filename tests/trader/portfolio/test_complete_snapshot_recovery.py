"""Complete account recovery independent of the equity action replay.

Subject: Persisted snapshot identity, ordering, membership and completeness.
Level: Persistence integration with actual DuckDB queries.
Collaborators: Public portfolio snapshot writer and recovery reader.
Guarantees: Same-time replacements remove holdings, cash belongs to the same
account, historical bounds work, and unidentified/incomplete state fails closed.
Non-goals: PostgreSQL durability (covered by corporate_actions_postgres),
concurrent account writers or migration of unidentified historical rows.
"""
from datetime import datetime, timedelta, timezone

import pytest

from trader.portfolio import PortfolioSnapshot, Position, load_latest_portfolio_state
from tests.support.duckdb_store import DuckDBEventStore


def test_complete_accounts_replace_membership_and_order_same_timestamp(tmp_path):
    """A removed symbol never reappears from an older group, even on a timestamp tie."""
    store = DuckDBEventStore(str(tmp_path / "snapshots.duckdb"))
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        PortfolioSnapshot(start, (Position("A", 2, 10), Position("B", 3, 20)), 100).persist(store)
        later = start + timedelta(minutes=1)
        PortfolioSnapshot(later, (Position("B", 4, 20),), 50).persist(store)
        PortfolioSnapshot(later, (Position("B", 5, 20),), 30).persist(store)
        state = load_latest_portfolio_state(store)
        assert state.positions == {"B": Position("B", 5, 20)}
        assert state.cash_balance == 30
        historical = load_latest_portfolio_state(store, asof_ts=start)
        assert set(historical.positions) == {"A", "B"}
        assert historical.cash_balance == 100
        PortfolioSnapshot(later, (), 130).persist(store)
        assert load_latest_portfolio_state(store).positions == {}
        assert load_latest_portfolio_state(store).cash_balance == 130
    finally:
        store.close()


def test_unidentified_or_incomplete_account_is_not_reconstructed(tmp_path):
    """Reject guessed legacy groupings and headers whose constituent rows are missing."""
    store = DuckDBEventStore(str(tmp_path / "invalid.duckdb"))
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        store.record_event("position_snapshots", {"asof_ts": start, "symbol": "OLD", "qty": 2,
                                                  "cash_balance": 100})
        with pytest.raises(ValueError, match="lacks complete snapshot identity"):
            load_latest_portfolio_state(store)
        PortfolioSnapshot(start, (Position("NEW", 1, 10),), 90).persist(store)
        assert set(load_latest_portfolio_state(store).positions) == {"NEW"}
        store.connection().execute("DELETE FROM position_snapshots WHERE snapshot_id IS NOT NULL")
        with pytest.raises(ValueError, match="Incomplete portfolio snapshot"):
            load_latest_portfolio_state(store)
    finally:
        store.close()
