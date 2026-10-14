"""Human hypothesis API authority and canonical intent validation.

Subject: Console brief transport and service boundary.
Level: In-process contract.
Collaborators: Real FastAPI routes, Pydantic and Research validation; capturing repository.
Guarantees: Authentication supplies attribution; agent/spoofed input and invalid intent fail before writes.
Non-goals: PostgreSQL durability, browser interaction and candidate execution.
"""
from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from trader_console_api.contracts import TraderPrincipal
from trader_console_api.hypothesis_brief_contracts import HypothesisBriefRequest
from trader_console_api.routers.hypothesis_briefs import router
from trader_console_api.services.hypothesis_briefs import (
    HypothesisBriefAuthorityError, HypothesisBriefService, HypothesisBriefValidationError,
)
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.governance import persist_hypothesis_brief
from trader_console_api.hypothesis_brief_contracts import HypothesisBriefResponse


def brief_request(brief_id: str = "test-human-brief") -> dict:
    """Return a bounded human-authored question and explicit proposed status."""
    return {
        "brief_id": brief_id, "revision": 1, "question": "Does momentum persist after costs?",
        "mechanism": "Delayed reaction", "falsifier": "Nonpositive holdout net return",
        "scope": {"universe": "Liquid equities", "timeframe": "1D",
                  "start": "2024-01-01T00:00:00Z", "end": "2024-06-30T00:00:00Z"},
        "data_requirements": [{"symbols": ["AAPL"], "asset_class": "equity", "timeframe": "1D",
                               "start": "2024-01-01T00:00:00Z", "end": "2024-06-30T00:00:00Z"}],
        "strategy_intent": "Bounded momentum", "risk_intent": "Limit position size",
        "expected_evidence": ["Net return"], "assumptions": ["Point-in-time bars"],
        "decision_rules": {"falsified": "Reject", "inconclusive": "Refine"}, "status": "proposed",
    }


class CapturingRepository:
    """Retain domain calls while leaving database guarantees to integration tests."""

    def __init__(self):
        self.calls = []
        self.store = InMemoryResearchArtifactStore()

    async def persist(self, brief):
        self.calls.append(brief)
        result = persist_hypothesis_brief(brief=brief, artifact_store=self.store)
        assert result.ok, result.errors
        return HypothesisBriefResponse.model_validate(result.data)


class FixedAuthentication:
    """Represent one trusted gateway identity independently of the HTTP payload."""

    def __init__(self, identity):
        self.identity = identity

    async def authenticate(self, request):
        return TraderPrincipal(principal_id=self.identity)


def test_human_acceptance_derives_attribution_and_preserves_decision_rules():
    """An explicit human acceptance retains the original falsifier and authenticated actor."""
    repository = CapturingRepository()
    request = brief_request()
    request["status"] = "accepted"
    response = asyncio.run(HypothesisBriefService(repository).create(
        HypothesisBriefRequest.model_validate(request), TraderPrincipal(principal_id="operator:jared")))
    assert response.hypothesis_brief.actor == "operator:jared"
    assert response.hypothesis_brief.requested_by == "operator:jared"
    assert response.hypothesis_brief.status == "accepted"
    assert response.downstream_handoff.decision_rules == request["decision_rules"]


@pytest.mark.parametrize("identity", ["agent:research", "Hypothesis Agent", "anonymous"])
def test_agent_identity_cannot_author_or_read_private_human_intent(identity):
    """Nonhuman identities fail before repository access for every exposed operation."""
    repository = CapturingRepository()
    service = HypothesisBriefService(repository)
    principal = TraderPrincipal(principal_id=identity)
    operations = [service.create(HypothesisBriefRequest.model_validate(brief_request()), principal),
                  service.get("brief", principal), service.list(principal, limit=20, offset=0)]
    for operation in operations:
        with pytest.raises(HypothesisBriefAuthorityError):
            asyncio.run(operation)
    assert repository.calls == []


@pytest.mark.parametrize("change", [
    {"falsifier": ""}, {"decision_rules": {}},
    {"scope": {"universe": "Equities", "timeframe": "1D", "start": "2024-07-01", "end": "2024-01-01"}},
    {"scope": {"universe": "Equities", "timeframe": "1D", "start": "2024-01-01", "end": "2024-07-01", "excluded_symbols": ["AAPL"]}},
])
def test_invalid_intent_is_rejected_before_persistence(change):
    """Missing scientific intent or contradictory scope cannot become a durable brief."""
    repository = CapturingRepository()
    with pytest.raises((ValueError, HypothesisBriefValidationError)):
        request = HypothesisBriefRequest.model_validate({**brief_request(), **change})
        asyncio.run(HypothesisBriefService(repository).create(request, TraderPrincipal(principal_id="operator:jared")))
    assert repository.calls == []


@pytest.mark.parametrize("field", ["actor", "requested_by", "artifact_id", "scope_id"])
def test_http_rejects_client_authority_and_identity_claims(field):
    """Closed HTTP input prevents client content from supplying trusted identity fields."""
    repository = CapturingRepository()
    app = FastAPI()
    app.include_router(router)
    app.state.hypothesis_brief_service = HypothesisBriefService(repository)
    app.state.authentication_provider = FixedAuthentication("operator:jared")
    with TestClient(app) as client:
        response = client.post("/api/hypothesis-briefs", json={**brief_request(), field: "spoofed"})
    assert response.status_code == 422
    assert repository.calls == []


def test_http_authentication_agent_denial_and_success_have_explicit_outcomes():
    """Absent credentials and agent credentials fail; a human receives a no-store canonical receipt."""
    app = FastAPI()
    app.include_router(router)
    repository = CapturingRepository()
    app.state.hypothesis_brief_service = HypothesisBriefService(repository)
    with TestClient(app) as client:
        assert client.post("/api/hypothesis-briefs", json=brief_request()).status_code == 401
        app.state.authentication_provider = FixedAuthentication("agent:research")
        assert client.post("/api/hypothesis-briefs", json=brief_request()).status_code == 403
        app.state.authentication_provider = FixedAuthentication("operator:jared")
        response = client.post("/api/hypothesis-briefs", json=brief_request())
        assert response.status_code == 201, response.text
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["hypothesis_brief"]["actor"] == "operator:jared"
