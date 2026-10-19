"""Validated account refresh without revisiting retained commitments.

Subject: ReservationBook refresh and its host prepare boundary. Level: Unit contracts.
Collaborators: Real reservation/portfolio types; instrumented validator call counter.
Guarantees: Exact reference state, immutable snapshots, bounded history work, authority
and input rejection, unchanged public construction validation and host rollback.
Non-goals: Broker recovery, full-run performance, persistence or profitability.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from trader.portfolio import Portfolio, PortfolioState, Position
from trader.portfolio.reservations import ReservationError, ReservationOrder
import trader.portfolio.reservations.state as state_module
from tests.trader.portfolio.reservation_scaling import NOW, retained_owner


def test_refresh_reuses_history_with_exact_fully_validated_state(monkeypatch):
    """10,000 terminal rows and an active commitment survive without repeated validation."""
    owner = retained_owner(10000)
    before = owner.book.admit((ReservationOrder(10001, "pending", "DEMO", "buy", 1, 1, 100),),
                              expected_version=0).book
    positions = {"DEMO": Position("DEMO", 2, 98)}
    prices = {"DEMO": 101}
    portfolio = PortfolioState(positions, 804)
    later = NOW + timedelta(seconds=5)
    expected = replace(before, portfolio=portfolio, prices=prices, as_of=later, marked_at=NOW,
                       version=before.version + 1)
    calls = []
    original = state_module._validate_update

    def counted(*args):
        calls.append(1)
        return original(*args)

    monkeypatch.setattr(state_module, "_validate_update", counted)
    actual = before.refresh_account(portfolio, prices, as_of=later, marked_at=NOW,
                                    expected_version=before.version)
    assert not calls
    assert actual == expected and actual.capacity == expected.capacity
    assert actual.active is before.active and actual.terminal is before.terminal
    assert actual.policy is before.policy
    positions.clear()
    prices["DEMO"] = 200
    assert actual.portfolio.positions["DEMO"].qty == 2 and actual.prices["DEMO"] == 101
    assert before.portfolio.cash_balance == 1000 and before.prices["DEMO"] == 100
    assert replace(before) == before and len(calls) == 10000


@pytest.mark.parametrize("changes", [
    {"expected_version": 1}, {"expected_version": True},
    {"as_of": NOW - timedelta(seconds=1)}, {"marked_at": NOW + timedelta(seconds=1)},
    {"portfolio": PortfolioState({}, float("nan"))},
    {"portfolio": PortfolioState({"DEMO": Position("OTHER", 1, 1)}, 1)},
    {"portfolio": PortfolioState({"DEMO": Position("DEMO", float("inf"), 1)}, 1)},
    {"portfolio": PortfolioState({"DEMO": Position("DEMO", 1, -1)}, 1)},
    {"prices": {"DEMO": 0}}, {"prices": {"DEMO": float("nan")}},
    {"prices": {"": 1}},
])
def test_refresh_rejects_invalid_changed_inputs_without_mutation(changes):
    """Trusted retained commitments do not exempt incoming account authority or values."""
    before = retained_owner(2).book
    values = dict(portfolio=before.portfolio, prices=before.prices, as_of=NOW,
                  marked_at=NOW, expected_version=0)
    with pytest.raises(ReservationError):
        before.refresh_account(**(values | changes))
    assert before.version == 0 and len(before.terminal) == 2


def test_arbitrary_replacement_still_validates_retained_history():
    """A caller cannot inject foreign terminal facts through normal dataclass replacement."""
    before = retained_owner(2).book
    row = before.terminal[0]
    foreign = replace(row, update=replace(row.update, account_id="foreign"))
    with pytest.raises(ReservationError, match="Foreign"):
        replace(before, terminal=(foreign,))
    with pytest.raises(ReservationError, match="Foreign"):
        replace(before, as_of=NOW - timedelta(seconds=1), marked_at=NOW - timedelta(seconds=1))


def test_prepare_keeps_mark_authority_and_restores_prior_snapshot(monkeypatch):
    """Host refresh preserves older marks, increments once, and rolls back without history work."""
    owner = retained_owner(1000)
    owner.mark_times = {"DEMO": NOW}
    checkpoint = owner.checkpoint()

    def forbidden(*args):
        pytest.fail("prepare revalidated an unchanged terminal observation")

    monkeypatch.setattr(state_module, "_validate_update", forbidden)
    after = owner.prepare(Portfolio.empty(cash_balance=950), {"DEMO": 99}, NOW + timedelta(seconds=2),
                          mark_times={"DEMO": NOW - timedelta(seconds=1)})
    assert after.version == 1 and after.prices["DEMO"] == 100 and after.marked_at == NOW
    assert after.portfolio.cash_balance == 950
    with pytest.raises(ReservationError):
        owner.prepare(Portfolio.empty(cash_balance=950), {"DEMO": 0}, NOW + timedelta(seconds=3))
    assert owner.book is after and owner.mark_times == checkpoint[1]
    owner.restore(checkpoint)
    assert owner.book is checkpoint[0] and owner.book.portfolio.cash_balance == 1000
