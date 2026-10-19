"""Causal managed transport and retained profile gate contracts.

Subject: Production bounded delta codec and conservative profile gate.
Level: Unit and serialization contract.
Collaborators: Real core contexts/codecs, deterministic values; no OS or database.
Guarantees: Exact windows survive movement/revision/reset; stale/future inputs fail.
Non-goals: Linux isolation or performance numbers; real-worker integration and
the separately retained campaign own those observations.
"""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json

import pytest

from trader.portfolio import PortfolioState
from trader.backtest.recent_bars import InMemoryRecentBarReader
from trader.signals import Bar
from trader.strategies import DecisionContext, TrainingLabel, materialize_decision_context
from trader_research.experiments.implementations.isolation.codec import decision_payload, json_default
from trader_research.experiments.implementations.isolation.window_transport import WindowDecoder, WindowEncoder


NOW = datetime(2026, 1, 5, tzinfo=timezone.utc)


def context(offset=0, symbols=("A",), lookback=4):
    """Build newest-first causal windows with stable timestamps and deterministic prices."""
    return DecisionContext(NOW + timedelta(minutes=offset), symbols, "stocks", "1Min", PortfolioState({}, 1000),
        {symbol: tuple(Bar(NOW + timedelta(minutes=offset-i), 100, 101, 99, 100 + offset-i, 10, None, None)
                       for i in range(lookback)) for symbol in symbols}, lookback)


def wire(value):
    """Use the actual JSON clock representation, not shared in-process objects."""
    return json.loads(json.dumps(value, default=json_default))


def test_sliding_window_revision_and_eviction_are_exact():
    """Revisions are upserted and evicted bars disappear without changing ordered values."""
    encoder, decoder = WindowEncoder(), WindowDecoder()
    first = context()
    assert decision_payload(decoder.decode(wire(encoder.encode(first)))) == decision_payload(first)
    moved = context(1)
    payload = wire(encoder.encode(moved))
    assert len(payload["windows"]["A"]["changed"]) == 1
    assert decision_payload(decoder.decode(payload)) == decision_payload(moved)
    revised = replace(moved, windows={"A": (moved.windows["A"][0], replace(moved.windows["A"][1], close=87), *moved.windows["A"][2:])})
    assert decision_payload(decoder.decode(wire(encoder.encode(revised)))) == decision_payload(revised)
    assert len(decoder.windows["A"]) == 4
    assert len(encoder._previous_windows["A"]) == 4


def test_scope_change_resets_and_fresh_worker_requires_reset():
    """Universe/lookback changes reset bounded state; a restarted worker cannot accept a delta."""
    encoder, decoder = WindowEncoder(), WindowDecoder()
    decoder.decode(wire(encoder.encode(context())))
    delta = wire(encoder.encode(context(1)))
    with pytest.raises(ValueError, match="predecessor"):
        WindowDecoder().decode(delta)
    decoder.decode(delta)
    changed = context(2, ("A", "B"), 8)
    reset = wire(encoder.encode(changed))
    assert reset["window_delta"]["base"] == 0
    assert decision_payload(decoder.decode(reset)) == decision_payload(changed)
    fresh = WindowEncoder().encode(changed)
    assert decision_payload(WindowDecoder().decode(wire(fresh))) == decision_payload(changed)


@pytest.mark.parametrize("sequence", [0, 1, 3, True])
def test_duplicate_stale_or_skipped_sequences_are_rejected(sequence):
    """A replayed, skipped or boolean sequence never silently changes cached values."""
    encoder, decoder = WindowEncoder(), WindowDecoder()
    decoder.decode(wire(encoder.encode(context())))
    payload = wire(encoder.encode(context(1)))
    payload["window_delta"]["sequence"] = sequence
    retained = deepcopy(decoder.windows)
    with pytest.raises(ValueError):
        decoder.decode(payload)
    assert decoder.windows == retained


def test_missing_history_requires_reset_without_mutating_cache():
    """Unrecoverable cache divergence fails closed instead of manufacturing absent bars."""
    encoder, decoder = WindowEncoder(), WindowDecoder()
    decoder.decode(wire(encoder.encode(context())))
    payload = wire(encoder.encode(context(1)))
    payload["windows"]["A"]["changed"] = []
    retained = deepcopy(decoder.windows)
    with pytest.raises(ValueError, match="missing history"):
        decoder.decode(payload)
    assert decoder.windows == retained


def test_reset_must_advance_exactly_one_sequence():
    """A full-looking reset cannot bypass a missing or unknown predecessor."""
    decoder = WindowDecoder()
    payload = wire(WindowEncoder().encode(context()))
    payload["window_delta"]["sequence"] = 7
    with pytest.raises(ValueError, match="predecessor"):
        decoder.decode(payload)
    assert decoder.sequence == 0 and decoder.windows == {}


def test_future_and_oversized_payloads_are_rejected_at_host_and_worker():
    """Both producer and decoder enforce the decision cutoff and bounded cardinality."""
    future = replace(context(), decision_ts=NOW-timedelta(minutes=1))
    with pytest.raises(ValueError, match="causal"):
        WindowEncoder().encode(future)
    payload = wire(WindowEncoder().encode(context()))
    payload["decision_ts"] = (NOW-timedelta(minutes=1)).isoformat()
    with pytest.raises(ValueError, match="future"):
        WindowDecoder().decode(payload)
    payload["lookback"] = 2
    with pytest.raises(ValueError, match="bounded"):
        WindowDecoder().decode(payload)


def test_account_and_mature_labels_are_sent_fresh_without_host_authority():
    """Cached bars cannot make account/labels stale or retain a reader/store capability."""
    encoder, decoder = WindowEncoder(), WindowDecoder()
    decoder.decode(wire(encoder.encode(context())))
    changed = replace(context(1), account=PortfolioState({}, 500), training_labels=(TrainingLabel("mature", NOW, 3),))
    actual = decoder.decode(wire(encoder.encode(changed)))
    assert actual.account.cash_balance == 500 and actual.training_labels == changed.training_labels
    assert not hasattr(actual, "reader") and not hasattr(actual, "event_store")
    assert set(actual.windows) == {"A"}
    assert not hasattr(encoder, "_previous")  # No previous account or labels are retained.


def test_large_universe_cache_remains_one_bounded_window():
    """Repeated eight-symbol decisions cannot accumulate evicted bar history."""
    symbols = tuple(f"ASSET{i}" for i in range(8))
    encoder, decoder = WindowEncoder(), WindowDecoder()
    for offset in range(20):
        selected = context(offset, symbols, 256)
        actual = decoder.decode(wire(encoder.encode(selected)))
        assert decision_payload(actual) == decision_payload(selected)
        assert sum(map(len, encoder._previous_windows.values())) == 8 * 256
        assert sum(map(len, decoder.windows.values())) == 8 * 256


def test_future_dataset_perturbation_cannot_change_selected_payload():
    """Changing future rows in the real replay reader leaves the transmitted window identical."""
    historical = tuple(reversed(context().windows["A"]))
    future = context(100).windows["A"][0]
    payloads = []
    for future_close in (100, 100000):
        reader = InMemoryRecentBarReader(bars_by_symbol={"A": (*historical, replace(future, close=future_close))},
                                        asset_class="stocks", timeframe="1Min")
        selected = materialize_decision_context(decision_ts=NOW, symbols=("A",), asset_class="stocks",
            timeframe="1Min", lookback=4, reader=reader.at_cutoff(NOW))
        payloads.append(wire(WindowEncoder().encode(selected)))
    assert payloads[0] == payloads[1]


@pytest.mark.parametrize(("transport", "candidate_transport", "candidate_full", "pairs", "expected"), [
    (25, 10, 80, 5, "go"), (14, 1, 80, 5, "defer"), (25, 16, 80, 5, "defer"),
    (25, 10, 91, 5, "defer"), (25, 10, 80, 1, "defer"),
])
def test_decision_gate_requires_attribution_prediction_observed_gain_and_repetition(
    transport, candidate_transport, candidate_full, pairs, expected,
):
    """A plausible fast prototype cannot pass with inadequate attribution or repeat evidence."""
    from tests.trader_research.experiments.transport_profile.campaign import compare, WORKLOADS
    samples = []
    for workload in WORKLOADS:
        for _ in range(pairs):
            for mode, seconds, cost in (("full", 100, transport), ("delta", candidate_full, candidate_transport)):
                samples.append({"workload": workload, "mode": mode, "full_seconds": seconds,
                    "steady_transport_seconds": cost, "reopened": True, "failed_runs": 0,
                    "input_digest": "fixture", "decisions": 1000, "economics_sha256": "same", "tables": {}})
    assert all(row["gate"] == expected for row in compare(samples).values())
