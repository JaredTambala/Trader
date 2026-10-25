"""Source-aware immutable equity input contracts.

Subject: Capture identity, validation and bounded replay.
Level: Unit with real domain objects.
Collaborators: No database, provider or runtime substitutes.
Guarantees: Source changes and corrections cannot reuse identity; replay is bounded.
Non-goals: PostgreSQL durability, session eligibility or execution economics.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource


BASE = datetime(2023, 1, 3, 14, 30, tzinfo=timezone.utc)


def capture() -> EquitySnapshot:
    """Build three observations with explicitly declared source semantics."""
    source = EquitySnapshotSource(
        provider="alpaca", endpoint="https://data.alpaca.markets/v2/stocks/bars",
        feed="sip", adjustment="raw", timestamp_convention="interval_start",
        extracted_at=BASE + timedelta(days=1), security_ids=(("SPY", "security-1"),),
        identity_observed_at=BASE, symbol_mapping_asof="2023-01-03",
        corporate_action_policy="raw prices; no action cash flows applied",
    )
    bars = tuple(BarRecord("SPY", "1Min", BASE + timedelta(minutes=i),
                           100, 102, 99, 100+i, 1000, None, None, "alpaca") for i in range(3))
    return EquitySnapshot(source, "1Min", BASE, BASE + timedelta(minutes=2), bars)


@pytest.mark.parametrize("field,value", [
    ("feed", "iex"), ("adjustment", "all"),
    ("timestamp_convention", "interval_end"),
    ("security_ids", (("SPY", "different-security"),)),
    ("extracted_at", BASE + timedelta(days=2)),
])
def test_source_semantics_change_identity(field, value):
    """Numerically identical observations from different sources are distinct inputs."""
    original = capture()
    changed = replace(original, source=replace(original.source, **{field: value}))
    assert changed.snapshot_id != original.snapshot_id


def test_correction_and_ordering_identity():
    """Corrections get a new identity while row order has no effect."""
    original = capture()
    corrected = replace(original, bars=(replace(original.bars[0], close=101), *original.bars[1:]))
    assert corrected.snapshot_id != original.snapshot_id
    assert replace(original, bars=tuple(reversed(original.bars))).snapshot_id == original.snapshot_id
    assert original.bars[0].close == 100
    assert EquitySnapshotSource.from_dict(original.source.to_dict()) == original.source


def test_replay_retains_exact_warmup_and_rejects_outside_scope():
    """A replay selects only retained observations and cannot request absent coverage."""
    snapshot = capture()
    bars = snapshot.replay_bars(symbols=["SPY"], timeframe="1Min",
                                start=BASE+timedelta(minutes=2), end=snapshot.end, lookback_bars=1)
    assert [bar.close for bar in bars["SPY"]] == [100, 101]
    with pytest.raises(ValueError, match="outside"):
        snapshot.replay_bars(symbols=["SPY"], timeframe="1Min", start=BASE,
                             end=snapshot.end+timedelta(minutes=2))
    with pytest.raises(ValueError, match="subset"):
        snapshot.replay_bars(symbols=["QQQ"], timeframe="1Min", start=BASE, end=snapshot.end)


@pytest.mark.parametrize("change", [
    {"close": float("nan")}, {"low": 101}, {"volume": -1},
    {"source": "other"}, {"ts": BASE.replace(tzinfo=None)},
])
def test_invalid_observations_fail_before_retention(change):
    """Invalid prices, provider mixing and ambiguous timestamps are rejected."""
    original = capture()
    with pytest.raises(ValueError):
        replace(original, bars=(replace(original.bars[0], **change),))


def test_duplicate_observations_are_not_silently_overwritten():
    """Conflicting rows require a new corrected capture, not last-write-wins."""
    original = capture()
    with pytest.raises(ValueError, match="duplicate"):
        replace(original, bars=(*original.bars, original.bars[0]))


def test_immutable_capture_identity_is_cached_per_instance_and_fresh_corrections_rehash():
    """Repeated access reuses one immutable digest; a corrected new capture derives a new identity."""
    from dataclasses import FrozenInstanceError

    original = capture()
    assert "snapshot_id" not in original.__dict__
    identity = original.snapshot_id
    assert original.__dict__["snapshot_id"] == identity
    assert original.snapshot_id == identity
    corrected = replace(original, bars=(replace(original.bars[0], close=101), *original.bars[1:]))
    assert "snapshot_id" not in corrected.__dict__
    assert corrected.snapshot_id != identity
    with pytest.raises(FrozenInstanceError):
        original.bars[0].close = 101
