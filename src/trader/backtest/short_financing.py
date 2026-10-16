"""Chronological conditional borrowing over completed marks and actual raw fills."""

from datetime import datetime
from typing import Callable,Mapping,Sequence

from trader.market_data.availability import bar_available_at
from trader.portfolio import EquityAccountActions,PortfolioState
from trader.portfolio.financing import CashFinancingPolicy
from trader.portfolio.financing.shorts import ShortBorrowPolicy
from trader.portfolio.financing.short_persistence import persist_short_account_accrual
from trader.signals import Bar
from .cash_financing import CashFinancingReplay


class ShortFinancingReplay(CashFinancingReplay):
    """Accrue collateral cash and stock-loan costs independently of strategy frequency."""

    def __init__(self,cash_policy:CashFinancingPolicy,short_policy:ShortBorrowPolicy,*,start:datetime,end:datetime,
                 bars_by_symbol:Mapping[str,Sequence[Bar]],actions:EquityAccountActions|None,
                 fill_marks:Callable[[],Mapping[str,tuple[datetime,float]]]) -> None:
        """Bind covered policies and known-price inputs without procuring hidden loan data."""
        super().__init__(cash_policy,start=start,end=end)
        short_policy.validate_window(start,end)
        self.short_policy=short_policy
        self._bars=bars_by_symbol
        self._actions=actions
        self._fill_marks=fill_marks

    def extra_boundaries(self) -> tuple[datetime,...]:
        """Include every available price/rate boundary, even without a strategy decision."""
        candidates={bar_available_at(bar) for bars in self._bars.values() for bar in bars}
        candidates.update(point.effective_at for point in self.short_policy.rates)
        candidates.update(point.effective_at for point in self.policy.rates)
        return tuple(sorted(at for at in candidates if self._last_timestamp<=at<=self._end))

    def marks_at(self,timestamp:datetime,symbols:Sequence[str],*,overrides:Mapping[str,float]|None=None):
        """Select known positive-activity marks, adjusting old share units only for known splits."""
        prices,evidence={},{}
        fills=self._fill_marks()
        mapping=dict(self._actions.security_symbols) if self._actions else {}
        for symbol in symbols:
            candidates=[bar for bar in self._bars.get(symbol,()) if bar_available_at(bar)<=timestamp
                        and bar.volume>0 and (bar.trade_count is None or bar.trade_count>0)]
            bar=max(candidates,key=bar_available_at) if candidates else None
            price,at,unit_at,kind=(bar.close,bar_available_at(bar),bar.timing.interval_start,'completed_close') if bar else (None,None,None,None)
            fill=fills.get(symbol)
            if fill is not None and fill[0]<=timestamp and (at is None or fill[0]>=at):
                at,price=fill
                unit_at,kind=at,'actual_fill_raw_open'
            if overrides is not None and symbol in overrides:
                price,at,unit_at,kind=overrides[symbol],timestamp,timestamp,'candidate_raw_open'
            if price is None or timestamp-at>self.short_policy.max_mark_age:
                raise ValueError('missing_or_stale_borrow_mark:'+symbol)
            splits=[]
            if self._actions is not None:
                for action in self._actions.evidence.actions:
                    if (action.kind=='split' and mapping.get(action.security_id)==symbol
                            and unit_at<action.effective_at<=timestamp):
                        price/=action.value
                        splits.append(action.action_id)
            prices[symbol]=price
            evidence[symbol]={'available_at':at.isoformat(),'kind':kind,'split_unit_adjustments':splits}
        return prices,evidence

    def admission_reason(self,state:PortfolioState,timestamp:datetime,overrides:Mapping[str,float]) -> str|None:
        """Return an explicit short-loan/collateral rejection before any fill commits."""
        try:
            prices,_=self.marks_at(timestamp,[s for s,p in state.positions.items() if p.qty<0],overrides=overrides)
            self.short_policy.validate_account(state,prices,timestamp)
        except ValueError as exc:
            return str(exc)
        return None

    def advance(self,timestamp:datetime,*,portfolio,store,run_id:str) -> bool:
        """Accrue on the preceding actual holdings and known marks before account changes."""
        if timestamp==self._last_timestamp:
            return False
        symbols=[s for s,p in portfolio.positions.items() if p.qty<0]
        prices,evidence=self.marks_at(self._last_timestamp,symbols)
        applied=persist_short_account_accrual(store=store,run_id=run_id,portfolio=portfolio,cash_policy=self.policy,
            short_policy=self.short_policy,prices=prices,mark_evidence=evidence,start=self._last_timestamp,end=timestamp)
        self._last_timestamp=timestamp
        return applied
