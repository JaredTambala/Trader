"""Transport qualification's exact order-evidence reader.

Subject: Bounded fresh-schema transaction/command ordering and complete row hashes.
Level: Unit contract.
Collaborators: Real canonical evidence encoder, explicit database-shaped rows.
Guarantees: Ambiguous order fails; changes in execution sequence or facts remain visible.
Non-goals: General PostgreSQL recovery, concurrent writers or runtime performance.
"""

from copy import deepcopy

import pytest

from tests.trader_research.experiments.transport_profile.insertion_evidence import fingerprint_commands


def rows():
    """Represent two separately inserted events in one transaction."""
    return [{"_transaction": 10, "_command": command, "order_event_id": str(command),
             "client_order_id": "order", "status": status, "qty": 2.5, "created_at": "market-time"}
            for command, status in enumerate(("created", "submitted"))]


def test_source_transaction_numbers_do_not_change_exact_event_facts():
    """Different fresh schemas may use different IDs without changing append order."""
    baseline = rows()
    candidate = deepcopy(baseline)
    for row in candidate:
        row["_transaction"] += 3
        row["order_event_id"] += "-random"
    assert fingerprint_commands(baseline, next_transaction=20) == fingerprint_commands(candidate, next_transaction=20)


@pytest.mark.parametrize("fault", ["duplicate", "reordered", "frozen", "wrapped", "future", "negative"])
def test_ambiguous_or_invalid_command_order_fails_closed(fault):
    """Unprovable insertion order cannot be silently sorted or accepted as parity."""
    selected, next_transaction = rows(), 20
    if fault == "duplicate":
        selected[1]["_command"] = 0
    elif fault == "reordered":
        selected.reverse()
    elif fault == "frozen":
        selected[0]["_transaction"] = 2
    elif fault == "wrapped":
        next_transaction = 2**32 + 20
    elif fault == "future":
        selected[1]["_transaction"] = next_transaction
    else:
        selected[0]["_command"] = -1
    with pytest.raises(AssertionError):
        fingerprint_commands(selected, next_transaction=next_transaction)


@pytest.mark.parametrize("field", ["status", "qty", "created_at", "client_order_id"])
def test_financial_and_execution_sequence_changes_remain_visible(field):
    """An ordering correction never removes market clocks, quantities or lifecycle facts."""
    baseline = rows()
    candidate = deepcopy(baseline)
    candidate[0][field] = "changed"
    assert fingerprint_commands(baseline, next_transaction=20) != fingerprint_commands(candidate, next_transaction=20)


def test_swapped_event_sequence_changes_fingerprint():
    """The same row multiset in a different insertion sequence must fail parity."""
    baseline = rows()
    candidate = list(reversed(deepcopy(baseline)))
    for command, row in enumerate(candidate):
        row["_command"] = command
    assert fingerprint_commands(baseline, next_transaction=20) != fingerprint_commands(candidate, next_transaction=20)
