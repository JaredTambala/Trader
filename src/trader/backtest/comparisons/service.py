"""Run real matched accounts, validate their retained scope and persist the comparison."""

from collections.abc import Callable, Sequence
import hashlib
import json

from trader.event_store import EventStore
from trader.risk import RiskManager
from ..accounts import publish_daily_account_series
from ..core import BacktestRunner
from ..export_payloads import serialize_backtest_result
from .models import AccountPolicyCase, MatchedAccountSetup


def _record(value):
    return json.loads(value) if isinstance(value, str) else dict(value)


def _identity(payload: dict[str, object]) -> str:
    return "matched-accounts:"+hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                                       allow_nan=False).encode()).hexdigest()


def _retained_constraints(event_store: EventStore, run_id: str, setup: MatchedAccountSetup, role: str):
    connection = event_store.connection()
    plans = [_record(row[0]) for row in connection.execute(
        "SELECT plan FROM rebalance_plans WHERE run_id=%s ORDER BY decision_at", [run_id]).fetchall()]
    if not plans:
        raise ValueError("Matched policy must retain complete mandate-assessed target plans")
    models, violations = {}, set()
    for plan in plans:
        assessment = plan.get("mandate_assessment")
        if not assessment or assessment["mandate"] != setup.mandate.to_dict():
            raise ValueError("Matched policy's retained mandate differs from the common constraint")
        models[plan["decision_at"]] = assessment["inputs"]
        violations.update(v for v in assessment["violations"] if not v.startswith("blocked_target:"))
        if role == "cash" and any(t["desired_qty"] != 0 for t in plan["targets"]):
            raise ValueError("Cash baseline emitted a nonzero security target")
    risks = {row[0] for row in connection.execute(
        "SELECT composition_fingerprint FROM risk_compositions WHERE run_id=%s", [run_id]).fetchall()}
    if len(risks) != 1:
        raise ValueError("Matched account must retain one complete risk composition")
    outcomes = [dict(zip(("outcome", "evidence"), (outcome, _record(evidence)))) for outcome, evidence in
                connection.execute("SELECT outcome,evidence FROM rebalance_executions WHERE run_id=%s "
                                   "ORDER BY execution_at,cycle_id", [run_id]).fetchall()]
    return {"models": models, "risk_fingerprint": next(iter(risks)), "mandate_violations": sorted(violations),
            "plans": plans, "executions": outcomes}


def _paired_returns(reference, candidate):
    first = reference["daily_account"]
    second = candidate["daily_account"]
    def rows(series):
        return series["observations"]+([series["terminal_stub"]] if series["terminal_stub"] else [])
    by_time = {row["timestamp"]: row for row in rows(second)}
    paired = []
    for row in rows(first):
        other = by_time.get(row["timestamp"])
        comparable = (reference["admissible"] and candidate["admissible"] and other is not None
                      and row["net_return"] is not None and other["net_return"] is not None
                      and row["return_start"] == other["return_start"])
        paired.append({"timestamp": row["timestamp"], "comparable": comparable,
                       "reference_net_return": row["net_return"],
                       "baseline_net_return": other["net_return"] if other else None,
                       "difference": row["net_return"]-other["net_return"] if comparable else None})
    return paired


def run_matched_accounts(*, setup: MatchedAccountSetup, cases: Sequence[AccountPolicyCase],
                         risk_factory: Callable[[], RiskManager], event_store: EventStore) -> dict[str, object]:
    """Execute each policy through the canonical runner and retain real streams.

    Comparable scope, risk composition and per-decision exposure models must be
    equal. Infeasible target mandates retain their evidence but cannot produce
    comparative excess returns. No frictionless synthetic benchmark is used.
    If execution or matching fails, completed runs remain auditable; no successful
    comparison artifact is published. Fresh factories prevent policy-state reuse.
    """
    cases = tuple(cases)
    if (len(cases) < 2 or len({case.name for case in cases}) != len(cases)
            or sum(case.role == "reference" for case in cases) != 1):
        raise ValueError("Matched comparison needs unique cases and exactly one reference")
    if not event_store.supports_admitted_events(("matched_account_comparisons",)):
        raise ValueError("Matched account evidence requires atomic retention")
    strategies = [case.strategy_factory(setup.mandate) for case in cases]
    risks = [risk_factory() for _ in cases]
    if len({id(s) for s in strategies}) != len(cases) or len({id(r) for r in risks}) != len(cases):
        raise ValueError("Construct a fresh strategy and risk manager for every policy")
    for strategy in strategies:
        info = strategy.strategy_info
        if info is None or info.parameters.get("mandate") != setup.mandate.to_dict():
            raise ValueError("Matched strategies must declare the common portfolio mandate")
    outputs = []
    expected = None
    for case, strategy, risk in zip(cases, strategies, risks):
        result = BacktestRunner(setup.config, setup.spec, strategy=strategy, risk_manager=risk,
            event_store=event_store, data_snapshot=setup.snapshot,
            symbols=[symbol for symbol, _ in setup.snapshot.source.security_ids], asset_class="stocks",
            initial_cash=setup.initial_cash, initial_positions=setup.initial_positions, assumptions=setup.assumptions,
            execution_policy=setup.execution_policy, cash_financing=setup.financing,
            terminal_position_policy=setup.terminal_policy, rebalance_execution_policy="complete_basket",
            account_actions=setup.account_actions, short_borrow_policy=setup.short_borrow_policy).run()
        constraints = _retained_constraints(event_store, result.run_id, setup, case.role)
        scope = {"fingerprint": result.review_scope.scope_fingerprint, "models": constraints["models"],
                 "risk_fingerprint": constraints["risk_fingerprint"]}
        if expected is None:
            expected = scope
        elif scope != expected:
            raise ValueError("Counterfactual data/window/cost/funding/risk/exposure scope differs")
        daily = publish_daily_account_series(event_store=event_store, run_id=result.run_id, snapshot=setup.snapshot,
                                              calendar=setup.calendar, policy=setup.daily_policy)
        outputs.append({"name": case.name, "role": case.role, "run_id": result.run_id,
                        "admissible": not constraints["mandate_violations"], "constraints": constraints,
                        "daily_account": daily, "result": serialize_backtest_result(result)})
    reference = next(row for row in outputs if row["role"] == "reference")
    comparisons = [{"reference": reference["name"], "baseline": row["name"],
                    "paired_returns": _paired_returns(reference, row)} for row in outputs if row is not reference]
    payload = {"schema_version": 1, "classification": "matched_economic_policy_replays",
               "scope": expected, "mandate": setup.mandate.to_dict(), "cases": outputs, "comparisons": comparisons,
               "limitations": ["Roles are supplied policies, not estimated causal controls.",
                               "Recorded opens and conditional borrow assumptions do not prove venue deployability."]}
    identity = _identity(payload)
    with event_store.transaction():
        event_store.record_event("matched_account_comparisons", {"comparison_id": identity,
            "payload": json.dumps(payload, sort_keys=True, allow_nan=False)})
    return {"comparison_id": identity, **payload}


def load_matched_accounts(*, comparison_id: str, event_store: EventStore) -> dict[str, object]:
    """Reopen actual retained counterfactual streams and verify their complete content identity."""
    row = event_store.connection().execute("SELECT payload FROM matched_account_comparisons WHERE comparison_id=%s",
                                            [comparison_id]).fetchone()
    if row is None:
        raise ValueError("Matched account comparison not found")
    payload = _record(row[0])
    if _identity(payload) != comparison_id:
        raise ValueError("Matched account comparison identity or content differs")
    return {"comparison_id": comparison_id, **payload}
