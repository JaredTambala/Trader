"""Independent manual/Decimal account qualification over actual runtime evidence.

Subject: Long/short, shared names, rebalance, rejection, gap, actions, financing and exits.
Level: Full canonical replay with a separately implemented ledger checker.
Collaborators: Real strategy/risk/broker and SQL journals; checked-in hand calculations.
Guarantees: Journal cash/shares and complete snapshots independently agree with manual examples.
Non-goals: Historical data coverage, scientific estimator quality or broker deployability.
"""

import pytest

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.account_qualification import ORACLES, reconcile_account, run_oracle_case


@pytest.mark.parametrize("name", sorted(ORACLES))
def test_actual_ledger_matches_independent_manual_account(name, tmp_path):
    """Each public replay reconciles against a separate signed-cash/share implementation."""
    store = DuckDBEventStore(str(tmp_path/(name+".duckdb")))
    try:
        result = run_oracle_case(store, name)
        report = reconcile_account(store.connection(), run_id=result.run_id, name=name)
        assert report["economics"]["nav"] == pytest.approx(result.equity_curve[-1].equity, abs=1e-8)
    finally:
        store.close()


def test_independent_checker_detects_a_changed_fill_charge(tmp_path):
    """A journal correction cannot pass merely because the producer returned a plausible NAV."""
    store = DuckDBEventStore(str(tmp_path/"corrupt.duckdb"))
    try:
        result = run_oracle_case(store, "funded_liquidation")
        store.connection().execute("UPDATE fill_events SET fee_amount=fee_amount+1 WHERE run_id=%s", [result.run_id])
        with pytest.raises(AssertionError, match="ledger mismatch"):
            reconcile_account(store.connection(), run_id=result.run_id, name="funded_liquidation")
    finally:
        store.close()
