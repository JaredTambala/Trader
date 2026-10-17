"""Persist exchange-session observations derived from retained equity inputs."""

from collections.abc import Mapping

from trader.market_data.equity.sessions import ExchangeCalendar, build_session_observation_grid, session_grid_identity
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.foundation import DATA_DOMAIN_OWNER, ResearchArtifactStore, json_payload_hash

from trader.market_data.diagnostics import emit, observed

SESSION_OBSERVATION_GRID = "session_observation_grid"


@observed("research.data.session_grid")
def create_session_observation_grid(*, snapshot_id: str, snapshot_store: PostgresEquitySnapshotStore,
                                    calendar: ExchangeCalendar, artifact_store: ResearchArtifactStore,
                                    interval_minutes: int = 60) -> dict[str, object]:
    """Load exact inputs, derive actual values and persist their complete grid evidence.

    Missing constituents remain explicit exclusions. A captured grid is not an
    experiment qualification or a claim that partial intervals are eligible.
    """
    snapshot = snapshot_store.load(snapshot_id)
    grid = build_session_observation_grid(snapshot, calendar, interval_minutes=interval_minutes)
    grid_payload = grid.to_dict()
    payload = {
        "artifact_type": SESSION_OBSERVATION_GRID, "schema_version": "1",
        "grid_id": grid.grid_id, "grid": grid_payload,
        "grid_sha256": json_payload_hash(grid_payload),
        "complete_intervals": sum(row.complete for row in grid.observations),
        "missing_intervals": sum(not row.complete for row in grid.observations),
        "partial_intervals": sum(row.partial_interval for row in grid.observations),
        "status": "captured",
    }
    record = artifact_store.save_artifact(
        artifact_type=SESSION_OBSERVATION_GRID, artifact_id=grid.grid_id, domain_owner=DATA_DOMAIN_OWNER,
        producer_tool="data_create_session_observation_grid", payload=payload, status="captured",
        metadata={"source_snapshot_id": snapshot_id, "calendar_id": calendar.calendar_id},
    )
    emit("research.data.session_grid.retained", "Session observations retained", snapshot_id=snapshot_id,
         rows_accepted=payload["complete_intervals"], rows_excluded=payload["missing_intervals"],
         partial_intervals=payload["partial_intervals"])
    return {"grid": payload, "artifact_reference": record.reference().to_dict()}


def load_session_observation_grid(*, grid_id: str, artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Reload producer output and reject a changed retained grid payload."""
    payload = dict(artifact_store.load_artifact_record(SESSION_OBSERVATION_GRID, grid_id).payload)
    grid = payload.get("grid")
    if (not isinstance(grid, Mapping) or payload.get("grid_id") != grid_id
            or session_grid_identity(grid) != grid_id or json_payload_hash(grid) != payload.get("grid_sha256")):
        raise ValueError("Retained session grid identity or content digest differs")
    return payload
