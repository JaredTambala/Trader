"""Conditional borrowing and collateral calculations against independent oracles.

Subject: Short proceeds, available shares, stock-loan charges and cash interest.
Level: Pure deterministic account arithmetic.
Collaborators: Explicit supplied policies and canonical signed portfolio state.
Guarantees: Reserved proceeds cannot be spent, missing loans are not free, simple
fees reconcile, and splitting time cannot change collateral cash economics.
Non-goals: Broker margin rules, historical deployability or execution integration.
"""

from dataclasses import replace
from datetime import timedelta
import math

import pytest

from trader.portfolio import PortfolioState,Position
from trader.portfolio.financing.shorts import BorrowRatePoint,ShortBorrowPolicy,calculate_short_account_accrual
from tests.trader.portfolio.test_cash_financing import financing_policy
from tests.trader.backtest.test_recorded_open_execution import open_capture


def borrow_policy(start,end,*,available=100,rate=.365,ratio=1.5):
    """Declare a labelled scenario with explicit stock-loan availability and collateral."""
    return ShortBorrowPolicy(start,end,(('security-SPY','SPY'),),
        (BorrowRatePoint('security-SPY',start,start,available,rate,'scenario:loan-v1'),),ratio,
        timedelta(days=4),'assumed_available','simple_actual_365_continuous','zero')


def test_short_proceeds_are_reserved_instead_of_free_buying_power():
    """Shorting ten shares at 100 reserves 1500 from cash 2000, leaving 500 spendable."""
    now=open_capture().start
    policy=borrow_policy(now,now+timedelta(days=1))
    state=PortfolioState({'SPY':Position('SPY',-10,100)},2000)
    assert policy.validate_account(state,{'SPY':100},now)==1500
    with pytest.raises(ValueError,match='insufficient_cash_collateral'):
        policy.validate_account(replace(state,cash_balance=1499),{'SPY':100},now)
    with pytest.raises(ValueError,match='borrow_unavailable'):
        borrow_policy(now,now,available=0).validate_account(state,{'SPY':100},now)
    with pytest.raises(ValueError,match='missing_borrow_evidence'):
        replace(policy,rates=()).validate_account(state,{'SPY':100},now)


def test_one_day_simple_borrow_charge_and_free_cash_interest_reconcile():
    """A 1000 short liability at 36.5% costs exactly one dollar per elapsed day."""
    start=open_capture().start
    end=start+timedelta(days=1)
    state=PortfolioState({'SPY':Position('SPY',-10,100)},2000)
    result=calculate_short_account_accrual(cash_policy=financing_policy(start,end,credit=0,debit=0),
        short_policy=borrow_policy(start,end),state=state,prices={'SPY':100},start=start,end=end)
    assert result.borrow_fee==pytest.approx(1)
    assert result.cash_interest==pytest.approx(0)
    assert result.cash_after==pytest.approx(1999)
    assert result.collateral==1500


def test_continuous_fees_and_interest_do_not_depend_on_decision_frequency():
    """Only the 500 free cash earns interest; continuous loan fees reduce its interest base consistently."""
    start=open_capture().start
    end=start+timedelta(days=1)
    cash_policy=financing_policy(start,end,credit=.1,debit=.2)
    short_policy=borrow_policy(start,end)
    state=PortfolioState({'SPY':Position('SPY',-10,100)},2000)
    whole=calculate_short_account_accrual(cash_policy=cash_policy,short_policy=short_policy,
        state=state,prices={'SPY':100},start=start,end=end)
    growth=math.log1p(.1)/365
    expected=1500+500*math.exp(growth)-math.expm1(growth)/growth
    assert whole.cash_after==pytest.approx(expected)
    cash=2000
    for hour in range(24):
        result=calculate_short_account_accrual(cash_policy=cash_policy,short_policy=short_policy,
            state=replace(state,cash_balance=cash),prices={'SPY':100},
            start=start+timedelta(hours=hour),end=start+timedelta(hours=hour+1))
        cash=result.cash_after
    assert cash==pytest.approx(whole.cash_after,abs=1e-9)
    assert whole.cash_interest < 1000*(1.1**(1/365)-1)
