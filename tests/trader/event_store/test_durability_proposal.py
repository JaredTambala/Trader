"""Executable decision examples for the proposed asynchronous durability boundary.

Subject: Atomic groups, confirmed prefixes, bounded admission and publication decisions.
Level: Pure illustrative specification; NOT production implementation qualification.
Collaborators: Test-only immutable bytes/ledger model, explicit clock and fault outcomes.
Guarantees: Review scenarios distinguish working, durable, acknowledged and published state.
Non-goals: PostgreSQL isolation/durability, threads, RSS, broker idempotency or crash recovery.
Production tasks must prove these outcomes through real APIs and fresh-process database reads.
"""

from dataclasses import dataclass, field

import pytest


@dataclass(frozen=True)
class _Group:
    sequence: int
    rows: tuple[bytes, ...]
    accepted_at: float

    @property
    def size(self) -> int:
        return sum(len(row) for row in self.rows)


@dataclass
class _DecisionModel:
    """Single-stream decision model; durable entries stand for whole SQL transactions."""

    pending: list[_Group] = field(default_factory=list)
    durable: dict[int, _Group] = field(default_factory=dict)
    accepted: int = 0
    confirmed: int = 0
    in_flight: bool = False
    sealed: bool = False
    failed: bool = False
    completed: bool = False
    max_count: int = 2
    max_bytes: int = 12
    max_group_bytes: int = 8
    max_age: float = 5.0

    def admit(self, rows, *, now=0.0):
        if self.failed or self.sealed:
            raise RuntimeError("admission closed")
        group = _Group(self.accepted + 1, tuple(bytes(row) for row in rows), now)
        if group.size > self.max_group_bytes:
            raise ValueError("oversized atomic group")
        if (len(self.pending) >= self.max_count
                or sum(item.size for item in self.pending) + group.size > self.max_bytes
                or (self.pending and now - self.pending[0].accepted_at >= self.max_age)):
            raise BlockingIOError("backpressure before working-state publication")
        self.pending.append(group)
        self.accepted = group.sequence
        return group

    def commit(self, group, *, sql_fails=False, acknowledgment_lost=False):
        if self.failed:
            raise RuntimeError("writer failed")
        previous = self.durable.get(group.sequence)
        if previous is not None and previous != group:
            self.failed = True
            raise ValueError("identity conflict")
        if previous is None:
            if group.sequence != len(self.durable) + 1:
                raise ValueError("sequence gap")
            if sql_fails:
                self.failed = True
                raise RuntimeError("transaction rolled back")
            self.durable[group.sequence] = group
        if acknowledgment_lost:
            return  # Durable fact exists, but the producer cannot assert it yet.
        self.confirmed = max(self.confirmed, group.sequence)
        self.pending = [item for item in self.pending if item.sequence > self.confirmed]
        self.in_flight = False

    def barrier(self, sequence):
        if self.failed:
            raise RuntimeError("writer failed")
        if sequence > self.confirmed:
            raise BlockingIOError("commit receipt unavailable")

    def publish(self, *, completion_committed):
        if not self.sealed:
            raise RuntimeError("producer not sealed")
        self.barrier(self.accepted)
        if not completion_committed:
            raise BlockingIOError("completion acknowledgment unavailable")
        self.completed = True

    def paper_action(self, intent_sequence, *, authority=True, broker_uncertain=False):
        self.barrier(intent_sequence)
        if not authority:
            return "retain unsent outcome"
        return "reconcile same identity" if broker_uncertain else "submit stable identity"


def test_group_freezes_nested_caller_owned_payload():
    """Mutating caller data after admission cannot change the retained group."""
    source = bytearray(b"leg-a")
    model = _DecisionModel()
    group = model.admit([source])
    source[:] = b"other"
    assert group.rows == (b"leg-a",)


def test_builder_failure_admits_no_partial_basket():
    """A failure while materializing the second leg leaves no group or working advance."""
    def broken_rows():
        yield b"leg-a"
        raise ValueError("invalid second leg")

    model = _DecisionModel()
    with pytest.raises(ValueError, match="second leg"):
        model.admit(broken_rows())
    assert model.accepted == 0 and model.pending == [] and model.durable == {}


def test_transaction_failure_publishes_neither_basket_leg():
    """SQL failure leaves the whole basket absent and stops subsequent admission."""
    model = _DecisionModel()
    basket = model.admit([b"a", b"b", b"acct"])
    with pytest.raises(RuntimeError, match="rolled back"):
        model.commit(basket, sql_fails=True)
    assert model.durable == {} and model.confirmed == 0
    with pytest.raises(RuntimeError, match="closed"):
        model.admit([b"next"])
    with pytest.raises(RuntimeError, match="failed"):
        model.barrier(1)


def test_empty_dispatch_queue_does_not_satisfy_in_flight_barrier():
    """A dequeued group still consumes budget and prevents successful publication."""
    model = _DecisionModel(max_count=1)
    group = model.admit([b"a"])
    model.in_flight = True
    model.sealed = True
    with pytest.raises(BlockingIOError, match="receipt"):
        model.publish(completion_committed=True)
    model.commit(group)
    model.publish(completion_committed=True)
    assert model.completed


def test_later_group_cannot_skip_missing_prefix():
    """A maximum observed sequence cannot stand in for contiguous commitment."""
    model = _DecisionModel()
    model.admit([b"a"])
    second = model.admit([b"b"])
    with pytest.raises(ValueError, match="gap"):
        model.commit(second)
    assert model.durable == {} and model.confirmed == 0


def test_lost_acknowledgment_reuses_one_exact_group():
    """Matching durable identity resolves a lost acknowledgment without duplicate rows."""
    model = _DecisionModel()
    group = model.admit([b"fill", b"cash"])
    model.commit(group, acknowledgment_lost=True)
    with pytest.raises(BlockingIOError, match="receipt"):
        model.barrier(1)
    model.commit(group)
    model.barrier(1)
    assert tuple(model.durable.values()) == (group,) and model.pending == []


def test_retry_with_changed_content_is_terminal():
    """The same sequence cannot overwrite an already committed economic fact."""
    model = _DecisionModel()
    group = model.admit([b"fill"])
    model.commit(group, acknowledgment_lost=True)
    with pytest.raises(ValueError, match="conflict"):
        model.commit(_Group(1, (b"other",), 0.0))
    assert model.durable[1] == group and model.failed


def test_crash_retains_only_incomplete_committed_prefix():
    """Working progress ahead of PostgreSQL cannot produce a complete research result."""
    model = _DecisionModel()
    for row in (b"a", b"b"):
        model.commit(model.admit([row]))
    model.admit([b"c"])
    assert (model.accepted, model.confirmed) == (3, 2)
    reopened = _DecisionModel(durable=dict(model.durable), confirmed=2)
    assert tuple(reopened.durable) == (1, 2) and not reopened.completed
    # No strategy state or pending tail is reconstructed by reading durable events.
    assert reopened.pending == []


@pytest.mark.parametrize("limit", ["count", "bytes", "age", "in_flight"])
def test_backpressure_leaves_working_sequence_unchanged(limit):
    """Every exhausted resource blocks admission, including already-dequeued bytes."""
    model = _DecisionModel(max_count=1 if limit in {"count", "in_flight"} else 2,
                           max_bytes=8 if limit == "bytes" else 12)
    model.admit([b"12345678"])
    model.in_flight = limit == "in_flight"
    with pytest.raises(BlockingIOError, match="backpressure"):
        model.admit([b"x"], now=5.0 if limit == "age" else 0.0)
    assert model.accepted == 1 and len(model.pending) == 1


def test_oversized_group_is_rejected_whole():
    """An atomic transition is rejected before publication rather than split to fit."""
    model = _DecisionModel()
    with pytest.raises(ValueError, match="oversized"):
        model.admit([b"123456789"])
    assert model.accepted == 0 and not model.pending


def test_drain_without_completion_commit_cannot_publish():
    """Confirmed evidence is necessary but does not itself establish successful completion."""
    model = _DecisionModel()
    model.commit(model.admit([b"fill"]))
    model.sealed = True
    with pytest.raises(BlockingIOError, match="completion"):
        model.publish(completion_committed=False)
    assert not model.completed
    model.publish(completion_committed=True)
    assert model.completed


def test_shutdown_deadline_failure_wakes_waiters_and_prevents_success():
    """Expired drain becomes sticky failure rather than a successful close or result."""
    model = _DecisionModel()
    model.admit([b"fill"])
    model.sealed = True
    model.failed = True  # Explicit deadline outcome; no sleeping or real worker here.
    with pytest.raises(RuntimeError, match="failed"):
        model.publish(completion_committed=True)
    assert not model.completed and len(model.pending) == 1


def test_paper_requires_confirmed_intent_and_revalidation():
    """Queued or ambiguously committed intent cannot reach a broker side effect."""
    model = _DecisionModel()
    intent = model.admit([b"intent"])
    for lost_ack in (False, True):
        if lost_ack:
            model.commit(intent, acknowledgment_lost=True)
        with pytest.raises(BlockingIOError, match="receipt"):
            model.paper_action(intent.sequence)
    model.commit(intent)
    assert model.paper_action(1, authority=False) == "retain unsent outcome"
    assert model.paper_action(1) == "submit stable identity"
    assert model.paper_action(1, broker_uncertain=True) == "reconcile same identity"
