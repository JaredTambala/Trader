"""Run and reopen the public custom-Python authoring journey on retained test data.

This is an executable learning example, not a scientific E1 campaign. It creates
an isolated retained schema; it never loads providers or submits broker orders.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader_logging import RuntimeLogger, resolve_config
from trader_research.experiments.diagnostics import research_logging, emit
from trader.backtest.recent_bars import InMemoryRecentBarReader
from trader.config import build_config
from trader.operational import operational_logging
from trader.event_store import BufferedEventStore, PostgresEventStore
from trader.event_store.evidence.postgres import PostgresGroupSink
from trader.backtest import BacktestCompletion, require_backtest_completion
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.market_data.queries.domain import BarRecord
from trader.portfolio import PortfolioState
from trader.risk import RiskContext
from trader.signals import Bar
from trader.strategies import materialize_strategy_context
from trader_research.data import bind_retained_equity_snapshot, build_replay_data_identity
from trader_research.experiments import (
    create_strategy_specification, validate_strategy_specification,
    create_risk_stack_specification, validate_risk_stack_specification,
    create_backtest_specification, validate_backtest_specification,
    run_backtest_specification, get_backtest_results,
)
from trader_research.experiments.implementations import (
    BehaviorCase, PythonSourceBundle, capture_python_environment, submit_python_revision,
    load_passed_implementation,
)
from trader_research.foundation import json_payload_hash
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

START = datetime(2026, 1, 5, 15, tzinfo=timezone.utc)
SOURCES = Path(__file__).with_name("python_research")
ORDER = {"symbol": "DEMO", "side": "buy", "qty": 4, "order_type": "market"}


def require(result, key):
    """Stop with the public service's actionable error rather than forge evidence."""
    if not result.ok:
        raise ValueError(f"{result.operation}: {result.errors}")
    return result.data[key]


def submit_revision(store, kind, value, expected, previous=None):
    """Capture editor-visible code and a declared helper edit into an immutable bundle."""
    strategy = kind == "strategy"
    source = (SOURCES / ("strategy.py" if strategy else "risk.py")).read_text()
    rule = f"{'threshold' if strategy else 'cap'} = {value}\n"
    reader = InMemoryRecentBarReader(bars_by_symbol={"DEMO": [
        Bar(START-timedelta(minutes=1), 100, 100, 100, 100, 100, None, None)
    ]}, asset_class="stocks", timeframe="1Min")
    context = materialize_strategy_context(decision_ts=START, symbols=["DEMO"],
        asset_class="stocks", timeframe="1Min", lookback=1, reader=reader,
        account=PortfolioState({}, 1000)) if strategy else RiskContext({}, (), {"DEMO": 100}, "admission", "case", START)
    return submit_python_revision(name="Tutorial entry" if strategy else "Tutorial cap",
        version=str(value), implementation_kind=kind,
        bundle=PythonSourceBundle({"idea": source, "rules": rule}, "idea", capture_python_environment(), {"research": 7}),
        factory_name="build_strategy" if strategy else "build_risk_manager",
        parameter_schema={"type": "object", "properties": {"qty": {"type": "number", "minimum": 0.01, "maximum": 1000, "default": 4}},
                          "required": ["qty"]} if strategy else None,
        behavior_cases=[BehaviorCase("first decision", context, expected, () if strategy else (ORDER,))],
        previous_implementation_ref=previous, artifact_store=store)


def retain_inputs(connection):
    """Retain four explicitly synthetic observations, including one warmup bar."""
    records = tuple(BarRecord("DEMO", "1Min", START+timedelta(minutes=i),
        101+i, 101+i, 101+i, 101+i, 100, 1, 101+i, "controlled_tutorial") for i in (-1, 0, 1, 2))
    snapshot = EquitySnapshot(EquitySnapshotSource(
        provider="controlled_tutorial", endpoint="https://example.test/controlled-bars", feed="synthetic",
        adjustment="raw", timestamp_convention="interval_start", extracted_at=START,
        security_ids=(("DEMO", "synthetic-demo"),), identity_observed_at=START,
        symbol_mapping_asof="2026-01-05", corporate_action_policy="synthetic; no actions"),
        "1Min", records[0].ts, records[-1].ts, records)
    snapshots = PostgresEquitySnapshotStore(connection)
    snapshots.install_schema()
    snapshots.save(snapshot)
    manifest = {"dataset_id": "tutorial", "symbols": ["DEMO"], "asset_class": "stocks",
        "timeframe": "1Min", "time_range": {"start": START.isoformat(), "end": records[-1].ts.isoformat()},
        "total_rows": 3, "complete": True, "source_filter": None,
        "replay_data_identity": build_replay_data_identity(records[1:], provider="controlled_tutorial",
            source_policy="observed", asset_class="stocks", symbols=("DEMO",), timeframe="1Min", inspected_at=START).to_dict()}
    return snapshots, bind_retained_equity_snapshot(manifest, snapshot)


def execute_trial(store, events, snapshots, manifest, strategy, risk, run_id):
    """Use the same public specification and execution services as ordinary research."""
    strategy_spec = require(create_strategy_specification(
        implementation_validation_ref=strategy["validation_id"], parameters={}, artifact_store=store), "strategy_specification")
    strategy_check = require(validate_strategy_specification(
        strategy_specification_id=strategy_spec["strategy_specification_id"], artifact_store=store), "strategy_specification_validation_report")
    risk_spec = require(create_risk_stack_specification(risk_managers=[{
        "implementation_validation_ref": risk["validation_id"], "parameters": {}}], artifact_store=store), "risk_stack_specification")
    risk_check = require(validate_risk_stack_specification(
        risk_stack_specification_id=risk_spec["risk_stack_specification_id"], artifact_store=store), "risk_stack_specification_validation_report")
    quality = {key: manifest[key] for key in ("symbols", "asset_class", "timeframe", "time_range", "complete")}
    spec = require(create_backtest_specification(
        strategy_specification_validation_ref=strategy_check["validation_id"],
        risk_stack_specification_validation_ref=risk_check["validation_id"],
        dataset_manifest=manifest, data_quality_report=quality, initial_cash=1000,
        assumptions={"fees": {"fixed_per_order": 1}, "slippage": {"bps": 10},
            "recorded_open_policy": {"convention": "full_minute_delay", "delay_intervals": 1}},
        log_cycle_details=True, artifact_store=store), "backtest_specification")
    validation = require(validate_backtest_specification(
        backtest_specification_id=spec["backtest_specification_id"], artifact_store=store), "backtest_specification_validation_report")
    config = build_config({"broker": {"type": "noop"}, "market_data": {"source": "noop"}})
    return require(run_backtest_specification(event_store=events, config=config,
        backtest_specification_validation_ref=validation["validation_id"], artifact_store=store,
        snapshot_store=snapshots, run_id=run_id), "backtest_run")


def run_journey(dsn, *, buffered=False):
    """Retain failed/fixed authoring, four actual trials and independently checkable receipts."""
    schema = "python_journey_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    scoped_dsn = make_conninfo(dsn, options=f"-c search_path={schema}")
    store = PostgresResearchArtifactStore(dsn=scoped_dsn)
    events = PostgresEventStore(dsn=scoped_dsn)
    if buffered:
        events = BufferedEventStore(events, writer_factory=lambda stream, owner: PostgresGroupSink(
            lambda: PostgresEventStore(dsn=scoped_dsn), stream, owner))
    try:
        with psycopg.connect(scoped_dsn, autocommit=True) as connection:
            snapshots, manifest = retain_inputs(connection)
            failed = submit_revision(store, "strategy", 99, (ORDER,))
            if failed.ok:
                raise AssertionError("Deliberate incorrect expectation unexpectedly passed")
            emit("research.expected_rejection", "Tutorial incorrect expectation rejected as intended",
                 expected_rejection=True)
            parent = failed.data["implementation_version"]["implementation_version_id"]
            entry = require(submit_revision(store, "strategy", 101, (ORDER,), parent), "implementation_validation_report")
            no_entry = require(submit_revision(store, "strategy", 99, ()), "implementation_validation_report")
            cap = require(submit_revision(store, "risk_manager", 2, ({**ORDER, "qty": 2},)), "implementation_validation_report")
            tight = require(submit_revision(store, "risk_manager", 1, ({**ORDER, "qty": 1},)), "implementation_validation_report")
            runs = {}
            for label, strategy, risk in (("base", entry, cap), ("repeat", entry, cap),
                                         ("entry_edit", no_entry, cap), ("risk_edit", entry, tight)):
                runs[label] = execute_trial(store, events, snapshots, manifest, strategy, risk, f"{schema}_{label}")
            return {"schema": schema, "data_snapshot_id": manifest["equity_snapshot_id"],
                "failed_validation_id": failed.data["implementation_validation_report"]["validation_id"],
                "strategy_validation_id": entry["validation_id"], "risk_validation_id": cap["validation_id"],
                "runs": {label: {"run_id": run["run_id"], "sha256": json_payload_hash(run),
                    "result": run["bundle"]["result"]} for label, run in runs.items()}}
    finally:
        events.close()
        store.close()


def reopen(dsn, receipt):
    """Resolve canonical retained results and identities without executing researcher code."""
    schema = receipt["schema"]
    if not isinstance(schema, str) or not schema.startswith("python_journey_") or not schema.replace("_", "").isalnum():
        raise ValueError("Invalid tutorial schema")
    store = PostgresResearchArtifactStore(dsn=make_conninfo(dsn, options=f"-c search_path={schema}"), ensure_schema=False)
    events = PostgresEventStore(dsn=make_conninfo(dsn, options=f"-c search_path={schema}"))
    try:
        load_passed_implementation(store, receipt["strategy_validation_id"], expected_kind="strategy")
        load_passed_implementation(store, receipt["risk_validation_id"], expected_kind="risk_manager")
        try:
            load_passed_implementation(store, receipt["failed_validation_id"], expected_kind="strategy")
        except ValueError:
            pass
        else:
            raise AssertionError("Failed revision became admitted")
        for row in receipt["runs"].values():
            run = require(get_backtest_results(run_id=row["run_id"], artifact_store=store), "backtest_run")
            require_backtest_completion(events, row["run_id"],
                BacktestCompletion.from_dict(run["bundle"]["result"]["completion"]))
            if json_payload_hash(run) != row["sha256"]:
                raise AssertionError("Retained run identity changed")
        return {"status": "reopened", "schema": schema, "run_ids": [r["run_id"] for r in receipt["runs"].values()]}
    finally:
        events.close()
        store.close()


def main():
    """Accept credentials from an environment variable and keep them out of the receipt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn-env", default="TRADER_RESEARCH_DSN")
    parser.add_argument("--output", type=Path, default=Path("python-journey.json"))
    parser.add_argument("--reopen", type=Path)
    parser.add_argument("--buffered", action="store_true", help="Use the ordered PostgreSQL evidence writer")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
    parser.add_argument("--log-format", choices=["human", "json"])
    args = parser.parse_args()
    sink = RuntimeLogger("trader_research.journey", resolve_config(level=args.log_level, format=args.log_format))
    with research_logging(sink), operational_logging(sink):
        try:
            dsn = os.environ[args.dsn_env]
            if args.reopen:
                print(json.dumps(reopen(dsn, json.loads(args.reopen.read_text())), indent=2))
            else:
                receipt = run_journey(dsn, buffered=args.buffered)
                args.output.write_text(json.dumps(receipt, indent=2)+"\n")
                print(json.dumps({"receipt": str(args.output), "schema": receipt["schema"],
                                  "run_ids": [r["run_id"] for r in receipt["runs"].values()]}, indent=2))
        except Exception:
            emit("research.journey.failed", "Research journey failed; inspect configured inputs and preceding phase",
                 level="ERROR", error_code="journey_failed")
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
