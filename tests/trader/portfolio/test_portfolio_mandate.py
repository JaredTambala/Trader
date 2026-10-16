"""Whole-account mandate validation against hand-computed NAV exposures.

Subject: Aggregate target feasibility, signed cash and retained rejection evidence.
Level: Pure numerical oracles and actual universe replay integration.
Collaborators: Real target strategy, runner and SQL evidence store; supplied models.
Guarantees: Netting precedes constraints, unchanged holdings count, invalid/future
inputs fail closed, and rejected target books emit no partial orders.
Non-goals: Optimisation, beta estimation, fill-price or complete-basket guarantees.
"""

from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.portfolio import PortfolioState, Position
from trader.portfolio.targets import (ExposureInputs, ExposureRange, PortfolioMandate,
    TargetContribution, assess_rebalance_mandate, net_rebalance_targets)
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.portfolio.test_target_netting import CONTRIBUTIONS, SECURITIES, run_target_case
from tests.trader.backtest.test_recorded_open_execution import open_capture


def mandate(**overrides):
    """Declare generous fixture limits; individual oracles tighten one at a time."""
    return replace(PortfolioMandate("fixture:v1", 2, ExposureRange(-1, 1), 1,
        {"tech": ExposureRange(-1, 1), "other": ExposureRange(-1, 1)},
        ExposureRange(-1, 1), timedelta(minutes=1)), **overrides)


def inputs(now, **overrides):
    """Supply independently declared marks and beta loadings for the fixture book."""
    return replace(ExposureInputs(now, now, "fixture:known-model", {"A":100, "B":100, "C":100},
        {"A":"tech", "B":"tech", "C":"other"}, {"A":1, "B":1.5, "C":0.5}), **overrides)


def test_netting_order_independence_and_signed_cash_nav():
    """A6/B-5/C3 uses NAV 1000, gross 1.4, net .4, beta zero and cash .6."""
    now = open_capture().start
    reports = []
    for contributions in (CONTRIBUTIONS, tuple(reversed(CONTRIBUTIONS))):
        plan = net_rebalance_targets(decision_at=now, securities=SECURITIES,
            contributions=contributions, positions={})
        reports.append(assess_rebalance_mandate(plan, account=PortfolioState({},1000),
            mandate=mandate(), inputs=inputs(now)))
    assert reports[0] == reports[1]
    report = reports[0]
    assert report["accepted"]
    assert report["measures"]["nav"] == 1000
    assert report["measures"]["cash"] == 600
    assert report["measures"]["gross"] == pytest.approx(1.4)
    assert report["measures"]["net"] == pytest.approx(.4)
    assert report["measures"]["beta"] == pytest.approx(0)
    assert report["measures"]["sector_net"] == pytest.approx({"tech":.1,"other":.3})


@pytest.mark.parametrize("limits,violation", [
    ({"gross_max":1},"gross_limit"), ({"net":ExposureRange(-.1,.1)},"net_limit"),
    ({"per_name_max":.55},"name_limit:A"), ({"beta":ExposureRange(.1,.2)},"beta_limit"),
    ({"sector_net":{"tech":ExposureRange(-.05,.05),"other":ExposureRange(-1,1)}},"sector_limit:tech"),
    ({"cash_min":.7},"cash_limit")])
def test_every_declared_constraint_rejects_without_resizing(limits, violation):
    """Each constraint blocks the entire proposed book and preserves its original targets."""
    now = open_capture().start
    plan = net_rebalance_targets(decision_at=now,securities=SECURITIES,contributions=CONTRIBUTIONS,positions={})
    report = assess_rebalance_mandate(plan,account=PortfolioState({},1000),mandate=mandate(**limits),inputs=inputs(now))
    assert violation in report["violations"]
    assert not report["accepted"]
    rejected = replace(plan, mandate_assessment=report)
    assert rejected.orders() == ()
    assert [target.desired_qty for target in rejected.targets] == [6,-5,3]


def test_outside_holdings_and_borrowed_cash_are_in_denominator():
    """Unmanaged holdings count; negative cash reduces NAV instead of inflating capital."""
    now = open_capture().start
    account = PortfolioState({"A":Position("A",15,100), "OUT":Position("OUT",5,100)},-1000)
    plan = net_rebalance_targets(decision_at=now,securities={"security-A":"A"},
        contributions=(TargetContribution("same","security-A",15),),positions=account.positions)
    model = inputs(now, prices={"A":100,"OUT":100}, sectors={"A":"tech","OUT":"other"},betas={"A":1,"OUT":1})
    report = assess_rebalance_mandate(plan,account=account,mandate=mandate(),inputs=model)
    assert report["measures"]["nav"] == 1000
    assert report["measures"]["cash_weight"] == -1
    assert report["measures"]["gross"] == 2
    assert report["measures"]["name_weights"]["OUT"] == .5
    assert {"name_limit:A","net_limit","beta_limit"} <= set(report["violations"])


@pytest.mark.parametrize("case,reason",[("missing","missing_exposure_input:A"),("stale","stale_exposure_inputs"),
    ("future","future_exposure_inputs"),("zero_nav","nonpositive_or_invalid_nav"),("pending","blocked_target:A")])
def test_unusable_inputs_or_pending_legs_fail_closed(case, reason):
    """No partial mandate pass is emitted for absent/future/stale marks or invalid account state."""
    now = open_capture().start
    model = inputs(now)
    if case == "missing":
        model = replace(model,betas={"B":1,"C":1})
    if case == "stale":
        model = replace(model,observed_at=now-timedelta(hours=1))
    if case == "future":
        model = replace(model,available_at=now+timedelta(seconds=1))
    plan = net_rebalance_targets(decision_at=now,securities=SECURITIES,contributions=CONTRIBUTIONS,positions={},
        pending_symbols=frozenset({"A"}) if case == "pending" else frozenset())
    report = assess_rebalance_mandate(plan,account=PortfolioState({},0 if case == "zero_nav" else 1000),mandate=mandate(),inputs=model)
    assert not report["accepted"]
    assert reason in report["violations"]


def test_cost_reserve_reduces_cash_and_nav_before_limits():
    """Declared three-dollar cost reduces denominator to 997 and projected cash to 597."""
    now = open_capture().start
    plan = net_rebalance_targets(decision_at=now,securities=SECURITIES,contributions=CONTRIBUTIONS,positions={})
    report = assess_rebalance_mandate(plan,account=PortfolioState({},1000),mandate=mandate(),inputs=inputs(now,cost_reserve=3))
    assert report["measures"]["nav"] == 997
    assert report["measures"]["cash"] == 597
    assert report["measures"]["gross"] == pytest.approx(1400/997)


@pytest.mark.parametrize("gross_limit,expected_fills",[(1,0),(2,3)])
def test_actual_replay_retains_aggregate_acceptance_before_orders(tmp_path,gross_limit,expected_fills):
    """The actual strategy persists inspectable model/limit evidence; a rejection trades no legs."""
    store = DuckDBEventStore(str(tmp_path / "mandate.duckdb"))
    try:
        run_target_case(store,mandate=mandate(gross_max=gross_limit),exposure_provider=lambda context:inputs(context.decision_at))
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == expected_fills
        report = json.loads(store.connection().execute("SELECT plan FROM rebalance_plans ORDER BY decision_at LIMIT 1").fetchone()[0])["mandate_assessment"]
        assert report["accepted"] == bool(expected_fills)
        assert report["inputs"]["source_ref"] == "fixture:known-model"
        assert report["mandate"]["gross_max"] == gross_limit
    finally:
        store.close()
