"""Purpose-specific comparison evidence at the Console application boundary.

Subject: Comparison evidence normalization and missing-section semantics.
Level: In-process application service contract.
Collaborators: Explicit repository fake and real public response contracts.
Guarantees: Producer comparison fields pass through unchanged, review status uses
canonical normalization, and unknown runs remain distinct from missing sections.
Non-goals: PostgreSQL query planning, transport or browser rendering.
"""

import asyncio
from typing import Any

from trader_console_api.services.resources import ResourceService


class _Repository:
    def __init__(self, *, missing: bool = False) -> None:
        self.missing = missing
        self.calls: list[tuple[str, int]] = []

    async def get_comparison_evidence(self, *, run_id: str, section_limit: int) -> dict[str, Any] | None:
        self.calls.append((run_id, section_limit))
        if self.missing:
            return None
        return {
            "run": {
                "experiment_run_id": "er-1", "experiment_id": "exp-1", "run_id": run_id,
                "status": "success", "symbols": ["AAPL"], "artifact_dir": "/producer-only",
            },
            "comparison_summary": {"run_id": run_id, "strategy_total_return": 0.123},
            "scope": {"run_id": run_id, "scope_fingerprint": "scope:a"},
            "chart": {"run_id": run_id, "points": [], "coverage": {
                "source_total": 0, "source_count": 0, "returned_count": 0, "max_points": 1000,
                "full_start": None, "full_end": None, "range_start": None, "range_end": None,
                "series_extrema": {},
            }},
            "review_evidence": [{
                "artifact_type": "robustness_report", "artifact_id": "robust-1", "artifact_status": "blocked",
                "blockers": ["stress variants missing"], "origin_kind": "independent_review",
            }],
        }


def test_comparison_service_preserves_producer_fields_and_missing_review_states() -> None:
    """Return only comparison fields and preserve producer values and skeptical review status."""
    repository = _Repository()
    service = ResourceService(repository)  # type: ignore[arg-type]

    evidence = asyncio.run(service.comparison_evidence(run_id="run-1", section_limit=17))

    assert repository.calls == [("run-1", 17)]
    assert evidence is not None
    assert set(evidence.model_dump()) == {
        "configuration", "run", "comparison_summary", "scope", "chart", "review_evidence",
    }
    assert evidence.run.symbols == ("AAPL",)
    assert evidence.comparison_summary is not None
    assert evidence.comparison_summary.model_dump()["strategy_total_return"] == 0.123
    assert evidence.scope is not None
    assert evidence.scope.model_dump()["scope_fingerprint"] == "scope:a"
    assert evidence.chart.coverage.source_count == 0
    assert [(item.evidence_kind, item.status) for item in evidence.review_evidence] == [
        ("evaluation", "missing"), ("multiple_testing", "missing"), ("adversarial", "blocked"),
    ]
    assert evidence.review_evidence[2].reason == "stress variants missing"


def test_comparison_service_preserves_an_unknown_run() -> None:
    """Keep an absent run separate from a known run with empty comparison evidence."""
    service = ResourceService(_Repository(missing=True))  # type: ignore[arg-type]

    assert asyncio.run(service.comparison_evidence(run_id="missing", section_limit=17)) is None
