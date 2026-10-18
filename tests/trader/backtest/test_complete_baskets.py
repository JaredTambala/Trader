"""Whole research basket admission against missing legs, risk edits and price changes.

Subject: Actual-price portfolio feasibility and atomic multi-leg account transition.
Level: Actual universe runner integration and transactional failure oracles.
Collaborators: Target strategy, supplied mandate, ordinary per-order risk, pending broker and SQL store.
Guarantees: No partial basket survives missing prices, transformed/rejected risk legs,
execution-price mandate failure or publication failure; costs apply to every net fill.
Non-goals: Venue atomicity, borrow procurement or optimizer/strategy efficacy.
"""

from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.portfolio import Portfolio
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.portfolio.test_target_netting import run_target_case
from tests.trader.portfolio.test_portfolio_mandate import mandate,inputs


class DropLeg(NoOpRiskManager):
    """Reject one requested leg through the normal risk extension."""

    def validate(self,orders,context):
        """Block B while allowing other requested securities."""
        return [order for order in orders if order['symbol']!='B']


class ResizeLeg(NoOpRiskManager):
    """Transform one requested leg through the normal risk extension."""

    def evaluate(self,orders,context):
        """Change A's quantity; the complete-basket layer must detect the broken target."""
        return [{**order,'qty':order['qty']/2} if order['symbol']=='A' else order for order in orders],[]


def run_basket_case(store,**kwargs):
    """Execute the known A6/B-5/C3 proposal with a five-minute supplied-model age bound."""
    return run_target_case(store,execution='complete_basket',mandate=mandate(max_input_age=timedelta(minutes=5)),
        exposure_provider=lambda context:inputs(context.decision_at),**kwargs)


@pytest.mark.parametrize('reverse',[False,True])
def test_complete_basket_fills_net_account_and_costs_independent_of_leg_order(tmp_path,reverse):
    """The whole 6/-5/3 book fills once, retaining its actual-price mandate and three fees."""
    store=DuckDBEventStore(str(tmp_path/'basket.duckdb'))
    try:
        result=run_basket_case(store,reverse=reverse)
        assert Portfolio.from_event_store(store).cash_balance==597
        assert result.equity_curve[-1].equity==997
        row=store.connection().execute("SELECT outcome,evidence FROM rebalance_executions WHERE outcome='filled'").fetchone()
        assert row is not None
        evidence=json.loads(row[1])
        assert evidence['mandate_assessment']['measures']['nav']==997
        assert evidence['reference_evidence']['actual_cost']==3
        assert result.review_scope.rebalance_execution_policy=='complete_basket'
    finally:
        store.close()


@pytest.mark.parametrize('failure,reason',[
    ('missing','ineligible_basket_reference'),('zero','ineligible_basket_reference'),
    ('risk_reject','missing_or_transformed_risk_leg'),('risk_resize','missing_or_transformed_risk_leg'),
    ('gap','execution_mandate_rejected')])
def test_one_bad_leg_or_actual_price_violation_rejects_whole_basket(tmp_path,failure,reason):
    """No cash or holdings change when one leg disappears or execution prices violate the mandate."""
    def transform(snapshot):
        cutoff=snapshot.start+timedelta(minutes=2)
        rows=[]
        for bar in snapshot.bars:
            if bar.symbol=='B' and bar.ts>=cutoff:
                if failure=='missing':
                    continue
                if failure=='zero':
                    bar=replace(bar,volume=0)
            if bar.symbol=='A' and bar.ts>=cutoff and failure=='gap':
                bar=replace(bar,open=200,high=200,low=200,close=200)
            rows.append(bar)
        return replace(snapshot,bars=tuple(rows))
    store=DuckDBEventStore(str(tmp_path/'bad-leg.duckdb'))
    try:
        run_basket_case(store,transform=transform,
            risk=DropLeg() if failure=='risk_reject' else ResizeLeg() if failure=='risk_resize' else None)
        account=Portfolio.from_event_store(store)
        assert account.cash_balance==1000 and not account.positions
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
        if failure in {'risk_reject', 'risk_resize'}:
            # Accepted cutover: refuse the whole proposal before broker submission.
            assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='submitted'").fetchone()[0] == 0
            rows = store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchall()
            assert rows and all(row[0] == 'basket_rejected' for row in rows)
        else:
            rows=store.connection().execute("SELECT evidence FROM rebalance_executions WHERE outcome='rejected'").fetchall()
            assert rows and json.loads(rows[0][0])['reason']==reason
    finally:
        store.close()


def test_basket_publication_failure_rolls_back_all_fills_and_account(tmp_path):
    """A failure after all leg writes leaves no partial fill or changed complete account."""
    store=DuckDBEventStore(str(tmp_path/'rollback.duckdb'))
    original=store.record_event
    def fail_outcome(event_type,payload):
        if event_type=='rebalance_executions':
            raise RuntimeError('injected basket outcome failure')
        return original(event_type,payload)
    store.record_event=fail_outcome
    try:
        with pytest.raises(RuntimeError,match='basket outcome'):
            run_basket_case(store)
        account=Portfolio.from_event_store(store)
        assert account.cash_balance==1000 and not account.positions
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
    finally:
        store.close()


def test_delayed_basket_uses_one_exact_execution_clock(tmp_path):
    """A two-minute delay executes every leg together, with no earlier partial exposure."""
    from tests.trader.backtest.test_recorded_open_execution import open_capture
    store=DuckDBEventStore(str(tmp_path/'delay.duckdb'))
    try:
        run_basket_case(store,delay=2)
        rows=store.connection().execute('SELECT fill_ts,COUNT(*) FROM fill_events GROUP BY fill_ts').fetchall()
        assert len(rows)==1 and rows[0][1]==3
        assert rows[0][0].isoformat()==(open_capture().start+timedelta(minutes=3)).replace(tzinfo=None).isoformat()
        early=store.connection().execute('SELECT MAX(position_count) FROM portfolio_snapshots WHERE asof_ts<%s',
                                        [open_capture().start+timedelta(minutes=3)]).fetchone()[0]
        assert early==0
    finally:
        store.close()


def test_actual_costs_can_reject_an_initially_feasible_gross_limit(tmp_path):
    """A 1.4 gross book passes at decision NAV 1000 but fails after its three dollars of execution cost."""
    store=DuckDBEventStore(str(tmp_path/'cost-limit.duckdb'))
    try:
        run_target_case(store,execution='complete_basket',mandate=mandate(gross_max=1.4,max_input_age=timedelta(minutes=5)),
                        exposure_provider=lambda context:inputs(context.decision_at))
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
        evidence=json.loads(store.connection().execute("SELECT evidence FROM rebalance_executions WHERE outcome='rejected' ORDER BY execution_at LIMIT 1").fetchone()[0])
        assert evidence['mandate_assessment']['violations']==['gross_limit']
        assert evidence['mandate_assessment']['measures']['gross']==pytest.approx(1400/997)
    finally:
        store.close()


def test_cancelling_one_corporate_action_leg_cancels_entire_pending_basket(tmp_path):
    """An action discontinuity in one security cannot leave its other pending legs executable."""
    from trader.broker import InternalPaperBroker
    from trader.backtest import RecordedOpenIndex,RecordedOpenPolicy
    from trader.backtest.execution.pending import PendingRecordedOpenBroker
    from tests.trader.backtest.test_recorded_open_execution import open_capture
    store=DuckDBEventStore(str(tmp_path/'cancel.duckdb'))
    now=open_capture().start
    broker=PendingRecordedOpenBroker(policy=RecordedOpenPolicy('full_minute_delay'),prices=RecordedOpenIndex({}),
                                    fill_broker=InternalPaperBroker(),store=store,complete_baskets=True)
    try:
        broker.set_decision_time(now)
        broker.submit_orders([{'symbol':s,'side':'buy','qty':1,'order_type':'market','run_id':'cancel-run',
            'cycle_id':'cancel-cycle','client_order_id':s,'created_at':now} for s in ('A','B')])
        broker.cancel(now,Portfolio(cash_balance=1000),reason='corporate_action_discontinuity',symbols={'A'})
        assert not broker._pending
        assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='canceled'").fetchone()[0]==2
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
    finally:
        store.close()
