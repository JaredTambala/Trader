"""Persist supplied forecasts using canonical research artifact contracts."""

from trader.backtest import RecordedOpenPolicy
from trader.predictions import ModelIdentity
from trader_research.foundation import EXPERIMENTS_DOMAIN_OWNER, ResearchArtifactStore

from .models import SuppliedForecast, SuppliedForecastSequence

SUPPLIED_FORECAST_SEQUENCE = "supplied_forecast_sequence"


def retain_forecast_sequence(*, sequence: SuppliedForecastSequence,
                             artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Retain actual supplied values; changed content receives a new exact identity."""
    payload = {"artifact_type": SUPPLIED_FORECAST_SEQUENCE, "schema_version": "1",
               "sequence_id": sequence.sequence_id, "sequence": sequence.to_dict(), "status": "captured"}
    record = artifact_store.save_artifact(artifact_type=SUPPLIED_FORECAST_SEQUENCE,
        artifact_id=sequence.sequence_id, domain_owner=EXPERIMENTS_DOMAIN_OWNER,
        producer_tool="retain_forecast_sequence", payload=payload, status="captured",
        metadata={"classification": sequence.classification})
    return {"sequence": payload, "artifact_reference": record.reference().to_dict()}


def load_forecast_sequence(*, sequence_id: str, artifact_store: ResearchArtifactStore) -> SuppliedForecastSequence:
    """Rebuild exact immutable forecasts and reject tampering or incompatible semantics."""
    payload = dict(artifact_store.load_artifact_record(SUPPLIED_FORECAST_SEQUENCE, sequence_id).payload)
    values = dict(payload["sequence"])
    policy = values["execution_policy"]
    sequence = SuppliedForecastSequence(ModelIdentity(**values["estimator"]),
        RecordedOpenPolicy(policy["convention"], policy["delay_intervals"]), values["return_semantics"],
        values["classification"], tuple(SuppliedForecast.from_dict(row) for row in values["forecasts"]))
    if payload.get("sequence_id") != sequence_id or sequence.sequence_id != sequence_id or values != sequence.to_dict():
        raise ValueError("Supplied forecast sequence identity or content differs")
    return sequence
