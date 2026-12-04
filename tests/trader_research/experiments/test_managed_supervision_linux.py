"""Terminal outcomes and cleanup for actual managed Linux workers.

Subject: Research-worker budgets, cancellation, attempt identity and partial evidence.
Level: OS/process integration and research-to-core execution integration.
Collaborators: Actual Bubblewrap/Python, kernel resource limits and DuckDB events.
Guarantees: Failures are bounded, terminal and inspectable; descendants cannot
survive cancellation; accepted earlier cycles remain distinct from failed work.
Non-goals: Aggregate process-tree RSS quotas, hostile multi-tenant workloads,
Console cancellation commands or scientific E1 qualification.
"""

from concurrent.futures import ThreadPoolExecutor
import ctypes
from datetime import timedelta
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time

import pytest

from trader.backtest import BacktestRunner, BacktestSpec
from trader_standard import NoOpRiskManager
from trader_research.experiments.implementations import (
    ImplementationVersion, register_strategy_implementation, instantiate_strategy,
    close_runtime_instance, cancel_runtime_instance,
)
from trader_research.experiments.implementations.isolation.process import (
    IsolationUnavailable, ManagedProcess, _Namespace,
)
from trader_research.experiments.implementations.isolation.supervision import ManagedExecutionError
from trader_research.experiments.implementations.isolation.window_transport import WindowEncoder
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_managed_python_linux import SOURCE, ARGUMENTS, NOW
from tests.trader_research.experiments.test_decision_context import _context
from tests.cross_package.workflows.test_model_backtest_integration import _config, _record_bar
from tests.support.duckdb_store import DuckDBEventStore

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux managed execution profile")


def _implementation(source=SOURCE, bounds=None):
    result = register_strategy_implementation(name="supervised", version="1", source_code=source,
        factory_name="build_strategy", runtime_requirements={"execution_profile": "linux_bwrap"},
        resource_bounds=bounds or {}, artifact_store=InMemoryResearchArtifactStore())
    assert result.ok, result.errors
    return ImplementationVersion.from_dict(result.data["implementation_version"])


def _decide(worker):
    encoder = getattr(worker, "_test_window_encoder", None)
    if encoder is None:
        encoder = worker._test_window_encoder = WindowEncoder()
    return worker.request({"operation": "evaluate", "context": encoder.encode(_context())})


@pytest.mark.parametrize(("body", "code"), [
    ("while True: pass", "request_timeout"),
    ("bytearray(4_294_967_296)", "memory_limit"),
    ("while True: print('x' * 4096, flush=True)", "output_limit"),
    ("print('fit step', flush=True); raise ValueError('bad research idea')", "user_exception"),
    ("__import__('os')._exit(9)", "worker_lost"),
])
def test_failures_are_terminal_bounded_and_never_retried(body, code):
    """Real loop, allocation, flood, exception and worker loss retain one failed attempt."""
    source = SOURCE.replace("self.calls += 1", body)
    # Deliberately below AST admission: these tests qualify supervision itself.
    # This oracle targets callback failures, so permit cold imports before request 2.
    # The separate initialization-timeout diagnostic test pins a short startup budget.
    worker = ManagedProcess(_implementation(source, {"request_timeout_seconds": 10}).to_dict(), ARGUMENTS)
    try:
        with pytest.raises(ManagedExecutionError) as error:
            _decide(worker)
        failure = error.value.failure
        assert failure.code == code
        assert failure.status == "failed"
        if code == "user_exception":
            assert "fit step" in failure.diagnostics
        assert failure.request_index == 2
        assert failure.operation == "evaluate"
        assert worker.limits.request_timeout_seconds == 10
        assert len(failure.message) <= 1024 and len(failure.diagnostics) <= 2048
        assert worker._process.poll() is not None
        with pytest.raises(ManagedExecutionError) as repeated:
            _decide(worker)
        assert repeated.value.failure == failure
        assert worker._request_index == 2
        with ManagedWorker(_implementation()) as next_worker:
            assert next_worker.attempt_id != worker.attempt_id
    finally:
        worker.close()


class ManagedWorker:
    """Test-owned worker lifetime with unconditional cleanup."""

    def __init__(self, implementation):
        self.worker = ManagedProcess(implementation.to_dict(), ARGUMENTS)

    def __enter__(self):
        return self.worker

    def __exit__(self, *_):
        self.worker.close()


def _descendants(pid):
    children_file = Path(f"/proc/{pid}/task/{pid}/children")
    children = {int(p) for p in children_file.read_text().split()} if children_file.exists() else set()
    return children | {descendant for child in children for descendant in _descendants(child)}


def test_cancel_reaps_descendants_even_after_new_session():
    """Killing the PID namespace removes a child that escaped the worker's process group."""
    source = "import os\nimport time\n" + SOURCE.replace("self.calls = 0", '''self.calls = 0
        child = os.fork()
        if child == 0:
            os.setsid()
            while True: time.sleep(0.05)''').replace("self.calls += 1", "while True: pass")
    worker = ManagedProcess(_implementation(source).to_dict(), ARGUMENTS)
    descendants = _descendants(worker._process.pid)
    assert descendants
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_decide, worker)
            deadline = time.monotonic() + 2
            while worker._request_index < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
            worker.cancel()
            with pytest.raises(ManagedExecutionError) as error:
                future.result(timeout=3)
        assert error.value.failure.status == "cancelled"
        deadline = time.monotonic() + 3
        while any(Path(f"/proc/{p}").exists() for p in descendants) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not any(Path(f"/proc/{p}").exists() for p in descendants)
    finally:
        worker.close()


def test_launch_rejects_an_unrelated_process_before_requesting_code(tmp_path) -> None:
    """A plausible launch message cannot turn the host into a cancellation target."""
    launcher = tmp_path / "monitor"
    launcher.write_text(
        "#!" + sys.executable + "\nimport json, os, sys\n"
        "os.write(int(sys.argv[2]), json.dumps({'child-pid': os.getppid()}).encode())\n"
        "sys.stdin.buffer.read()\n"
    )
    launcher.chmod(0o700)
    with pytest.raises(IsolationUnavailable, match="monitored namespace init"):
        _Namespace().launch([str(launcher)], 5)


def _check_supervised_cleanup() -> None:
    # Confine adoption of orphaned processes to this test's fresh interpreter.
    pr_set_child_subreaper = 36
    assert ctypes.CDLL(None).prctl(pr_set_child_subreaper, 1, 0, 0, 0) == 0
    try:
        test_cancel_reaps_descendants_even_after_new_session()
        with ManagedWorker(_implementation()) as worker:
            descendants = _descendants(worker._process.pid)
            assert descendants
        assert not any(Path(f"/proc/{pid}").exists() for pid in descendants)
    finally:
        for pid in _descendants(os.getpid()):
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass


def test_cancel_and_close_leave_no_worker_for_a_supervising_parent_to_reap() -> None:
    """Cancel and close collect the namespace even when the host adopts orphaned children."""
    check = multiprocessing.get_context("spawn").Process(target=_check_supervised_cleanup)
    check.start()
    try:
        check.join(timeout=60)
        assert check.exitcode == 0
    finally:
        if check.is_alive():
            check.kill()
            check.join(timeout=5)
        check.close()


def test_total_wall_budget_expires_idle_worker():
    """Lifetime supervision operates even when the host makes no further requests."""
    # Permit cold initialization; this oracle targets expiry after readiness.
    worker = ManagedProcess(_implementation(bounds={"wall_time_seconds": 10}).to_dict(), ARGUMENTS)
    try:
        assert worker.limits.wall_time_seconds == 10
        deadline = time.monotonic() + 12
        while worker.failure is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert worker.failure is not None
        assert worker.failure.code == "wall_time_exceeded"
        assert worker._process.poll() is not None
    finally:
        worker.close()


def test_resource_bounds_are_canonical_and_reject_invalid_limits():
    """Registration pins defaults and refuses malformed budgets before source execution."""
    payload = _implementation().to_dict()
    assert payload["resource_bounds"]["memory_bytes"] == 2_147_483_648
    payload["resource_bounds"].pop("memory_bytes")
    # Removing an explicit default normalizes to the same budget, not a downgrade.
    assert ImplementationVersion.from_dict(payload).resource_bounds["memory_bytes"] == 2_147_483_648
    payload["resource_bounds"]["memory_bytes"] = 4_294_967_296
    with pytest.raises(ValueError, match="canonical implementation"):
        ImplementationVersion.from_dict(payload)
    for bounds in ({"memory_bytes": True}, {"wall_time_seconds": 0}, {"unknown": 1}):
        result = register_strategy_implementation(name="invalid", version="1", source_code=SOURCE,
            factory_name="build_strategy", runtime_requirements={"execution_profile": "linux_bwrap"},
            resource_bounds=bounds, artifact_store=InMemoryResearchArtifactStore())
        assert not result.ok


def test_public_cancel_marks_managed_instance_terminal():
    """Research callers can cancel through the public helper without invoking user hooks."""
    strategy = instantiate_strategy(_implementation(), **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})
    try:
        cancel_runtime_instance(strategy)
        assert strategy._strategy._worker.failure.status == "cancelled"
    finally:
        close_runtime_instance(strategy)


def test_failed_backtest_retains_partial_events_and_terminal_receipt(tmp_path):
    """A real second-cycle failure leaves prior fills and a failed run, never a success summary."""
    store = DuckDBEventStore(str(tmp_path / "failed-run.duckdb"))
    try:
        verify_failed_supervised_replay(store, _config(tmp_path / "failed-run.duckdb"))
    finally:
        store.close()


def verify_failed_supervised_replay(store, config):
    """Exercise the same partial-evidence contract against DuckDB or PostgreSQL."""
    source = SOURCE.replace("self.calls += 1", "self.calls += 1\n        if self.calls == 2: raise ValueError('second decision failed')")
    strategy = instantiate_strategy(_implementation(source), **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})
    try:
        for minute in (0, 1):
            _record_bar(store, "SPY", NOW + timedelta(minutes=minute), 100.0)
        runner = BacktestRunner(config=config, spec=BacktestSpec(start=NOW, end=NOW + timedelta(minutes=2), timeframe="1Min"),
            strategy=strategy, risk_manager=NoOpRiskManager(), symbols=("SPY",), asset_class="stocks", initial_cash=1000,
            event_store=store, run_id="failed-research-attempt")
        with pytest.raises(ManagedExecutionError) as error:
            runner.run()
        connection = store.connection()
        status, message = connection.execute("SELECT status, error_message FROM runs WHERE run_id='failed-research-attempt'").fetchone()
        assert status == "failed"
        receipt = json.loads(message)
        assert receipt["attempt_id"] == error.value.failure.attempt_id
        assert receipt["code"] == "user_exception"
        assert connection.execute("SELECT count(*) FROM fill_events").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM run_events WHERE status='failed'").fetchone()[0] == 1
        return receipt
    finally:
        close_runtime_instance(strategy)
