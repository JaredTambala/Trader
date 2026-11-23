"""Freeze a controlled Python study and execute only its declared comparison.

This synthetic example qualifies protocol enforcement, not an E1 scientific
hypothesis. It creates an isolated retained PostgreSQL schema and no live orders.
"""

import argparse
from trader_logging import RuntimeLogger, resolve_config
from trader_research.experiments.diagnostics import research_logging, emit

from datetime import datetime, timezone
import json
import os
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader_research.governance import StudyDesign
from trader_research.experiments import freeze_study_protocol
from trader_research.experiments import (
    create_strategy_specification, validate_strategy_specification,
    create_risk_stack_specification, validate_risk_stack_specification,
    create_backtest_specification, validate_backtest_specification, run_backtest_specification,
)
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from examples.python_research_journey import require, submit_revision, retain_inputs, ORDER


def study_design(strategy_ref: str, risk_ref: str) -> StudyDesign:
    """Declare all choices explicitly; dates and proportions are editable research choices."""
    return StudyDesign.model_validate({
        "question": "Does the declared threshold produce the expected delayed order?",
        "primary": {"name": "threshold", "source_reference": "examples/python_research/strategy.py",
            "source_equation": "buy when first completed close < 101", "estimator_identity": "fixed threshold; no fit",
            "changed_component": "primary baseline", "strategy_validation_ref": strategy_ref, "risk_validation_ref": risk_ref},
        "alternatives": [], "comparison_budget": 1,
        "development": {"start": "2026-01-01T00:00:00Z", "end": "2026-06-30T23:59:59Z"},
        "validation": {"start": "2026-07-01T00:00:00Z", "end": "2026-08-31T23:59:59Z"},
        "final_evaluation": {"start": "2026-09-01T00:00:00Z", "end": "2026-12-31T23:59:59Z"},
        "proposed_split_fractions": [0.6, 0.2, 0.2],
        "split_rationale": "Illustrative proposed observation proportions, not measured calendar ratios or optima",
        "symbols": ["DEMO"], "timeframe": "1Min", "null_hypothesis": "No order generated",
        "main_statistic": "filled quantity", "decision_rule": "Engineering check passes only with quantity two",
        "execution_horizon": "Three decision minutes; inspect open position at final completed price",
        "execution_convention": "full_minute_delay", "delay_intervals": 1,
        "commission_per_order": 1, "slippage_bps": 10, "initial_cash": 1000,
        "fixed_components": {"risk": "cap at two shares", "sizing": "request four shares", "universe": "DEMO"},
        "comparison_kind": "signal", "amendment_policy": "Retain successor and reason; outcome-driven edits are new trials",
    })


def freeze_example(store):
    """Admit visible Python strategy/risk code and freeze their exact specification revisions."""
    entry = require(submit_revision(store, "strategy", 101, (ORDER,)), "implementation_validation_report")
    cap = require(submit_revision(store, "risk_manager", 2, ({**ORDER, "qty": 2},)), "implementation_validation_report")
    strategy = require(create_strategy_specification(implementation_validation_ref=entry["validation_id"],
        parameters={"qty": ORDER["qty"]}, artifact_store=store), "strategy_specification")
    strategy_check = require(validate_strategy_specification(strategy_specification_id=strategy["strategy_specification_id"],
        artifact_store=store), "strategy_specification_validation_report")
    risk = require(create_risk_stack_specification(risk_managers=[{"implementation_validation_ref": cap["validation_id"],
        "parameters": {}}], artifact_store=store), "risk_stack_specification")
    risk_check = require(validate_risk_stack_specification(risk_stack_specification_id=risk["risk_stack_specification_id"],
        artifact_store=store), "risk_stack_specification_validation_report")
    design = study_design(strategy_check["validation_id"], risk_check["validation_id"])
    return freeze_study_protocol(design=design, owner="human:researcher", artifact_store=store)["study_protocol"]


def run_example(dsn: str) -> dict:
    """Retain a frozen study, reject changed costs, and execute the allowed managed run."""
    schema = "frozen_study_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    scoped = make_conninfo(dsn, options=f"-c search_path={schema}")
    store = PostgresResearchArtifactStore(dsn=scoped)
    events = PostgresEventStore(dsn=scoped)
    try:
        protocol = freeze_example(store)  # Freeze before even retaining the example data.
        with psycopg.connect(scoped, autocommit=True) as connection:
            snapshots, manifest = retain_inputs(connection)
            variant = protocol["design"]["primary"]
            assumptions = {"study": {"protocol_id": protocol["protocol_id"], "variant": "threshold", "partition": "development"},
                "fees": {"fixed_per_order": 1}, "slippage": {"bps": 10},
                "recorded_open_policy": {"convention": "full_minute_delay", "delay_intervals": 1}}
            request = dict(strategy_specification_validation_ref=variant["strategy_validation_ref"],
                risk_stack_specification_validation_ref=variant["risk_validation_ref"], dataset_manifest=manifest,
                data_quality_report={key: manifest[key] for key in ("symbols", "asset_class", "timeframe", "time_range", "complete")},
                initial_cash=1000, artifact_store=store)
            rejected = create_backtest_specification(**request, assumptions={**assumptions, "slippage": {"bps": 0}})
            if rejected.ok:
                raise AssertionError("Changed frozen costs unexpectedly admitted")
            emit("research.expected_rejection", "Frozen cost change rejected as intended", expected_rejection=True)
            spec = require(create_backtest_specification(**request, assumptions=assumptions), "backtest_specification")
            validation = require(validate_backtest_specification(backtest_specification_id=spec["backtest_specification_id"],
                artifact_store=store), "backtest_specification_validation_report")
            run = require(run_backtest_specification(event_store=events,
                config=build_config({"broker": {"type": "noop"}, "market_data": {"source": "noop"}}),
                backtest_specification_validation_ref=validation["validation_id"], artifact_store=store,
                snapshot_store=snapshots, run_id=schema), "backtest_run")
            return {"schema": schema, "protocol": protocol, "run": run, "rejected_cost_change": rejected.errors,
                    "recorded_at": datetime.now(timezone.utc).isoformat()}
    finally:
        events.close()
        store.close()


def main():
    """Run with common stderr diagnostics and a machine-readable JSON stdout result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
    parser.add_argument("--log-format", choices=["human", "json"])
    args = parser.parse_args()
    sink = RuntimeLogger("trader_research.study", resolve_config(level=args.log_level, format=args.log_format))
    with research_logging(sink):
        try:
            print(json.dumps(run_example(os.environ["TRADER_RESEARCH_DSN"]), indent=2))
        except Exception:
            emit("research.journey.failed", "Research journey failed; inspect configured inputs and preceding phase",
                 level="ERROR", error_code="journey_failed")
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
