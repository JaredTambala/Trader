"""Complete research rebalance admission and atomic account publication."""

from dataclasses import replace
from datetime import datetime, timedelta
import json
from typing import TYPE_CHECKING

from trader.diagnostics import fact, order_ids, public_code
from trader.portfolio import Portfolio, PortfolioState
from trader.portfolio.targets import (ContributionAllocation, ExposureInputs, ExposureRange, PortfolioMandate,
                                      RebalancePlan, SecurityTarget, assess_rebalance_mandate)
from trader.portfolio.transitions import apply_portfolio_order_mappings

if TYPE_CHECKING:
    from .pending import PendingOrder, PendingRecordedOpenBroker


def _retained_plan(broker, group):
    first = group[0].order
    working = broker.store.working_evidence
    if working is not None:
        working.require_run(str(first['run_id']))
        value = working.plans.get(str(first['cycle_id']))
    else:
        row = broker.store.connection().execute("SELECT plan FROM rebalance_plans WHERE run_id=%s AND cycle_id=%s",
                                               [first['run_id'],first['cycle_id']]).fetchone()
        value = row[0] if row else None
    if value is None:
        return None
    value = json.loads(value) if isinstance(value, str) else value
    return RebalancePlan(value['plan_id'],datetime.fromisoformat(value['decision_at']),value['netting_policy'],
        tuple(SecurityTarget(**target) for target in value['targets']),
        tuple(ContributionAllocation(**item) for item in value['contributions']),value.get('mandate_assessment'))


def _execution_assessment(plan, state, prices, cost, timestamp):
    record = plan.mandate_assessment
    limits, model = record['mandate'],record['inputs']
    mandate = PortfolioMandate(limits['mandate_id'],limits['gross_max'],ExposureRange(**limits['net']),
        limits['per_name_max'],{k:ExposureRange(**v) for k,v in limits['sector_net'].items()},
        ExposureRange(**limits['beta']),timedelta(seconds=limits['max_input_age_seconds']),limits['cash_min'])
    inputs = ExposureInputs(datetime.fromisoformat(model['observed_at']),datetime.fromisoformat(model['available_at']),
        model['source_ref'],prices,model['sectors'],model['betas'],cost)
    return assess_rebalance_mandate(replace(plan,decision_at=timestamp),account=state,mandate=mandate,inputs=inputs)


def _preflight(broker, group, portfolio):
    plan = _retained_plan(broker,group)
    if plan is None or plan.mandate_assessment is None or not plan.mandate_assessment['accepted']:
        return plan,'missing_accepted_mandate',{},(),None
    expected = {(o['symbol'],o['side'],o['qty']) for o in plan.orders()}
    actual = {(p.order['symbol'],p.order['side'],p.order['qty']) for p in group}
    if expected != actual or len(actual) != len(group):
        return plan,'missing_or_transformed_risk_leg',{},(),None
    for pending in group:
        evidence = pending.order.get('decision_evidence')
        evidence = json.loads(evidence) if isinstance(evidence,str) else evidence
        if not isinstance(evidence,dict) or evidence.get('rebalance_plan_id') != plan.plan_id:
            return plan,'changed_plan_identity',{},(),None
    at = group[0].target_at
    if any(p.target_at != at or p.decision_at != plan.decision_at for p in group):
        return plan,'inconsistent_basket_clock',{},(),None
    symbols = {s for s,p in portfolio.positions.items() if p.qty != 0}
    symbols.update(t.symbol for t in plan.targets if t.current_qty != 0 or t.desired_qty != 0)
    references = {s:broker.prices.at(symbol=s,timestamp=at) for s in sorted(symbols)}
    missing = {s:r.reason for s,r in references.items() if r.price is None}
    if missing:
        return plan,'ineligible_basket_reference',{'missing':missing},(),None
    prices = {s:r.price for s,r in references.items()}
    responses = tuple(broker.fill_broker.submit_orders([{**p.order,'price':prices[p.order['symbol']],'created_at':at}])[0]
                      for p in group)
    if any(r.get('status')!='filled' or r.get('fill_qty')!=p.order['qty'] for p,r in zip(group,responses)):
        return plan,'non_full_basket_fill',{'prices':prices},(),None
    state = PortfolioState(dict(portfolio.positions),portfolio.cash_balance)
    cost = sum(r['fee_amount']+r['slippage_amount'] for r in responses)
    assessment = _execution_assessment(plan,state,prices,cost,at)
    if not assessment['accepted']:
        return plan,'execution_mandate_rejected',{'prices':prices},(),assessment
    mappings = tuple({'symbol':p.order['symbol'],'side':p.order['side'],'qty':r['fill_qty'],
                      'price':r['fill_price'],'fee_amount':r['fee_amount']} for p,r in zip(group,responses))
    final_state = apply_portfolio_order_mappings(state,mappings,price_lookup=prices).application.state
    if broker.admission_state is not None:
        book = broker.admission_state.book
        completed = {pending.order["client_order_id"] for pending in group}
        remaining = tuple(row for row in book.active if row.order.client_order_id not in completed)
        assessed = replace(book, portfolio=final_state, prices={**book.prices, **prices},
                           active=remaining, as_of=at, marked_at=book.marked_at)
        if assessed.capacity.blockers:
            return plan,'account_policy_rejected',{'prices':prices,
                'account_reason':assessed.capacity.blockers[0]},(),assessment
    if broker._account_guard is not None:
        try:
            admission_reason = broker._account_guard(final_state,at,prices)
            if admission_reason is not None:
                return plan,'account_policy_rejected',{'prices':prices,'account_reason':admission_reason},(),assessment
        except ValueError as exc:
            return plan,'account_policy_rejected',{'prices':prices,'account_reason':str(exc)},(),assessment
    return plan,None,{'prices':prices,'actual_cost':cost},responses,assessment


def execute_basket(broker: 'PendingRecordedOpenBroker', group: tuple['PendingOrder', ...],
                   portfolio: Portfolio, *, cancellation: str | None = None, timestamp: datetime | None = None) -> bool:
    """Fill all unchanged approved legs or reject all with retained evidence.

    Execution references cover every held/targeted security. Mandate arithmetic
    uses actual open marks and fees/slippage, without sequentially resizing legs.
    The transaction includes each lifecycle/fill/account record and one basket
    outcome; memory and queued intents survive any publication failure.
    """
    at = timestamp if timestamp is not None else group[0].target_at
    if cancellation:
        plan,reason,evidence,responses,assessment = _retained_plan(broker,group),cancellation,{},(),None
    else:
        plan,reason,evidence,responses,assessment = _preflight(broker,group,portfolio)
    fact("execution.basket_eligible", "Basket reached execution boundary", identities=order_ids(group[0].order),
         target_ts=at.isoformat(), count=len(group))
    positions,cash,marks,warnings = dict(portfolio.positions),portfolio.cash_balance,dict(broker.marks),list(broker.warnings)
    try:
        with broker.store.admit_transition():
            for index,pending in enumerate(group):
                if reason:
                    broker._finish(pending,portfolio,at,reason=reason,cancelled=bool(cancellation),publish_diagnostics=False)
                else:
                    broker._finish(pending,portfolio,at,price=evidence['prices'][pending.order['symbol']],
                                   prepared_response=responses[index],check_account=False,publish_diagnostics=False)
            first = group[0].order
            broker.store.record_event('rebalance_executions',{'run_id':first['run_id'],'cycle_id':first['cycle_id'],
                'plan_id':plan.plan_id if plan else None,'execution_at':at,
                'outcome':'canceled' if cancellation else ('rejected' if reason else 'filled'),
                'evidence':json.dumps({'reason':reason,'reference_evidence':evidence,'mandate_assessment':assessment,
                    'submitted_symbols':sorted(p.order['symbol'] for p in group)},sort_keys=True,allow_nan=False)})
    except BaseException:
        portfolio.positions,portfolio.cash_balance,broker.marks,broker.warnings = positions,cash,marks,warnings
        raise
    for index, pending in enumerate(group):
        broker._log_outcome(pending, portfolio, at, response=responses[index] if not reason else None,
                            reason=reason, cancelled=bool(cancellation))
        broker._pending.remove(pending)
    fact("execution.basket_admitted" if broker.store.deferred else "execution.basket_committed",
         "Basket outcome admitted" if broker.store.deferred else "Basket outcome committed",
         **broker.store.persistence_fields(),
         identities={**order_ids(group[0].order), **({"basket_id": plan.plan_id} if plan else {})},
         outcome="cancelled" if cancellation else ("rejected" if reason else "filled"),
         reason_code=public_code(reason) if reason else "filled", count=len(group), fill_ts=at.isoformat(),
         cash_balance=portfolio.cash_balance, position_count=len(portfolio.positions))
    return reason is None


def pending_baskets(broker: 'PendingRecordedOpenBroker') -> tuple[tuple['PendingOrder', ...], ...]:
    """Group all submitted legs by their shared account/cycle, in stable symbol order."""
    groups = {}
    for pending in broker._pending:
        key = (pending.order['run_id'],pending.order['cycle_id'])
        groups.setdefault(key,[]).append(pending)
    return tuple(tuple(sorted(group,key=lambda p:p.order['symbol'])) for _,group in sorted(groups.items()))
