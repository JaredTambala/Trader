"""Producer Data status translation at the saved-scope application boundary.

Subject: Exact saved-scope revalidation. Level: PostgreSQL and HTTP integration.
Collaborators: Actual producer projection SQL, Console repository/service/routes,
guarded PostgreSQL and producer-shaped canonical Data fixture payloads.
Guarantees: Complete evidence is reusable; incomplete or missing evidence remains
explicitly stale/unavailable without changing scope identity.
Non-goals: Computing quality findings or validating external market-data providers.
"""

from fastapi.testclient import TestClient
import psycopg
from psycopg.types.json import Jsonb
import pytest

from tests.trader_console_api.repositories.test_candidate_authoring_postgres import authoring_inputs as authoring_inputs
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(("producer_status", "saved_status"), [
    ("complete", "active"), ("partial", "stale"), ("warning", "stale"),
    ("empty", "stale"), ("stale", "stale"), ("unavailable", "unavailable"),
])
def test_saved_scope_revalidation_maps_real_producer_status_without_identity_drift(authoring_inputs, producer_status, saved_status):
    """Each real producer verdict maps explicitly and preserves the immutable Data selection."""
    dsn, request = authoring_inputs
    handoff = request["data_scope"]
    quality_id = handoff["quality_artifact_id"]
    with psycopg.connect(dsn) as connection:
        if producer_status == "unavailable":
            connection.execute("DELETE FROM research_artifacts WHERE artifact_type = 'data_quality_report' AND artifact_id = %s", [quality_id])
        elif producer_status == "stale":
            connection.execute("UPDATE research_artifacts SET status = 'failed' WHERE artifact_type = 'data_quality_report' AND artifact_id = %s", [quality_id])
        elif producer_status != "complete":
            values = {"partial": {"complete": False}, "warning": {"warnings": ["coverage concern"]}, "empty": {"total_bars": 0}}
            connection.execute("UPDATE research_artifacts SET payload = payload || %s WHERE artifact_type = 'data_quality_report' AND artifact_id = %s", [Jsonb(values[producer_status]), quality_id])
        assert connection.execute("SELECT evidence_status FROM console_read.data_scope_evidence WHERE manifest_artifact_id = %s", [handoff["manifest_artifact_id"]]).fetchone()[0] == producer_status
    with TestClient(candidate_app(dsn)) as client:
        response = client.post(f"/api/data-scopes/{handoff['saved_scope_id']}/revalidate")
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["evidence_status"] == saved_status
        assert result["fingerprint"] == handoff["fingerprint"]
        assert result["manifest_artifact_id"] == handoff["manifest_artifact_id"]
        assert result["quality_artifact_id"] == handoff["quality_artifact_id"]
        if saved_status != "active":
            assert result["evidence_reason"]


@pytest.mark.parametrize("authoring_inputs", [
    {"producer_asset_class": producer, "brief_asset_class": brief}
    for producer, brief in (("stock", "equity"), ("stocks", "equities"), ("equity", "stock"), ("equities", "stocks"))
], indirect=True)
def test_canonical_stock_aliases_match_console_scope_without_payload_changes(authoring_inputs):
    """Each explicit stock alias matches while accepted intent and canonical Data retain their exact hashes."""
    dsn, request = authoring_inputs
    handoff = request["data_scope"]
    identities = [handoff["manifest_artifact_id"], handoff["quality_artifact_id"], request["brief_handoff"]["brief_ref"]["artifact_id"]]
    with psycopg.connect(dsn) as connection:
        before = connection.execute("SELECT artifact_id,payload,source_hash FROM research_artifacts WHERE artifact_id=ANY(%s) ORDER BY 1", [identities]).fetchall()
    with TestClient(candidate_app(dsn)) as client:
        saved = client.post(f"/api/data-scopes/{handoff['saved_scope_id']}/revalidate")
        assert saved.status_code == 200, saved.text
        assert saved.json()["evidence_status"] == "active"
        assert saved.json()["fingerprint"] == handoff["fingerprint"]
        comparison = client.post("/api/strategy-candidates/comparisons", json=request)
        assert comparison.status_code == 201, comparison.text
        assert comparison.json()["eligible"]
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT artifact_id,payload,source_hash FROM research_artifacts WHERE artifact_id=ANY(%s) ORDER BY 1", [identities]).fetchall() == before


@pytest.mark.parametrize("authoring_inputs", [
    {field: value} for field in ("producer_asset_class", "brief_asset_class") for value in ("crypto", "unknown")
], indirect=True)
def test_stock_alias_normalization_rejects_other_assets_and_unknown_values(authoring_inputs):
    """Neither producer nor accepted requirement may substitute crypto or an unknown class for stock."""
    dsn, request = authoring_inputs
    with TestClient(candidate_app(dsn)) as client:
        response = client.post("/api/strategy-candidates/comparisons", json=request)
        assert response.status_code == 409, response.text
    with psycopg.connect(dsn) as connection:
        brief_id = request["brief_handoff"]["brief_id"]
        assert connection.execute("SELECT count(*) FROM console_app.candidate_comparisons WHERE payload#>>'{inputs,brief_handoff,brief_id}'=%s", [brief_id]).fetchone()[0] == 0
