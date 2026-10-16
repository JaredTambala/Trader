"""Persist source-pinned raw and statistical equity return observations."""

from collections.abc import Mapping

from trader.market_data.equity.corporate_actions import CorporateActionEvidence, build_total_return_series
from trader.market_data.equity.sessions import ExchangeCalendar, build_session_observation_grid
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.foundation import DATA_DOMAIN_OWNER, ResearchArtifactStore, stable_research_id

EQUITY_RETURN_SERIES = "equity_return_series"


def create_equity_return_series(*, snapshot_id: str, snapshot_store: PostgresEquitySnapshotStore,
                                calendar: ExchangeCalendar, actions: CorporateActionEvidence,
                                artifact_store: ResearchArtifactStore, interval_minutes: int = 60,
                                knowledge_mode: str = "point_in_time", currency: str = "USD") -> dict[str, object]:
    """Derive and retain actual returns, pinning raw inputs, calendar and action evidence."""
    snapshot = snapshot_store.load(snapshot_id)
    grid = build_session_observation_grid(snapshot, calendar, interval_minutes=interval_minutes)
    series = build_total_return_series(snapshot=snapshot, grid=grid, actions=actions,
                                      knowledge_mode=knowledge_mode, currency=currency)
    series["source_grid"] = grid.to_dict()
    series_id = stable_research_id("equity_return_series", series)
    payload = {"artifact_type": EQUITY_RETURN_SERIES, "schema_version": "1",
               "series_id": series_id, "series": series, "status": "captured"}
    record = artifact_store.save_artifact(
        artifact_type=EQUITY_RETURN_SERIES, artifact_id=series_id, domain_owner=DATA_DOMAIN_OWNER,
        producer_tool="data_create_equity_return_series", payload=payload, status="captured",
        metadata={"source_snapshot_id": snapshot_id, "action_evidence_id": actions.evidence_id,
                  "knowledge_mode": knowledge_mode},
    )
    return {"series": payload, "artifact_reference": record.reference().to_dict()}


def load_equity_return_series(*, series_id: str, artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Reload actual statistical observations and verify their complete input/content identity."""
    payload = dict(artifact_store.load_artifact_record(EQUITY_RETURN_SERIES, series_id).payload)
    series = payload.get("series")
    if (not isinstance(series, Mapping) or payload.get("series_id") != series_id
            or stable_research_id("equity_return_series", series) != series_id):
        raise ValueError("Retained equity return series identity or content differs")
    return payload
