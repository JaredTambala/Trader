"""Worker entrypoint, launched only inside the host's Linux namespace profile."""

import contextlib
import inspect
import json
import sys

from trader.risk import RiskManager
from trader.risk.history.serialization import requirement_payload
from trader.strategies import DecisionResult, DecisionStrategy
from ..bundles import PythonSourceBundle
from ..domain import ImplementationVersion
from ..runtime import _call_supported, _factory, _load_implementation_source
from .codec import json_default, risk_context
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
    elif implementation.implementation_kind == "risk_manager":
        kwargs = {"parameters": parameters} if "parameters" in inspect.signature(factory).parameters else parameters
    else:
        raise ValueError("Managed profile supports DecisionStrategy and RiskManager only")
    bundle = implementation.runtime_requirements.get("python_bundle")
    if bundle is not None:
        kwargs["seeds"] = dict(PythonSourceBundle.from_dict(bundle).seeds)
    instance = _call_supported(factory, kwargs)
    if implementation.implementation_kind == "strategy":
        if not isinstance(instance, DecisionStrategy):
            raise ValueError("Managed strategy factory must return DecisionStrategy; host adapters are trusted_local only")
        return instance, {"strategy_id": instance.strategy_id, "decision_scope": instance.decision_scope,
                          "required_lookback": instance.required_lookback}
    if not isinstance(instance, RiskManager):
        raise ValueError("Managed risk factory must return RiskManager")
    return instance, {"implementation_version_id": implementation.implementation_version_id,
                      "history_requirements": [requirement_payload(item) for item in instance.history_requirements()]}


def main() -> None:
    """Dispatch JSON-only requests; never deserialize executable host objects."""
    incoming, outgoing = sys.stdin.buffer, sys.stdout
    instance = None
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
                elif request["operation"] == "decide" and isinstance(instance, DecisionStrategy):
                    result = instance.decide(windows.decode(request["context"]))
                    if not isinstance(result, DecisionResult):
                        raise ValueError("Managed strategy must return DecisionResult")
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
