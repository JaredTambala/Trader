"""Risk-permitted targets on maintained strategy and recorded-open replay.

Subject: Original holdings requests, final target-risk evidence and executable deltas.
Level: Maintained strategy and real replay integration with independent numerical cases.
Collaborators: Supplied marks and targets, actual host, risk, broker and DuckDB evidence.
Guarantees: Veto, explicit signed clipping, complete recheck and reopen drive the same orders.
Non-goals: Broker submission, accounting for pending fills and execution scheduling.
"""

from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.portfolio import PortfolioState, Position
from trader.portfolio.targets import (
    ExposureInputs, ExposureRange, PortfolioMandate, RebalancePlan, TargetContribution, TargetRiskPolicy,
    apply_target_risk, net_rebalance_targets,
)
from trader.strategies import StrategyContext
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import TargetRebalanceStrategy
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import open_capture


def target_strategy(policy, *, gross=1.0, requested=200.0, exposure=None):
    """Create a strategy with an explicit signed target, broad factor limits and a 10% name cap."""
    def producer(context):
        if requested is None:
            return None
        return () if requested == 0 else (TargetContribution("allocator", "stock", requested, "fixture:allocation"),)

    wide = ExposureRange(-1.0, 1.0)
    mandate = PortfolioMandate("fixture:limits", gross, wide, 0.1, {"market": wide}, wide, timedelta(minutes=5))

    def model(context):
        return ExposureInputs(context.decision_at, context.decision_at, "fixture:marks",
                              {"SPY": 10.0}, {"SPY": "market"}, {"SPY": 1.0})

    return TargetRebalanceStrategy(provider_id="fixture:allocator", securities={"stock": "SPY"}, producer=producer,
                                   mandate=mandate, exposure_provider=exposure or model, target_risk_policy=policy)


def run_target_risk_case(store, policy, *, gross=1.0, opening_price=10.0):
    """Work a requested 200 shares from 60 held through actual deferred complete-basket admission."""
    snapshot = open_capture()
    bars = tuple(replace(bar, open=opening_price, close=10.0, high=max(opening_price, 10.0), low=10.0)
                 for bar in snapshot.bars)
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    return BacktestRunner(
        config, BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min"),
        strategy=target_strategy(policy, gross=gross), risk_manager=NoOpRiskManager(), event_store=store,
        data_snapshot=replace(snapshot, bars=bars), execution_policy=RecordedOpenPolicy("full_minute_delay", 1),
        rebalance_execution_policy="complete_basket", initial_cash=9400, initial_positions=[Position("SPY", 60, 10)],
    ).run()


def first_plan(connection):
    """Reopen the first retained requested and permitted book from either supported SQL test store."""
    payload = connection.execute("SELECT plan FROM rebalance_plans ORDER BY decision_at LIMIT 1").fetchone()[0]
    return RebalancePlan.from_dict(json.loads(payload) if isinstance(payload, str) else payload)


@pytest.mark.parametrize(("policy", "gross", "disposition", "qty"), [
    (TargetRiskPolicy.REJECT, 1.0, "vetoed", 0),
    (TargetRiskPolicy.CAP_PER_NAME, 1.0, "adjusted", 40),
    (TargetRiskPolicy.CAP_PER_NAME, 0.08, "vetoed", 0),
])
def test_reopened_target_sizes_deferred_orders_from_the_permitted_book(tmp_path, policy, gross, disposition, qty):
    """The same request trades zero, forty or zero shares under the three named risk conditions."""
    with closing(DuckDBEventStore(str(tmp_path / "target.duckdb"))) as store:
        run_target_risk_case(store, policy, gross=gross)
        connection = store.connection()
        plan = first_plan(connection)
        decision = plan.target_risk
        assert decision.disposition == disposition
        assert (decision.policy, decision.policy_revision) == (policy.value, 1)
        assert (plan.targets[0].current_qty, plan.targets[0].desired_qty) == (60, 200)
        assert (plan.contributions[0].desired_qty, plan.contributions[0].source_ref) == (200, "fixture:allocation")
        assert "name_limit:SPY" in decision.original_violations
        assert [t.desired_qty for t in decision.adjustments] == ([100] if policy == TargetRiskPolicy.CAP_PER_NAME else [])
        assert [o["qty"] for o in plan.orders()] == ([qty] if qty else [])
        assert connection.execute("SELECT fill_qty FROM fill_events").fetchall() == ([(qty,)] if qty else [])
        if qty:
            assert plan.permitted_targets[0].desired_qty == 100
            assert plan.orders()[0]["side"] == "buy"
            assert json.loads(plan.orders()[0]["decision_evidence"])["rebalance_plan_id"] == plan.plan_id
            assert connection.execute("SELECT outcome FROM rebalance_executions").fetchall() == [("filled",)]
            assert plan.mandate_assessment["violations"] == []
        else:
            assert plan.permitted_targets is None
            expected = "gross_limit" if gross == 0.08 else "name_limit:SPY"
            assert plan.mandate_assessment["violations"] == [expected]


def test_execution_price_rechecks_the_approved_book_without_resizing_again(tmp_path):
    """A higher recorded open makes the permitted 100 shares infeasible and prevents any fill."""
    with closing(DuckDBEventStore(str(tmp_path / "gap.duckdb"))) as store:
        run_target_risk_case(store, TargetRiskPolicy.CAP_PER_NAME, opening_price=11.0)
        connection = store.connection()
        assert first_plan(connection).orders()[0]["qty"] == 40
        reason = connection.execute("SELECT evidence FROM rebalance_executions ORDER BY execution_at").fetchone()[0]
        assert json.loads(reason)["reason"] == "execution_mandate_rejected"
        assert connection.execute("SELECT count(*) FROM fill_events").fetchone()[0] == 0


@pytest.mark.parametrize(("requested", "pending", "status", "signed_order"), [
    (None, False, "unavailable", None), (0.0, False, "approved", -60),
    (200.0, True, "vetoed", None), (-200.0, False, "adjusted", -160),
])
def test_input_availability_and_working_orders_remain_distinct(requested, pending, status, signed_order):
    """Missing input, cash, a pending leg and a signed short target produce distinct decisions."""
    strategy = target_strategy(TargetRiskPolicy.CAP_PER_NAME, requested=requested)
    strategy.set_pending_symbols(["SPY"] if pending else [])
    context = StrategyContext(open_capture().start, ("SPY",), "stocks", "1Min",
                              PortfolioState({"SPY": Position("SPY", 60, 10)}, 9400), {}, 0)
    result = strategy.evaluate(context)
    plan = strategy.consume_rebalance_plan()
    reopened = RebalancePlan.from_dict(plan.to_dict())
    assert reopened == plan
    assert reopened.target_risk.disposition == status
    assert [o["qty"] * (1 if o["side"] == "buy" else -1) for o in result.orders] == (
        [] if signed_order is None else [signed_order]
    )
    if pending:
        assert reopened.target_risk.original_violations == ("blocked_target:SPY",)


def test_legacy_plan_reopens_its_original_quantities_without_a_policy_revision():
    """A pre-policy accepted or rejected plan retains exactly its original order semantics."""
    strategy = target_strategy(TargetRiskPolicy.CAP_PER_NAME)
    context = StrategyContext(open_capture().start, ("SPY",), "stocks", "1Min",
                              PortfolioState({"SPY": Position("SPY", 60, 10)}, 9400), {}, 0)
    strategy.evaluate(context)
    legacy = strategy.consume_rebalance_plan().to_dict()
    del legacy["target_risk"]
    legacy["mandate_assessment"] = {"accepted": True}
    restored = RebalancePlan.from_dict(legacy)
    assert restored.target_risk is None
    assert restored.orders()[0]["qty"] == 140
    legacy["mandate_assessment"] = {"accepted": False}
    assert RebalancePlan.from_dict(legacy).orders() == ()


@pytest.mark.parametrize("damage", ["veto_with_permission", "failed_assessment", "different_delta"])
def test_reopen_refuses_inconsistent_target_permission(tmp_path, damage):
    """Contradictory saved dispositions and deltas cannot turn into executable orders."""
    with closing(DuckDBEventStore(str(tmp_path / "malformed.duckdb"))) as store:
        run_target_risk_case(store, TargetRiskPolicy.CAP_PER_NAME)
        payload = json.loads(json.dumps(first_plan(store.connection()).to_dict()))
    if damage == "veto_with_permission":
        payload["target_risk"]["disposition"] = "vetoed"
    elif damage == "failed_assessment":
        payload["mandate_assessment"]["accepted"] = False
    else:
        payload["targets"][0]["delta_qty"] = 40
    with pytest.raises(ValueError, match="must agree|delta must equal"):
        RebalancePlan.from_dict(payload)


def test_recheck_can_introduce_a_new_breach_and_approval_can_have_no_legs():
    """The complete recheck finds a new net-floor breach, while an approved empty book stays distinct."""
    now = open_capture().start
    account = PortfolioState({"SPY": Position("SPY", 60, 10)}, 9400)
    raw = net_rebalance_targets(decision_at=now, securities={"stock": "SPY"}, positions=account.positions,
                                contributions=(TargetContribution("allocator", "stock", 200),))
    wide = ExposureRange(-1, 1)
    limits = PortfolioMandate("fixture:floor", 1, ExposureRange(0.15, 1), 0.1, {"market": wide}, wide,
                              timedelta(minutes=5))
    model = ExposureInputs(now, now, "fixture:marks", {"SPY": 10}, {"SPY": "market"}, {"SPY": 1})
    decision = apply_target_risk(raw, account=account, mandate=limits, inputs=model, policy=TargetRiskPolicy.CAP_PER_NAME)
    assert decision.target_risk.original_violations == ("name_limit:SPY",)
    assert decision.mandate_assessment["violations"] == ["net_limit"]
    assert decision.permitted_targets is None and decision.orders() == ()
    accepted = apply_target_risk(replace(raw, targets=(), contributions=()), account=PortfolioState({}, 10000),
                                 mandate=replace(limits, net=wide), inputs=model)
    assert RebalancePlan.from_dict(accepted.to_dict()).permitted_targets == ()
