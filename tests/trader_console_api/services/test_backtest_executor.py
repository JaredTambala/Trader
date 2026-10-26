"""Concrete worker adapter contracts for the canonical backtest runner.

Subject: Frozen definition resolution, assumption mapping, run identity, and async progress bridging.
Level: Adapter unit tests.
Collaborators: Maintained catalogue and a fake BacktestRunner; no database or broker.
Guarantees: The adapter resolves allowlisted strategy/risk objects, preserves assumptions, and maps runner output without fake success.
Non-goals: Core replay behavior, PostgreSQL evidence persistence, and worker lease transitions.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from trader_console_api.backtest_executor import BacktestDefinitionExecutor, _assumption_mapping
from trader_console_api.contracts import BacktestDefinition
from trader_console_api.data_scope_contracts import BacktestDataScopeHandoff, DataScopeEvidenceStatus, DataScopeSourcePolicy
from trader_console_api.worker import AmbiguousExecutionError
from trader_standard.catalogue import maintained_catalogue
from tests.trader_console_api.support import implementation_lineage


@pytest.fixture(autouse=True)
def admitted_implementation_boundary(monkeypatch):
    """Isolate replay/runner contracts from separately tested Research admission."""
    monkeypatch.setattr(
        "trader_console_api.backtest_executor._revalidate_implementation_admission",
        lambda config, definition: None,
    )


def _definition() -> BacktestDefinition:
    """Build one frozen no-op definition with non-default assumptions."""
    return BacktestDefinition(
        display_name="Adapter smoke",
        strategy_profile_id="noop",
        strategy_catalogue_version="standard-1",
        strategy_implementation_lineage=implementation_lineage(),
        risk_profile_id="noop",
        risk_catalogue_version="standard-1",
        risk_implementation_lineage=implementation_lineage(kind="risk", suffix="risk"),
        asset_class="stock",
        symbols=("AAPL",),
        timeframe="1Min",
        start=datetime(2026, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 1, 1, tzinfo=UTC),
        initial_cash=100_000,
        data_scope=BacktestDataScopeHandoff(
            saved_scope_id="00000000-0000-0000-0000-000000000001", fingerprint="a" * 64,
            asset_class="stock", symbols=("AAPL",), timeframe="1Min", interval="1Min",
            start=datetime(2026, 1, 1, tzinfo=UTC), end=datetime(2026, 1, 1, 1, tzinfo=UTC),
            source_policy=DataScopeSourcePolicy(provider="fixture", source="fixture"),
            manifest_artifact_id="manifest-1", quality_artifact_id="quality-1",
            evidence_status=DataScopeEvidenceStatus.ACTIVE,
        ),
    )


def test_assumptions_map_to_core_value_objects() -> None:
    """Typed Console assumptions become the exact core fee, slippage and data objects."""
    from trader.backtest import build_backtest_assumptions
    assumptions = build_backtest_assumptions(_assumption_mapping(_definition()))
    assert assumptions.fill_model == "full_fill"
    assert assumptions.fees.bps == 0.0
    assert assumptions.data.allow_price_carry_forward is True


def test_adapter_resolves_catalogue_and_bridges_runner_progress(monkeypatch) -> None:
    """The injected runner receives typed dependencies and its progress reaches the async sink."""
    calls: dict[str, object] = {}

    class _Runner:
        def __init__(self, **kwargs):
            calls.update(kwargs)

        def run(self, *, progress_callback, log_cycle_details=False, runtime_logger=None):
            progress_callback(1, 2, datetime(2026, 1, 1, tzinfo=UTC))
            return SimpleNamespace(total_runs=2, failed_runs=0, warnings=("demo",))

    monkeypatch.setattr("trader.backtest.invocation.BacktestRunner", _Runner)
    seen: list[tuple[int, int | None]] = []

    async def progress(processed, total, last_ts):
        seen.append((processed, total))

    config = SimpleNamespace(
        event_store="noop",
        log_signal_events=False,
        log_indicator_events=True,
        log_order_events=False,
        log_fill_events=True,
        log_position_snapshots=False,
    )
    executor = BacktestDefinitionExecutor(config=config, catalogue=maintained_catalogue())  # type: ignore[arg-type]
    outcome = asyncio.run(executor.execute(_definition(), run_id="run-a", progress=progress))

    assert outcome.status == "completed"
    assert outcome.processed_cycles == 2
    assert outcome.warnings == ("demo",)
    assert seen == [(1, 2)]
    assert calls["run_id"] == "run-a"
    assert calls["strategy"].__class__.__name__ == "NoOpStrategy"
    assert calls["risk_manager"].__class__.__name__ == "NoOpRiskManager"
    snapshot = cast(dict[str, Any], calls["config_snapshot"])
    assert snapshot["strategy"] == {
        "id": "noop", "version": "standard-1", "parameters": {},
    }
    assert snapshot["market_data"]["source"] == "fixture"
    assert snapshot["market_data"]["provider"] == "fixture"
    assert snapshot["logging"]["persist"] == {
        "signals": False, "indicators": True, "orders": False,
        "fills": True, "positions": False,
    }
    assert snapshot["backtest"]["data_scope"]["fingerprint"] == "a" * 64
    assert snapshot["backtest"]["data_scope"]["saved_scope_id"] == (
        "00000000-0000-0000-0000-000000000001"
    )


def test_adapter_persists_typed_result_for_postgres_only(monkeypatch) -> None:
    """A durable Console worker records the completed typed result once."""
    result = SimpleNamespace(total_runs=1, failed_runs=0, warnings=())
    persisted: list[tuple[str, object, object]] = []

    class _Runner:
        def __init__(self, **kwargs):
            del kwargs

        def run(self, *, progress_callback, log_cycle_details=False, runtime_logger=None):
            del progress_callback
            return result

    def persist(run_id, typed_result, config):
        persisted.append((run_id, typed_result, config))

    monkeypatch.setattr("trader.backtest.invocation.BacktestRunner", _Runner)
    monkeypatch.setattr("trader_console_api.backtest_executor.persist_backtest_result", persist)
    config = SimpleNamespace(event_store="postgres")

    async def progress(processed, total, last_ts):
        del processed, total, last_ts

    executor = BacktestDefinitionExecutor(config=config, catalogue=maintained_catalogue())  # type: ignore[arg-type]
    asyncio.run(executor.execute(_definition(), run_id="run-pg", progress=progress))

    assert persisted == [("run-pg", result, config)]


def test_adapter_marks_result_persistence_failure_for_reconciliation(monkeypatch) -> None:
    """A produced run without a durable result cannot become a failed or completed command."""
    class _Runner:
        def __init__(self, **kwargs):
            del kwargs

        def run(self, *, progress_callback, log_cycle_details=False, runtime_logger=None):
            del progress_callback
            return SimpleNamespace(total_runs=1, failed_runs=0, warnings=())

    def unavailable_result(*_args: object) -> None:
        raise OSError("result store unavailable")

    monkeypatch.setattr("trader.backtest.invocation.BacktestRunner", _Runner)
    monkeypatch.setattr(
        "trader_console_api.backtest_executor.persist_backtest_result", unavailable_result
    )
    executor = BacktestDefinitionExecutor(
        config=SimpleNamespace(event_store="postgres"), catalogue=maintained_catalogue()
    )  # type: ignore[arg-type]

    async def progress(processed, total, last_ts):
        del processed, total, last_ts

    with pytest.raises(AmbiguousExecutionError, match="could not be reconciled"):
        asyncio.run(executor.execute(_definition(), run_id="run-pg", progress=progress))
