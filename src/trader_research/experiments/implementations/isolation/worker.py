"""Worker entrypoint, launched only inside the host's Linux namespace profile."""

import contextlib
import inspect
import json
import sys

from trader.risk import RiskManager
from trader.risk.history.serialization import requirement_payload
from trader.strategies import StrategyOutput, Strategy
from trader.predictions import CompositeSignal, ScoreSnapshot, SessionSignal
from trader.signals import Signal
from trader_standard.bar_signals import compute_signal_evaluations
from trader_research.foundation.signal_callers import BAR
from .bar_signal import decode_bars, encode_evaluation, require_signal
from trader.portfolio import AllocationPolicy, AllocationResult
from ..bundles import PythonSourceBundle
from ..domain import ImplementationVersion, PURE_COMPONENT_KINDS
from ..runtime import _call_supported, _factory, _load_implementation_source
from .named_signal import named_inputs, named_output
from trader_research.foundation.signal_interfaces import NUMERICAL, NamedObservationSignal
from .codec import component_input, component_output, json_default, risk_context
from .window_transport import WindowDecoder


MAX_FRAME_BYTES = 8_000_000


def _initialize(request):
    implementation = ImplementationVersion.from_dict(request["implementation"])
    if implementation.runtime_requirements["execution_profile"] != "linux_bwrap":
        raise ValueError("Worker requires an explicitly pinned linux_bwrap implementation")
    arguments = request["arguments"]
    factory = _factory(_load_implementation_source(implementation), implementation)
    parameters = dict(arguments["parameters"])
    if implementation.implementation_kind == "strategy":
        kwargs = {"symbols": arguments["symbols"], "asset_class": arguments["asset_class"],
                  "timeframe": arguments["timeframe"], **parameters, **arguments["sizing"]}
    elif implementation.implementation_kind in {"risk_manager"} | PURE_COMPONENT_KINDS:
        kwargs = {"parameters": parameters} if "parameters" in inspect.signature(factory).parameters else parameters
    else:
        raise ValueError("Managed profile does not support this implementation kind")
    bundle = implementation.runtime_requirements.get("python_bundle")
    if bundle is not None:
        kwargs["seeds"] = dict(PythonSourceBundle.from_dict(bundle).seeds)
    instance = _call_supported(factory, kwargs)
    if implementation.implementation_kind in PURE_COMPONENT_KINDS:
        contract = implementation.entrypoint["runtime_contract"]
        if contract == BAR:
            instance = require_signal(instance, parameters["window"])
            return instance, {"implementation_version_id": implementation.implementation_version_id,
                              "implementation_kind": "signal", "name": instance.name, "window": instance.window}
        signal = NamedObservationSignal if contract == NUMERICAL else SessionSignal
        interface = {"signal": signal, "composite": CompositeSignal, "allocation": AllocationPolicy}[
            implementation.implementation_kind]
        if not isinstance(instance, interface) or isinstance(instance, Signal):
            raise ValueError(f"Managed component factory must implement {contract}")
        # Runtime protocols check names only. Require the real caller's positional
        # argument here, then check the returned value on every invocation.
        method = getattr(instance, "allocate" if implementation.implementation_kind == "allocation" else "evaluate")
        inspect.signature(method).bind(object())
        return instance, {"implementation_version_id": implementation.implementation_version_id,
                          "implementation_kind": implementation.implementation_kind}
    if implementation.implementation_kind == "strategy":
        if not isinstance(instance, Strategy):
            raise ValueError("Managed strategy factory must return Strategy; host adapters are trusted_local only")
        return instance, {"strategy_id": instance.strategy_id, "evaluation_scope": instance.evaluation_scope,
                          "required_lookback": instance.required_lookback}
    if not isinstance(instance, RiskManager):
        raise ValueError("Managed risk factory must return RiskManager")
    return instance, {"implementation_version_id": implementation.implementation_version_id,
                      "history_requirements": [requirement_payload(item) for item in instance.history_requirements()]}


def main() -> None:
    """Dispatch JSON-only requests; never deserialize executable host objects."""
    incoming, outgoing = sys.stdin.buffer, sys.stdout
    instance = None
    component_kind = None
    named_observations = None
    windows = WindowDecoder()
    while True:
        raw = incoming.readline(MAX_FRAME_BYTES + 1)
        if not raw:
            return
        if len(raw) > MAX_FRAME_BYTES or not raw.endswith(b"\n"):
            return
        try:
            request = json.loads(raw)
            with contextlib.redirect_stdout(sys.stderr):
                if request["operation"] == "initialize" and instance is None:
                    instance, value = _initialize(request)
                    component_kind = value.get("implementation_kind")
                    if request["implementation"]["entrypoint"]["runtime_contract"] == NUMERICAL:
                        named_observations = dict(request["arguments"]["parameters"]["observations"])
                elif instance is None:
                    raise ValueError("Worker must be initialized before evaluation")
                elif request["operation"] == "component" and component_kind == "signal" and isinstance(instance, Signal):
                    bars = decode_bars(request["input"], instance.window)
                    evaluations = compute_signal_evaluations(signals=[instance], bars=bars)
                    if instance.name not in evaluations:
                        raise ValueError("Core bar caller received no valid SignalEvaluation")
                    value = encode_evaluation(evaluations[instance.name])
                elif request["operation"] == "component" and component_kind == "signal" and named_observations is not None:
                    observations = named_inputs(request["input"], named_observations)
                    value = named_output(instance.evaluate(observations))
                elif request["operation"] == "component" and component_kind in PURE_COMPONENT_KINDS:
                    inputs = component_input(component_kind, request["input"])
                    result = instance.allocate(inputs) if component_kind == "allocation" else instance.evaluate(inputs)
                    expected = AllocationResult if component_kind == "allocation" else ScoreSnapshot
                    if not isinstance(result, expected):
                        raise ValueError("Managed component must return its complete typed core result")
                    value = component_output(component_kind, result.to_dict()).to_dict()
                elif request["operation"] == "evaluate" and isinstance(instance, Strategy):
                    result = instance.evaluate(windows.decode(request["context"]))
                    if not isinstance(result, StrategyOutput):
                        raise ValueError("Managed strategy must return StrategyOutput")
                    value = result.to_dict()
                elif request["operation"] == "risk" and isinstance(instance, RiskManager):
                    approved, rejected = instance.evaluate(request["orders"], risk_context(request["context"]))
                    value = {"approved": list(approved), "rejected": list(rejected)}
                else:
                    raise ValueError("Invalid managed worker operation")
            reply = {"ok": True, "value": value}
            encoded = json.dumps(reply, default=json_default, allow_nan=False)
            if len(encoded.encode()) > MAX_FRAME_BYTES:
                raise ValueError("Managed worker output exceeds frame limit")
        except Exception as exc:
            code = "memory_limit" if isinstance(exc, MemoryError) else "user_exception"
            encoded = json.dumps({"ok": False, "value": {"code": code, "message": f"{type(exc).__name__}: {exc}"[:1024]}})
        outgoing.write(encoded + "\n")
        outgoing.flush()
