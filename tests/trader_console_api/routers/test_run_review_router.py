"""Bounded whole-run review transport and validation.

Subject: Chart ranges and exact fill-page admission at the HTTP boundary.
Level: In-process transport contract.
Collaborators: Real FastAPI routes and typed responses with a recording service.
Guarantees: Invalid ranges/budgets fail before reads; UTC normalization, empty
ranges, exact empty-page totals, and 404/503 semantics remain explicit.
Non-goals: SQL selection/reduction and browser rendering, covered by their owners.
"""

from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from trader_console_api.contracts import RunChartResponse, RunTradesResponse
from trader_console_api.routers.resources import get_resource_service, router
from trader_console_api.services.resources import ResourceDatabaseUnavailable


class _Service:
    def __init__(self, state: str = "available") -> None:
        self.state = state
        self.calls: list[dict[str, object]] = []

    async def run_chart(self, **kwargs: object) -> RunChartResponse | None:
        self.calls.append(kwargs)
        if self.state == "missing":
            return None
        if self.state == "unavailable":
            raise ResourceDatabaseUnavailable("unavailable")
        return RunChartResponse.model_validate({
            "run_id": "run-1", "points": [], "coverage": {
                "source_total": 41004, "source_count": 0, "returned_count": 0,
                "max_points": kwargs["max_points"],
                "full_start": {"point_index": 0, "ts": "2026-01-01T00:00:00Z"},
                "full_end": {"point_index": 41003, "ts": "2026-02-01T00:00:00Z"},
                "range_start": None, "range_end": None, "series_extrema": {},
            },
        })

    async def run_trades(self, **kwargs: object) -> RunTradesResponse | None:
        self.calls.append(kwargs)
        if self.state == "missing":
            return None
        if self.state == "unavailable":
            raise ResourceDatabaseUnavailable("unavailable")
        return RunTradesResponse.model_validate({
            "run_id": "run-1", "items": [], "page": {
                "limit": kwargs["limit"], "offset": kwargs["offset"], "total": 4730, "has_more": False,
            },
        })


def _client(service: _Service) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_resource_service] = lambda: service
    return TestClient(app)


@pytest.mark.parametrize("query", (
    "max_points=99", "max_points=5001", "start=2026-01-01T00:00:00",
    "end=2026-01-01T00:00:00", "start=2026-02-01T00:00:00Z&end=2026-01-01T00:00:00Z",
))
def test_chart_invalid_budget_or_range_does_not_read(query: str) -> None:
    """Reject naive/reversed ranges and oversized or undersized response budgets."""
    service = _Service()
    assert _client(service).get("/api/runs/run-1/chart?" + query).status_code == 422
    assert service.calls == []


def test_chart_normalizes_inclusive_offsets_and_preserves_empty_range_domain() -> None:
    """Forward normalized UTC bounds and retain whole-run counts on an empty zoom."""
    service = _Service()
    response = _client(service).get(
        "/api/runs/run-1/chart?start=2026-01-01T01:00:00%2B01:00&end=2026-01-02T00:00:00Z",
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["coverage"]["source_total"] == 41004
    assert response.json()["coverage"]["source_count"] == 0
    assert service.calls == [{
        "run_id": "run-1", "start": datetime(2026, 1, 1, tzinfo=UTC),
        "end": datetime(2026, 1, 2, tzinfo=UTC), "max_points": 1000,
    }]


@pytest.mark.parametrize("query", ("limit=0", "limit=101", "offset=-1"))
def test_trade_pages_reject_invalid_bounds(query: str) -> None:
    """Reject an unbounded fill request before it reaches persistence."""
    service = _Service()
    assert _client(service).get("/api/runs/run-1/trades?" + query).status_code == 422
    assert service.calls == []


def test_trade_empty_page_retains_exact_total() -> None:
    """An offset past the last fill remains a known run with an exact source count."""
    service = _Service()
    response = _client(service).get("/api/runs/run-1/trades?offset=5000")
    assert response.status_code == 200
    assert response.json()["page"] == {"limit": 50, "offset": 5000, "total": 4730, "has_more": False}
    assert response.headers["cache-control"] == "no-store"
    assert service.calls == [{"run_id": "run-1", "limit": 50, "offset": 5000}]


@pytest.mark.parametrize("path", ("chart", "trades"))
@pytest.mark.parametrize(("state", "status", "code"), (
    ("missing", 404, "run_not_found"), ("unavailable", 503, "database_unavailable"),
))
def test_review_routes_preserve_unavailable_and_missing(path: str, state: str, status: int, code: str) -> None:
    """Keep unknown run identities distinct from database outages without caching."""
    response = _client(_Service(state)).get("/api/runs/run-1/" + path)
    assert response.status_code == status
    assert response.json()["code"] == code
    assert response.headers["cache-control"] == "no-store"
