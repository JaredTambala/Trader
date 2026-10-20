"""Host observations around real managed adapters; no production imports of this module."""

from collections import Counter
from contextlib import contextmanager
import json
from time import perf_counter
from unittest.mock import patch

from trader.strategies import StrategyOutput
from trader_research.experiments.implementations.isolation import adapters, process
from trader_research.experiments.implementations.isolation.codec import strategy_payload, json_default
from trader_research.experiments.implementations import strategy_adapter
from tests.trader_research.experiments.transport_profile.protocol import WindowEncoder


class Meter:
    """Keep startup, steady strategy/risk transport, and overlapping counters distinct."""

    def __init__(self, mode):
        self.mode = mode
        self.phase = "admission"
        self.samples = {}
        self.startups = []
        self.current = None

    def bucket(self, operation):
        """Select one operation and workflow phase without mixing admission into replay."""
        return self.samples.setdefault(self.phase + ":" + operation, Counter())

    @contextmanager
    def install(self):
        """Instrument actual host transport and select the qualification worker entrypoint."""
        original_init = process.ManagedProcess.__init__
        original_request = process.ManagedProcess.request
        original_close = process.ManagedProcess.close
        original_risk = adapters.risk_payload
        original_popen = process.subprocess.Popen
        original_context = strategy_adapter.materialize_strategy_context
        meter = self

        class JsonMeter:
            def dumps(self, value, **kwargs):
                start = perf_counter()
                result = json.dumps(value, **kwargs)
                if meter.current is not None:
                    meter.current["host_encode_seconds"] += perf_counter() - start
                    size = len(result.encode()) + 1
                    meter.current["request_bytes"] += size
                    meter.current["max_request_bytes"] = max(meter.current["max_request_bytes"], size)
                return result

            def loads(self, value):
                start = perf_counter()
                result = json.loads(value)
                if meter.current is not None:
                    meter.current["host_decode_seconds"] += perf_counter() - start
                    meter.current["reply_bytes"] += len(value)
                return result

        class OsMeter:
            def __getattr__(self, name):
                return getattr(original_os, name)

            def write(self, fd, value):
                start = perf_counter()
                count = original_os.write(fd, value)
                if meter.current is not None:
                    meter.current["pipe_write_seconds"] += perf_counter() - start
                    meter.current["pipe_bytes_written"] += count
                return count

            def read(self, fd, count):
                start = perf_counter()
                value = original_os.read(fd, count)
                if meter.current is not None:
                    meter.current["pipe_read_seconds"] += perf_counter() - start
                    meter.current["pipe_bytes_read"] += len(value)
                return value

        def launch(command, *args, **kwargs):
            command = list(command)
            command[-1] = command[-1].replace("isolation.worker import main", "isolation.profile_worker import main")
            return original_popen(command, *args, **kwargs)

        def start(worker, *args, **kwargs):
            before = perf_counter()
            original_init(worker, *args, **kwargs)
            worker._qualification_encoder = WindowEncoder()
            worker._qualification_profile_closed = False
            meter.startups.append({"phase": meter.phase, "seconds": perf_counter() - before})

        def request(worker, payload):
            bucket = meter.bucket(payload["operation"])
            previous = meter.current
            meter.current = bucket
            before = perf_counter()
            try:
                reply = original_request(worker, payload)
            finally:
                bucket["request_seconds"] += perf_counter() - before
                meter.current = previous
            bucket["calls"] += 1
            profile = reply["profile"]
            for key, value in profile.items():
                if key == "max_rss_kib":
                    bucket["worker_max_rss_kib"] = max(bucket["worker_max_rss_kib"], value)
                else:
                    bucket["worker_" + key] += value
            return reply["result"]

        def close(worker):
            if not getattr(worker, "_qualification_profile_closed", True):
                worker._qualification_profile_closed = True
                if not worker._closed and worker.failure is None:
                    worker.request({"operation": "profile"})
            return original_close(worker)

        def evaluate(strategy, context):
            bucket = meter.bucket("evaluate")
            before = perf_counter()
            if meter.mode == "delta":
                payload = strategy._worker._qualification_encoder.encode(context)
            else:
                payload = strategy_payload(context)
            bucket["payload_copy_seconds"] += perf_counter() - before
            bucket["bars_selected"] += sum(len(bars) for bars in context.windows.values())
            return StrategyOutput.from_dict(strategy._worker.request({"operation": "evaluate", "context": payload}))

        def risk(context):
            before = perf_counter()
            payload = original_risk(context)
            bucket = meter.bucket("risk")
            bucket["payload_copy_seconds"] += perf_counter() - before
            history = payload["history"]
            if history:
                count = len(history["active"]) + len(history["terminal"])
                if count > bucket["max_history_rows"]:
                    bucket["max_history_rows"] = count
                    bucket["max_history_bytes"] = len(json.dumps(history, default=json_default).encode())
            return payload

        def materialize(**kwargs):
            before = perf_counter()
            try:
                return original_context(**kwargs)
            finally:
                meter.bucket("evaluate")["host_materialization_seconds"] += perf_counter() - before

        original_os = process.os
        with patch.object(process, "os", OsMeter()), patch.object(process, "json", JsonMeter()), \
             patch.object(process.subprocess, "Popen", launch), \
             patch.object(process.ManagedProcess, "__init__", start), \
             patch.object(process.ManagedProcess, "request", request), \
             patch.object(process.ManagedProcess, "close", close), \
             patch.object(adapters.ManagedStrategyWorker, "evaluate", evaluate), \
             patch.object(strategy_adapter, "materialize_strategy_context", materialize), \
             patch.object(adapters, "risk_payload", risk):
            yield self

    def report(self):
        """Return disjoint transport estimate plus clearly labelled inclusive detail."""
        steady = [self.samples.get("replay:" + operation, Counter()) for operation in ("evaluate", "risk")]
        for row in self.samples.values():
            row["pipe_wait_scheduling_supervision_residual_seconds"] = max(0, row["request_seconds"]
                - row["host_encode_seconds"] - row["host_decode_seconds"] - row["worker_wall_seconds"]
                - row["pipe_read_seconds"] - row["pipe_write_seconds"])
        transport = sum(row["payload_copy_seconds"] + row["request_seconds"] - row["worker_compute_seconds"] for row in steady)
        return {"phases": self.samples, "cold_worker_startups": self.startups,
                "steady_transport_seconds": transport,
                "steady_user_compute_seconds": sum(row["worker_compute_seconds"] for row in steady),
                "interpretation": "Transport includes host copy/framing, worker decode/context, pipe wait, scheduling and supervision; detailed counters overlap. Worker previous-encode cost is returned by the next reply, including a final profile-only request."}
