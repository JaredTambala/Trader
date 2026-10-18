"""Atomic conditional stock-loan charges, cash interest and complete account state."""

from datetime import datetime
import hashlib
import json
from typing import Mapping

from trader.event_store import EventStore
from trader.market_data.availability import utc_timestamp
from trader.portfolio import Portfolio,PortfolioSnapshot,PortfolioState,persist_portfolio_snapshot
from .models import CashFinancingPolicy
from .persistence import retain_cash_financing_policy
from .shorts import ShortBorrowPolicy,calculate_short_account_accrual


def retain_short_borrow_policy(store:EventStore,policy:ShortBorrowPolicy,*,run_id:str) -> None:
    """Freeze conditional source/collateral assumptions before posting any stock-loan charges."""
    if not store.supports_admitted_events(('short_borrow_policies','borrow_charge_events','cash_accrual_events',
                                        'portfolio_snapshots','position_snapshots')):
        raise ValueError('Short accounts require atomic admitted policy, loan, cash and snapshot evidence')
    working = store.working_evidence
    if working is not None:
        working.require_run(run_id)
        retained = working.policies.get("short_borrow_policies")
        row = (retained,) if retained is not None else None
    else:
        if store.deferred:
            raise ValueError("Deferred short financing requires fresh replay working state")
        row=store.connection().execute('SELECT policy_id FROM short_borrow_policies WHERE run_id=%s',[run_id]).fetchone()
    if row is not None:
        if row[0]!=policy.policy_id:
            raise ValueError('Short borrowing policy cannot change within a run')
        return
    store.record_event('short_borrow_policies',{'run_id':run_id,'policy_id':policy.policy_id,
        'policy':json.dumps(policy.to_dict(),sort_keys=True,allow_nan=False)})


def persist_short_account_accrual(*,store:EventStore,run_id:str,portfolio:Portfolio,cash_policy:CashFinancingPolicy,
        short_policy:ShortBorrowPolicy,prices:Mapping[str,float],mark_evidence:Mapping[str,object],
        start:datetime,end:datetime) -> bool:
    """Post rate-aware interest/loan fees and one complete account together.

    A committed interval retry cannot double-charge. Failed publication leaves
    both the account in memory and persisted snapshots unchanged. This remains
    single-writer bounded replay, not automatic interrupted-strategy recovery.
    """
    if start==end:
        return False
    retain_cash_financing_policy(store,cash_policy,run_id=run_id)
    retain_short_borrow_policy(store,short_policy,run_id=run_id)
    identity='short-accrual:'+hashlib.sha256(f'{run_id}:{start.isoformat()}:{end.isoformat()}'.encode()).hexdigest()
    working = store.working_evidence
    if working is not None:
        if working.interval_seen("borrow_charge_events", identity, start, end):
            return False
    else:
        connection=store.connection()
        if connection.execute('SELECT 1 FROM borrow_charge_events WHERE event_id=%s',[identity]).fetchone():
            return False
        latest=connection.execute('SELECT MAX(end_at) FROM borrow_charge_events WHERE run_id=%s',[run_id]).fetchone()[0]
        if latest is not None and utc_timestamp(latest)!=start:
            raise ValueError('Short-account accrual intervals must be contiguous and ordered')
    result=calculate_short_account_accrual(cash_policy=cash_policy,short_policy=short_policy,
        state=PortfolioState(portfolio.positions,portfolio.cash_balance),prices=prices,start=start,end=end)
    with store.admit_transition():
        store.record_event('cash_accrual_events',{'event_id':identity+':cash','run_id':run_id,'policy_id':cash_policy.policy_id,
            'start_at':start,'end_at':end,'cash_before':result.cash_before,
            'cash_after':result.cash_before+result.cash_interest,'amount':result.cash_interest,'kind':'financing_charge' if result.cash_before<0 else 'collateral_cash_interest'})
        store.record_event('borrow_charge_events',{'event_id':identity,'run_id':run_id,'policy_id':short_policy.policy_id,
            'start_at':start,'end_at':end,'cash_before':result.cash_before+result.cash_interest,
            'cash_after':result.cash_after,'borrow_fee':result.borrow_fee,'collateral':result.collateral,
            'evidence':json.dumps({'prices':dict(prices),'marks':dict(mark_evidence),
                'availability_assumption':short_policy.availability_assumption},sort_keys=True,allow_nan=False)})
        persist_portfolio_snapshot(PortfolioSnapshot(end,tuple(portfolio.positions.values()),result.cash_after,
            run_id=run_id,session_id=run_id),store)
    portfolio.cash_balance=result.cash_after
    return True
