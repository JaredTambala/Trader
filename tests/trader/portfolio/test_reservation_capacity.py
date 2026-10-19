"""Reservation funding/exposure policies with explicit conditional stock borrowing.

Subject: Production capacity calculations for funded, credit and short accounts.
Level: Pure unit tests.
Collaborators: Actual ShortBorrowPolicy evidence, portfolio values and explicit price clocks.
Guarantees: No free pending proceeds, no pending buy/sell netting, explicit credit,
borrow availability/collateral, costs, missing marks and deterministic constraints.
Non-goals: Broker margin, loan procurement, financing accrual or complete-basket
execution (which remains a separate existing actual-final-account policy).
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from trader.portfolio import Position
from trader.portfolio.financing import BorrowRatePoint, ShortBorrowPolicy
from trader.portfolio.reservations import ReservationError, ReservationPolicy
from tests.trader.portfolio.test_reservations import NOW, admitted, book, event, order


def shorts(*, available=1000, ratio=1.5):
    return ShortBorrowPolicy(NOW, NOW + timedelta(days=10), (("security-A", "A"),),
                             (BorrowRatePoint("security-A", NOW, NOW, available, 0.1, "supplied:loan"),),
                             ratio, timedelta(days=1), "supplied_evidence", "simple_actual_365_continuous", "zero")


@pytest.mark.parametrize("policy,accepted", [
    (ReservationPolicy(), False),
    (ReservationPolicy(capital="credit", credit_limit=400), True),
    (ReservationPolicy(capital="credit", credit_limit=399), False),
    (ReservationPolicy(capital="unconstrained"), True),
])
def test_financing_is_an_explicit_capacity_policy_not_an_implicit_cash_floor(policy, accepted):
    """Two 700 buys need 400 declared credit; unconstrained research is explicitly labelled."""
    result = book(policy=policy).admit((order(), order("b", 2)), expected_version=0)
    assert (result.outcomes[1][1] is None) is accepted
    assert result.book.policy == policy


def test_pending_buys_and_sells_do_not_net_gross_or_held_quantity():
    """A simultaneous sell cannot hide exposure from a buy filling first."""
    state = book(1000, positions={"A": Position("A", 100, 1)}, policy=ReservationPolicy(max_gross_notional=150))
    result = state.admit((order("sell", qty=100, side="sell"), order("buy", 2, 100)), expected_version=0)
    assert result.outcomes == (("sell", None), ("buy", "gross_limit"))
    assert result.book.capacity.gross_notional == 100
    empty = admitted(book(), order(qty=100))
    assert empty.admit((order("sell", 2, 100, side="sell"),), expected_version=1).outcomes == (("sell", "shorts_not_permitted:A"),)


def test_short_reservation_requires_collateral_before_any_sale_proceeds():
    """A 500 short reserves 750, then confirmed proceeds fund only cash above collateral."""
    pending = admitted(book(policy=ReservationPolicy(short_borrow=shorts())), order(qty=500, side="sell"))
    assert pending.capacity.collateral == 750 and pending.capacity.available_cash == 250
    assert pending.admit((order("buy", 2, 300, symbol="B"),), expected_version=1).outcomes == (("buy", "insufficient_cash"),)
    partial = pending.apply(event(qty=200), expected_version=1)
    assert partial.portfolio.cash_balance == 1200 and partial.portfolio.positions["A"].qty == -200
    assert partial.capacity.collateral == 750 and partial.capacity.available_cash == 450
    filled = partial.apply(event(sequence=2, status="filled", qty=500), expected_version=2)
    assert filled.capacity.collateral == 750 and filled.capacity.available_cash == 750
    assert filled.capacity.collateral == shorts().collateral(filled.portfolio, filled.prices, NOW)


def test_cover_does_not_free_collateral_until_it_fills():
    """An outstanding cover cannot release its short collateral to an unrelated buy."""
    state = book(2000, positions={"A": Position("A", -1000, 1)}, policy=ReservationPolicy(short_borrow=shorts()))
    result = state.admit((order("cover", qty=500), order("buy", 2, 1, symbol="B")), expected_version=0)
    assert result.outcomes == (("cover", None), ("buy", "insufficient_cash"))
    filled = result.book.apply(event("cover", status="filled", qty=500), expected_version=1)
    assert filled.portfolio.cash_balance == 1500 and filled.capacity.collateral == 750
    assert filled.capacity.available_cash == 750


def test_borrow_limits_include_existing_and_all_pending_short_quantity():
    """An existing 200 short plus pending 300 exhausts a 500 share loan limit."""
    state = book(2000, positions={"A": Position("A", -200, 1)},
                 policy=ReservationPolicy(short_borrow=shorts(available=500)))
    result = state.admit((order(qty=300, side="sell"), order("b", 2, 1, side="sell")), expected_version=0)
    assert result.outcomes == (("a", None), ("b", "borrow_unavailable:A"))
    assert result.book.capacity.collateral == 750


def test_selling_long_quantity_reserves_only_incremental_short_collateral():
    """A 500 sale against 200 shares reserves held quantity and collateral for 300 short."""
    pending = admitted(book(1000, positions={"A": Position("A", 200, 1)},
                            policy=ReservationPolicy(short_borrow=shorts())), order(qty=500, side="sell"))
    assert pending.capacity.collateral == 450
    partial = pending.apply(event(qty=250), expected_version=1)
    assert partial.portfolio.positions["A"].qty == -50 and partial.capacity.collateral == 450


def test_observed_execution_price_updates_short_collateral_even_above_reserved_bound():
    """Unexpected costly execution is retained and marked, never hidden behind the old bound."""
    pending = admitted(book(policy=ReservationPolicy(short_borrow=shorts())), order(qty=500, side="sell"))
    filled = pending.apply(event(status="filled", qty=500, filled_notional=1500), expected_version=1)
    assert filled.prices["A"] == 3
    assert filled.portfolio.cash_balance == 2500 and filled.capacity.collateral == 2250
    assert filled.capacity.available_cash == 250


@pytest.mark.parametrize("failure", ["missing", "unavailable", "stale", "uncovered"])
def test_unknown_or_expired_borrow_authority_blocks_short_admission(failure):
    """No missing loan, zero availability, stale mark or uncovered time implies permission."""
    policy = shorts(available=0 if failure == "unavailable" else 1000)
    if failure == "missing":
        policy = replace(policy, rates=())
    state = book(policy=ReservationPolicy(short_borrow=policy))
    if failure in {"stale", "uncovered"}:
        state = replace(state, as_of=NOW + timedelta(days=2 if failure == "stale" else 11))
    result = state.admit((order(qty=100, side="sell"),), expected_version=0)
    assert result.outcomes[0][1] is not None and not result.book.active


def test_missing_marks_fail_closed_and_revaluation_changes_gross_capacity():
    """Bounds do not silently fabricate market marks; revaluation reveals over-limit holdings."""
    state = replace(book(), prices={})
    assert state.admit((order(),), expected_version=0).outcomes == (("a", "missing_mark:A"),)
    state = book(1000, positions={"A": Position("A", 100, 1)}, policy=ReservationPolicy(max_gross_notional=150))
    valued = state.revalue({"A": 2, "B": 1}, as_of=NOW, expected_version=0)
    assert valued.capacity.gross_notional == 200 and valued.capacity.blockers == ("gross_limit",)


@pytest.mark.parametrize("fields", [
    {"capital": "implicit"}, {"credit_limit": 1}, {"capital": "credit", "credit_limit": -1},
    {"max_gross_notional": float("nan")}, {"capital": "credit", "short_borrow": shorts()},
])
def test_invalid_or_unsupported_capital_combinations_are_explicit(fields):
    """Unsupported generic margin and invalid funding limits cannot silently become funded cash."""
    with pytest.raises(ReservationError):
        ReservationPolicy(**fields)


def test_unrepresentable_aggregate_capacity_fails_without_accepting_infinite_commitments():
    """Even explicitly unconstrained research cannot accept nonfinite aggregate accounting."""
    state = book(1e308, policy=ReservationPolicy(capital="unconstrained"))
    result = state.admit((order(qty=1e308), order("b", 2, 1e308)), expected_version=0)
    assert result.outcomes == (("a", None), ("b", "nonfinite_capacity"))
    assert len(result.book.active) == 1


def test_slippage_bound_reserves_more_than_the_last_market_mark():
    """The execution bound, not the cheaper observed mark, funds the pending buy."""
    result = book(1000).admit((order(qty=500, price_bound=2, fee_bound=1),), expected_version=0)
    assert result.outcomes == (("a", "insufficient_cash"),)
