"""Instrumented worker used only in a separately pinned qualification source tree.

The production initializer, codecs, user interfaces and Bubblewrap launcher are
real. This loop adds timing metadata and an experimental window-delta decoder.
Both compared variants run this exact source and pinned environment.
"""

import contextlib
import json
import resource
import sys
from time import perf_counter, process_time

from trader.risk import RiskManager
from trader.strategies import DecisionResult, DecisionStrategy
from trader_research.experiments.implementations.isolation.codec import decision_context, risk_context, json_default
from trader_research.experiments.implementations.isolation.worker import _initialize, MAX_FRAME_BYTES
from trader_research.experiments.implementations.isolation.profile_protocol import WindowDecoder


def main():
    """Measure actual JSON, context, callback and reply costs within the namespace."""
    incoming, outgoing = sys.stdin.buffer, sys.stdout
    instance = None
    decoder = WindowDecoder()
    previous_encode = 0.0
    while True:
        raw = incoming.readline(MAX_FRAME_BYTES + 1)
        if not raw or len(raw) > MAX_FRAME_BYTES or not raw.endswith(b"\n"):
            return
        wall, cpu = perf_counter(), process_time()
        try:
            started = perf_counter()
            request = json.loads(raw)
            decode = perf_counter() - started
            context_seconds = compute = 0.0
            with contextlib.redirect_stdout(sys.stderr):
                if request["operation"] == "initialize" and instance is None:
                    instance, value = _initialize(request)
                elif request["operation"] == "profile":
                    value = {}
                elif request["operation"] == "decide" and isinstance(instance, DecisionStrategy):
                    started = perf_counter()
                    payload = request["context"]
                    context = decoder.decode(payload) if "window_delta" in payload else decision_context(payload)
                    context_seconds = perf_counter() - started
                    started = perf_counter()
                    result = instance.decide(context)
                    compute = perf_counter() - started
                    if not isinstance(result, DecisionResult):
                        raise ValueError("Managed strategy must return DecisionResult")
                    value = result.to_dict()
                elif request["operation"] == "risk" and isinstance(instance, RiskManager):
                    started = perf_counter()
                    context = risk_context(request["context"])
                    context_seconds = perf_counter() - started
                    started = perf_counter()
                    approved, rejected = instance.evaluate(request["orders"], context)
                    compute = perf_counter() - started
                    value = {"approved": list(approved), "rejected": list(rejected)}
                else:
                    raise ValueError("Invalid qualification worker operation")
            profile = {"decode_seconds": decode, "context_seconds": context_seconds,
                       "compute_seconds": compute, "cpu_seconds": process_time() - cpu,
                       "wall_seconds": perf_counter() - wall, "previous_encode_seconds": previous_encode,
                       "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
            reply = {"ok": True, "value": {"result": value, "profile": profile}}
            started = perf_counter()
            encoded = json.dumps(reply, default=json_default, allow_nan=False)
            previous_encode = perf_counter() - started
            if len(encoded.encode()) > MAX_FRAME_BYTES:
                raise ValueError("Managed worker output exceeds frame limit")
        except Exception as exc:
            code = "memory_limit" if isinstance(exc, MemoryError) else "user_exception"
            encoded = json.dumps({"ok": False, "value": {"code": code, "message": f"{type(exc).__name__}: {exc}"[:1024]}})
        outgoing.write(encoded + "\n")
        outgoing.flush()


if __name__ == "__main__":
    main()
