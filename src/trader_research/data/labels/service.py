"""Retain and verify executable label producer output through research artifacts."""

from collections.abc import Mapping, Sequence

from trader.backtest.execution.policy import RecordedOpenPolicy
from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.foundation import DATA_DOMAIN_OWNER, ResearchArtifactStore, stable_research_id

from .derivation import build_executable_label_series
from trader_research.foundation import ExecutableLabelRequest

EXECUTABLE_LABEL_SERIES = "executable_label_series"


def create_executable_label_series(*, snapshot_id: str, snapshot_store: PostgresEquitySnapshotStore,
                                   calendar: ExchangeCalendar, actions: CorporateActionEvidence,
                                   requests: Sequence[ExecutableLabelRequest], execution_policy: RecordedOpenPolicy,
                                   normal_sessions_only: bool,
                                   artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Load the exact raw capture, compute actual labels and retain all policy evidence."""
    series = build_executable_label_series(snapshot=snapshot_store.load(snapshot_id), calendar=calendar,
              actions=actions, requests=requests, execution_policy=execution_policy,
              normal_sessions_only=normal_sessions_only)
    series_id = stable_research_id(EXECUTABLE_LABEL_SERIES, series)
    payload = {"artifact_type": EXECUTABLE_LABEL_SERIES, "schema_version": "1", "series_id": series_id,
               "series": series, "status": "captured"}
    record = artifact_store.save_artifact(
        artifact_type=EXECUTABLE_LABEL_SERIES, artifact_id=series_id, domain_owner=DATA_DOMAIN_OWNER,
        producer_tool="data_create_executable_label_series", payload=payload, status="captured",
        metadata={"source_snapshot_id": snapshot_id, "action_evidence_id": actions.evidence_id})
    return {"series": payload, "artifact_reference": record.reference().to_dict()}


def load_executable_label_series(*, series_id: str, artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Reload computed outcomes and reject changes to their values, policy or exclusions."""
    payload = dict(artifact_store.load_artifact_record(EXECUTABLE_LABEL_SERIES, series_id).payload)
    series = payload.get("series")
    if (not isinstance(series, Mapping) or payload.get("series_id") != series_id
            or stable_research_id(EXECUTABLE_LABEL_SERIES, series) != series_id):
        raise ValueError("Retained executable label identity or content differs")
    return payload
