"""Funded research admission through the actual retained-data runner.

Subject: Public Python example, pending obligations and policy provenance.
Level: Runner integration with deterministic retained bars and real SQL evidence.
Collaborators: Example strategy, pending broker, lifecycle owner and DuckDB store.
Guarantees: Pending orders reserve cash, actual gaps cannot overspend and review
identity distinguishes capital assumptions. Known affordable economics remain exact.
Non-goals: Venue guarantees, production performance or profitable E1 research.
"""

from dataclasses import replace
import json

from trader.portfolio import Portfolio
from examples.funded_admission import run_funded_example
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import open_capture


def test_public_funded_example_preserves_pending_cash_and_provenance(tmp_path):
    """Only one unit fills at 130; the intervening decision cannot spend its pending reserve."""
    store = DuckDBEventStore(str(tmp_path / "funded.duckdb"))
    try:
        result = run_funded_example(store, open_capture())
        assert result.failed_runs == 0
        assert result.positions[0].qty == 1
        assert Portfolio.from_event_store(store).cash_balance == 70
        policy = result.review_scope.reservation_policy
        assert policy["capital"] == "funded" and not policy["allow_unborrowed_shorts"]
        rows = store.connection().execute("SELECT decision_evidence FROM order_events WHERE status='validated'").fetchall()
        assert len(rows) == 1 and json.loads(rows[0][0])["admission"]["reserved_qty"] == 1
        config = store.connection().execute("SELECT config_snapshot FROM runs").fetchone()[0]
        config = json.loads(config) if isinstance(config, str) else config
        assert config["account_admission"]["capital"] == "funded"
    finally:
        store.close()


def test_actual_open_gap_refuses_fill_and_releases_commitment(tmp_path):
    """A delayed price above the entire cash balance produces a rejection, never negative cash."""
    snapshot = open_capture()
    snapshot = replace(snapshot, bars=tuple(replace(bar, open=300, high=300, low=300, close=300)
        if i >= 2 else bar for i, bar in enumerate(snapshot.bars)))
    store = DuckDBEventStore(str(tmp_path / "gap.duckdb"))
    try:
        result = run_funded_example(store, snapshot)
        assert result.failed_runs == 0 and not result.positions
        assert Portfolio.from_event_store(store).cash_balance == 200
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE rejection_reason='insufficient_cash'").fetchone()[0] > 0
    finally:
        store.close()
