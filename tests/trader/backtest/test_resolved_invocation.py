"""Resolved execution boundary over the real funded account engine.

Subject: Policy propagation and construction/execution failure classification.
Level: SQL-backed engine parity plus focused fault injection.
Collaborators: Real retained-input strategy/risk/accounting; injected failed runner only for failure phase tests.
Guarantees: Shared invocation preserves costs, holdings and final funded NAV.
Non-goals: Approval, HTTP schemas or application receipt persistence.
"""
from dataclasses import replace

import pytest

from trader.backtest import BacktestRunner
from trader.backtest.invocation import BacktestExecutionInterrupted, ResolvedBacktest, execute_resolved_backtest
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_matched_accounts import matched_fixture


def _request():
    setup, cases = matched_fixture()
    return setup, ResolvedBacktest(spec=setup.spec, strategy=cases[0].strategy_factory(setup.mandate),
        risk_manager=NoOpRiskManager(), run_id='resolved', symbols=('SPY',), asset_class='stocks',
        initial_positions=setup.initial_positions, initial_cash=setup.initial_cash, assumptions=setup.assumptions,
        config_snapshot={}, data_snapshot=setup.snapshot, account_actions=setup.account_actions,
        execution_policy=setup.execution_policy, cash_financing=setup.financing,
        terminal_position_policy=setup.terminal_policy, rebalance_execution_policy='complete_basket',
        short_borrow_policy=setup.short_borrow_policy)


def test_resolved_invocation_preserves_real_account_economics():
    """Both paths buy two shares at 110, sell at 120 and charge two dollars for NAV 1018."""
    setup, resolved = _request()
    _, direct = _request()
    stores = [DuckDBEventStore(':memory:'), DuckDBEventStore(':memory:')]
    try:
        first = execute_resolved_backtest(resolved, config=setup.config, event_store=stores[0])
        second = BacktestRunner(config=setup.config, event_store=stores[1], **vars(replace(direct, run_id='direct'))).run()
        assert first.equity_curve == second.equity_curve
        assert first.equity_curve[-1].equity == 1018
        evidence = [store.connection().execute('SELECT fill_qty,fill_price,fee_amount FROM fill_events ORDER BY fill_ts').fetchall() for store in stores]
        assert evidence[0] == evidence[1]
        assert len(evidence[0]) == 2
    finally:
        for store in stores:
            store.close()


@pytest.mark.parametrize('during_run', [False, True])
def test_failure_phase_preserves_ambiguity_boundary(monkeypatch, during_run):
    """Only a failure after entering run is classified as potentially side-effecting."""
    class BrokenRunner:
        def __init__(self, **kwargs):
            if not during_run:
                raise ValueError('construction')

        def run(self, **kwargs):
            raise ValueError('execution')

    monkeypatch.setattr('trader.backtest.invocation.BacktestRunner', BrokenRunner)
    setup, request = _request()
    with pytest.raises(BacktestExecutionInterrupted if during_run else ValueError):
        execute_resolved_backtest(request, config=setup.config)
