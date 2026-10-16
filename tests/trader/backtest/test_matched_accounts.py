"""Actual economic counterfactuals under shared account and execution assumptions.

Subject: Cash/passive/exposure comparisons, mandate admissibility and evidence identity.
Level: Real runner integration with independent cash arithmetic.
Collaborators: Maintained target strategies, risk, complete baskets and SQL event store.
Guarantees: Costs and delays affect actual baseline fills; incompatible scopes never qualify.
Non-goals: Estimated causal controls, fitted strategies or historical liquidity claims.
"""

from dataclasses import replace
from datetime import time, timedelta

import pytest

from trader.backtest import (AccountPolicyCase, BacktestAssumptions, BacktestSpec, FeeAssumptions,
    MatchedAccountSetup, RecordedOpenPolicy, TerminalPositionPolicy, run_matched_accounts, load_matched_accounts)
from trader.backtest.accounts import DailyAccountPolicy
from trader.config import build_config
from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader.portfolio.corporate_actions import EquityAccountActions
from trader.portfolio.financing import CashFinancingPolicy, CashRatePoint
from trader.portfolio.targets import TargetContribution, ExposureInputs, ExposureRange
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import TargetRebalanceStrategy, PassiveTargets, cash_targets
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.market_data.test_sessions import session_inputs
from tests.trader.portfolio.test_portfolio_mandate import mandate


def matched_fixture(*, positive_net=False, incompatible_model=False):
    """Four declared policies share five raw bars, one-dollar fills and delayed prices."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    opens, closes = [100, 105, 110, 115, 120], [100, 105, 115, 120, 120]
    bars = tuple(replace(row, open=opens[i], high=max(opens[i], closes[i]), low=opens[i], close=closes[i])
                 for i, row in enumerate(snapshot.bars[:5]))
    snapshot = replace(snapshot, bars=bars, end=bars[-1].ts)
    start, end = snapshot.start+timedelta(minutes=1), snapshot.end
    actions = CorporateActionEvidence("fixture", "1", calendar.extracted_at, snapshot.start,
                                       end+timedelta(minutes=1), ("fixture-spy",), True, ())
    setup = MatchedAccountSetup(build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}}),
        BacktestSpec(start, end, "1Min"), snapshot, 1000, (),
        BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=1)), RecordedOpenPolicy("full_minute_delay"),
        CashFinancingPolicy(start, end, (CashRatePoint(start, start, 0, 0, "explicit-zero"),),
                            "effective_annual_actual_365", "immediate"),
        TerminalPositionPolicy("liquidate_at_end_open", "fail"), calendar,
        DailyAccountPolicy(time(9, 33), timedelta(0), "none"),
        mandate(net=ExposureRange(.1 if positive_net else 0, 1), gross_max=1.5),
        EquityAccountActions.for_snapshot(snapshot, actions, distribution_cash_timing="effective_at"))
    def factory(name, role, producer_factory):
        def build(common_mandate):
            def model(context):
                return ExposureInputs(context.decision_at, context.decision_at,
                    "changed" if incompatible_model and role == "cash" else "common-fixture-exposures",
                    {"SPY": 100}, {"SPY": "tech"}, {"SPY": 1})
            return TargetRebalanceStrategy(provider_id=name, securities={"fixture-spy": "SPY"},
                producer=producer_factory(), mandate=common_mandate, exposure_provider=model)
        return AccountPolicyCase(name, role, build)
    cases = [factory("two-shares", "reference", lambda: lambda context: (TargetContribution("fixture", "fixture-spy", 2),)),
        factory("cash", "cash", lambda: cash_targets),
        factory("passive-half", "passive", lambda: PassiveTargets(securities={"fixture-spy": "SPY"},
                                                                  weights={"fixture-spy": .5}, timeframe="1Min")),
        factory("one-share-exposure", "exposure", lambda: lambda context: (TargetContribution("fixture", "fixture-spy", 1),))]
    return setup, cases


def test_baselines_pay_actual_delayed_costs_and_retain_comparable_daily_streams(tmp_path):
    """110-to-120 fills earn 2q minus two fees; cash stays 1000 with explicit zero interest."""
    store = DuckDBEventStore(str(tmp_path/"matched.duckdb"))
    try:
        setup, cases = matched_fixture()
        report = run_matched_accounts(setup=setup, cases=cases, risk_factory=NoOpRiskManager, event_store=store)
        assert [row["result"]["equity_curve"][-1]["equity"] for row in report["cases"]] == [1018, 1000, 1048, 1008]
        assert all(row["admissible"] for row in report["cases"])
        assert [len(row["result"]["trades"]) for row in report["cases"]] == [2, 0, 2, 2]
        for row in report["cases"]:
            if row["role"] != "cash":
                assert [trade["raw_fill_price"] for trade in row["result"]["trades"]] == [110, 120]
                assert sum(trade["fee_amount"] for trade in row["result"]["trades"]) == 2
        assert all(row["comparable"] for comparison in report["comparisons"] for row in comparison["paired_returns"])
        assert load_matched_accounts(comparison_id=report["comparison_id"], event_store=store) == report
    finally:
        store.close()


def test_cash_baseline_that_violates_minimum_exposure_cannot_claim_matched_excess_returns(tmp_path):
    """A positive-net mandate makes flat cash inadmissible even though its account executes successfully."""
    store = DuckDBEventStore(str(tmp_path/"inadmissible.duckdb"))
    try:
        setup, cases = matched_fixture(positive_net=True)
        report = run_matched_accounts(setup=setup, cases=cases[:2], risk_factory=NoOpRiskManager, event_store=store)
        cash = report["cases"][1]
        assert not cash["admissible"] and "net_limit" in cash["constraints"]["mandate_violations"]
        assert all(row["difference"] is None for row in report["comparisons"][0]["paired_returns"])
    finally:
        store.close()


def test_changed_exposure_inputs_reject_comparison_publication(tmp_path):
    """An apparently identical run with a different risk-model source cannot be called matched."""
    store = DuckDBEventStore(str(tmp_path/"mismatch.duckdb"))
    try:
        setup, cases = matched_fixture(incompatible_model=True)
        with pytest.raises(ValueError, match="scope differs"):
            run_matched_accounts(setup=setup, cases=cases[:2], risk_factory=NoOpRiskManager, event_store=store)
        assert store.connection().execute("SELECT COUNT(*) FROM matched_account_comparisons").fetchone()[0] == 0
        assert store.connection().execute("SELECT COUNT(*) FROM runs WHERE status='success'").fetchone()[0] == 2
    finally:
        store.close()
