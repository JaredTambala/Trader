"""Canonical backtest receipt identity at research lookup and comparison boundaries.

Subject: Retained result interpretation after core publication.
Level: Application contract tests with the real in-memory artifact adapter.
Collaborators: Real canonical services, receipts and structured logger.
Guarantees: Missing/malformed/drifted receipts cannot be returned as passed evidence.
Non-goals: Actual commitment; PostgreSQL workflow tests establish that guarantee.
"""

from dataclasses import asdict
import io
import json

import pytest

from trader.backtest import BacktestCompletion
from trader_logging import LogConfig, RuntimeLogger
from trader_research.experiments import get_backtest_results, compare_backtest_results, research_logging
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.governance.artifacts import DOMAIN_OWNER_BY_ARTIFACT_TYPE


@pytest.mark.parametrize("mutation", ["none", "missing", "other_run", "invalid_sequence"])
def test_lookup_and_comparison_require_valid_saved_receipt_identity(mutation):
    """Only well-formed matching completion can cross either public research read boundary."""
    store = InMemoryResearchArtifactStore()
    for run_id in ("a", "b"):
        receipt = asdict(BacktestCompletion(run_id, "ordered", "stream", 0, 2))
        if run_id == "a":
            if mutation == "missing":
                receipt = None
            elif mutation == "other_run":
                receipt["run_id"] = "other"
            elif mutation == "invalid_sequence":
                receipt["required_sequence"] = False
        store.save_artifact(artifact_type="backtest_run", artifact_id=run_id,
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE["backtest_run"],
            producer_tool="research_run_backtest_specification", status="passed",
            payload={"run_id": run_id, "status": "passed", "summary": {"sharpe": 1},
                     "bundle": {"result": {"run_id": run_id, "completion": receipt}}})
    logs = io.StringIO()
    with research_logging(RuntimeLogger("receipts", LogConfig("INFO", "json"), logs)):
        result = get_backtest_results(run_id="a", artifact_store=store)
        comparison = compare_backtest_results(backtest_run_refs=["a", "b"],
            ranking_metric="sharpe", artifact_store=store)
    assert result.ok == comparison.ok == (mutation == "none")
    records = [json.loads(line) for line in logs.getvalue().splitlines()]
    terminal = "research.reopen.completed" if result.ok else "research.reopen.failed"
    assert sum(row["event"] == terminal for row in records) == 1
