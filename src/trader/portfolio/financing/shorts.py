"""Explicit conditional stock-loan availability, cash collateral and loan charges."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import json
import math
from typing import Mapping

from trader.market_data.availability import utc_timestamp
from trader.portfolio.models import PortfolioState
from .models import CashFinancingPolicy, calculate_cash_accrual

YEAR_SECONDS = 365 * 86400


@dataclass(frozen=True)
class BorrowRatePoint:
    """Supplied shares available and simple annual borrow rate for a stable security."""

    security_id: str
    effective_at: datetime
    available_at: datetime
    available_qty: float
    annual_rate: float
    source_ref: str

    def __post_init__(self) -> None:
        """Require identified, knowable and finite stock-loan assumptions."""
        if self.effective_at.tzinfo is None or self.available_at.tzinfo is None:
            raise ValueError('Borrow rates require aware timestamps')
        object.__setattr__(self,'effective_at',utc_timestamp(self.effective_at))
        object.__setattr__(self,'available_at',utc_timestamp(self.available_at))
        if not self.security_id.strip() or not self.source_ref.strip() or self.available_at > self.effective_at:
            raise ValueError('Borrow evidence needs identities and availability no later than effectiveness')
        if any(isinstance(v,bool) or not math.isfinite(v) or v < 0 for v in (self.available_qty,self.annual_rate)):
            raise ValueError('Borrow quantity and annual rate must be finite and nonnegative')

    def to_dict(self) -> dict[str, object]:
        """Retain stock-loan scope, clocks, availability and rate source."""
        return {'security_id':self.security_id,'effective_at':self.effective_at.isoformat(),
                'available_at':self.available_at.isoformat(),'available_qty':self.available_qty,
                'annual_rate':self.annual_rate,'source_ref':self.source_ref}


@dataclass(frozen=True)
class ShortBorrowPolicy:
    """A cash-secured conditional short account, with no implicit free proceeds.

    Collateral equals the declared ratio (at least 1) times marked short liability.
    Only cash above that reserve earns the cash rate; collateral earns zero.
    Stock-loan fees use simple ACT/365 on marked liability, settled continuously.
    Borrow assumptions do not establish historical broker access or deployability.
    """

    start: datetime
    end: datetime
    security_symbols: tuple[tuple[str,str], ...]
    rates: tuple[BorrowRatePoint, ...]
    collateral_ratio: float
    max_mark_age: timedelta
    availability_assumption: str
    fee_convention: str
    collateral_interest: str

    def __post_init__(self) -> None:
        """Freeze explicit coverage, security mapping, reserve and loan conventions."""
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError('Borrow coverage requires aware timestamps')
        object.__setattr__(self,'start',utc_timestamp(self.start))
        object.__setattr__(self,'end',utc_timestamp(self.end))
        mapping=dict(self.security_symbols)
        if (self.start > self.end or not mapping or len(mapping)!=len(self.security_symbols)
                or len(set(mapping.values()))!=len(mapping) or any(not k.strip() or not v.strip() for k,v in mapping.items())):
            raise ValueError('Borrow policy requires covered dates and a one-to-one security mapping')
        if (not math.isfinite(self.collateral_ratio) or self.collateral_ratio < 1 or self.max_mark_age < timedelta(0)
                or self.availability_assumption not in {'assumed_available','supplied_evidence'}
                or self.fee_convention!='simple_actual_365_continuous'
                or self.collateral_interest!='zero'):
            raise ValueError('Declare collateral >= liability, mark age, availability evidence, continuous ACT/365 fees and zero collateral interest')
        rates=tuple(sorted(self.rates,key=lambda r:(r.security_id,r.effective_at)))
        if len({(r.security_id,r.effective_at) for r in rates})!=len(rates):
            raise ValueError('Duplicate stock-loan rate boundary')
        if any(r.security_id not in mapping or r.effective_at>self.end for r in rates):
            raise ValueError('Borrow evidence is outside its policy security/date scope')
        object.__setattr__(self,'security_symbols',tuple(sorted(mapping.items())))
        object.__setattr__(self,'rates',rates)

    def validate_window(self,start:datetime,end:datetime) -> None:
        """Reject uncovered replay or accrual periods instead of assuming free borrowing."""
        if not self.start<=start<=end<=self.end:
            raise ValueError('Stock-loan evidence does not cover the requested account window')

    def rate_at(self,symbol:str,timestamp:datetime) -> BorrowRatePoint:
        """Resolve supplied availability/rates or explicitly block the security."""
        self.validate_window(timestamp,timestamp)
        reverse={symbol:security for security,symbol in self.security_symbols}
        candidates=[r for r in self.rates if r.security_id==reverse.get(symbol) and r.effective_at<=timestamp]
        if not candidates:
            raise ValueError('missing_borrow_evidence:'+symbol)
        return candidates[-1]

    def collateral(self,state:PortfolioState,prices:Mapping[str,float],timestamp:datetime) -> float:
        """Check signed short quantity against evidence and calculate reserved cash."""
        liabilities=[]
        for symbol,position in sorted(state.positions.items()):
            if position.qty>=0:
                continue
            point=self.rate_at(symbol,timestamp)
            if -position.qty>point.available_qty+1e-12:
                raise ValueError('borrow_unavailable:'+symbol)
            price=prices.get(symbol)
            if price is None or not math.isfinite(price) or price<=0:
                raise ValueError('missing_borrow_mark:'+symbol)
            liabilities.append(-position.qty*price)
        return self.collateral_ratio*math.fsum(liabilities)

    def validate_account(self,state:PortfolioState,prices:Mapping[str,float],timestamp:datetime) -> float:
        """Reserve proceeds/margin before permitting additional account spending."""
        if not math.isfinite(state.cash_balance) or any(not math.isfinite(p.qty) for p in state.positions.values()):
            raise ValueError('Short account requires finite cash and holdings')
        collateral=self.collateral(state,prices,timestamp)
        if collateral and state.cash_balance+1e-10<collateral:
            raise ValueError('insufficient_cash_collateral')
        return collateral

    def to_dict(self) -> dict[str,object]:
        """Retain all conditional borrowing and collateral assumptions."""
        return {'start':self.start.isoformat(),'end':self.end.isoformat(),'security_symbols':dict(self.security_symbols),
                'rates':[r.to_dict() for r in self.rates],'collateral_ratio':self.collateral_ratio,
                'max_mark_age_seconds':self.max_mark_age.total_seconds(),'availability_assumption':self.availability_assumption,
                'fee_convention':self.fee_convention,'collateral_interest':self.collateral_interest,
                'classification':'conditional_research_not_historical_deployability'}

    @property
    def policy_id(self) -> str:
        """Identify exact rate/source/availability/collateral assumptions."""
        return 'short-policy:'+hashlib.sha256(json.dumps(self.to_dict(),sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class ShortAccountAccrual:
    """Cash interest and stock-loan fees reconciled to one resulting cash balance."""

    cash_before: float
    cash_after: float
    cash_interest: float
    borrow_fee: float
    collateral: float


def calculate_short_account_accrual(*, cash_policy:CashFinancingPolicy, short_policy:ShortBorrowPolicy,
        state:PortfolioState,prices:Mapping[str,float],start:datetime,end:datetime) -> ShortAccountAccrual:
    """Integrate collateral cash interest and continuous simple stock-loan fees.

    Prices/holdings are fixed over this interval; the replay splits at every
    available price, fill, action and rate change. Solving interest and fees
    together prevents inserting extra strategy decisions from changing cash.
    """
    cash_policy.validate_window(start,end)
    short_policy.validate_window(start,end)
    cash=state.cash_balance
    initial_collateral=short_policy.validate_account(state,prices,start)
    if not any(p.qty<0 for p in state.positions.values()):
        result=calculate_cash_accrual(cash_policy,start=start,end=end,cash_balance=cash)
        return ShortAccountAccrual(cash,result.cash_after,result.amount,0,0)
    boundaries=sorted({start,end,*(r.effective_at for r in cash_policy.rates if start<r.effective_at<end),
                        *(r.effective_at for r in short_policy.rates if start<r.effective_at<end)})
    total_fee=0.0
    collateral=initial_collateral
    for left,right in zip(boundaries,boundaries[1:]):
        collateral=short_policy.validate_account(PortfolioState(state.positions,cash),prices,left)
        point=next(p for p in reversed(cash_policy.rates) if p.effective_at<=left)
        seconds=(right-left).total_seconds()
        annual_fee=math.fsum(-p.qty*prices[s]*short_policy.rate_at(s,left).annual_rate
                             for s,p in state.positions.items() if p.qty<0)
        fee_per_second=annual_fee/YEAR_SECONDS
        growth=math.log1p(point.cash_rate)/YEAR_SECONDS
        factor=math.expm1(growth*seconds)
        integrated_fee=fee_per_second*(factor/growth if growth else seconds)
        cash+=(cash-collateral)*factor-integrated_fee
        total_fee+=fee_per_second*seconds
        if not math.isfinite(cash):
            raise ValueError('Short financing overflows supported cash range')
    return ShortAccountAccrual(state.cash_balance,cash,cash-state.cash_balance+total_fee,total_fee,collateral)
