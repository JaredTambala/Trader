"""Actual admitted-worker reset/revision/fail-closed probes for the staged prototype."""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta

from trader_research.experiments.implementations import (
    BehaviorCase, PythonSourceBundle, capture_python_environment,
    submit_python_revision, load_passed_implementation, instantiate_strategy,
    close_runtime_instance,
)
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_transport_profile import context, wire
from tests.trader_research.experiments.transport_profile.instrumentation import Meter
from tests.trader_research.experiments.transport_profile.protocol import WindowEncoder


SOURCE = '''from trader.strategies import DecisionStrategy, DecisionResult, DecisionDiagnostic
class Probe(DecisionStrategy):
    strategy_id = "causal-transport-probe"
    required_lookback = 4
    def decide(self, context):
        assert not hasattr(context, "reader") and not hasattr(context, "event_store")
        assert all(bar.ts <= context.decision_ts for rows in context.windows.values() for bar in rows)
        return DecisionResult(diagnostics=(DecisionDiagnostic("sum", sum(bar.close for rows in context.windows.values() for bar in rows), "price_sum"),))
def build_strategy():
    return Probe()
'''


def run_probes():
    """Verify actual isolated callbacks see exact revisions and never accept broken deltas."""
    store = InMemoryResearchArtifactStore()
    meter = Meter("delta")
    outcomes = []
    with meter.install():
        result = submit_python_revision(name="Causal profile probe", version="1", implementation_kind="strategy",
            bundle=PythonSourceBundle({"idea": SOURCE}, "idea", capture_python_environment(), {"research": 7}),
            factory_name="build_strategy", behavior_cases=[BehaviorCase("closed context", context(), ())], artifact_store=store)
        if not result.ok:
            raise AssertionError(result.errors)
        report = result.data["implementation_validation_report"]
        implementation, _ = load_passed_implementation(store, report["validation_id"], expected_kind="strategy")

        def fresh():
            return instantiate_strategy(implementation, symbols=["A"], asset_class="stocks", timeframe="1Min", parameters={})

        strategy = fresh()
        try:
            for selected in (context(), context(1), replace(context(1), windows={"A": tuple(replace(bar, close=87) for bar in context(1).windows["A"])})):
                returned = strategy._strategy.decide(selected)
                assert returned.diagnostics[0].value == sum(bar.close for bars in selected.windows.values() for bar in bars)
            outcomes.append("actual_worker_revision_and_eviction_exact")
        finally:
            close_runtime_instance(strategy)
        strategy = fresh()
        try:
            assert strategy._strategy.decide(context()).diagnostics[0].value == 394
            outcomes.append("fresh_worker_full_reset_exact")
        finally:
            close_runtime_instance(strategy)

        for case in ("missing", "skipped_sequence", "future", "restart_without_reset"):
            strategy = fresh()
            encoder = WindowEncoder()
            worker = strategy._strategy._worker
            try:
                reset = wire(encoder.encode(context()))
                if case != "restart_without_reset":
                    worker.request({"operation": "decide", "context": reset})
                payload = wire(encoder.encode(context(1)))
                if case == "missing":
                    payload["windows"]["A"]["changed"] = []
                elif case == "skipped_sequence":
                    payload["window_delta"]["sequence"] += 1
                elif case == "future":
                    payload = deepcopy(reset)
                    payload["window_delta"]["sequence"] = 2
                    payload["decision_ts"] = (context().decision_ts - timedelta(days=1)).isoformat()
                try:
                    worker.request({"operation": "decide", "context": payload})
                except RuntimeError:
                    assert worker.failure is not None and worker._process.poll() is not None
                else:
                    raise AssertionError("Invalid delta accepted: " + case)
                outcomes.append("actual_worker_rejects_" + case)
            finally:
                close_runtime_instance(strategy)
    return {"passed": outcomes, "execution_profile": "actual_linux_bwrap",
            "admission_validation_id": report["validation_id"], "instrumentation": meter.report()}
