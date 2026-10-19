"""Indicative complete-run measurement of the installed managed worker protocol.

Run this module with either baseline or candidate ``src`` first on PYTHONPATH.
Each sample owns a fresh guarded PostgreSQL schema and reopens committed evidence
in a separate interpreter. It does not replace controlled release qualification.
"""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from trader.event_store import PostgresEventStore
from trader_logging import LogConfig, RuntimeLogger
from trader.operational import operational_logging
from trader_research.experiments.diagnostics import research_logging

from .campaign import WORKLOADS, imports
from .insertion_evidence import order_insertion_evidence
from .workload import run_trial

MODULE = "tests.trader_research.experiments.transport_profile.production"


class Phase:
    """Provide the workload's admission/replay phase marker without instrumentation."""

    phase = "admission"


def sample(workload_name: str, count: int, output: Path) -> None:
    """Retain complete wall time and exact fresh-process economic evidence."""
    test_dsn, environment, reopen, snapshot, start, json_value = imports()
    from support.postgres_verification import assert_verification_database, load_test_settings

    assert_verification_database(load_test_settings(required=True))
    workload = WORKLOADS[workload_name]
    data = snapshot(count, workload["symbols"])
    schema = "hot_path_" + uuid4().hex
    with psycopg.connect(test_dsn(), autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    events = PostgresEventStore(dsn=test_dsn(schema))
    settings = environment(events.connection())
    output.parent.mkdir(parents=True, exist_ok=True)
    wall = perf_counter()
    try:
        with output.with_suffix(".jsonl").open("w") as log:
            sink = RuntimeLogger("qualification.production_transport", LogConfig("INFO", "json"), log)
            with research_logging(sink), operational_logging(sink):
                result, pinned = run_trial(events, test_dsn(schema), data, workload["lookback"], Phase())
                events.record_event("metrics_snapshots", {"ts": start, "run_id": "hot_path_run",
                    "session_id": "hot_path_run", "cycle_id": None, "payload": json.dumps(result)})
                events.close()
        execution_seconds = perf_counter() - wall
        # Reopen in the same selected source tree, but a fresh interpreter.
        import subprocess
        import sys
        command = [sys.executable, "-m", MODULE, "reopen", "--schema", schema]
        completed = subprocess.run(command, capture_output=True, text=True, check=True)
        evidence = json.loads(completed.stdout)
        full_seconds = perf_counter() - wall
        if evidence["decisions"] != count or evidence["failed_runs"]:
            raise AssertionError("Requested managed replay did not complete")
        report = {**evidence, "full_seconds": full_seconds, "execution_seconds": execution_seconds,
            "readback_seconds": full_seconds - execution_seconds, "input_digest": data.snapshot_id,
            "workload": workload_name, "count": count, "window": workload["lookback"],
            "symbols": len(workload["symbols"]), "schema": schema, "environment": settings,
            "pinned_environment": pinned, "classification": "Indicative admitted Python and PostgreSQL development sample"}
        output.write_text(json.dumps(report, indent=2, default=json_value) + "\n")
        print(json.dumps({key: report[key] for key in ("workload", "count", "full_seconds", "economics_sha256")}))
    finally:
        events.close()


def normalized_risk_tables(dsn: str) -> dict[str, object]:
    """Normalize only source-bound risk identities while preserving their links."""
    from hot_path_evidence import encoded, fingerprint_rows

    with psycopg.connect(dsn, row_factory=dict_row) as connection:
        compositions = connection.execute("SELECT * FROM risk_compositions ORDER BY risk_composition_record_id").fetchall()
        if len(compositions) != 1 or compositions[0]["manager_count"] != 1:
            raise AssertionError("Expected one admitted risk composition")
        composition = compositions[0]
        managers = composition["managers"]
        if len(managers) != 1:
            raise AssertionError("Expected one admitted risk manager")
        manager_id = managers[0]["manager_id"]
        fingerprint = composition["composition_fingerprint"]
        normalized_composition = {**composition, "risk_composition_record_id": "riskcomp:0",
            "composition_fingerprint": "composition:0",
            "managers": [{**managers[0], "manager_id": "manager:0"}]}
        decisions = connection.execute("SELECT * FROM risk_decisions ORDER BY risk_decision_id").fetchall()
        if any(row["manager_id"] != manager_id or row["composition_fingerprint"] != fingerprint
               for row in decisions):
            raise AssertionError("Risk decision source references differ from the admitted composition")
        normalized_decisions = [{**row, "manager_id": "manager:0", "composition_fingerprint": "composition:0"}
            for row in decisions]
    return {"risk_compositions": fingerprint_rows("risk_compositions", [normalized_composition]),
        "risk_decisions": fingerprint_rows("risk_decisions", normalized_decisions),
        "normalized_fields_sha256": hashlib.sha256(encoded({"manager_id": manager_id,
            "composition_fingerprint": fingerprint,
            "risk_composition_record_id": composition["risk_composition_record_id"]})).hexdigest()}


def compare(before_path: Path, after_path: Path) -> dict[str, object]:
    """Require exact economics and ordered evidence except verified source IDs."""
    from hot_path_campaign import test_dsn

    before, after = (json.loads(path.read_text()) for path in (before_path, after_path))
    if (before["workload"], before["count"]) != (after["workload"], after["count"]):
        raise AssertionError("Compared workload shapes differ")
    for sample_report in (before, after):
        if not sample_report["reopened"] or sample_report["failed_runs"]:
            raise AssertionError("Managed run did not complete and reopen")
    for field in ("input_digest", "decisions", "economics_sha256"):
        if before[field] != after[field]:
            raise AssertionError("Economic mismatch: " + field)
    if before["provenance"]["intent_sha256"] != after["provenance"]["intent_sha256"]:
        raise AssertionError("Admitted researcher intent differs")
    source_bound = {"risk_compositions", "risk_decisions"}
    if any(before["tables"][table] != after["tables"][table]
           for table in before["tables"] if table not in source_bound | {"order_events"}):
        raise AssertionError("Source-independent ordered evidence differs")
    # Retain the original ctid fingerprints, but verify actual insertion order.
    # Heap free-space reuse must not be mistaken for a different event sequence.
    order_evidence = [order_insertion_evidence(test_dsn(report["schema"])) for report in (before, after)]
    if any(row["count"] != report["tables"]["order_events"]["count"]
           for row, report in zip(order_evidence, (before, after), strict=True)):
        raise AssertionError("Order evidence count changed since fresh-process reopen")
    if order_evidence[0] != order_evidence[1]:
        raise AssertionError("Order insertion sequence or facts differ")
    normalized = [normalized_risk_tables(test_dsn(report["schema"])) for report in (before, after)]
    if any(normalized[0][table] != normalized[1][table] for table in source_bound):
        raise AssertionError("Risk decisions differ after source identity normalization")
    return {"exact_parity": True, "order_insertion_evidence": order_evidence[0],
        "normalized_source_bound_tables": sorted(source_bound),
        "normalized_source_identity_digests": [row["normalized_fields_sha256"] for row in normalized],
        "baseline_seconds": before["full_seconds"], "candidate_seconds": after["full_seconds"],
        "paired_improvement": 1 - after["full_seconds"] / before["full_seconds"],
        "workload": before["workload"], "count": before["count"]}


def main() -> None:
    """Run one sample or inspect its committed evidence in a fresh process."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("sample", "reopen", "compare"))
    parser.add_argument("--workload", choices=WORKLOADS, default="universe")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--schema")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    if args.operation == "reopen":
        _, _, reopen, _, _, _ = imports()
        print(json.dumps(reopen(args.schema)))
    elif args.operation == "compare":
        if args.before is None or args.after is None:
            parser.error("compare requires --before and --after")
        imports()
        print(json.dumps(compare(args.before, args.after), indent=2))
    else:
        if args.output is None or args.count <= 0:
            parser.error("sample requires --output and a positive --count")
        sample(args.workload, args.count, args.output)


if __name__ == "__main__":
    main()
