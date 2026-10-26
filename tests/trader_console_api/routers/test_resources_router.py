"""Contracts for resource HTTP transport.

Subject: Resource route status and error envelopes.
Level: In-process FastAPI transport.
Collaborators: Fake application service; no database or browser.
Guarantees: Public typed resources expose stable 404/503 responses.
Non-goals: Repository SQL and PostgreSQL compatibility admission.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

import pytest

from trader_console_api.contracts import BarsResponse, ComparisonEvidence, MarketDataEvidenceResponse, PageInfo, RiskDecision, RiskDecisionsResponse
from trader_console_api.routers.resources import get_resource_service, router
from trader_console_api.services.resources import ResourceDatabaseUnavailable


class _Service:
    def __init__(self) -> None:
        self.bar_calls: list[dict[str, object]] = []

    async def bars(self, **_kwargs: object) -> BarsResponse:
        self.bar_calls.append(_kwargs)
        return BarsResponse(items=(), page=PageInfo(limit=1000, offset=0, total=0, has_more=False))

    async def market_data_evidence(self, **_kwargs: object) -> MarketDataEvidenceResponse:
        return MarketDataEvidenceResponse(
            scope={
                "asset_class": "stock", "symbols": ("AAPL",), "timeframe": "1Min",
                "interval": "1Min", "bar_type": "trade_bar",
                "start": "2026-01-01T00:00:00Z", "end": "2026-01-02T00:00:00Z",
            },
            state="unavailable",
            evidence_reason="No matching evidence.",
            warnings=("Data evidence is unavailable.",),
        )

    async def run_detail(self, **_kwargs: object) -> None:
        return None

    async def risk_decisions(self, **_kwargs: object) -> RiskDecisionsResponse:
        return RiskDecisionsResponse(
            items=(
                RiskDecision(
                    risk_decision_id="riskdec-1",
                    composition_fingerprint="fingerprint",
                    run_id="run-1",
                    cycle_id="cycle-1",
                    decision_ts="2026-01-01T00:00:00Z",
                    manager_id="max_orders_per_run",
                    manager_type="trader_standard.risk.MaxOrdersPerRunRiskManager",
                    manager_position=0,
                    outcome="rejected",
                    reason_code="limit_exceeded",
                    before_qty=0.2,
                ),
            ),
            page=PageInfo(limit=25, offset=0, total=1, has_more=False),
        )


class _MissingRiskService(_Service):
    """Service double returning no published run for trace lookup."""

    async def risk_decisions(self, **_kwargs: object) -> None:
        """Represent an unknown canonical run."""
        return None


def _app(service: object) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_resource_service] = lambda: service
    return app


def test_run_not_found_is_a_stable_error() -> None:
    """Report absent runs without conflating them with a database outage."""
    response = TestClient(_app(_Service())).get("/api/runs/missing")
    assert response.status_code == 404
    assert response.json()["code"] == "run_not_found"


def test_bar_response_is_typed_and_empty_is_valid() -> None:
    """Allow an empty data slice while retaining explicit pagination evidence."""
    service = _Service()
    response = TestClient(_app(service)).get("/api/market-data/bars?symbol=AAPL&limit=50000")
    assert response.status_code == 200
    assert response.json()["page"]["total"] == 0
    assert service.bar_calls[0]["limit"] == 50000


def test_bar_limit_rejects_values_above_the_50k_window() -> None:
    """Keep oversized chart windows outside the API contract."""
    response = TestClient(_app(_Service())).get("/api/market-data/bars?symbol=AAPL&limit=50001")
    assert response.status_code == 422


def test_data_evidence_route_requires_an_exact_utc_window_and_preserves_state() -> None:
    """Reject unbounded evidence requests and expose producer qualification state."""
    response = TestClient(_app(_Service())).get(
        "/api/market-data/evidence?asset_class=stock&symbols=AAPL&timeframe=1Min&start=2026-01-01T00:00:00Z&end=2026-01-02T00:00:00Z"
    )

    assert response.status_code == 200
    assert response.json()["state"] == "unavailable"
    assert response.json()["scope"]["symbols"] == ["AAPL"]

    missing_window = TestClient(_app(_Service())).get(
        "/api/market-data/evidence?asset_class=stock&symbols=AAPL&timeframe=1Min"
    )
    assert missing_window.status_code == 422


def test_risk_decisions_route_exposes_typed_filters_and_page() -> None:
    """Return a bounded manager trace through the public read contract."""
    response = TestClient(_app(_Service())).get(
        "/api/runs/run-1/risk-decisions?manager_id=max_orders_per_run&outcome=rejected&limit=25"
    )

    assert response.status_code == 200
    assert response.json()["items"][0]["reason_code"] == "limit_exceeded"
    assert response.json()["page"] == {"limit": 25, "offset": 0, "total": 1, "has_more": False}


def test_risk_decisions_route_rejects_unknown_outcomes() -> None:
    """Keep trace filtering inside the allowlisted outcome vocabulary."""
    response = TestClient(_app(_Service())).get("/api/runs/run-1/risk-decisions?outcome=blocked")

    assert response.status_code == 422


def test_risk_decisions_route_preserves_unknown_run_as_404() -> None:
    """Do not confuse an absent run with an empty risk trace."""
    response = TestClient(_app(_MissingRiskService())).get("/api/runs/missing/risk-decisions")

    assert response.status_code == 404
    assert response.json()["code"] == "run_not_found"


class _ComparisonService(_Service):
    def __init__(self, *, state: str = "available") -> None:
        super().__init__()
        self.state = state
        self.comparison_calls: list[dict[str, object]] = []

    async def comparison_evidence(self, **kwargs: object) -> ComparisonEvidence | None:
        self.comparison_calls.append(kwargs)
        if self.state == "missing":
            return None
        if self.state == "unavailable":
            raise ResourceDatabaseUnavailable("database unavailable")
        return ComparisonEvidence(
            run={"experiment_run_id": "er-1", "experiment_id": "exp-1", "run_id": "run-1", "status": "success"},
            comparison_summary={"run_id": "run-1", "strategy_total_return": 0.123},
            scope={"run_id": "run-1", "scope_fingerprint": "scope:a"},
            chart={"run_id": "run-1", "points": [], "coverage": {
                "source_total": 0, "source_count": 0, "returned_count": 0, "max_points": 1000,
                "full_start": None, "full_end": None, "range_start": None, "range_end": None,
                "series_extrema": {},
            }},
        )


@pytest.mark.parametrize("limit", (None, 1, 5000))
def test_comparison_evidence_route_has_a_dedicated_bounded_shape(limit: int | None) -> None:
    """Return comparison evidence with its own contract and the existing bounded limit policy."""
    service = _ComparisonService()
    query = "" if limit is None else f"?section_limit={limit}"
    response = TestClient(_app(service)).get("/api/runs/run-1/comparison-evidence" + query)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"configuration", "run", "comparison_summary", "scope", "chart", "review_evidence"}
    assert response.json()["comparison_summary"]["strategy_total_return"] == 0.123
    assert response.json()["scope"]["scope_fingerprint"] == "scope:a"
    assert service.comparison_calls == [{"run_id": "run-1", "section_limit": 1000 if limit is None else limit}]


@pytest.mark.parametrize("limit", (0, 5001))
def test_comparison_evidence_route_rejects_unbounded_section_limits(limit: int) -> None:
    """Reject invalid section bounds before querying comparison evidence."""
    service = _ComparisonService()
    response = TestClient(_app(service)).get(f"/api/runs/run-1/comparison-evidence?section_limit={limit}")

    assert response.status_code == 422
    assert service.comparison_calls == []


@pytest.mark.parametrize(("state", "status", "code"), (
    ("missing", 404, "run_not_found"), ("unavailable", 503, "database_unavailable"),
))
def test_comparison_evidence_route_preserves_missing_and_unavailable_errors(
    state: str, status: int, code: str,
) -> None:
    """Keep unknown runs and database outages distinct with uncached error responses."""
    response = TestClient(_app(_ComparisonService(state=state))).get("/api/runs/run-1/comparison-evidence")

    assert response.status_code == status
    assert response.json()["code"] == code
    assert response.headers["cache-control"] == "no-store"
