"""Persist auditable equity sample exclusions and decision-window readiness."""

from collections.abc import Mapping, Sequence

from trader.market_data.equity.quality import EquityQualityPolicy, assess_equity_observations
from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshots import EquitySnapshotSource
from trader_research.foundation import DATA_DOMAIN_OWNER, ResearchArtifactStore, stable_research_id

from trader.market_data.diagnostics import emit, observed

def assessment_sessions(report: object) -> list[dict]:
    """Read session findings from the producer's equity quality report."""
    assessment = report.get("assessment") if isinstance(report, Mapping) else None
    sessions = assessment.get("sessions") if isinstance(assessment, Mapping) else None
    if not isinstance(sessions, list) or any(not isinstance(row, dict) for row in sessions):
        raise ValueError("Equity eligibility evidence requires session findings.")
    return sessions


DATA_QUALITY_REPORT = "data_quality_report"


@observed("research.data.equity_quality")
def create_equity_observation_quality(*, rows: Sequence[BarRecord], source: EquitySnapshotSource,
                                      calendar: ExchangeCalendar, policy: EquityQualityPolicy,
                                      artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Persist actual candidate defects without silently repairing or retaining bad rows."""
    assessment = assess_equity_observations(rows=rows, source=source, calendar=calendar, policy=policy)
    report_id = stable_research_id("equity_observation_quality", assessment)
    payload = {"artifact_type": DATA_QUALITY_REPORT, "schema_version": "1",
               "report_kind": "equity_observation_eligibility", "report_id": report_id,
               "assessment": assessment, "status": "captured"}
    sessions = assessment_sessions(payload)
    record = artifact_store.save_artifact(
        artifact_type=DATA_QUALITY_REPORT, artifact_id=report_id, domain_owner=DATA_DOMAIN_OWNER,
        producer_tool="data_create_equity_observation_quality", payload=payload, status="captured",
        metadata={"input_id": assessment["input_id"], "calendar_id": calendar.calendar_id},
    )
    emit("research.data.equity_quality.retained", "Equity eligibility findings retained",
         report_id=report_id, session_count=len(sessions),
         eligible_count=sum(row["decision"]["new_trade_data_eligible"] for row in sessions),
         excluded_count=sum(not row["research_sample_eligible"] for row in sessions),
         stale_count=sum("stale" in row["decision"]["exclusions"] for row in sessions))
    return {"report": payload, "artifact_reference": record.reference().to_dict()}


def load_equity_observation_quality(*, report_id: str, artifact_store: ResearchArtifactStore) -> dict[str, object]:
    """Reload producer findings and reject modified assessment content."""
    payload = dict(artifact_store.load_artifact_record(DATA_QUALITY_REPORT, report_id).payload)
    assessment = payload.get("assessment")
    if (not isinstance(assessment, Mapping) or payload.get("report_id") != report_id
            or stable_research_id("equity_observation_quality", assessment) != report_id):
        raise ValueError("Retained equity quality identity or content differs")
    return payload
