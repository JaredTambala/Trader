"""Host proxies for closed strategy, risk and pure component worker contracts."""

from typing import Any, Iterable, Mapping, Sequence, TypeVar

from trader.risk import RiskContext, RiskManager
from trader.risk.history import HistoryRequirement
from trader.risk.history.serialization import requirement_from_payload
from trader.broker.internal_execution import normalize_order_created_at
from trader.strategies import StrategyContext, StrategyOutput, Strategy, StrategyHost
from trader.predictions import ScoreSnapshot, SessionCloseInput
from trader.signals import Bar, Signal, SignalEvaluation
from .bar_signal import decode_evaluation, encode_bars
from trader.portfolio import AllocationInput, AllocationResult
from .codec import component_input, component_output, risk_payload
from .process import ManagedProcess
from .window_transport import WindowEncoder


_Result = TypeVar("_Result", ScoreSnapshot, AllocationResult)


class _ManagedComponent:
    """Shared lifecycle only; each concrete proxy exposes its declared core port."""

    def __init__(self, worker: ManagedProcess, kind: str, implementation_id: str) -> None:
        self._worker, self._kind = worker, kind
        if worker.descriptor != {"implementation_kind": kind, "implementation_version_id": implementation_id}:
            worker.close()
            raise ValueError("managed component descriptor differs from its exact implementation")

    def _invoke(self, payload: object, expected: type[_Result]) -> _Result:
        component_input(self._kind, payload)
        result = component_output(self._kind, self._worker.request({"operation": "component", "input": payload}))
        if not isinstance(result, expected):
            raise ValueError(f"managed {self._kind} did not return {expected.__name__}")
        return result

    def cancel(self) -> None:
        """Interrupt a component attempt without calling arbitrary user hooks."""
        self._worker.cancel()

    def close(self) -> None:
        """End this isolated component instance and release its source snapshot."""
        self._worker.close()


class ManagedBarSignal(Signal):
    """Core Signal proxy whose generated implementation lives only in the isolated worker."""

    def __init__(self, worker: ManagedProcess, kind: str, implementation_id: str) -> None:
        descriptor = worker.descriptor
        if descriptor.get("implementation_version_id") != implementation_id or descriptor.get("implementation_kind") != kind:
            worker.close()
            raise ValueError("Bar signal descriptor differs from the admitted version")
        self._worker = worker
        self._name = descriptor["name"]
        self._window = descriptor["window"]

    @property
    def name(self) -> str:
        """Return the actual generated class's signal name."""
        return self._name

    @property
    def window(self) -> int:
        """Return the verified bar window."""
        return self._window

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Send the caller's bar sequence and recover its typed evaluation."""
        return decode_evaluation(self._worker.request({"operation": "component", "input": encode_bars(bars)}))

    def close(self) -> None:
        """Release the local worker and its source snapshot."""
        self._worker.close()

    def cancel(self) -> None:
        """Interrupt an outstanding evaluation."""
        self._worker.cancel()


class ManagedNumericalSignal(_ManagedComponent):
    """Expose the bound numerical signal through the existing isolated worker."""

    def evaluate(self, sample: dict) -> dict:
        """Check complete returned values after the worker enforces observation cutoffs."""
        from .named_signal import named_output

        return named_output(self._worker.request({"operation": "component", "input": sample}))


class ManagedSessionSignal(_ManagedComponent):
    """SessionSignal proxy retaining no executable researcher object on the host."""

    def evaluate(self, inputs: SessionCloseInput) -> ScoreSnapshot:
        """Send only typed session levels and validate the complete returned score."""
        if not isinstance(inputs, SessionCloseInput):
            raise ValueError("managed session signal requires SessionCloseInput")
        return self._invoke(inputs.to_dict(), ScoreSnapshot)


class ManagedCompositeSignal(_ManagedComponent):
    """CompositeSignal proxy with an explicit complete ordered child snapshot tuple."""

    def evaluate(self, inputs: tuple[ScoreSnapshot, ...]) -> ScoreSnapshot:
        """Evaluate exactly the supplied children without loading or replacing any child."""
        if not isinstance(inputs, tuple) or any(not isinstance(item, ScoreSnapshot) for item in inputs):
            raise ValueError("managed composite requires a tuple of ScoreSnapshot values")
        return self._invoke([item.to_dict() for item in inputs], ScoreSnapshot)


class ManagedAllocationPolicy(_ManagedComponent):
    """AllocationPolicy proxy returning desired weights and cash without account access."""

    def allocate(self, inputs: AllocationInput) -> AllocationResult:
        """Evaluate only the explicit score/constraint input and revalidate conservation."""
        if not isinstance(inputs, AllocationInput):
            raise ValueError("managed allocation requires AllocationInput")
        return self._invoke(inputs.to_dict(), AllocationResult)


class ManagedStrategyWorker(Strategy):
    """Value-only proxy; the researcher instance and factory exist only in the worker."""

    def __init__(self, worker: ManagedProcess) -> None:
        """Validate worker declarations before allowing host data materialization."""
        self._worker = worker
        self._window_encoder = WindowEncoder()
        descriptor = worker.descriptor
        try:
            identity, scope, lookback = (descriptor["strategy_id"], descriptor["evaluation_scope"], descriptor["required_lookback"])
            if not isinstance(identity, str) or not identity.strip() or len(identity) > 256:
                raise ValueError("Managed strategy requires a bounded strategy_id")
            if scope not in {"per_symbol", "universe_snapshot"}:
                raise ValueError("Managed strategy evaluation_scope is unsupported")
            if type(lookback) is not int or not 0 <= lookback <= 200_000:
                raise ValueError("Managed strategy lookback must be between 0 and 200000")
            self._strategy_id, self.evaluation_scope, self.required_lookback = identity, scope, lookback
        except Exception:
            worker.close()
            raise

    @property
    def strategy_id(self) -> str:
        """Return validated identity without executing user code on the host."""
        return self._strategy_id

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Send only pre-materialized values and revalidate returned evidence."""
        return StrategyOutput.from_dict(self._worker.request(
            {"operation": "evaluate", "context": self._window_encoder.encode(context)}))

    def cancel(self) -> None:
        """Interrupt managed work and retain a terminal cancellation receipt."""
        self._worker.cancel()

    def close(self) -> None:
        """End the isolated strategy instance and release its snapshot."""
        self._worker.close()


class ManagedRiskManager(RiskManager):
    """Isolated risk implementation; returned decisions still enter the host risk pipeline."""

    def __init__(self, worker: ManagedProcess, implementation_id: str) -> None:
        """Bind immutable identity and retain no researcher object on the host."""
        self._worker = worker
        self._implementation_id = implementation_id
        self._run_id: str | None = None
        try:
            self._history_requirements = tuple(requirement_from_payload(item) for item in worker.descriptor["history_requirements"])
        except Exception:
            worker.close()
            raise

    def history_requirements(self) -> tuple[HistoryRequirement, ...]:
        """Return validated declarations captured once during isolated initialization."""
        return self._history_requirements

    def risk_descriptor(self) -> Mapping[str, object]:
        """Identify isolated code without executing an arbitrary descriptor callback."""
        return {"manager_id": self._implementation_id, "manager_type": "managed_python",
                "catalogue_version": "linux_bwrap", "parameters": {}}

    def validate(self, orders: Iterable[Mapping[str, object]], context: RiskContext) -> Sequence[Mapping[str, object]]:
        """Return the approved side of the same isolated evaluation."""
        return self.evaluate(orders, context)[0]

    def evaluate(self, orders: Iterable[Mapping[str, object]], context: RiskContext):
        """Evaluate detached JSON facts and reject malformed or cross-run replies."""
        if self._run_id is not None and self._run_id != context.run_id:
            raise ValueError("Managed risk instance cannot cross runs; construct a fresh instance")
        self._run_id = context.run_id
        context = context.for_history(self.history_requirements())
        reply = self._worker.request({"operation": "risk", "orders": list(orders), "context": risk_payload(context)})
        if not isinstance(reply, dict) or set(reply) != {"approved", "rejected"}:
            raise ValueError("Managed risk returned an invalid result")
        if any(not isinstance(reply[key], list) or any(not isinstance(o, dict) for o in reply[key])
               for key in ("approved", "rejected")):
            raise ValueError("Managed risk decisions must be lists of order mappings")
        for returned_orders in reply.values():
            for returned_order in returned_orders:
                if "created_at" in returned_order:
                    returned_order["created_at"] = normalize_order_created_at(returned_order["created_at"])
        return tuple(reply["approved"]), tuple(reply["rejected"])

    def cancel(self) -> None:
        """Interrupt managed work and retain a terminal cancellation receipt."""
        self._worker.cancel()

    def close(self) -> None:
        """End this risk instance and release its runtime snapshot."""
        self._worker.close()


def start_strategy(implementation, arguments: Mapping[str, Any]) -> StrategyHost:
    """Construct the existing research host adapter around an isolated callback."""
    worker = ManagedProcess(implementation.to_dict(), arguments)
    return StrategyHost(ManagedStrategyWorker(worker), symbols=arguments["symbols"],
        asset_class=arguments["asset_class"], timeframe=arguments["timeframe"],
        implementation_ref=implementation.implementation_version_id)
