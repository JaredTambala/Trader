"""Managed research Python in actual Linux namespaces.

Subject: linux_bwrap strategy/risk execution and its authority boundary.
Level: Real OS subprocess integration plus domain admission contracts.
Collaborators: Actual Bubblewrap, Python runtime, source admission and host adapter.
Guarantees: Code/factories execute without host secrets, network, data/filesystem
or inherited descriptors; bounded inputs, state and cleanup follow the real path.
Non-goals: Enterprise multi-tenant sandboxing, CPU/memory supervision, scientific
validity or complete E1/Console qualification. Missing isolation fails, not skips.
"""

from datetime import datetime, timedelta, timezone
from dataclasses import replace
import os
import sys
from pathlib import Path

import pytest

from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader.risk import RiskContext
from trader_research.experiments.implementations import (
    ImplementationVersion, PythonSourceBundle, capture_python_environment,
    close_runtime_instance, instantiate_strategy, instantiate_risk_manager,
    register_strategy_implementation, register_risk_manager_implementation,
    validate_strategy_implementation,
)
from trader_research.experiments.implementations.isolation.process import ManagedProcess, IsolationUnavailable
from trader_research.experiments.implementations.isolation.codec import decision_payload
from trader_research.experiments.implementations.isolation.window_transport import WindowEncoder
from trader_research.experiments.implementations.isolation.supervision import ManagedExecutionError
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_decision_context import _context

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="linux_bwrap is a Linux-only execution profile")

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SOURCE = '''from trader.strategies import DecisionStrategy, DecisionResult
class Idea(DecisionStrategy):
    strategy_id = "managed-fixture"
    required_lookback = 2
    def __init__(self):
        self.calls = 0
    def decide(self, context):
        self.calls += 1
        return DecisionResult(orders=({"symbol": context.symbols[0], "side": "buy", "qty": self.calls},))
def build_strategy():
    return Idea()
'''
ARGUMENTS = {"symbols": ["SPY"], "asset_class": "stocks", "timeframe": "1Min", "parameters": {}, "sizing": {}}


def implementation(source=SOURCE, *, kind="strategy", requirements=None, store=None):
    """Register exact source without executing it, including deliberately adversarial fixtures."""
    service = register_strategy_implementation if kind == "strategy" else register_risk_manager_implementation
    result = service(name="managed", version="1", source_code=source, factory_name="build_strategy" if kind == "strategy" else "build_risk",
        runtime_requirements={"execution_profile": "linux_bwrap", **(requirements or {})},
        artifact_store=store or InMemoryResearchArtifactStore())
    assert result.ok, result.errors
    return ImplementationVersion.from_dict(result.data["implementation_version"])


def test_actual_managed_admission_and_stateful_closed_decisions():
    """Normal admission uses OS workers, preserves within-run state and closes explicitly."""
    artifacts = InMemoryResearchArtifactStore()
    impl = implementation(store=artifacts)
    report = validate_strategy_implementation(implementation_version_id=impl.implementation_version_id, artifact_store=artifacts)
    assert report.ok, report.errors
    strategy = instantiate_strategy(impl, **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})
    worker = strategy._strategy._worker
    try:
        for expected in (1, 2):
            orders = strategy.generate_orders_with_recent_bar_reader(run_id="one", cycle_id=str(expected), decision_ts=NOW,
                event_store=NoOpEventStore(), portfolio=Portfolio.empty(), recent_bar_reader=None)
            assert orders[0]["qty"] == expected
        with pytest.raises(ValueError, match="cannot cross runs"):
            strategy.generate_orders(run_id="two", cycle_id="c", decision_ts=NOW,
                event_store=NoOpEventStore(), portfolio=Portfolio.empty())
    finally:
        close_runtime_instance(strategy)
    assert worker._process.poll() is not None
    with pytest.raises(RuntimeError, match="closed"):
        worker.request({"operation": "decide", "context": WindowEncoder().encode(_context())})


def test_actual_worker_reconstructs_revisions_and_fails_closed_on_skipped_delta():
    """The real namespace sees revised values and cannot decide after a lost update."""
    source = '''from trader.strategies import DecisionStrategy, DecisionResult, DecisionDiagnostic
class Idea(DecisionStrategy):
    strategy_id = "window-probe"
    required_lookback = 2
    def decide(self, context):
        return DecisionResult(diagnostics=(DecisionDiagnostic("sum", sum(bar.close for bar in context.windows["SPY"]), "price_sum"),))
def build_strategy():
    return Idea()
'''
    worker = ManagedProcess(implementation(source).to_dict(), ARGUMENTS)
    encoder = WindowEncoder()
    first = _context()
    revised = replace(first, decision_ts=NOW + timedelta(minutes=1), windows={
        "SPY": (replace(first.windows["SPY"][0], close=77), *first.windows["SPY"][1:])})
    try:
        initial = worker.request({"operation": "decide", "context": encoder.encode(first)})
        updated = worker.request({"operation": "decide", "context": encoder.encode(revised)})
        assert initial["diagnostics"][0]["value"] == 20
        assert updated["diagnostics"][0]["value"] == 87
        skipped = encoder.encode(revised)
        skipped["window_delta"]["sequence"] += 1
        with pytest.raises(ManagedExecutionError) as error:
            worker.request({"operation": "decide", "context": skipped})
        assert error.value.failure.operation == "decide"
        assert worker._process.poll() is not None
        with pytest.raises(ManagedExecutionError):
            worker.request({"operation": "decide", "context": encoder.encode(revised)})
    finally:
        worker.close()


def test_actual_worker_rejects_obsolete_full_window_operation():
    """The managed decide operation has one protocol and no old full-window reader."""
    worker = ManagedProcess(implementation().to_dict(), ARGUMENTS)
    try:
        with pytest.raises(ManagedExecutionError) as error:
            worker.request({"operation": "decide", "context": decision_payload(_context())})
        assert error.value.failure.operation == "decide"
        assert worker._process.poll() is not None
    finally:
        worker.close()


PROBE = '''import os
import socket
from trader.strategies import DecisionStrategy, DecisionResult, DecisionDiagnostic
class Probe(DecisionStrategy):
    strategy_id = "adversarial-os-probe"
    def __init__(self, host_path, future_path, runtime_path):
        self.results = {}
        with open(runtime_path) as handle:
            assert "Worker entrypoint" in handle.read()
        self.results["secret_absent"] = int(os.getenv("TRADER_ISOLATION_CANARY") is None)
        self.results["credential_environment_absent"] = int(not any(k.startswith(("PG_", "PGPASSWORD", "ALPACA", "AWS_")) for k in os.environ))
        for label, path, mode in (("host_read_denied", host_path, "r"), ("host_write_denied", host_path, "w"),
                                  ("future_data_denied", future_path, "r"), ("runtime_write_denied", runtime_path, "a")):
            try:
                with open(path, mode):
                    self.results[label] = 0
            except OSError:
                self.results[label] = 1
        for label, address in (("database_network_denied", ("127.0.0.1",5432)), ("external_network_denied", ("192.0.2.1",9))):
            with socket.socket() as sock:
                sock.settimeout(0.2)
                try:
                    sock.connect(address)
                    self.results[label] = 0
                except OSError:
                    self.results[label] = 1
        try:
            os.fstat(200)
            self.results["host_fd_denied"] = 0
        except OSError:
            self.results["host_fd_denied"] = 1
        self.results["private_tmp_writable"] = 0
        with open("/tmp/worker-local", "w") as handle:
            handle.write("ephemeral")
            self.results["private_tmp_writable"] = 1
    def decide(self, context):
        self.results["bounded_context"] = int(not hasattr(context, "reader") and not hasattr(context, "event_store") and
            all(b.ts <= context.decision_ts for bars in context.windows.values() for b in bars))
        return DecisionResult(diagnostics=tuple(DecisionDiagnostic(k,v,"flag") for k,v in self.results.items()))
def build_strategy(**kwargs):
    return Probe(kwargs["host_path"], kwargs["future_path"], kwargs["runtime_path"])
'''


def test_adversarial_code_is_denied_by_actual_worker_not_ast(tmp_path, monkeypatch):
    """Bypass AST admission deliberately to prove factory and callback OS restrictions."""
    from trader_research.experiments.implementations.runtime import source_safety_blockers
    from trader_research.experiments.implementations.isolation import worker as worker_module
    host, future = tmp_path / "host-secret", tmp_path / "future-bars.json"
    host.write_text("unchanged host canary")
    future.write_text("not an allowed input")
    runtime = Path(worker_module.__file__)
    original_runtime = runtime.read_bytes()
    monkeypatch.setenv("TRADER_ISOLATION_CANARY", "must-not-inherit")
    impl = implementation(PROBE)
    assert source_safety_blockers(impl)  # The OS test intentionally goes below admission.
    fd = os.open(host, os.O_RDONLY)
    os.dup2(fd, 200, inheritable=True)
    try:
        worker = ManagedProcess(impl.to_dict(), {**ARGUMENTS, "parameters": {
            "host_path": str(host), "future_path": str(future),
            "runtime_path": "/opt/trader-python-source/trader_research/experiments/implementations/isolation/worker.py"}})
        try:
            result = worker.request({"operation": "decide", "context": WindowEncoder().encode(_context())})
            flags = {d["name"]: d["value"] for d in result["diagnostics"]}
            assert len(flags) == 11 and all(v == 1 for v in flags.values()), flags
        finally:
            worker.close()
    finally:
        os.close(200)
        os.close(fd)
    assert host.read_text() == "unchanged host canary"
    assert runtime.read_bytes() == original_runtime
    assert not Path("/tmp/worker-local").exists()


def test_missing_or_failed_isolation_never_executes_on_host(monkeypatch):
    """Both missing runtime and unsuccessful namespace startup fail before source execution."""
    from trader_research.experiments.implementations.isolation import process
    impl = implementation()
    monkeypatch.setattr(process.shutil, "which", lambda name: None)
    with pytest.raises(IsolationUnavailable, match="requires Linux"):
        instantiate_strategy(impl, **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})
    monkeypatch.setattr(process.shutil, "which", lambda name: "/usr/bin/false")
    with pytest.raises(IsolationUnavailable, match="initialization failed"):
        instantiate_strategy(impl, **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})


def test_managed_code_cannot_be_loaded_in_host_namespace():
    """The public raw-source loader refuses managed implementations even after admission."""
    from trader_research.experiments.implementations.runtime import load_implementation
    with pytest.raises(ValueError, match="cannot be loaded on the host"):
        load_implementation(implementation())


def test_numerical_bundle_rechecks_same_environment_inside_worker():
    """An actual NumPy/pandas/SciPy helper bundle runs under isolation with its pinned identity."""
    from tests.trader_research.experiments.test_python_bundles import SOURCE as source, HELPER
    bundle = PythonSourceBundle({"strategy": source, "helper": HELPER}, "strategy", capture_python_environment(), {"fit": 7})
    impl = implementation(source, requirements={"python_bundle": bundle.to_dict()})
    strategy = instantiate_strategy(impl, **{k: v for k, v in ARGUMENTS.items() if k != "sizing"})
    try:
        orders = strategy.generate_orders(run_id="bundle", cycle_id="c", decision_ts=NOW,
            event_store=NoOpEventStore(), portfolio=Portfolio.empty())
        assert orders[0]["qty"] > 3
    finally:
        close_runtime_instance(strategy)


def test_risk_manager_uses_separate_worker_and_detached_account():
    """Risk evaluation crosses JSON, retaining rejection evidence without host authority."""
    source = '''from trader.risk import RiskManager
class Risk(RiskManager):
    def validate(self, orders, context):
        return [o for o in orders if o["qty"] <= 2]
def build_risk():
    return Risk()
'''
    manager = instantiate_risk_manager(implementation(source, kind="risk_manager"), parameters={})
    context = RiskContext({}, (), {"SPY": 10}, "run", "cycle", NOW)
    try:
        approved, rejected = manager.evaluate([{"client_order_id": "a", "qty": 1}, {"client_order_id": "b", "qty": 3}], context)
        assert [o["client_order_id"] for o in approved] == ["a"]
        assert rejected[0]["rejection_reason"] == "risk_rejected"
        assert manager.risk_descriptor()["catalogue_version"] == "linux_bwrap"
    finally:
        close_runtime_instance(manager)


def test_protocol_timeout_terminates_worker_without_retry():
    """A nonreturning callback cannot leave the host blocked on its reply pipe."""
    source = SOURCE.replace('self.calls += 1', 'while True: pass')
    worker = ManagedProcess(implementation(source).to_dict(), ARGUMENTS)
    worker._timeout = 0.1
    with pytest.raises(RuntimeError, match="deadline"):
        worker.request({"operation": "decide", "context": WindowEncoder().encode(_context())})
    assert worker._process.poll() is not None



def test_execution_profile_is_pinned_and_cannot_be_silently_removed():
    """Changing or omitting a retained profile invalidates identity instead of downgrading execution."""
    payload = implementation().to_dict()
    payload["runtime_requirements"].pop("execution_profile")
    with pytest.raises(ValueError, match="canonical implementation content"):
        ImplementationVersion.from_dict(payload)
