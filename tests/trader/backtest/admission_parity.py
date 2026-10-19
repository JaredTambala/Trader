"""Bounded before/after economic oracle for gathered admission.

Subject: Affordable unchanged-semantics replay, two decision scopes and two fill policies.
Level: Paired source-revision qualification helper.
Collaborators: Actual runner, deterministic retained bars and per-case SQL evidence.
Guarantees: Exact selected economic results and semantic event rows, excluding only
wall-clock duration and new policy/admission metadata. This helper is run from each revision.
Non-goals: Performance measurement, changed admission outcomes or venue equivalence.
"""

from dataclasses import asdict
import json
import hashlib
import subprocess
import trader.backtest.core as replay_core
from pathlib import Path
import tempfile

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_risk_history_replay import _run
from trader.backtest import RecordedOpenPolicy
from trader_standard.risk import NoOpRiskManager


def collect():
    """Return exact economic/semantic evidence for a small affordable campaign."""
    results = {}
    with tempfile.TemporaryDirectory(prefix="trader-admission-parity-") as directory:
        for scope in ("per_symbol", "universe_snapshot"):
            for delayed in (False, True):
                key = f"{scope}-{'delayed' if delayed else 'immediate'}"
                store = DuckDBEventStore(str(Path(directory) / f"{key}.duckdb"))
                try:
                    result = _run(store, NoOpRiskManager(), scope=scope,
                                  policy=RecordedOpenPolicy("full_minute_delay") if delayed else None)
                    fields = ("total_runs", "success_runs", "failed_runs", "positions", "realized_pnl",
                              "total_fees", "total_slippage", "equity_curve", "trades", "strategy_performance")
                    values = asdict(result)
                    economics = {field: values[field] for field in fields}
                    queries = {
                        "orders": "SELECT client_order_id,symbol,side,qty,status,rejection_reason,created_at FROM order_events ORDER BY created_at,client_order_id,status",
                        "fills": "SELECT client_order_id,fill_qty,fill_price,raw_fill_price,fee_amount,slippage_amount,fill_ts FROM fill_events ORDER BY fill_ts,client_order_id",
                        "decisions": "SELECT client_order_id,manager_id,manager_position,outcome,before_qty,after_qty,reason_code FROM risk_decisions ORDER BY client_order_id,manager_position",
                    }
                    results[key] = {"economics": economics,
                                    "events": {name: store.connection().execute(sql).fetchall() for name, sql in queries.items()}}
                finally:
                    store.close()
    return results


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "--compare":
        baseline = json.loads(Path(sys.argv[2]).read_text())
        candidate = json.loads(Path(sys.argv[3]).read_text())
        equal = {key: value == candidate["cases"].get(key) for key, value in baseline["cases"].items()}
        report = {"exact_economic_and_semantic_parity": all(equal.values()), "cases": equal,
                  "baseline": sys.argv[2], "candidate": sys.argv[3],
                  "excluded": ["wall-clock duration", "new admission and policy provenance"]}
        Path(sys.argv[4]).write_text(json.dumps(report, sort_keys=True, indent=2))
        if not all(equal.values()):
            raise SystemExit("economic parity failed")
        raise SystemExit(0)
    source = Path(replay_core.__file__).resolve()
    repository = source.parents[3]
    manifest = {str(path.relative_to(repository)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((repository / "src").rglob("*.py"))}
    report = {"source": {"root": str(repository), "revision": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repository, text=True).strip(),
        "python_sha256": manifest, "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "cases": collect()}
    Path(sys.argv[1]).write_text(json.dumps(report, default=str, sort_keys=True, indent=2))
