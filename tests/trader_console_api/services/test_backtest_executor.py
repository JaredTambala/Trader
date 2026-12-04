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
from trader_console_api.diagnostics import console_logging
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


def _experiment():
    """Build retained metadata from an already admitted worker command."""
    from trader_console_api.named_experiment_contracts import NamedExperiment
    return NamedExperiment(experiment_id="00000000-0000-0000-0000-000000000002", scope_id="test",
        owner="human:jared", name="Named replay", question="Bounded exploratory run", revision=1,
        idempotency_key="create", created_at=datetime(2026, 1, 1, tzinfo=UTC), updated_at=datetime(2026, 1, 1, tzinfo=UTC))


@pytest.mark.parametrize("failed_runs,status", [(0, "completed"), (1, "partial")])
def test_named_adapter_publishes_membership_before_execution_and_actual_terminal_status(monkeypatch, failed_runs, status):
    """Named publication uses existing EventStore methods around the same actual result persistence."""
    from unittest.mock import Mock
    sequence = []
    store = Mock()
    store.record_experiment_run_start.side_effect = lambda **kwargs: sequence.append("membership")
    store.record_experiment_run_finish.side_effect = lambda **kwargs: sequence.append("terminal")
    result = SimpleNamespace(total_runs=2, failed_runs=failed_runs, warnings=("Actual warning",))
    def execute(*args, **kwargs):
        sequence.append("producer")
        return result
    def persist(*args, **kwargs):
        sequence.append("metrics")
    monkeypatch.setattr("trader_console_api.backtest_executor.build_event_store", lambda config: store)
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", execute)
    monkeypatch.setattr("trader_console_api.backtest_executor.persist_backtest_result", persist)
    executor = BacktestDefinitionExecutor(SimpleNamespace(event_store="postgres"), maintained_catalogue())
    async def progress(*args):
        pass
    outcome = asyncio.run(executor.execute(_definition(), run_id="named-run", progress=progress, experiment=_experiment()))
    assert outcome.status == status
    assert sequence == ["membership", "producer", "metrics", "terminal"]
    assert store.record_experiment_run_start.call_args.kwargs["experiment_run_id"] == "named-run"
    finish = store.record_experiment_run_finish.call_args.kwargs
    assert finish["status"] == status and finish["result_summary"]["failed_runs"] == failed_runs
    assert store.close.call_count == 2


@pytest.mark.parametrize("failure", ["membership", "metrics", "terminal", "interrupted"])
def test_named_publication_uncertainty_remains_reconciliation_required(monkeypatch, failure):
    """A committed result survives a logged membership failure. Earlier uncertainty needs reconciliation."""
    from unittest.mock import Mock
    from trader.backtest.invocation import BacktestExecutionInterrupted
    store = Mock()
    producer = Mock(return_value=SimpleNamespace(total_runs=2, failed_runs=0, warnings=()))
    if failure == "membership":
        store.record_experiment_run_start.side_effect = OSError("membership unavailable")
    if failure == "terminal":
        store.record_experiment_run_finish.side_effect = OSError("terminal unavailable")
    if failure == "interrupted":
        producer.side_effect = BacktestExecutionInterrupted("producer interrupted")
    monkeypatch.setattr("trader_console_api.backtest_executor.build_event_store", lambda config: store)
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", producer)
    persistence = Mock(side_effect=OSError("metrics unavailable") if failure == "metrics" else None)
    monkeypatch.setattr("trader_console_api.backtest_executor.persist_backtest_result", persistence)
    executor = BacktestDefinitionExecutor(SimpleNamespace(event_store="postgres"), maintained_catalogue())
    async def progress(*args):
        pass
    if failure == "terminal":
        with console_logging():
            outcome = asyncio.run(executor.execute(_definition(), run_id="uncertain", progress=progress, experiment=_experiment()))
        assert outcome.status == "completed"
        assert any("terminal publication" in warning for warning in outcome.warnings)
    else:
        with pytest.raises(AmbiguousExecutionError):
            asyncio.run(executor.execute(_definition(), run_id="uncertain", progress=progress, experiment=_experiment()))
    if failure == "membership":
        producer.assert_not_called()
    if failure == "interrupted":
        persistence.assert_not_called()
        assert store.record_experiment_run_finish.call_args.kwargs["status"] == "reconciliation_required"


def test_real_adapter_keeps_worker_loop_free_during_source_and_replay_preparation(monkeypatch) -> None:
    """Blocking source verification and runner preparation use threads while the saved worker renews its lease."""
    import threading
    import time
    from trader_console_api.worker import BacktestExecutionWorker
    from tests.trader_console_api.services.test_backtest_worker import _command, _Repository, _Session

    definition = _definition()
    source_policy = definition.data_scope.source_policy.model_copy(update={"equity_snapshot_id":"retained-capture"})
    scope = definition.data_scope.model_copy(update={"source_policy":source_policy})
    definition = definition.model_copy(update={"data_scope":scope})
    thread_ids = []

    def blocking_source(*args):
        thread_ids.append(threading.get_ident())
        time.sleep(0.75)
        return object()

    class PreparingRunner:
        def __init__(self, **kwargs):
            pass

        def run(self, *, progress_callback, log_cycle_details=False, runtime_logger=None):
            thread_ids.append(threading.get_ident())
            time.sleep(0.75)
            progress_callback(1, 1, None)
            return SimpleNamespace(total_runs=1, failed_runs=0, warnings=())

    class Session(_Session):
        async def load_definition(self, definition_id, revision):
            return definition

    monkeypatch.setattr("trader_console_api.backtest_executor.load_qualified_equity_snapshot", blocking_source)
    monkeypatch.setattr("trader.backtest.invocation.BacktestRunner", PreparingRunner)
    session = Session(_command())
    executor = BacktestDefinitionExecutor(
        config=SimpleNamespace(event_store="noop", pg_dsn="postgresql://unused.invalid/test"),  # type: ignore[arg-type]
        catalogue=maintained_catalogue(),
    )

    async def scenario():
        loop_thread = threading.get_ident()
        assert await BacktestExecutionWorker(_Repository(session), executor, worker_id="worker-a", lease_seconds=1).run_once()
        assert len(thread_ids) == 2 and all(identity != loop_thread for identity in thread_ids)

    asyncio.run(scenario())
    assert session.calls.count("heartbeat") >= 4
    assert "finish:completed" in session.calls
