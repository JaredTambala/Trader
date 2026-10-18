"""Executable decision table for the proposed funded-account admission policy.

Subject: Proposed cash reservations, ordered transforms and stale-snapshot refusal.
Level: Pure illustrative specification, deliberately NOT production qualification.
Collaborators: A test-only integer-money model; no runtime, database or broker.
Guarantees: The documented examples are arithmetically consistent and reviewable.
Non-goals: Accepted policy, margin/short implementation, price bounds or venue atomicity.
The production cutover must exercise the same outcomes through real runtime APIs.
"""

from dataclasses import dataclass, replace

import pytest


@dataclass(frozen=True)
class _Proposal:
    key: str
    notional: int
    fee: int = 0
    allowed: bool = True


@dataclass(frozen=True)
class _Snapshot:
    cash: int
    reserved: tuple[tuple[str, int], ...] = ()
    version: int = 0

    @property
    def available(self):
        return self.cash - sum(amount for _, amount in self.reserved)


def _admit(snapshot, proposals, *, current_version=0, complete=False, control_fresh=True, halted=False):
    """Model final transformed funded buys; reject stale versions before reserving."""
    if current_version != snapshot.version or not control_fresh or halted:
        return snapshot, (), tuple(p.key for p in proposals)
    working = snapshot
    approved, rejected = [], []
    for proposal in proposals:
        cost = proposal.notional + proposal.fee
        if not proposal.allowed or cost > working.available:
            rejected.append(proposal.key)
        else:
            working = replace(working, reserved=(*working.reserved, (proposal.key, cost)))
            approved.append(proposal.key)
    if complete and rejected:
        return snapshot, (), tuple(p.key for p in proposals)
    return working, tuple(approved), tuple(rejected)


def _settle(snapshot, key, *, cash_spent, remaining_reserve):
    """Replace reservation after an authoritative fill or confirmed terminal event."""
    reserved = tuple((k, amount) for k, amount in snapshot.reserved if k != key)
    if remaining_reserve:
        reserved = (*reserved, (key, remaining_reserve))
    return _Snapshot(snapshot.cash - cash_spent, reserved, snapshot.version + 1)


@pytest.mark.parametrize("keys", [("a", "b"), ("b", "a")])
def test_two_700_buys_use_explicit_strategy_order(keys):
    """Only the first buy reserves 700; order is a deliberate input to admission."""
    state, approved, rejected = _admit(_Snapshot(1000), tuple(_Proposal(k, 700) for k in keys))
    assert (approved, rejected, state.available) == ((keys[0],), (keys[1],), 300)


def test_pending_sell_proceeds_do_not_increase_available_cash():
    """A pending sale promises no cash; only confirmed fill proceeds can fund a buy."""
    before = _Snapshot(300)
    assert _admit(before, (_Proposal("buy", 700),))[1] == ()
    after_sale_fill = _settle(before, "sell", cash_spent=-700, remaining_reserve=0)
    assert _admit(after_sale_fill, (_Proposal("buy", 700),), current_version=1)[1] == ("buy",)


def test_partial_fill_preserves_remaining_commitment_and_cancel_releases_it():
    """A 200 fill leaves 500 reserved; only confirmed cancellation releases the 500."""
    pending, _, _ = _admit(_Snapshot(1000), (_Proposal("a", 700),))
    partial = _settle(pending, "a", cash_spent=200, remaining_reserve=500)
    assert (partial.cash, partial.available) == (800, 300)
    assert _admit(partial, (_Proposal("b", 700),), current_version=1)[1] == ()
    canceled = _settle(partial, "a", cash_spent=0, remaining_reserve=0)
    assert (canceled.cash, canceled.available) == (800, 800)


def test_final_manager_resize_and_rejection_determine_reservation():
    """Reserve a final 300 resize, reserve nothing for rejection, then admit 700."""
    proposals = (_Proposal("resized", 300), _Proposal("rejected", 900, allowed=False), _Proposal("last", 700))
    state, approved, rejected = _admit(_Snapshot(1000), proposals)
    assert approved == ("resized", "last") and rejected == ("rejected",)
    assert state.available == 0


@pytest.mark.parametrize("bad_leg", [_Proposal("b", 700), _Proposal("b", 100, allowed=False)])
def test_dependent_basket_releases_all_tentative_reservations(bad_leg):
    """An unaffordable or rejected dependent leg leaves no accepted partial basket."""
    before = _Snapshot(1000)
    assert _admit(before, (_Proposal("a", 700), bad_leg), complete=True) == (before, (), ("a", "b"))


@pytest.mark.parametrize("cost,fee,approved", [(999, 1, True), (1000, 1, False)])
def test_reservation_includes_costs_and_preserves_inclusive_cash_boundary(cost, fee, approved):
    """A funded account reserves fees as well as notional, including exact equality."""
    assert bool(_admit(_Snapshot(1000), (_Proposal("a", cost, fee),))[1]) is approved


@pytest.mark.parametrize("change", ["fill", "halt", "stale_control"])
def test_changes_during_strategy_work_prevent_stale_submission(change):
    """Revalidation rejects a changed account version or unsafe control authority."""
    before = _Snapshot(1000)
    state, approved, rejected = _admit(
        before, (_Proposal("a", 700),), current_version=int(change == "fill"),
        control_fresh=change != "stale_control", halted=change == "halt",
    )
    assert (state, approved, rejected) == (before, (), ("a",))
