"""Immutable supplied forecasts at deterministic policy-consumer boundaries.

Subject: Forecast content identity, complete cut matching and point-in-time replay.
Level: Pure values and actual artifact service integration.
Collaborators: Core PredictionBatch, real artifact store and two simple target policies.
Guarantees: Consumers see identical values; revisions, missing data and future inputs fail explicitly.
Non-goals: Estimator calibration, optimal allocation or profitable research claims.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from trader.backtest import RecordedOpenPolicy
from trader.predictions import ModelIdentity
from trader_research.data import ExecutableLabelRequest
from trader_research.experiments import (ForecastReplayRequest, SuppliedForecast, SuppliedForecastSequence,
                                         retain_forecast_sequence, load_forecast_sequence)
from trader_research.foundation import InMemoryResearchArtifactStore


def forecast_fixture():
    """Two dates and securities contain explicitly unvalidated known-answer returns."""
    start = datetime(2023, 3, 13, 15, 30, tzinfo=timezone.utc)
    estimator = ModelIdentity("engineering-fixture", "1", "fixture-v1", "sha256:fixture",
                              "sha256:signature", "fixture-source", "supplied", "1")
    forecasts = []
    for day in range(2):
        stamp = start+timedelta(days=day)
        for symbol, value in (("A", .01+day*.01), ("B", -.005-day*.005)):
            request = ExecutableLabelRequest(f"{symbol}-{day}", "id-"+symbol, stamp, stamp+timedelta(days=1, minutes=1))
            forecasts.append(SuppliedForecast(request, symbol, stamp-timedelta(minutes=1), stamp,
                                              value, f"input-{day}", f"risk-{day}"))
    return SuppliedForecastSequence(estimator, RecordedOpenPolicy("full_minute_delay"),
                                    "expected_residual_return", "engineering_fixture", tuple(forecasts))


def replay_requests(sequence):
    """Build explicit consumer requests for the fixture's supplied schedule."""
    result = []
    for decision in sorted({f.window.decision_at for f in sequence.forecasts}):
        rows = [f for f in sequence.forecasts if f.window.decision_at == decision]
        result.append(ForecastReplayRequest(tuple(f.window for f in rows), rows[0].input_id,
                      rows[0].risk_input_id, sequence.execution_policy, sequence.return_semantics))
    return result


def two_policies(sequence):
    """Return consumed batches and distinct bounded target rules, not fitted estimators."""
    batches, proportional, capped = [], [], []
    for request in replay_requests(sequence):
        first, second = sequence.read(request), sequence.read(request)
        assert first.to_dict() == second.to_dict()
        batches.append(first.to_dict())
        proportional.append({o.symbol: o.value*100 for o in first.observations})
        capped.append({o.symbol: max(-1, min(1, o.value*100)) for o in second.observations})
    return {"batches": batches, "proportional": proportional, "capped": capped}


def test_two_policies_consume_identical_retained_sequence_and_keep_separate_targets():
    """A capped allocator differs from proportional exposure despite identical immutable forecasts."""
    original = forecast_fixture()
    store = InMemoryResearchArtifactStore()
    retain_forecast_sequence(sequence=original, artifact_store=store)
    restored = load_forecast_sequence(sequence_id=original.sequence_id, artifact_store=store)
    result = two_policies(restored)
    assert result["proportional"] == [{"A": 1, "B": -.5}, {"A": 2, "B": -1}]
    assert result["capped"] == [{"A": 1, "B": -.5}, {"A": 1, "B": -1}]
    assert restored.to_dict() == original.to_dict()
    request = replay_requests(restored)[0]
    batch = restored.read(request)
    batch.observations[0].metadata["security_id"] = "tampered-consumer-copy"
    assert restored.read(request).observations[0].metadata["security_id"] == "id-A"


@pytest.mark.parametrize("change,match", [
    ({"input_id": "revised"}, "input or risk"),
    ({"risk_input_id": "revised"}, "input or risk"),
    ({"return_semantics": "expected_gross_return"}, "semantics"),
    ({"execution_policy": RecordedOpenPolicy("full_minute_delay", 2)}, "semantics"),
])
def test_incompatible_consumer_requests_fail_without_fallback(change, match):
    """Policy, unit interpretation and source revisions cannot silently reuse a stream."""
    sequence = forecast_fixture()
    with pytest.raises(ValueError, match=match):
        sequence.read(replace(replay_requests(sequence)[0], **change))


def test_missing_duplicate_horizon_and_unavailable_entries_fail_explicitly():
    """No implicit subset, next-date fill, revised horizon or future forecast is admitted."""
    sequence = forecast_fixture()
    request = replay_requests(sequence)[0]
    with pytest.raises(ValueError, match="coverage"):
        sequence.read(replace(request, windows=request.windows[:1]))
    with pytest.raises(ValueError, match="coverage"):
        sequence.read(replace(request, windows=tuple(replace(w, exit_at=w.exit_at+timedelta(minutes=1))
                                                     for w in request.windows)))
    with pytest.raises(ValueError, match="missing"):
        sequence.read(replace(request, windows=tuple(replace(w, decision_at=w.decision_at-timedelta(days=1))
                                                     for w in request.windows)))
    with pytest.raises(ValueError, match="unique"):
        replace(sequence, forecasts=sequence.forecasts+(sequence.forecasts[0],))
    with pytest.raises(ValueError, match="availability"):
        replace(sequence.forecasts[0], available_at=sequence.forecasts[0].available_at+timedelta(seconds=1))


def test_revision_changes_exact_identity_and_mutated_retention_is_rejected():
    """Revised values require a new ID; the earlier comparison reference cannot drift."""
    sequence = forecast_fixture()
    revised = replace(sequence, forecasts=(replace(sequence.forecasts[0], value=.9),)+sequence.forecasts[1:])
    assert revised.sequence_id != sequence.sequence_id
    store = InMemoryResearchArtifactStore()
    retain_forecast_sequence(sequence=sequence, artifact_store=store)
    record = store.load_artifact_record("supplied_forecast_sequence", sequence.sequence_id)
    record.payload["sequence"]["forecasts"][0]["value"] = .9
    with pytest.raises(ValueError, match="content"):
        load_forecast_sequence(sequence_id=sequence.sequence_id, artifact_store=store)


def test_artifact_ownership_does_not_grant_agent_authority():
    """Executable labels belong to Data; supplied policy-comparison streams belong to Experiments."""
    from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE
    assert DOMAIN_OWNER_BY_ARTIFACT_TYPE["executable_label_series"] == "Data"
    assert DOMAIN_OWNER_BY_ARTIFACT_TYPE["supplied_forecast_sequence"] == "Experiments"


@pytest.mark.parametrize("change", [
    {"labels": []}, {"window": None}, {"available_at": 0},
    {"observation_cutoff": None}, {"value": "0.01"}, {"value": True},
])
def test_retained_forecast_rejects_unknown_fields_and_implicit_conversions(change):
    """Reload cannot discard fields or coerce malformed clocks and supplied values into a forecast."""
    payload = forecast_fixture().forecasts[0].to_dict()
    with pytest.raises(ValueError):
        SuppliedForecast.from_dict({**payload, **change})
