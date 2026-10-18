"""Run a frozen real-Postgres hot-path workload or independently reopen its evidence.

Launch this file with the selected checkout first on PYTHONPATH. Only the harness
is shared between checkouts; imported Trader sources belong to the selected tree.
Credentials come exclusively from the explicit PG_TEST_* environment profile.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from time import perf_counter, process_time
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from hot_path_evidence import (BASELINE, BUDGETS, TABLES, WORKLOADS, encoded,
                               fingerprint_rows, json_value, result_economics)
from hot_path_instrumentation import measure_phases
from hot_path_workloads import START, TimedConnection, managed_trial, runner, snapshot
from trader.backtest import serialize_backtest_result
from trader.event_store import PostgresEventStore
from trader_logging import LogConfig, RuntimeLogger


def test_dsn(schema=None):
    """Require an explicit disposable database and never derive production credentials."""
    names = {"host": "HOST", "port": "PORT", "dbname": "DB", "user": "USER", "password": "PASSWORD"}
    values = {k: os.environ["PG_TEST_" + v] for k, v in names.items()}
    if not values["dbname"].endswith(("_test", "_testing")):
        raise ValueError("Hot-path qualification requires a disposable test database")
    if schema:
        if not schema.startswith("hot_path_") or not schema.replace("_", "").isalnum():
            raise ValueError("Not a campaign-owned schema")
        values["options"] = f"-c search_path={schema}"
    return make_conninfo(**values)


def reopen(schema):
    """Hash actual committed rows from a new process without running a strategy."""
    tables = {}
    identities = {}
    with psycopg.connect(test_dsn(schema), row_factory=dict_row) as connection:
        if connection.execute("SELECT status FROM runs WHERE run_id='hot_path_run'").fetchone()["status"] != "success":
            raise AssertionError("Durable run is not completed")
        for table in TABLES:
            columns = connection.execute("""SELECT a.attname FROM pg_index i
                JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=ANY(i.indkey)
                WHERE i.indrelid=%s::regclass AND i.indisprimary ORDER BY a.attnum""", (table,)).fetchall()
            order = [sql.Identifier(row["attname"]) for row in columns]
            if table in {"order_events", "portfolio_snapshots"}:
                order = []  # Random surrogate IDs are normalized in append order.
            # Primary keys preserve event sequence where the producer uses identities;
            # stable logical IDs otherwise make ordering reproducible across fresh schemas.
            query = sql.SQL("SELECT * FROM {} ORDER BY {}").format(
                sql.Identifier(table), sql.SQL(",").join(order) if order else sql.SQL("ctid"))
            with connection.cursor(name="evidence_" + table) as cursor:
                cursor.execute(query)
                tables[table] = fingerprint_rows(table, cursor, identities)
        result = connection.execute("SELECT payload FROM metrics_snapshots ORDER BY ts DESC LIMIT 1").fetchone()["payload"]
        provenance = managed_provenance(connection, schema)
    if isinstance(result, str):
        result = json.loads(result)
    economics = result_economics(result)
    return {"reopened": True, "failed_runs": result["failed_runs"], "decisions": result["total_runs"],
            "economics_sha256": hashlib.sha256(encoded(economics)).hexdigest(), "tables": tables,
            "provenance": provenance}


def managed_provenance(connection, schema):
    """Revalidate admitted sources and compare intent separately from changed runtime code.

    Bundle and admission identities deliberately change with Trader code. Retain
    those identities, verify their content, and compare researcher source, seeds,
    parameters, dependency versions and admission evidence exactly instead.
    """
    exists = connection.execute("SELECT to_regclass('research_implementation_validations') AS name").fetchone()
    if exists["name"] is None:
        return {"intent_sha256": None, "admissions": []}
    from trader_research.experiments.implementations import PythonSourceBundle, load_passed_implementation
    from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
    artifacts = PostgresResearchArtifactStore(dsn=test_dsn(schema))
    intents, admissions = [], []
    try:
        reports = connection.execute("SELECT payload FROM research_implementation_validations ORDER BY payload->>'implementation_kind'").fetchall()
        for row in reports:
            report = row["payload"]
            implementation, checked = load_passed_implementation(artifacts, report["validation_id"],
                expected_kind=report["implementation_kind"])
            payload = implementation.to_dict()
            bundle = PythonSourceBundle.from_dict(payload["runtime_requirements"]["python_bundle"])
            bundle.verify_environment()
            document = bundle.to_dict()
            admissions.append({"implementation_id": implementation.implementation_version_id,
                "validation_id": checked["validation_id"], "bundle_id": document["bundle_id"],
                "environment_digest": document["environment_digest"],
                "trader_code_digest": document["environment"]["trader_code_digest"]})
            # Explicit identity exclusions only, after canonical loaders verify them.
            del payload["implementation_version_id"]
            del document["bundle_id"], document["environment_digest"], document["environment"]["trader_code_digest"]
            payload["runtime_requirements"]["python_bundle"] = document
            admission = {k: v for k, v in checked.items() if k not in {"implementation_version_id", "validation_id"}}
            intents.append({"implementation": payload, "validation": admission})
    finally:
        artifacts.close()
    if len(admissions) != 2:
        raise AssertionError("Managed workload requires both admitted strategy and risk code")
    return {"intent_sha256": hashlib.sha256(encoded(intents)).hexdigest(), "admissions": admissions}


def environment(connection):
    """Capture reproducibility settings without recording DSNs or passwords."""
    import trader
    return {"python": sys.version, "platform": platform.platform(), "cpu_count": os.cpu_count(),
        "cpu_model": next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                           if line.startswith("model name")), "unknown"),
        "source": str(Path(trader.__file__).resolve()),
        "native_threads": {k: os.getenv(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")},
        "postgres": {key: connection.execute(sql.SQL("SHOW {}").format(sql.Identifier(key))).fetchone()[0]
                     for key in ("server_version", "synchronous_commit", "fsync", "shared_buffers")}}


def execute(args):
    """Measure a complete replay through persistence, drain and fresh-process readback."""
    setup_start = perf_counter()
    schema = "hot_path_" + uuid4().hex
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    symbols = ("DEMO", "OTHER") if args.workload == "universe" else ("DEMO",)
    data = snapshot(args.count or WORKLOADS[args.workload], symbols)
    with psycopg.connect(test_dsn(), autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    events = PostgresEventStore(dsn=test_dsn(schema))
    settings = environment(events.connection())
    measurement = TimedConnection(events.connection())
    events._connection = measurement
    cycles = []
    phases = Counter()
    import trader.backtest.core as core
    import trader_standard.strategies.policy_driven as policies
    original_cycle, original_signals = core.run_cycle, policies.compute_signal_map

    def timed_cycle(*a, **kw):
        start = perf_counter()
        try:
            return original_cycle(*a, **kw)
        finally:
            cycles.append(perf_counter() - start)

    def timed_signals(*a, **kw):
        start = perf_counter()
        try:
            return original_signals(*a, **kw)
        finally:
            phases["signal_and_evidence"] += perf_counter() - start

    core.run_cycle, policies.compute_signal_map = timed_cycle, timed_signals
    setup_seconds = perf_counter() - setup_start
    wall_start, cpu_start = perf_counter(), process_time()
    try:
        with measure_phases() as (phase_seconds, phase_calls), output.with_suffix(".jsonl").open("w") as log:
            sink = RuntimeLogger("qualification.hot_path", LogConfig("INFO", "json"), log)
            if args.workload == "managed":
                from trader_research.experiments.diagnostics import research_logging
                with research_logging(sink):
                    result = managed_trial(events, test_dsn(schema), data)
            else:
                result = serialize_backtest_result(runner(events, data, args.workload).run(runtime_logger=sink))
            events.record_event("metrics_snapshots", {"ts": START, "run_id": "hot_path_run",
                "session_id": "hot_path_run", "cycle_id": None, "payload": json.dumps(result)})
            drain_start = perf_counter()
            events.close()
            drain = perf_counter() - drain_start
        execution_seconds = perf_counter() - wall_start
        completed = subprocess.run([sys.executable, str(Path(__file__).resolve()), "reopen", "--schema", schema],
            capture_output=True, text=True, check=True, env=os.environ.copy())
        evidence = json.loads(completed.stdout)
        if evidence["decisions"] != (args.count or WORKLOADS[args.workload]):
            raise AssertionError("Workload did not execute the requested number of decisions")
        if args.workload in {"orders", "universe"}:
            expected_orders = ((evidence["decisions"] + 9) // 10) * len(symbols)
            if evidence["tables"]["fill_events"]["count"] != expected_orders:
                raise AssertionError("Order-bearing workload did not retain every expected fill")
        full_seconds = perf_counter() - wall_start
        cycles.sort()
        report = {**evidence, "input_digest": data.snapshot_id, "workload": args.workload,
            "full_seconds": full_seconds, "execution_seconds": execution_seconds,
            "reported_duration_seconds": result["duration_seconds"],
            "setup_seconds": setup_seconds, "inclusive_phase_seconds": dict(phase_seconds),
            "phase_calls": dict(phase_calls),
            "readback_seconds": full_seconds - execution_seconds, "drain_seconds": drain,
            "cpu_seconds": process_time() - cpu_start, "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "children_max_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "children_cpu_seconds": resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime,
            "cycle_p50_seconds": cycles[len(cycles)//2] if cycles else None,
            "cycle_p95_seconds": cycles[min(len(cycles)-1, int(len(cycles)*.95))] if cycles else None,
            "signal_phase_seconds": phases["signal_and_evidence"], "sql_counts": dict(measurement.counts),
            "sql_seconds": dict(measurement.seconds), "environment": settings,
            "baseline_commit": BASELINE, "budgets": BUDGETS, "schema": schema,
            "writer": {"mode": "synchronous", "queue_bytes": 0, "queue_lag_seconds": 0, "enqueue_seconds": 0,
                       "commit_wait": "included in synchronous SQL write time (autocommit)"},
            "classification": "synthetic engineering workload; not a scientific E1 result"}
        output.write_text(json.dumps(report, indent=2, default=json_value) + "\n")
        print(json.dumps({k: report[k] for k in ("workload", "decisions", "full_seconds", "economics_sha256")}), flush=True)
    finally:
        core.run_cycle, policies.compute_signal_map = original_cycle, original_signals
        events.close()
        # Keep the owned schema for independent investigation/reopen. It is never
        # shared with another run or silently recycled between benchmark samples.


def main():
    """Select a workload or read-only reopen operation using explicit arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("run", "reopen", "signals", "history"))
    parser.add_argument("--workload", choices=tuple(WORKLOADS), default="orders")
    parser.add_argument("--count", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--schema")
    args = parser.parse_args()
    if args.operation != "signals":
        from support.postgres_verification import assert_verification_database, load_test_settings
        assert_verification_database(load_test_settings(required=True))
    if args.operation == "reopen":
        print(json.dumps(reopen(args.schema)))
    elif args.operation == "run":
        execute(args)
    else:
        from hot_path_phases import signal_phase, history_phase
        report = signal_phase(args.count or 10_000) if args.operation == "signals" else history_phase(
            test_dsn(), "hot_path_history_" + uuid4().hex)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, default=json_value) + "\n")
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
