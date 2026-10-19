"""Confirmed paper execution updates against the recovered account owner.

Subject: Cumulative broker observations, deduplication and account publication.
Level: PostgreSQL integration. Collaborators: Real recovery, risk history, reservation
book, event store and controlled broker fixtures; no external broker mutation.
Guarantees: Partial/final execution charges only unseen quantity and fees, duplicate
and late updates do not double charge, terminal cancellation releases residual exposure.
Non-goals: Venue subscription, periodic account refresh or throughput qualification.
"""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from trader.cycle.admission import AccountAdmissionState
from trader.cycle import run_cycle
from trader.config import build_config
from trader.cycle.paper_events import PaperReconciliationRequired, apply_confirmed_paper_execution
from trader.cycle.proposals import StrategyProposal, admit_proposal
from trader.control import ControlState
from trader.portfolio import Portfolio
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import NoOpStrategy
from tests.trader.runtime.test_paper_account_recovery_postgres import (
    Broker, NOW, local_order, order, recover, session,
)

pytestmark = pytest.mark.postgres


@pytest.fixture
def prepared(postgres_event_store):
    """Seed two scoped sessions and one completed mark in the isolated SQL store."""
    store = postgres_event_store
    session(store, "old")
    session(store, "new")
    store.record_event("stock_bar_events", {
        "symbol": "AAPL", "timeframe": "1Min", "ts": NOW - timedelta(minutes=1),
        "open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "source": "fixture",
    })
    return store


def _recovered(prepared):
    local_order(prepared, order(status="submitted", fill_qty=0))
    recovered = recover(prepared, Broker([order()]))
    owner = AccountAdmissionState(book=recovered.reservations, paper_execution=True)
    portfolio = Portfolio(positions=dict(owner.book.portfolio.positions), cash_balance=owner.book.portfolio.cash_balance)
    intent = {"client_order_id": "active", "run_id": "new", "session_id": "new", "cycle_id": "paper-update",
              "symbol": "AAPL", "side": "buy", "qty": 5, "order_type": "market", "created_at": NOW}
    return recovered, owner, portfolio, intent


def _apply(prepared, recovered, owner, portfolio, intent, *, status, quantity, fee, execution_id, price=100):
    return apply_confirmed_paper_execution(
        owner=owner, portfolio=portfolio, history=recovered.history, event_store=prepared,
        strategy_id="original-strategy", order=intent,
        response={"client_order_id": "active", "broker_order_id": "broker-active", "status": status,
                  "raw_status": status, "fill_qty": quantity, "fill_price": price if quantity else None,
                  "cumulative_fee_amount": fee, "fill_event_id": execution_id,
                  "fill_ts": NOW + timedelta(minutes=1)},
    )


def test_partial_final_duplicate_and_late_updates_charge_exact_unseen_delta(prepared):
    """A recovered two-share baseline reaches five shares with only three new shares charged."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    assert _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
                  quantity=3, fee=0.4, execution_id="exec-3")
    version = owner.book.version
    assert portfolio.cash_balance == pytest.approx(699.6)
    assert portfolio.positions["AAPL"].qty == 3
    assert owner.book.active[0].remaining_qty == 2
    assert not _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
                      quantity=3, fee=0.4, execution_id="exec-3")
    assert owner.book.version == version
    assert _apply(prepared, recovered, owner, portfolio, intent, status="filled",
                  quantity=5, fee=1.0, execution_id="exec-5")
    assert not _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
                      quantity=3, fee=0.4, execution_id="late-exec-3")
    assert portfolio.cash_balance == pytest.approx(499.0)
    assert portfolio.positions["AAPL"].qty == 5
    assert not owner.book.active
    assert owner.book.terminal[0].remaining_qty == 0
    assert prepared.connection().execute(
        "SELECT COUNT(*), SUM(fill_qty), SUM(fee_amount) FROM fill_events WHERE run_id='new'"
    ).fetchone() == pytest.approx((3, 5, 1.0))
    assert Portfolio.from_event_store(prepared).cash_balance == pytest.approx(499.0)
    with pytest.raises(PaperReconciliationRequired, match="Conflicting broker execution ID"):
        _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
               quantity=3, fee=0.4, execution_id="exec-5")
    assert portfolio.cash_balance == pytest.approx(499.0)


def test_confirmed_cancellation_releases_only_unfilled_commitment(prepared):
    """Cancellation retains the reflected two-share baseline and frees the other three."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    assert _apply(prepared, recovered, owner, portfolio, intent, status="canceled",
                  quantity=2, fee=0, execution_id="cancel-2")
    assert portfolio.cash_balance == 800
    assert portfolio.positions["AAPL"].qty == 2
    assert owner.book.capacity.cash_reserved == 0
    assert not owner.book.active
    assert prepared.connection().execute(
        "SELECT COUNT(*) FROM fill_events WHERE run_id='new'"
    ).fetchone()[0] == 1  # Recovery retained the broker-reflected two-share fill.


def test_changed_cumulative_average_charges_only_new_execution_notional(prepared):
    """A changed broker average price derives the new share price from cumulative value."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    assert _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
                  quantity=3, fee=0.4, execution_id="repriced-3", price=110)
    assert portfolio.cash_balance == pytest.approx(669.6)
    assert portfolio.positions["AAPL"].qty == 3
    assert prepared.connection().execute(
        "SELECT fill_price, fill_qty FROM fill_events WHERE fill_event_id='repriced-3'"
    ).fetchone() == pytest.approx((130, 1))


def test_cancel_with_new_partial_fill_records_fill_before_releasing_remainder(prepared):
    """One cancellation update can confirm another share and release only the other two."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    assert _apply(prepared, recovered, owner, portfolio, intent, status="canceled",
                  quantity=3, fee=0.4, execution_id="cancel-after-3")
    assert portfolio.cash_balance == pytest.approx(699.6)
    assert portfolio.positions["AAPL"].qty == 3
    assert not owner.book.active
    assert owner.book.capacity.cash_reserved == 0
    assert prepared.connection().execute(
        "SELECT status FROM order_events WHERE run_id='new' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()[0] == "canceled"


def test_pending_cancel_retains_exposure_and_requires_recovery(prepared):
    """An acknowledged pending cancellation is uncertainty, not released cash."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    applied = apply_confirmed_paper_execution(
        owner=owner, portfolio=portfolio, history=recovered.history, event_store=prepared,
        strategy_id="original-strategy", order=intent,
        response={"client_order_id": "active", "broker_order_id": "broker-active",
                  "status": "error", "raw_status": "pending_cancel", "fill_qty": 2,
                  "fill_price": 100, "fill_event_id": "pending-cancel-2"},
    )
    assert applied
    assert owner.paper_reconciliation_required
    assert owner.book.active[0].remaining_qty == 3
    assert owner.book.capacity.cash_reserved == 301
    assert portfolio.cash_balance == 800
    with pytest.raises(PaperReconciliationRequired):
        _apply(prepared, recovered, owner, portfolio, intent, status="canceled",
               quantity=2, fee=0, execution_id="later-cancel")


def test_conflicting_execution_identity_keeps_account_reserved_for_recovery(prepared):
    """Conflicting broker evidence blocks further updates without mutating balances."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
           quantity=3, fee=0.4, execution_id="same-id")
    with pytest.raises(PaperReconciliationRequired, match="Conflicting broker execution ID"):
        _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
               quantity=4, fee=0.6, execution_id="same-id")
    assert owner.book.active[0].remaining_qty == 2
    assert portfolio.cash_balance == pytest.approx(699.6)
    assert owner.paper_reconciliation_required


def test_fill_during_complete_strategy_compute_invalidates_captured_account(prepared):
    """A confirmed fill between account capture and admission rejects the whole stale proposal."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    control = ControlState(replay=True)
    proposal = StrategyProposal(
        ({**intent, "client_order_id": "next", "qty": 1, "price": 100},),
        owner.book, control.snapshot().version, NOW,
    )
    _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
           quantity=3, fee=0.4, execution_id="during-compute")
    runtime = SimpleNamespace(admission_state=owner, portfolio=portfolio, control=control,
                              run_id="new", cycle_id="next-cycle")
    approved, rejected, _, _ = admit_proposal(runtime, proposal)
    assert not approved
    assert rejected[0]["rejection_reason"] == "stale_account_version"
    assert owner.book.active[0].remaining_qty == 2


def test_unchanged_updates_with_new_ids_cannot_exceed_retention_capacity(prepared):
    """Even no-op cumulative updates exhaust the bounded identity budget and require recovery."""
    recovered, owner, portfolio, intent = _recovered(prepared)
    owner.book = replace(owner.book, active_capacity=1, terminal_capacity=1)
    for identity in ("repeat-1", "repeat-2"):
        assert not _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
                          quantity=2, fee=0, execution_id=identity)
    before = owner.book
    with pytest.raises(PaperReconciliationRequired, match="identity capacity exhausted"):
        _apply(prepared, recovered, owner, portfolio, intent, status="partially_filled",
               quantity=2, fee=0, execution_id="repeat-3")
    assert owner.book == before
    assert len(owner.paper_execution_ids) == 2
    assert portfolio.cash_balance == 800


def test_history_alone_cannot_authorize_external_cycle(prepared):
    """A direct caller missing the execution owner fails before any broker submission."""
    recovered, _, portfolio, _ = _recovered(prepared)
    broker = Broker()
    config = build_config({"broker": {"type": "alpaca"},
                           "market_data": {"symbols": ["AAPL"], "asset_class": "stocks"}})
    with pytest.raises(ValueError, match="recovered execution account owner"):
        run_cycle(config=config, event_store=prepared, strategy=NoOpStrategy(),
                  risk_manager=NoOpRiskManager(), broker=broker, portfolio=portfolio,
                  risk_history=recovered.history, run_id="new", run_type="trading", decision_ts=NOW)
    assert broker.calls == 0
    assert prepared.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='submitted' AND run_id='new'").fetchone()[0] == 0
