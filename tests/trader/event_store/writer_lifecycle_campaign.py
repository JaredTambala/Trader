"""Measure bounded writer admission plus final drain against a selected checkout.

This development benchmark owns a unique schema in an explicit PG_TEST_* database.
It qualifies writer overhead/evidence parity, not full replay or research release speed.
Run this file with the selected checkout's src and root first on PYTHONPATH.
"""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from statistics import median
from time import perf_counter
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.event_store import BufferedEventStore, NoOpEventStore, PostgresEventStore
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.event_store.test_evidence_groups_postgres import _group


def measure(*, bounded: bool, count: int) -> dict:
    """Measure real commits under backpressure and independently reopen every group digest."""
    names = {"host": "HOST", "port": "PORT", "dbname": "DB", "user": "USER", "password": "PASSWORD"}
    values = {name: os.environ["PG_TEST_" + suffix] for name, suffix in names.items()}
    if not values["dbname"].endswith(("_test", "_testing")):
        raise ValueError("Writer measurement requires an explicit disposable test database")
    schema = "writer_lifecycle_" + uuid4().hex
    dsn = make_conninfo(**values, options=f"-c search_path={schema}")
    policy = {}
    if bounded:
        from trader.event_store.evidence import WriterLimits
        policy["limits"] = WriterLimits(max_bytes=8192, max_group_bytes=2048, max_batch_bytes=8192)
    with psycopg.connect(**values, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        store = None
        try:
            store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner:
                                       PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), stream, owner),
                                       max_queue_size=8, max_batch_size=4, **policy)
            now = datetime(2026, 1, 1, tzinfo=timezone.utc)
            store.record_run_session_start("run", "backtest", now)
            store.flush()  # Exclude schema/startup from steady-state producer measurement.
            latencies = []
            started = perf_counter()
            for index in range(count):
                admission = perf_counter()
                with store.group():
                    for write in _group(cash=1000 - index).writes:
                        payload = write.thaw()
                        for key in ("client_order_id", "order_event_id", "fill_event_id", "snapshot_id"):
                            if key in payload:
                                payload[key] += str(index)
                        store.record_event(write.event_type, payload)
                latencies.append(perf_counter() - admission)
            store.record_run_session_finish("run", "backtest", now, now, "success", None)
            producer = perf_counter() - started
            draining = perf_counter()
            store.close()
            drain = perf_counter() - draining
            elapsed = perf_counter() - started
            health = asdict(store.health()) if bounded else None
            if health:
                del health["stream_id"]
            # Reopen on a new connection; committed evidence must match across versions.
            with psycopg.connect(dsn) as reopened:
                digest_rows = reopened.execute("SELECT sequence, digest FROM evidence_groups ORDER BY sequence").fetchall()
                tables = {table: reopened.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]
                          for table in ("order_events", "fill_events", "position_snapshots", "portfolio_snapshots")}
                assert set(tables.values()) == {count}
                assert len(digest_rows) == count + 2
                assert reopened.execute("SELECT status FROM runs").fetchone() == ("success",)
                server_version = reopened.info.server_version
            return {"bounded": bounded, "groups": count, "producer_seconds": producer, "final_drain_seconds": drain,
                    "elapsed_seconds": elapsed, "admission_p50_seconds": median(latencies),
                    "admission_p95_seconds": sorted(latencies)[int(len(latencies) * .95)],
                    "health": health, "tables": tables,
                    "ledger_sha256": sha256(json.dumps(digest_rows).encode()).hexdigest(),
                    "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "python": platform.python_version(), "platform": platform.platform(),
                    "postgres_version": server_version}
        finally:
            if store is not None:
                store.close()
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def paired_campaign(baseline: Path, output: Path, *, count: int, baseline_label: str) -> None:
    """Run one warmup then five alternating pairs, retaining raw results and source fingerprints."""
    root = Path(__file__).resolve().parents[3]
    output.mkdir(parents=True, exist_ok=True)
    for pair in range(6):
        for candidate in ([False, True] if pair % 2 == 0 else [True, False]):
            tree = root if candidate else baseline.resolve()
            label = "candidate" if candidate else "baseline"
            target = output / f"{'warmup' if pair == 0 else 'pair-' + str(pair)}-{label}.json"
            env = {**os.environ, "PYTHONPATH": f"{tree / 'src'}:{tree}"}
            command = [sys.executable, str(Path(__file__).resolve()), "--groups", str(count), "--output", str(target)]
            if candidate:
                command.append("--bounded")
            subprocess.run(command, cwd=tree, env=env, check=True, timeout=60,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            result = json.loads(target.read_text())
            print(pair, label, round(result["elapsed_seconds"], 4), flush=True)
    results = {label: [json.loads((output / f"pair-{pair}-{label}.json").read_text()) for pair in range(1, 6)]
               for label in ("baseline", "candidate")}
    digests = {row["ledger_sha256"] for records in results.values() for row in records}
    if len(digests) != 1:
        raise AssertionError("Candidate persisted evidence differs from baseline")
    keys = ("elapsed_seconds", "producer_seconds", "final_drain_seconds", "admission_p50_seconds",
            "admission_p95_seconds", "max_rss_kib")
    changes = [100 * (candidate["elapsed_seconds"] / previous["elapsed_seconds"] - 1)
               for previous, candidate in zip(results["baseline"], results["candidate"])]
    paths = sorted({*root.glob("src/trader/event_store/evidence/*.py"),
                    *(root / "src/trader/event_store" / name for name in ("buffered.py", "factory.py", "factory_config.py", "postgres.py")),
                    root / "src/trader/config/core.py", root / "src/trader/operational.py", Path(__file__).resolve()})
    summary = {"baseline_commit": baseline_label, "pairs": 5, "groups_per_trial": count,
               "max_queue_size": 8, "max_batch_size": 4, "identical_ledger_digest": digests.pop(),
               "candidate_source_sha256": {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest() for path in paths},
               "measurements": {label: {key: median(row[key] for row in records) for key in keys}
                                for label, records in results.items()},
               "paired_elapsed_change_percent": changes, "median_paired_elapsed_change_percent": median(changes)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary["measurements"], indent=2))
    print("Median paired elapsed change:", summary["median_paired_elapsed_change_percent"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bounded", action="store_true")
    parser.add_argument("--groups", type=int, default=500)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline-root", type=Path)
    parser.add_argument("--baseline-label", default="unspecified")
    args = parser.parse_args()
    if args.groups <= 0:
        parser.error("groups must be positive")
    if args.baseline_root:
        paired_campaign(args.baseline_root, args.output.resolve(), count=args.groups, baseline_label=args.baseline_label)
    else:
        result = measure(bounded=args.bounded, count=args.groups)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
