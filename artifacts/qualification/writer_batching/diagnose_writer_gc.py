import gc
import json
from time import perf_counter
from tests.trader.event_store.writer_batch_campaign import sample, PostgresGroupSink

original = PostgresGroupSink.commit
stats, collections = [], []
active = None
started = None


def collect(phase, info):
    global started
    if phase == "start":
        started = perf_counter()
    elif active is not None:
        collections.append((active, info, perf_counter() - started))


def timed(self, groups):
    global active
    active = (self._stream_id, groups[0].sequence)
    start = perf_counter()
    try:
        return original(self, groups)
    finally:
        if self._stream_id == "direct":
            stats.append((groups[0].sequence, perf_counter() - start))
        active = None


gc.callbacks.append(collect)
PostgresGroupSink.commit = timed
sample(32)
print("COMMITS", json.dumps(stats))
print("GC", json.dumps(collections))
