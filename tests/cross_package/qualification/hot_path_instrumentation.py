"""Inclusive phase stopwatches around real execution; no replacement algorithms."""

from collections import Counter
from contextlib import contextmanager
from time import perf_counter
from unittest.mock import patch


@contextmanager
def measure_phases():
    """Observe nested host/worker phases without attributing IPC wait to CPU work.

    The counters overlap by design: risk includes managed-risk roundtrips, and
    roundtrips include JSON framing, worker computation and host scheduling.
    They must not be summed as exclusive phase percentages.
    """
    import trader.cycle.proposals as proposals
    from trader_research.experiments.implementations.isolation import adapters, process

    seconds, calls = Counter(), Counter()
    patches = []

    def wrap(owner, name, phase):
        original = getattr(owner, name)

        def measured(*args, **kwargs):
            start = perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                seconds[phase] += perf_counter() - start
                calls[phase] += 1

        replacement = patch.object(owner, name, measured)
        replacement.start()
        patches.append(replacement)

    wrap(proposals, "_evaluate_cycle_order_risk", "risk_evaluation_and_trace")
    wrap(adapters, "decision_payload", "decision_payload_construction")
    wrap(adapters, "risk_payload", "risk_payload_construction")
    wrap(process.ManagedProcess, "__init__", "managed_startup")
    wrap(process.ManagedProcess, "request", "managed_roundtrip")
    try:
        yield seconds, calls
    finally:
        for replacement in reversed(patches):
            replacement.stop()
