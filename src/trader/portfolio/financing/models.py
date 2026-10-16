"""Explicit rate schedules and decision-frequency-independent cash accrual."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math

from trader.portfolio.models import PortfolioState


@dataclass(frozen=True)
class CashRatePoint:
    """Effective annual credit/debit rates, their knowledge time and source evidence."""

    effective_at: datetime
    available_at: datetime
    cash_rate: float
    borrowing_rate: float
    source_ref: str

    def __post_init__(self) -> None:
        """Reject unknowable rates, undefined growth factors and missing provenance."""
        for timestamp in (self.effective_at, self.available_at):
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Cash rates require aware timestamps")
        object.__setattr__(self, "effective_at", self.effective_at.astimezone(timezone.utc))
        object.__setattr__(self, "available_at", self.available_at.astimezone(timezone.utc))
        if self.available_at > self.effective_at or not self.source_ref.strip():
            raise ValueError("Cash rates need source evidence available by effectiveness")
        if (not math.isfinite(self.cash_rate) or self.cash_rate <= -1
                or not math.isfinite(self.borrowing_rate) or self.borrowing_rate < 0):
            raise ValueError("Cash rate must exceed -1 and borrowing rate must be nonnegative; both finite")

    def to_dict(self) -> dict[str, object]:
        """Return source-identified rates with explicit effective and knowledge clocks."""
        return {"effective_at": self.effective_at.isoformat(), "available_at": self.available_at.isoformat(),
                "cash_rate": self.cash_rate, "borrowing_rate": self.borrowing_rate, "source_ref": self.source_ref}


@dataclass(frozen=True)
class CashFinancingPolicy:
    """A completely covered, explicitly settled effective-annual rate schedule.

    Annual rates use a 365-day elapsed-time year, including weekends. Growth is
    exponential under the declared effective annual factor, so inserting extra
    strategy decisions does not alter interest. This baseline supports long-only
    holdings with positive or negative cash, not interest on short-sale proceeds.
    """

    start: datetime
    end: datetime
    rates: tuple[CashRatePoint, ...]
    accrual_convention: str
    settlement_convention: str

    def __post_init__(self) -> None:
        """Require complete rate coverage and explicit supported accounting conventions."""
        if (self.start.tzinfo is None or self.end.tzinfo is None or self.start > self.end
                or self.accrual_convention != "effective_annual_actual_365"
                or self.settlement_convention != "immediate"):
            raise ValueError("Declare aware coverage, effective_annual_actual_365 accrual and immediate cash settlement")
        object.__setattr__(self, "start", self.start.astimezone(timezone.utc))
        object.__setattr__(self, "end", self.end.astimezone(timezone.utc))
        rates = tuple(sorted(self.rates, key=lambda point: point.effective_at))
        if not rates or rates[0].effective_at > self.start or len({point.effective_at for point in rates}) != len(rates):
            raise ValueError("Cash financing requires nonduplicate rate evidence covering the opening boundary")
        if any(point.effective_at > self.end for point in rates):
            raise ValueError("Rate schedule extends beyond declared coverage")
        object.__setattr__(self, "rates", rates)

    def validate_window(self, start: datetime, end: datetime) -> None:
        """Fail rather than substituting zero outside the supplied rate window."""
        if not self.start <= start <= end <= self.end:
            raise ValueError("Cash rate evidence does not cover the accrual window")

    def validate_account(self, state: PortfolioState) -> None:
        """Reject unqualified short-sale proceeds before a financed fill commits."""
        if not math.isfinite(state.cash_balance) or any(position.qty < 0 for position in state.positions.values()):
            raise ValueError("Cash financing requires finite cash and long-only holdings; short economics are separate")

    def to_dict(self) -> dict[str, object]:
        """Retain the complete rate/source and settlement assumptions for replay."""
        return {"start": self.start.isoformat(), "end": self.end.isoformat(),
                "rates": [point.to_dict() for point in self.rates],
                "accrual_convention": self.accrual_convention, "settlement_convention": self.settlement_convention}

    @property
    def policy_id(self) -> str:
        """Identify rates, source revisions, coverage and accounting conventions together."""
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return "cash-policy:" + hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class CashAccrual:
    """Signed cash change over an explicit interval and rate schedule."""

    start: datetime
    end: datetime
    cash_before: float
    cash_after: float
    amount: float
    kind: str


def calculate_cash_accrual(policy: CashFinancingPolicy, *, start: datetime, end: datetime,
                           cash_balance: float) -> CashAccrual:
    """Integrate effective annual rates, splitting at rate changes without invented rates."""
    policy.validate_window(start, end)
    if not math.isfinite(cash_balance):
        raise ValueError("Cash principal must be finite")
    boundaries = [start, *(point.effective_at for point in policy.rates if start < point.effective_at < end), end]
    logarithmic_growth = []
    for left, right in zip(boundaries, boundaries[1:]):
        point = next(point for point in reversed(policy.rates) if point.effective_at <= left)
        rate = point.cash_rate if cash_balance >= 0 else point.borrowing_rate
        logarithmic_growth.append(math.log1p(rate) * (right - left).total_seconds() / (365 * 86400))
    try:
        amount = cash_balance * math.expm1(math.fsum(logarithmic_growth))
    except OverflowError as exc:
        raise ValueError("Cash accrual overflows the supported numeric range") from exc
    after = cash_balance + amount
    if not math.isfinite(after):
        raise ValueError("Cash accrual produces nonfinite account value")
    return CashAccrual(start, end, cash_balance, after, amount,
                       "cash_interest" if cash_balance >= 0 else "financing_charge")
