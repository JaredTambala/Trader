"""Stage an explicitly instrumented runtime and compare real isolated transports.

Run with ``python -m tests.trader_research.experiments.transport_profile.campaign``.
Only the disposable PG_TEST_* database is used. Production source is never edited.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter, process_time
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[4]
MODULE = "tests.trader_research.experiments.transport_profile.campaign"
WORKLOADS = {"e1": {"symbols": ("DEMO",), "lookback": 32},
             "universe": {"symbols": tuple("ASSET" + str(i) for i in range(8)), "lookback": 256}}


def stage_runtime(destination):
    """Pin production source plus the two disclosed qualification-only worker files."""
    shutil.copytree(ROOT / "src", destination / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    package = destination / "src/trader_research/experiments/implementations/isolation"
    for source, target in (("worker.py", "profile_worker.py"), ("protocol.py", "profile_protocol.py")):
        shutil.copyfile(Path(__file__).with_name(source), package / target)
    return {str(path.relative_to(destination)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((destination / "src").rglob("*.py"))}


def imports():
    """Reuse the retained economic oracle and guarded database configuration."""
    sys.path.insert(0, str(ROOT / "tests/cross_package/qualification"))
    from hot_path_campaign import test_dsn, environment, reopen
    from hot_path_workloads import snapshot, START
    from hot_path_evidence import json_value
    return test_dsn, environment, reopen, snapshot, START, json_value


def sample(args):
    """Measure admission through actual canonical publication and fresh-process reopen."""
    import psycopg
    from psycopg import sql
    from trader.event_store import PostgresEventStore
    from trader_logging import LogConfig, RuntimeLogger
    from trader.operational import operational_logging
    from trader_research.experiments.diagnostics import research_logging
    from tests.trader_research.experiments.transport_profile.instrumentation import Meter
    from tests.trader_research.experiments.transport_profile.workload import run_trial
    test_dsn, environment, _, snapshot, start, json_value = imports()
    from support.postgres_verification import assert_verification_database, load_test_settings

    assert_verification_database(load_test_settings(required=True))
    workload = WORKLOADS[args.workload]
    data = snapshot(args.count, workload["symbols"])
    schema = "hot_path_" + uuid4().hex
    with psycopg.connect(test_dsn(), autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    events = PostgresEventStore(dsn=test_dsn(schema))
    settings = environment(events.connection())
    meter = Meter(args.mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    wall, cpu = perf_counter(), process_time()
    try:
        with args.output.with_suffix(".jsonl").open("w") as log:
            sink = RuntimeLogger("qualification.transport", LogConfig("INFO", "json"), log)
            with meter.install(), research_logging(sink), operational_logging(sink):
                result, pinned = run_trial(events, test_dsn(schema), data, workload["lookback"], meter)
                events.record_event("metrics_snapshots", {"ts": start, "run_id": "hot_path_run", "session_id": "hot_path_run",
                    "cycle_id": None, "payload": json.dumps(result)})
                events.close()
        execution_seconds = perf_counter() - wall
        command = [sys.executable, "-m", MODULE, "reopen", "--schema", schema]
        completed = subprocess.run(command, capture_output=True, text=True, check=True)
        evidence = json.loads(completed.stdout)
        full_seconds = perf_counter() - wall
        if evidence["decisions"] != args.count or evidence["failed_runs"]:
            raise AssertionError("Requested replay did not complete")
        report = {**evidence, **meter.report(), "full_seconds": full_seconds,
            "execution_seconds": execution_seconds, "readback_seconds": full_seconds - execution_seconds,
            "input_digest": data.snapshot_id, "workload": args.workload, "mode": args.mode, "count": args.count,
            "window": workload["lookback"], "symbols": len(workload["symbols"]), "schema": schema,
            "host_cpu_seconds": process_time() - cpu, "host_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "child_cpu_seconds": resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime,
            "child_max_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "environment": settings, "pinned_environment": pinned,
            "classification": "Synthetic admitted E1/multi-asset engineering profile; not scientific acceptance or release qualification"}
        args.output.write_text(json.dumps(report, indent=2, default=json_value) + "\n")
        print(json.dumps({key: report[key] for key in ("workload", "mode", "count", "full_seconds", "steady_transport_seconds")}))
    finally:
        events.close()


def compare(samples):
    """Apply the predeclared attribution and improvement gates with exact parity."""
    imports()
    from hot_path_evidence import assert_equivalent
    reports = {}
    for workload in WORKLOADS:
        full = [row for row in samples if row["workload"] == workload and row["mode"] == "full"]
        delta = [row for row in samples if row["workload"] == workload and row["mode"] == "delta"]
        for before, after in zip(full, delta, strict=True):
            assert_equivalent(before, after)
        fractions = [row["steady_transport_seconds"] / row["full_seconds"] for row in full]
        predicted = [(before["steady_transport_seconds"] - after["steady_transport_seconds"]) / before["full_seconds"]
                     for before, after in zip(full, delta, strict=True)]
        improvements = [1 - after["full_seconds"] / before["full_seconds"] for before, after in zip(full, delta, strict=True)]
        enough = len(full) >= 5
        gate = enough and median(fractions) >= .15 and median(predicted) >= .10 and median(improvements) >= .10
        reports[workload] = {"paired_runs": len(full), "parity": True, "transport_fraction": median(fractions),
            "predicted_full_run_improvement": median(predicted), "observed_full_run_improvement": median(improvements),
            "paired_improvements": improvements, "paired_spread": max(improvements) - min(improvements),
            "gate": "go" if gate and max(improvements) - min(improvements) <= .15 else "defer",
            "full_median_seconds": median(row["full_seconds"] for row in full),
            "delta_median_seconds": median(row["full_seconds"] for row in delta)}
    return reports


def campaign(args):
    """Run alternating pairs after excluded warmups, with immutable staged source."""
    if args.output.exists():
        raise ValueError("Use a fresh output directory; never overwrite retained evidence")
    args.output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="trader-transport-runtime-") as directory:
        staged = Path(directory)
        hashes = stage_runtime(staged)
        harness_paths = [*Path(__file__).parent.glob("*.py"),
            ROOT / "tests/trader_research/experiments/test_transport_profile.py",
            ROOT / "examples/python_research_journey.py",
            *(ROOT / "tests/cross_package/qualification" / name for name in
              ("hot_path_campaign.py", "hot_path_evidence.py", "hot_path_workloads.py"))]
        harness_hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(harness_paths)}
        manifest = {"source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "staged_sources": hashes, "harness_sources": harness_hashes,
            "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
            "count": args.count, "pairs": args.pairs,
            "thresholds": {"transport_fraction": .15, "predicted_full_run_improvement": .10,
                           "observed_full_run_improvement": .10, "max_paired_spread": .15},
            "runtime_instrumentation": ["isolation/profile_worker.py", "isolation/profile_protocol.py"],
            "workloads": WORKLOADS,
            "normalization": "Existing hot_path_evidence exact oracle; only documented wall times and identity surrogates. Both variants share source/environment/source-admission identities."}
        (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        env = {**os.environ, "PYTHONPATH": str(staged / "src") + ":" + str(ROOT),
               "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        subprocess.run([sys.executable, "-m", MODULE, "probe", "--output", str(args.output / "probes.json")], env=env, check=True)
        if args.operation == "check":
            return
        samples = []
        for workload in WORKLOADS:
            for repetition in range(-1, args.pairs):
                modes = ("full", "delta") if repetition % 2 == 0 else ("delta", "full")
                for mode in modes:
                    label = "warmup" if repetition < 0 else str(repetition)
                    output = args.output / f"{workload}-{label}-{mode}.json"
                    command = [sys.executable, "-m", MODULE, "sample", "--count", str(args.count),
                               "--workload", workload, "--mode", mode, "--output", str(output)]
                    subprocess.run(command, env=env, check=True)
                    if repetition >= 0:
                        samples.append(json.loads(output.read_text()))
        report = compare(samples)
        if any(hashlib.sha256((staged / path).read_bytes()).hexdigest() != digest for path, digest in hashes.items()):
            raise AssertionError("Staged runtime changed during measurement")
        if any(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest for path, digest in harness_hashes.items()):
            raise AssertionError("Qualification harness changed during measurement")
        (args.output / "decision.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))


def main():
    """Select campaign orchestration, one sample, or independent committed readback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("campaign", "sample", "reopen", "check", "probe"))
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--pairs", type=int, default=5)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workload", choices=WORKLOADS, default="e1")
    parser.add_argument("--mode", choices=("full", "delta"), default="full")
    parser.add_argument("--schema")
    args = parser.parse_args()
    if args.operation == "probe":
        from tests.trader_research.experiments.transport_profile.probes import run_probes
        args.output.write_text(json.dumps(run_probes(), indent=2) + "\n")
    elif args.operation == "reopen":
        _, _, reopen, _, _, _ = imports()
        print(json.dumps(reopen(args.schema)))
    elif args.operation == "sample":
        sample(args)
    else:
        campaign(args)


if __name__ == "__main__":
    main()
