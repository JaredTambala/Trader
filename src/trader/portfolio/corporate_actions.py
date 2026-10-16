"""Raw-price equity account transformations and explicit distribution conventions."""

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math

from trader.market_data.equity.corporate_actions import CorporateActionEvidence, EquityCorporateAction
from trader.market_data.equity.snapshots import EquitySnapshot
from .models import PortfolioState, Position


@dataclass(frozen=True)
class AccountSplit:
    """Retained effective-time share ratio for reconstructing a fill cost basis."""

    effective_at: datetime
    symbol: str
    ratio: float


@dataclass(frozen=True)
class EquityAccountActions:
    """Bind account actions to raw executable inputs and an explicit cash convention.

    Attributes:
        snapshot_id: Retained raw-price capture used by the account.
        evidence: Complete effective-date action evidence with knowledge times.
        security_symbols: Stable security identity to trading-symbol mapping.
        distribution_cash_timing: Must explicitly select ``effective_at``. This
            baseline credits/debits distributions at their effective instant;
            payable-date receivables, tax and settlement lags are not modelled.
    """

    snapshot_id: str
    evidence: CorporateActionEvidence
    security_symbols: tuple[tuple[str, str], ...]
    distribution_cash_timing: str

    @classmethod
    def for_snapshot(cls, snapshot: EquitySnapshot, evidence: CorporateActionEvidence, *,
                     distribution_cash_timing: str) -> "EquityAccountActions":
        """Validate raw prices and freeze the account's source/action linkage."""
        if snapshot.source.adjustment != "raw":
            raise ValueError("Account actions require raw prices; adjusted dividends would be counted twice")
        return cls(snapshot.snapshot_id, evidence,
                   tuple((security, symbol) for symbol, security in snapshot.source.security_ids),
                   distribution_cash_timing)

    def __post_init__(self) -> None:
        """Reject incomplete evidence, ambiguous identities and unsupported economics."""
        if not self.snapshot_id or self.distribution_cash_timing != "effective_at":
            raise ValueError("Account actions require an explicit effective_at distribution cash convention")
        identities = dict(self.security_symbols)
        if len(identities) != len(self.security_symbols) or len(set(identities.values())) != len(identities):
            raise ValueError("Account security/symbol mapping must be one-to-one")
        if not identities or not self.evidence.complete or not set(identities) <= set(self.evidence.security_ids):
            raise ValueError("Account actions require complete evidence for every retained security")
        for action in self.evidence.actions:
            if action.kind not in {"split", "cash_dividend"} or action.currency != "USD":
                raise ValueError("Only USD splits and cash dividends are supported by equity account actions")
            if action.known_at is None or action.known_at > action.effective_at:
                raise ValueError("Account actions require knowledge evidence no later than effectiveness")
        object.__setattr__(self, "security_symbols", tuple(sorted(self.security_symbols)))

    def in_window(self, start: datetime, end: datetime) -> tuple[EquityCorporateAction, ...]:
        """Select actions in a completely covered account interval, splits first on ties."""
        if not self.evidence.start <= start <= end <= self.evidence.end:
            raise ValueError("Corporate-action evidence does not cover the replay decision window")
        identities = dict(self.security_symbols)
        return tuple(action for action in self.evidence.actions
                     if start <= action.effective_at <= end and action.security_id in identities)

    def to_dict(self) -> dict[str, object]:
        """Return retained policy and evidence needed to interpret account economics."""
        return {"snapshot_id": self.snapshot_id, "evidence": self.evidence.to_dict(),
                "security_symbols": dict(self.security_symbols),
                "distribution_cash_timing": self.distribution_cash_timing}

    @property
    def policy_id(self) -> str:
        """Identify both the action revision and the declared distribution convention."""
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return "equity-account-actions-v1:" + hashlib.sha256(payload.encode()).hexdigest()


def apply_equity_account_action(state: PortfolioState, *, symbol: str,
                               action: EquityCorporateAction) -> PortfolioState:
    """Apply a split or effective-time cash distribution to signed holdings.

    Splits preserve total cost basis; dividends credit longs and debit shorts.
    This pure calculation does not place orders, apply statistical adjustment,
    perform reinvestment or decide when a historical action was knowable.
    """
    if not math.isfinite(state.cash_balance):
        raise ValueError("Account cash must be finite")
    positions = dict(state.positions)
    position = positions.get(symbol)
    qty = position.qty if position is not None else 0.0
    if not math.isfinite(qty) or (position is not None and position.avg_price is not None
                                and not math.isfinite(position.avg_price)):
        raise ValueError("Account position and cost basis must be finite")
    cash = state.cash_balance
    if action.kind == "split":
        if position is not None:
            positions[symbol] = Position(symbol, qty * action.value,
                                         None if position.avg_price is None else position.avg_price / action.value)
    elif action.kind == "cash_dividend":
        cash += qty * action.value
    else:
        raise ValueError(f"Unsupported account corporate action: {action.kind}")
    if not math.isfinite(cash) or any(not math.isfinite(p.qty) for p in positions.values()):
        raise ValueError("Corporate action produces non-finite account state")
    return PortfolioState(positions, cash)
