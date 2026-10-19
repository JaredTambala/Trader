"""Account commitment admission and lifecycle transitions.

Subject: Production reservation state, separate from the accepted illustrative model.
Level: Pure unit/sequence tests.
Collaborators: Actual portfolio arithmetic; no mocked or external I/O.
Guarantees: Cash/quantity conservation, bounded retention, deterministic priority,
atomic basket admission, immutable snapshots and explicit stale/uncertain outcomes.
Non-goals: Runtime wiring, broker atomicity, persistence, throughput or unchanged
results for the deliberately corrected funded-account admission policy.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import permutations
import random

import pytest

from trader.portfolio import PortfolioState, Position
from trader.portfolio.reservations import (
    ReservationBook, ReservationError, ReservationOrder, ReservationUpdate,
)

NOW = datetime(2026, 1, 5, tzinfo=UTC)


def book(cash=1000, *, positions=None, **kwargs):
    return ReservationBook("account", "run", PortfolioState(positions or {}, cash),
                           {"A": 1, "B": 1}, NOW, NOW, **kwargs)


def order(key="a", ordinal=1, qty=700, **kwargs):
    values = dict(ordinal=ordinal, client_order_id=key, symbol="A", side="buy", requested_qty=qty,
                  approved_qty=qty, price_bound=1)
    return ReservationOrder(**(values | kwargs))


def event(key="a", sequence=1, status="partially_filled", qty=200, **kwargs):
    values = dict(account_id="account", run_id="run", sequence=sequence, event_id=f"event-{sequence}",
                  client_order_id=key, occurred_at=NOW, status=status, filled_qty=qty, filled_notional=qty)
    return ReservationUpdate(**(values | kwargs))


def admitted(state=None, *orders, **kwargs):
    state = state or book()
    return state.admit(orders or (order(),), expected_version=state.version, **kwargs).book


@pytest.mark.parametrize("keys", [("a", "b"), ("b", "a")])
def test_competing_orders_reserve_in_input_priority_without_changing_holdings(keys):
    """Only the first 700 buy can commit 1000 funded cash, regardless of symbol order."""
    before = book()
    result = before.admit((order(keys[0]), order(keys[1], 2, symbol="B")), expected_version=0)
    assert result.outcomes == ((keys[0], None), (keys[1], "insufficient_cash"))
    assert result.book.capacity.available_cash == 300
    assert result.book.portfolio == before.portfolio
    assert before.active == () and before.version == 0


def test_pending_sales_reserve_quantity_but_only_actual_fills_supply_cash():
    """A second sale cannot reuse held shares and pending proceeds cannot fund buys."""
    state = book(300, positions={"A": Position("A", 700, 1)})
    result = state.admit((order("sell", side="sell"), order("buy", 2), order("sell2", 3, 1, side="sell")),
                        expected_version=0)
    assert result.outcomes == (("sell", None), ("buy", "insufficient_cash"), ("sell2", "shorts_not_permitted:A"))
    assert result.book.capacity.sell_quantities == (("A", 700),)
    filled = result.book.apply(event("sell", status="filled", qty=700), expected_version=1)
    assert filled.portfolio.cash_balance == 1000 and not filled.portfolio.positions
    assert filled.admit((order("later", 4),), expected_version=2).outcomes == (("later", None),)


def test_partial_fill_cancel_request_and_ack_preserve_capacity_accounting():
    """A 200 fill consumes 200 of 700; only cancellation acknowledgement releases 500."""
    state = admitted()
    partial = state.apply(event(), expected_version=1)
    assert (partial.portfolio.cash_balance, partial.capacity.cash_reserved, partial.capacity.available_cash) == (800, 500, 300)
    request = partial.apply(event(sequence=2, status="cancel_requested"), expected_version=2)
    uncertain = request.apply(event(sequence=3, status="error"), expected_version=3)
    assert uncertain.capacity == request.capacity == partial.capacity
    canceled = uncertain.apply(event(sequence=4, status="canceled", reconciled=True), expected_version=4)
    assert canceled.capacity.available_cash == 800 and not canceled.active
    assert canceled.portfolio.positions["A"].qty == 200


@pytest.mark.parametrize("status", ["rejected", "canceled", "expired"])
def test_confirmed_terminal_without_fill_releases_without_changing_account(status):
    """A confirmed terminal outcome releases the entire pending order commitment."""
    pending = admitted()
    after = pending.apply(event(status=status, qty=0), expected_version=1)
    assert after.portfolio == pending.portfolio and after.capacity.available_cash == 1000


def test_final_manager_reductions_and_rejections_consume_only_approved_capacity():
    """Rejected proposals reserve nothing; a final 300 reduction leaves 700 available."""
    result = book().admit((order(approved_qty=300), order("rejected", 2, approved_qty=None), order("last", 3)),
                          expected_version=0)
    assert result.outcomes == (("a", None), ("rejected", "manager_rejected"), ("last", None))
    assert result.book.capacity.available_cash == 0


@pytest.mark.parametrize("legs", [
    (order(), order("b", 2)),
    (order(), order("b", 2, 100, approved_qty=None)),
    (order(), order("b", 2, 100, approved_qty=50)),
    (order(),),
    (),
])
def test_incomplete_resized_rejected_or_unaffordable_basket_leaves_no_commitment(legs):
    """Complete original membership is required even when a missing leg was omitted upstream."""
    before = book()
    result = before.admit(legs, expected_version=0, basket_order_ids=("a", "b"))
    assert result.outcomes == (("a", "basket_rejected"), ("b", "basket_rejected"))
    assert not result.book.active and result.book.portfolio == before.portfolio


def test_complete_feasible_basket_reserves_all_legs_together():
    """An exactly funded complete basket retains its declared ordering and both commitments."""
    result = book().admit((order(qty=300), order("b", 2)), expected_version=0, basket_order_ids=("a", "b"))
    assert result.outcomes == (("a", None), ("b", None)) and result.book.capacity.available_cash == 0


@pytest.mark.parametrize("qty,accepted", [(999, True), (1000, False)])
def test_fee_is_reserved_at_inclusive_cash_boundary(qty, accepted):
    """One unit of fee is additional to notional, including exact affordability."""
    result = book().admit((order(qty=qty, fee_bound=1),), expected_version=0)
    assert (result.outcomes[0][1] is None) is accepted


def test_partial_fees_are_not_assumed_proportional_and_actual_overruns_are_retained():
    """Keep all unspent fee budget, record actual excess costs and block further spending."""
    state = admitted(book(701), order(fee_bound=1))
    partial = state.apply(event(qty=200, fees=0.25), expected_version=1)
    assert (partial.portfolio.cash_balance, partial.capacity.cash_reserved) == (500.75, 500.75)
    overrun = partial.apply(event(sequence=2, status="filled", qty=700, filled_notional=702, fees=2), expected_version=2)
    assert overrun.portfolio.cash_balance == -3 and not overrun.active
    assert overrun.capacity.blockers == ("insufficient_cash",)
    assert overrun.admit((order("b", 2, 1),), expected_version=3).outcomes == (("b", "insufficient_cash"),)


def test_duplicate_events_are_noops_but_conflicts_stale_versions_and_foreign_scope_fail():
    """Only exact retained facts bypass version checks; conflicting replay cannot charge twice."""
    pending = admitted()
    update = event()
    partial = pending.apply(update, expected_version=1)
    assert partial.apply(update, expected_version=1) is partial
    for invalid in (replace(update, fees=1), event(sequence=2, account_id="other"),
                    event(sequence=2, run_id="other"), event(sequence=2, event_id=update.event_id),
                    event(sequence=2, occurred_at=NOW - timedelta(seconds=1)),
                    event(sequence=2, qty=100), event(sequence=2, filled_notional=201)):
        with pytest.raises(ReservationError):
            partial.apply(invalid, expected_version=2)
    with pytest.raises(ReservationError, match="Stale account version"):
        partial.admit((order("b", 2, 1),), expected_version=1)
    with pytest.raises(ReservationError, match="Stale account version"):
        partial.apply(event(sequence=2, qty=300), expected_version=1)
    assert partial.portfolio.cash_balance == 800


def test_late_reconciled_fills_after_cancellation_apply_only_unseen_cumulative_delta():
    """Reconciliation repairs retained terminal facts without charging already observed fills again."""
    partial = admitted().apply(event(), expected_version=1)
    canceled = partial.apply(event(sequence=2, status="canceled"), expected_version=2)
    late = event(sequence=3, status="canceled", qty=250, reconciled=True)
    repaired = canceled.apply(late, expected_version=3)
    assert repaired.portfolio.cash_balance == 750 and repaired.portfolio.positions["A"].qty == 250
    assert repaired.apply(late, expected_version=3) is repaired
    with pytest.raises(ReservationError, match="Terminal repair"):
        canceled.apply(replace(late, reconciled=False), expected_version=3)
    with pytest.raises(ReservationError, match="cannot reopen"):
        repaired.apply(event(sequence=4, qty=250, reconciled=True), expected_version=4)


def test_retention_is_bounded_and_eviction_never_frees_active_obligations():
    """Terminal eviction refuses stale replay while an uncertain active order remains reserved."""
    state = admitted(book(active_capacity=2, terminal_capacity=1), order("uncertain", qty=100))
    state = state.apply(event("uncertain", status="error", qty=0), expected_version=state.version)
    for ordinal in range(2, 22):
        state = admitted(state, order(str(ordinal), ordinal, 1))
        state = state.apply(event(str(ordinal), ordinal, "filled", 1), expected_version=state.version)
        assert len(state.active) == 1 and len(state.terminal) == 1
    assert state.active[0].status == "error" and state.capacity.cash_reserved == 100
    with pytest.raises(ReservationError, match="Unknown or evicted"):
        state.apply(event("2", 2, "filled", 1), expected_version=state.version)
    with pytest.raises(ReservationError, match="Stale or unordered"):
        state.admit((order("2", 2, 1),), expected_version=state.version)
    full = admitted(state, order("last", 22, 1))
    assert full.admit((order("excess", 23, 1),), expected_version=full.version).outcomes == (("excess", "active_capacity"),)


def test_snapshots_are_detached_and_revaluation_invalidates_strategy_version():
    """Caller mutations cannot alter snapshots; newly known prices invalidate old proposals."""
    positions = {"A": Position("A", 2, 1)}
    prices = {"A": 1}
    original = ReservationBook("account", "run", PortfolioState(positions, 100), prices, NOW, NOW)
    positions.clear()
    prices["A"] = 100
    assert original.portfolio.positions["A"].qty == 2 and original.prices["A"] == 1
    with pytest.raises(TypeError):
        original.portfolio.positions["B"] = Position("B", 1, 1)
    valued = original.revalue({"A": 2}, as_of=NOW, expected_version=0)
    with pytest.raises(ReservationError, match="Stale account version"):
        valued.admit((order(qty=1),), expected_version=0)
    assert valued.portfolio == original.portfolio and valued.capacity.gross_notional == 4


def test_sequence_oracle_conserves_cash_and_commitments_across_fill_interleavings():
    """Every fill permutation agrees with independent integer cash/quantity accounting."""
    for ordering in permutations(("a", "b", "c")):
        state = admitted(book(300), *(order(key, i, 100) for i, key in enumerate(ordering, 1)))
        filled = dict.fromkeys(ordering, 0)
        randomizer = random.Random(17)
        for seq in range(1, 31):
            key = randomizer.choice([k for k in ordering if filled[k] < 100])
            filled[key] += 10
            update = event(key, seq, "filled" if filled[key] == 100 else "partially_filled", filled[key])
            state = state.apply(update, expected_version=state.version)
            assert state.apply(update, expected_version=0) is state
            assert state.portfolio.cash_balance == 300 - sum(filled.values())
            assert state.portfolio.positions["A"].qty == sum(filled.values())
            assert state.capacity.cash_reserved == 300 - sum(filled.values())
            assert state.capacity.available_cash == 0


@pytest.mark.parametrize("changes", [
    {"qty": 0}, {"approved_qty": 701}, {"price_bound": 0}, {"price_bound": float("nan")},
    {"fee_bound": -1}, {"fee_bound": float("inf")}, {"ordinal": True}, {"side": "unknown"},
])
def test_invalid_order_bounds_fail_before_any_state_transition(changes):
    """Unknown cost, invalid identity ordering and manager expansion cannot enter a book."""
    with pytest.raises(ReservationError):
        order(**changes)
