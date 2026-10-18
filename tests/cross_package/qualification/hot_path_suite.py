"""Serial paired hot-path campaign against explicit reference and candidate trees.

Run only on the guarded disposable PG_TEST_* profile, with no concurrent tests or
benchmarks. Every sample is retained; a failed or noisy campaign is not a pass.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

from hot_path_evidence import BASELINE, BUDGETS, paired_report


def source_manifest(root):
    """Pin source content rather than assume an editable checkout equals HEAD."""
    files = sorted((root / "src").rglob("*.py"))
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def run_sample(root, output, workload, count=None):
    """Run one real sample to completion before starting its partner."""
    script = Path(__file__).with_name("hot_path_campaign.py").resolve()
    operation = {"phase": "signals", "history": "history"}.get(workload, "run")
    command = [sys.executable, str(script), operation, "--output", str(output)]
    if operation == "run":
        command += ["--workload", workload]
    if count is not None:
        command += ["--count", str(count)]
    env = {**os.environ, "PYTHONPATH": str(root / "src") + os.pathsep + str(root),
           "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    print(json.dumps({"started": str(output), "utc": datetime.now(timezone.utc).isoformat()}), flush=True)
    completed = subprocess.run(command, env=env, capture_output=True, text=True)
    output.with_suffix(".stderr").write_text(completed.stderr)
    if completed.returncode:
        raise RuntimeError(f"Sample failed ({completed.returncode}); inspect {output.with_suffix('.stderr')}")
    print(completed.stdout.strip(), flush=True)
    return json.loads(output.read_text())


def main():
    """Warm both implementations, alternate pair order and retain machine-readable verdicts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workloads", nargs="+", default=["phase", "managed", "universe", "signals", "history", "orders"],
                        choices=["phase", "managed", "universe", "signals", "history", "orders"])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = args.output / "manifest.json"
    if manifest.exists():
        raise ValueError("Use a new output directory; retained samples must not be overwritten")
    roots = {"reference": args.reference_root.resolve(), "candidate": args.candidate_root.resolve()}
    manifests = {name: source_manifest(root) for name, root in roots.items()}
    manifest.write_text(json.dumps({"baseline_commit": BASELINE, "budgets": BUDGETS,
        "source_files": manifests, "harness_files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(__file__).parent.glob("hot_path*.py"))},
        "workloads": args.workloads, "order": "reference/candidate then candidate/reference, alternating",
        "time_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n")
    reports = {}
    for workload in args.workloads:
        for name, root in roots.items():
            # Compute/history commands have their own measured-size warmup.
            if workload not in {"phase", "history"}:
                run_sample(root, args.output / f"{workload}-{name}-warmup.json", workload, 1000)
        samples = {name: [] for name in roots}
        for index in range(BUDGETS["repetitions"]):
            order = list(roots) if index % 2 == 0 else list(reversed(roots))
            for name in order:
                if source_manifest(roots[name]) != manifests[name]:
                    raise AssertionError("Source tree changed during retained measurement")
                samples[name].append(run_sample(roots[name],
                    args.output / f"{workload}-{name}-{index + 1}.json", workload))
        if workload == "history":
            old, new = samples["reference"], samples["candidate"]
            for before, after in zip(old, new, strict=True):
                assert [s["evidence"] for s in before["samples"]] == [s["evidence"] for s in after["samples"]]
            reports[workload] = {"status": "baseline_recorded", "reference_samples": old,
                                 "candidate_samples": new, "performance_claim": "none"}
        else:
            reports[workload] = paired_report(samples["reference"], samples["candidate"], signal_phase=workload == "phase")
        (args.output / "summary.json").write_text(json.dumps(reports, indent=2) + "\n")
        print(json.dumps({"workload": workload, "status": reports[workload]["status"]}), flush=True)
    if any(r["status"] not in {"pass", "baseline_recorded"} for r in reports.values()):
        raise SystemExit("Campaign did not establish all performance budgets; inspect retained summary")


if __name__ == "__main__":
    main()
