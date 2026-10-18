"""Frozen PostgreSQL batching benchmark with independent protocol and row evidence.

Run from the selected checkout using PYTHONPATH=<checkout>/src:<checkout>.
Owns only a unique schema in an explicitly configured disposable PG_TEST_* database.
Timings exclude setup and protocol tracing, but include actual COMMIT acknowledgments.
"""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from tempfile import TemporaryFile
from time import perf_counter
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.event_store import BufferedEventStore, NoOpEventStore, PostgresEventStore
from trader.event_store.evidence import EvidenceGroup, FrozenWrite, WriterLimits
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.event_store.test_evidence_groups_postgres import _group

GROUPS = 256
BATCH_SIZES = (8, 32)
TABLES = ("order_events", "fill_events", "position_snapshots", "portfolio_snapshots")


def groups(prefix, count=GROUPS):
    """Freeze four ordered domain operations with identical IDs and economic timestamps in both versions."""
    result = []
    for index in range(count):
        writes = []
        for source in _group(cash=1000 - index).writes:
            payload = source.thaw()
            payload["run_id"] = prefix
            for key in ("client_order_id", "order_event_id", "fill_event_id", "snapshot_id"):
                if key in payload:
                    payload[key] = f"{prefix}-{payload[key]}-{index}"
            writes.append(FrozenWrite.freeze(source.event_type, payload))
        result.append(EvidenceGroup(prefix, index + 1, tuple(writes)))
    return tuple(result)


def percentile(values):
    """Return the frozen nearest-rank-style p95 convention used by this campaign."""
    return sorted(values)[min(len(values) - 1, int(len(values) * .95))]


def sample(batch_size, trace_output=None):
    """Measure drain and admission separately, then trace an untimed batch and reopen full rows."""
    from trader.event_store.evidence import postgres as implementation
    source_path = Path(implementation.__file__).resolve()
    expected_source = Path(os.environ["PYTHONPATH"].split(os.pathsep)[0]).resolve()
    assert source_path.is_relative_to(expected_source), "Imported writer is not from the selected checkout"
    names = {"host": "HOST", "port": "PORT", "dbname": "DB", "user": "USER", "password": "PASSWORD"}
    values = {key: os.environ["PG_TEST_" + value] for key, value in names.items()}
    if not values["dbname"].endswith(("_test", "_testing")):
        raise ValueError("Require a disposable PG_TEST database")
    schema = "writer_batch_" + uuid4().hex
    dsn = make_conninfo(**values, options=f"-c search_path={schema}")
    with psycopg.connect(**values, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            started = perf_counter()
            sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "direct", "owner")
            startup = perf_counter() - started
            direct = groups("direct")
            commits = []
            started = perf_counter()
            try:
                for offset in range(0, GROUPS, batch_size):
                    before = perf_counter()
                    sink.commit(direct[offset:offset + batch_size])
                    commits.append(perf_counter() - before)
                sink.close()
                drain = perf_counter() - started
            finally:
                sink.close()
            queued = groups("queued")
            store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner:
                PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), stream, owner), max_batch_size=batch_size,
                max_queue_size=64, limits=WriterLimits(max_bytes=1048576, max_group_bytes=8192, max_batch_bytes=262144))
            store.flush()
            latencies = []
            started = perf_counter()
            try:
                for group in queued:
                    before = perf_counter()
                    with store.group():
                        for write in group.writes:
                            store.record_event(write.event_type, write.thaw())
                    latencies.append(perf_counter() - before)
                producer = perf_counter() - started
                before = perf_counter()
                store.close()
                final_drain = perf_counter() - before
                total = perf_counter() - started
                health = asdict(store.health())
                del health["stream_id"]
            finally:
                store.close()
            with psycopg.connect(dsn) as fresh:
                rows = {table: [row[0] for row in fresh.execute(sql.SQL("SELECT to_jsonb(t) FROM {} t ORDER BY ctid")
                                                            .format(sql.Identifier(table)))] for table in TABLES}
                assert all(len(items) == GROUPS * 2 for items in rows.values())
                ledger = fresh.execute("SELECT sequence, digest, event_count FROM evidence_groups ORDER BY digest, sequence").fetchall()
                assert len(ledger) == GROUPS * 2
                assert fresh.execute("SELECT count(*) FROM evidence_streams WHERE committed_sequence=%s", (GROUPS,)).fetchone() == (2,)
                assert fresh.execute("SELECT count(*) FROM fill_events f LEFT JOIN order_events o USING(client_order_id) WHERE o.client_order_id IS NULL").fetchone() == (0,)
                synchronous_commit = fresh.execute("SHOW synchronous_commit").fetchone()[0]
                server_version = fresh.info.server_version
                durability = {name: fresh.execute(sql.SQL("SHOW {}").format(sql.Identifier(name))).fetchone()[0]
                              for name in ("fsync", "full_page_writes")}
                assert synchronous_commit == "on"
            # Count protocol boundaries in a separate, untimed real batch. This is
            # not a count of execute() calls, TCP packets or inferred wall-clock waits.
            trace_store = PostgresEventStore(dsn=dsn)
            trace_sink = PostgresGroupSink(lambda: trace_store, "trace", "owner")
            try:
                with TemporaryFile(mode="w+b") as trace:
                    trace_store.connection().pgconn.trace(trace.fileno())
                    trace_sink.commit(groups("trace", batch_size))
                    trace_store.connection().pgconn.untrace()
                    trace.seek(0)
                    raw_trace = trace.read()
                    if trace_output:
                        trace_output.write_bytes(raw_trace)
                    lines = raw_trace.decode().splitlines()
                    ready = sum("\tReadyForQuery\t" in line for line in lines)
                    sync = sum(line.endswith("\tSync") for line in lines)
                    queries = sum("\tQuery\t" in line and "\tF\t" in line for line in lines)
                    assert ready > 0
            finally:
                trace_sink.close()
            return {"groups": GROUPS, "batch_size": batch_size, "events_per_group": 4, "startup_seconds": startup,
                    "drain_seconds": drain, "commit_seconds": commits, "commit_p50_seconds": median(commits), "commit_p95_seconds": percentile(commits),
                    "producer_seconds": producer, "final_drain_seconds": final_drain, "total_seconds": total,
                    "admission_p50_seconds": median(latencies), "admission_p95_seconds": percentile(latencies),
                    "protocol_ready_boundaries": ready, "protocol_sync_messages": sync, "protocol_simple_queries": queries,
                    "round_trips_per_1000_events": ready * 1000 / (batch_size * 4), "health": health,
                    "rows_sha256": sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                    "ledger_sha256": sha256(json.dumps(ledger).encode()).hexdigest(), "synchronous_commit": synchronous_commit,
                    "python": platform.python_version(), "platform": platform.platform(), "psycopg": psycopg.__version__,
                    "libpq": psycopg.pq.version(), "postgres_version": server_version, "durability": durability,
                    "writer_source": str(source_path), "protocol_trace_sha256": sha256(raw_trace).hexdigest(),
                    "cpu_count": os.cpu_count(), "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "native_threads": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def campaign(baseline, output):
    """Run serial warmups and five alternating pairs; enforce frozen performance and parity gates."""
    root = Path(__file__).resolve().parents[3]
    output.mkdir(parents=True, exist_ok=True)
    for size in BATCH_SIZES:
        for pair in range(6):
            for label in (("baseline", "candidate") if pair % 2 == 0 else ("candidate", "baseline")):
                tree = baseline.resolve() if label == "baseline" else root
                target = output / f"batch-{size}-pair-{pair}-{label}.json"
                command = [sys.executable, str(Path(__file__).resolve()), "--batch-size", str(size), "--output", str(target)]
                if pair == 0:
                    command.extend(["--trace-output", str(target.with_suffix(".trace"))])
                subprocess.run(command,
                               cwd=tree, env={**os.environ, "PYTHONPATH": f"{tree}/src:{tree}"}, check=True, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                result = json.loads(target.read_text())
                print(size, pair, label, round(result["drain_seconds"], 4), flush=True)
    results = {}
    for size in BATCH_SIZES:
        samples = {label: [json.loads((output / f"batch-{size}-pair-{pair}-{label}.json").read_text()) for pair in range(1, 6)]
                   for label in ("baseline", "candidate")}
        for field in ("rows_sha256", "ledger_sha256"):
            assert len({row[field] for items in samples.values() for row in items}) == 1, field
        metrics = ("drain_seconds", "total_seconds", "producer_seconds", "final_drain_seconds", "startup_seconds",
                   "commit_p50_seconds", "commit_p95_seconds", "admission_p50_seconds", "admission_p95_seconds",
                   "round_trips_per_1000_events")
        medians = {label: {key: median(row[key] for row in rows) for key in metrics} for label, rows in samples.items()}
        before, after = medians["baseline"], medians["candidate"]
        gates = {"round_trips": after["round_trips_per_1000_events"] <= before["round_trips_per_1000_events"] * .2,
                 "drain": after["drain_seconds"] <= before["drain_seconds"] * .8,
                 "total": after["total_seconds"] <= before["total_seconds"] * 1.05,
                 "admission_p95": after["admission_p95_seconds"] <= max(.025, before["admission_p95_seconds"] * 1.1),
                 "commit_p95": after["commit_p95_seconds"] <= max(.05, before["commit_p95_seconds"] * 1.1)}
        results[size] = {"medians": medians, "gates": gates, "rows_sha256": samples["candidate"][0]["rows_sha256"],
                         "ledger_sha256": samples["candidate"][0]["ledger_sha256"]}
    sources = [*root.glob("src/trader/event_store/evidence/*.py"), root / "src/trader/config/core.py", root / "src/trader/event_store/postgres.py", Path(__file__).resolve()]
    summary = {"source_sha256": {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest() for path in sources},
               "baseline": "d9de235245adaad477b20f5b4b42afd4a5650ea3", "pairs": 5, "groups": GROUPS, "results": results}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    assert all(all(row["gates"].values()) for row in results.values()), "Frozen batching gate failed"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-root", type=Path)
    parser.add_argument("--trace-output", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, choices=BATCH_SIZES, default=32)
    args = parser.parse_args()
    if args.baseline_root:
        campaign(args.baseline_root, args.output.resolve())
    else:
        args.output.write_text(json.dumps(sample(args.batch_size, args.trace_output), indent=2) + "\n")
