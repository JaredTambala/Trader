"""Contracts for the Console resource persistence adapter.

Subject: SQL selection and boundary normalization for published Console views.
Level: In-process repository adapter.
Collaborators: Recording asynchronous transaction/connection; no PostgreSQL server.
Guarantees: Stable views are selected, parameters carry caller values, and sections are bounded.
Non-goals: Query planning, producer migrations, and frontend rendering.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import asyncio

import pytest

from trader_console_api.repositories.resources import ConsoleResourceRepository


@pytest.fixture(autouse=True)
def historical_read_visibility(monkeypatch):
    """Keep SQL-shape tests on historical data; guarded PostgreSQL tests prove named authorization."""
    async def visibility(*args, **kwargs):
        return "TRUE", []
    monkeypatch.setattr("trader_console_api.repositories.named_experiments.experiment_visibility", visibility)


class _Cursor:
    def __init__(self, names: list[str], rows: list[tuple[Any, ...]]) -> None:
        self.description = [SimpleNamespace(name=name) for name in names]
        self._rows = rows

    async def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class _Connection:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object | None]] = []

    async def execute(self, query: str, parameters: object | None = None) -> _Cursor:
        self.calls.append((query, parameters))
        if "stock_bars" in query and "count(*) OVER" in query:
            return _Cursor(
                ["symbol", "timeframe", "ts", "open", "high", "low", "close", "volume", "total_count"],
                [("AAPL", "1Min", datetime(2026, 1, 1, tzinfo=timezone.utc), 1, 2, 0.5, 1.5, 100, 1)],
            )
        if "backtest_runs" in query and "scope_fingerprint" not in query:
            return _Cursor(
                ["experiment_id", "run_count", "latest_created_at", "statuses", "total_count"],
                [("exp-1", 2, None, ["completed"], 1)],
            )
        if "backtest_runs" in query:
            return _Cursor(
                ["experiment_run_id", "experiment_id", "run_id", "status", "scope_fingerprint", "comparison_projection_available", "comparison_eligible", "comparison_exclusion_reason", "total_count"],
                [("er-1", "exp-1", "run-1", "completed", "scope-a", True, True, None, 1)],
            )
        return _Cursor([], [])


class _Database:
    def __init__(self, connection: _Connection) -> None:
        self.connection = connection

    @asynccontextmanager
    async def transaction(self, *, repeatable_read: bool = False) -> Any:
        yield self.connection


class _DetailConnection(_Connection):
    def __init__(self, *, scope_fingerprint: str | None = "scope-a", comparison_available: bool = False) -> None:
        super().__init__()
        self.scope_fingerprint = scope_fingerprint
        self.comparison_available = comparison_available

    async def execute(self, query: str, parameters: object | None = None) -> _Cursor:
        self.calls.append((query, parameters))
        if "WITH equity_source AS MATERIALIZED" in query:
            return _Cursor([], [([], 0, 0, None, None, None, None, {})])
        if "FROM console_read.backtest_runs" in query:
            return _Cursor(
                ["experiment_run_id", "experiment_id", "run_id", "status", "scope_fingerprint"],
                [("er-1", "exp-1", "run-1", "failed", self.scope_fingerprint)],
            )
        if "FROM console_read.backtest_comparison_runs" in query:
            return _Cursor(
                ["run_id", "scope_fingerprint"],
                [("run-1", self.scope_fingerprint)] if self.comparison_available else [],
            )
        if "research_review_evidence" in query:
            return _Cursor(
                [
                    "artifact_type", "artifact_id", "domain_owner", "producer_tool", "artifact_status",
                    "schema_version", "source_hash", "created_at", "updated_at", "run_id", "claim_scope",
                    "data_roles", "limitations", "blockers", "independent_confirmation", "origin_kind",
                    "session_id", "session_digest", "graph_digest", "branch_id", "revision", "node_key",
                ],
                [("robustness_report", "robust-1", "Adversarial Agent", "adversarial_run_robustness", "blocked",
                  "1", None, None, None, "run-1", {"run_id": "run-1"}, ["protected_holdout"], [], ["variants missing"], False,
                  "independent_review", "session-1", "a" * 64, "b" * 64, "branch-1", 1,
                  "robustness_report:robust-1:r1")],
            )
        return _Cursor(["run_id"], [])


class _EvidenceConnection(_Connection):
    """Connection double for exact producer evidence lookup."""

    async def execute(self, query: str, parameters: object | None = None) -> _Cursor:
        self.calls.append((query, parameters))
        if "data_scope_evidence" in query:
            return _Cursor(
                ["manifest_artifact_id", "quality_artifact_id", "evidence_status"],
                [("manifest-1", "quality-1", "complete")],
            )
        return _Cursor([], [])


class _RiskDecisionConnection(_Connection):
    """Connection double for bounded and filtered risk trace reads."""

    async def execute(self, query: str, parameters: object | None = None) -> _Cursor:
        self.calls.append((query, parameters))
        if "SELECT run_id FROM console_read.backtest_runs" in query:
            return _Cursor(["run_id"], [("run-1",)])
        if "FROM console_read.risk_decisions" in query:
            return _Cursor(
                [
                    "risk_decision_id", "composition_fingerprint", "run_id", "session_id",
                    "cycle_id", "client_order_id", "decision_ts", "manager_id", "manager_type",
                    "manager_position", "outcome", "reason_code", "before_qty", "after_qty",
                    "before_order", "after_order", "total_count",
                ],
                [(
                    "riskdec-1", "fingerprint", "run-1", "session-1", "cycle-1", "order-1",
                    datetime(2026, 1, 1, tzinfo=timezone.utc), "max_orders_per_run",
                    "trader_standard.risk.MaxOrdersPerRunRiskManager", 0, "rejected", "limit_exceeded",
                    0.2, None, {"qty": 0.2}, None, 1,
                )],
            )
        return _Cursor([], [])


class _MissingRiskRunConnection(_Connection):
    """Connection double where the risk trace target run is absent."""

    async def execute(self, query: str, parameters: object | None = None) -> _Cursor:
        self.calls.append((query, parameters))
        if "SELECT run_id FROM console_read.backtest_runs" in query:
            return _Cursor(["run_id"], [])
        return _Cursor([], [])


def test_bars_use_allowlisted_relation_and_parameterized_filters() -> None:
    """Select the server-owned stock view without interpolating request values."""
    connection = _Connection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    rows, total = asyncio.run(
        repository.list_bars(
            asset_class="stock",
            symbol="AAPL' OR 1=1 --",
            timeframe="1Min",
            source=None,
            start=None,
            end=None,
            limit=10,
            offset=0,
        )
    )

    query, parameters = connection.calls[0]
    assert "console_read.stock_bars" in query
    assert "AAPL' OR 1=1 --" not in query
    assert parameters == ["AAPL' OR 1=1 --", "1Min", 10, 0]
    assert rows[0]["symbol"] == "AAPL"
    assert total == 1


def test_experiment_discovery_stays_on_published_run_projection() -> None:
    """Derive groups from backtest runs rather than bypassing the Console contract."""
    connection = _Connection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    rows, total = asyncio.run(repository.list_experiments(limit=10, offset=0))

    query, _parameters = connection.calls[0]
    assert "console_read.backtest_runs" in query
    assert "public.experiments" not in query
    assert rows == [{"experiment_id": "exp-1", "run_count": 2, "latest_created_at": None, "statuses": ["completed"]}]
    assert total == 1


def test_data_evidence_lookup_uses_exact_scope_and_producer_projection() -> None:
    """Bind every scope field as a parameter and read only the published evidence view."""
    connection = _EvidenceConnection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 2, tzinfo=timezone.utc)

    row = asyncio.run(
        repository.get_market_data_evidence(
            asset_class="stock",
            symbols=("AAPL", "MSFT"),
            timeframe="1Min",
            interval="1Min",
            bar_type="trade_bar",
            start=start,
            end=end,
            provider="alpaca",
            source_policy="alpaca",
        )
    )

    query, parameters = connection.calls[0]
    assert "console_read.data_scope_evidence" in query
    assert "AAPL" not in query
    assert parameters == [
        "stock", '["AAPL","MSFT"]', "1Min", "1Min", "trade_bar", start, end, "alpaca", "alpaca"
    ]
    assert row == {"manifest_artifact_id": "manifest-1", "quality_artifact_id": "quality-1", "evidence_status": "complete"}


def test_backtest_coverage_uses_allowlisted_bar_relation_and_returns_one_row_per_symbol() -> None:
    """Read only aggregate coverage evidence without loading market bars."""
    connection = _Connection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    rows = asyncio.run(
        repository.backtest_coverage(
            asset_class="stock",
            symbols=("AAPL", "MSFT"),
            timeframe="1Min",
        )
    )

    assert len(rows) == 2
    assert all("console_read.stock_bars" in query for query, _parameters in connection.calls)
    assert all(
        parameters == [symbol, "1Min"]
        for (_query, parameters), symbol in zip(connection.calls, ("AAPL", "MSFT"), strict=True)
    )


def test_run_discovery_returns_comparison_eligibility_as_a_run_property() -> None:
    """Expose scope compatibility without creating a separate comparison resource."""
    connection = _Connection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    rows, _total = asyncio.run(
        repository.list_experiment_runs(
            experiment_id="exp-1",
            compatible_with_run_id="run-0",
            limit=10,
            offset=0,
        )
    )

    query, parameters = connection.calls[-1]
    assert "console_read.backtest_scope" in query
    assert "console_read.backtest_comparison_runs" not in query
    assert parameters == ["run-0", "run-0", "run-0", "exp-1", 10, 0]
    assert rows[0]["comparison_eligible"] is True


def test_run_detail_bounds_each_evidence_section_and_keeps_empty_sections() -> None:
    """Load a failed run without dropping it and bound every detail projection."""
    connection = _DetailConnection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    detail = asyncio.run(repository.get_run_detail(run_id="run-1", section_limit=2))

    assert detail is not None
    assert detail["run"]["status"] == "failed"
    assert detail["run"]["comparison_exclusion_reason"] == "no_comparison_projection"
    assert detail["comparison_curves"] == []
    assert detail["review_evidence"][0]["artifact_id"] == "robust-1"
    section_calls = [
        (query, parameters)
        for query, parameters in connection.calls
        if "FROM console_read.backtest_runs" not in query
    ]
    assert section_calls
    bounded_sections = [
        parameters for query, parameters in section_calls if "LIMIT %s" in query
    ]
    assert bounded_sections
    assert all(parameters[-1] == 3 for parameters in bounded_sections)
    assert detail["section_coverage"]["equity_curve"] == {
        "returned_count": 0, "limit": 2, "has_more": False, "source_total": 0,
    }
    assert all("LIMIT" in query for query, _parameters in section_calls)


@pytest.mark.parametrize(
    ("scope_fingerprint", "comparison_available", "eligible", "exclusion_reason"),
    [
        (None, False, False, "missing_scope_fingerprint"),
        (None, True, False, "missing_scope_fingerprint"),
        ("scope-a", False, False, "no_comparison_projection"),
        ("scope-a", True, True, None),
    ],
)
def test_run_detail_reuses_comparison_summary_for_availability(
    scope_fingerprint: str | None,
    comparison_available: bool,
    eligible: bool,
    exclusion_reason: str | None,
) -> None:
    """Map availability and exclusion precedence from the single bounded summary read."""
    connection = _DetailConnection(
        scope_fingerprint=scope_fingerprint,
        comparison_available=comparison_available,
    )
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    detail = asyncio.run(repository.get_run_detail(run_id="run-1", section_limit=2))

    assert detail is not None
    assert detail["run"]["comparison_projection_available"] is comparison_available
    assert detail["run"]["comparison_eligible"] is eligible
    assert detail["run"]["comparison_exclusion_reason"] == exclusion_reason
    assert detail["comparison_summary"] == (
        {"run_id": "run-1", "scope_fingerprint": scope_fingerprint}
        if comparison_available else None
    )
    comparison_queries = [
        query for query, _parameters in connection.calls
        if "console_read.backtest_comparison_runs" in query
    ]
    assert len(comparison_queries) == 1
    assert "LIMIT 1" in comparison_queries[0]
    assert "console_read.backtest_comparison_runs" not in connection.calls[0][0]


def test_risk_decision_trace_is_filterable_and_bounded() -> None:
    """Risk trace reads keep manager filters in parameters and preserve a page count."""
    connection = _RiskDecisionConnection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    result = asyncio.run(
        repository.list_risk_decisions(
            run_id="run-1",
            manager_id="max_orders_per_run",
            outcome="rejected",
            cycle_id="cycle-1",
            client_order_id="order-1",
            limit=25,
            offset=50,
        )
    )

    assert result is not None
    rows, total = result
    assert total == 1
    assert rows[0]["reason_code"] == "limit_exceeded"
    query, parameters = connection.calls[1]
    assert "ORDER BY decisions.decision_ts" in query
    assert parameters == ["run-1", "max_orders_per_run", "rejected", "cycle-1", "order-1", 25, 50]


def test_risk_decision_trace_returns_none_for_unknown_run() -> None:
    """An unknown run remains distinguishable from a published run with no decisions."""
    connection = _MissingRiskRunConnection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    result = asyncio.run(
        repository.list_risk_decisions(
            run_id="missing",
            manager_id=None,
            outcome=None,
            cycle_id=None,
            client_order_id=None,
            limit=25,
            offset=0,
        )
    )

    assert result is None


def test_comparison_evidence_reads_only_its_published_sections() -> None:
    """Read the five comparison sections without loading full-detail evidence streams."""
    connection = _DetailConnection(comparison_available=True)
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    evidence = asyncio.run(repository.get_comparison_evidence(run_id="run-1", section_limit=7))

    assert evidence is not None
    assert set(evidence) == {"configuration", "run", "comparison_summary", "scope", "chart", "review_evidence"}
    assert evidence["configuration"] is None
    assert evidence["run"]["comparison_projection_available"] is True
    assert evidence["run"]["comparison_eligible"] is True
    assert evidence["comparison_summary"] == {"run_id": "run-1", "scope_fingerprint": "scope-a"}
    assert evidence["scope"] is None
    assert evidence["chart"]["points"] == []
    assert evidence["review_evidence"][0]["artifact_id"] == "robust-1"
    assert len(connection.calls) == 6
    assert connection.calls[-2] == ("SET LOCAL jit = off", None)
    assert [
        parameters for query, parameters in connection.calls if "LIMIT %s" in query
    ] == [["run-1", 7]]
    for query, _parameters in connection.calls:
        assert not any(relation in query for relation in (
            "backtest_performance", "backtest_exposure", "backtest_trades",
            "indicator_series", "risk_decisions", "order_lifecycle", "fill_lifecycle", "signal_lifecycle",
        ))


def test_comparison_evidence_stops_after_an_unknown_run() -> None:
    """An unknown identity returns no evidence and does not query dependent sections."""
    connection = _MissingRiskRunConnection()
    repository = ConsoleResourceRepository(_Database(connection))  # type: ignore[arg-type]

    assert asyncio.run(repository.get_comparison_evidence(run_id="missing", section_limit=7)) is None
    assert len(connection.calls) == 1
    assert "FROM console_read.backtest_runs" in connection.calls[0][0]
