"""Whole-account target validation against supplied exposure models and limits."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import math
from types import MappingProxyType
from typing import Mapping

from trader.market_data.availability import utc_timestamp
from trader.portfolio.models import PortfolioState
from .models import RebalancePlan


def _finite(value: float) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


@dataclass(frozen=True)
class ExposureRange:
    """Inclusive lower and upper NAV-weight limits for signed exposure."""

    lower: float
    upper: float

    def __post_init__(self) -> None:
        """Reject nonfinite and inverted bounds."""
        if not _finite(self.lower) or not _finite(self.upper) or self.lower > self.upper:
            raise ValueError("Exposure bounds must be finite and ordered")


@dataclass(frozen=True)
class PortfolioMandate:
    """Declared limits; no optimizer or implicit limit selection is supplied.

    Attributes:
        mandate_id: Versioned identity of the supplied mandate.
        gross_max: Maximum sum of absolute position weights.
        net: Permitted signed sum of position weights.
        per_name_max: Maximum absolute weight for every security.
        sector_net: Required signed ranges by sector, including zero exposures.
        beta: Permitted sum of signed weight times supplied security beta.
        max_input_age: Maximum age of the supplied exposure/mark observation.
        cash_min: Optional minimum signed cash/NAV after the supplied cost reserve.
    """

    mandate_id: str
    gross_max: float
    net: ExposureRange
    per_name_max: float
    sector_net: Mapping[str, ExposureRange]
    beta: ExposureRange
    max_input_age: timedelta
    cash_min: float | None = None

    def __post_init__(self) -> None:
        """Freeze the supplied ranges and reject ambiguous numeric limits."""
        if not self.mandate_id.strip() or any(not _finite(v) or v < 0 for v in (self.gross_max, self.per_name_max)):
            raise ValueError("Mandate identity and finite nonnegative gross/name limits are required")
        if self.max_input_age < timedelta(0) or (self.cash_min is not None and not _finite(self.cash_min)):
            raise ValueError("Mandate requires nonnegative input age and finite cash floor")
        if any(not key.strip() or not isinstance(value, ExposureRange) for key, value in self.sector_net.items()):
            raise ValueError("Sector constraints require named exposure ranges")
        object.__setattr__(self, "sector_net", MappingProxyType(dict(sorted(self.sector_net.items()))))

    def to_dict(self) -> dict[str, object]:
        """Return complete retained mandate assumptions for reproduction."""
        return {"mandate_id": self.mandate_id, "gross_max": self.gross_max, "net": asdict(self.net),
                "per_name_max": self.per_name_max, "sector_net": {k: asdict(v) for k, v in self.sector_net.items()},
                "beta": asdict(self.beta), "max_input_age_seconds": self.max_input_age.total_seconds(),
                "cash_min": self.cash_min}


@dataclass(frozen=True)
class ExposureInputs:
    """Point-in-time marks and supplied factor model for every held/target security.

    All maps use canonical account symbols. The caller owns model estimation and
    source validity. A single conservative observation/availability pair covers
    this snapshot; missing, future or stale inputs cannot pass validation.
    """

    observed_at: datetime
    available_at: datetime
    source_ref: str
    prices: Mapping[str, float]
    sectors: Mapping[str, str]
    betas: Mapping[str, float]
    cost_reserve: float = 0.0

    def __post_init__(self) -> None:
        """Freeze model inputs and validate finite marks, betas and declared costs."""
        observed, available = utc_timestamp(self.observed_at), utc_timestamp(self.available_at)
        if available < observed or not self.source_ref.strip():
            raise ValueError("Exposure inputs require ordered observation/availability and a source")
        if any(not _finite(p) or p <= 0 for p in self.prices.values()):
            raise ValueError("Exposure prices must be finite and positive")
        if any(not _finite(beta) for beta in self.betas.values()):
            raise ValueError("Exposure betas must be finite")
        if not _finite(self.cost_reserve) or self.cost_reserve < 0:
            raise ValueError("Cost reserve must be finite and nonnegative")
        object.__setattr__(self, "observed_at", observed)
        object.__setattr__(self, "available_at", available)
        for name in ("prices", "sectors", "betas"):
            object.__setattr__(self, name, MappingProxyType(dict(sorted(getattr(self, name).items()))))

    def to_dict(self) -> dict[str, object]:
        """Retain the supplied model and marks, not only a pass/fail flag."""
        return {"observed_at": self.observed_at.isoformat(), "available_at": self.available_at.isoformat(),
                "source_ref": self.source_ref, "prices": dict(self.prices), "sectors": dict(self.sectors),
                "betas": dict(self.betas), "cost_reserve": self.cost_reserve}


def assess_rebalance_mandate(plan: RebalancePlan, *, account: PortfolioState,
                             mandate: PortfolioMandate, inputs: ExposureInputs) -> dict[str, object]:
    """Assess the complete posttrade target without editing any target quantity.

    Returns retained input evidence, projected cash/NAV, all exposure measures and
    explicit violation codes. Marks are decision-time estimates, not future fills.
    Missing/stale model coverage and invalid NAV reject the entire target book.
    """
    evidence = {"mandate": mandate.to_dict(), "inputs": inputs.to_dict()}
    violations: list[str] = []
    if inputs.available_at > plan.decision_at:
        violations.append("future_exposure_inputs")
    if plan.decision_at - inputs.observed_at > mandate.max_input_age:
        violations.append("stale_exposure_inputs")
    if not _finite(account.cash_balance) or any(not _finite(p.qty) for p in account.positions.values()):
        raise ValueError("Mandate account must have finite cash and holdings")
    current = {symbol: position.qty for symbol, position in account.positions.items() if position.qty != 0}
    desired = dict(current)
    for target in plan.targets:
        if target.current_qty != current.get(target.symbol, 0):
            violations.append("account_changed:" + target.symbol)
        if target.blocked_reason:
            violations.append("blocked_target:" + target.symbol)
        desired[target.symbol] = target.desired_qty
    symbols = sorted(set(current) | {symbol for symbol, qty in desired.items() if qty != 0})
    for symbol in symbols:
        if symbol not in inputs.prices or symbol not in inputs.betas or not inputs.sectors.get(symbol):
            violations.append("missing_exposure_input:" + symbol)
        elif inputs.sectors[symbol] not in mandate.sector_net:
            violations.append("undeclared_sector:" + inputs.sectors[symbol])
    if violations:
        return {**evidence, "accepted": False, "violations": sorted(set(violations)), "measures": None}
    nav = math.fsum([account.cash_balance, *(current.get(s, 0) * inputs.prices[s] for s in symbols), -inputs.cost_reserve])
    cash = account.cash_balance - math.fsum((desired.get(s, 0) - current.get(s, 0)) * inputs.prices[s] for s in symbols) - inputs.cost_reserve
    if not math.isfinite(nav) or nav <= 0 or not math.isfinite(cash):
        return {**evidence, "accepted": False, "violations": ["nonpositive_or_invalid_nav"], "measures": None}
    weights = {s: desired.get(s, 0) * inputs.prices[s] / nav for s in symbols}
    gross, net = math.fsum(abs(w) for w in weights.values()), math.fsum(weights.values())
    beta = math.fsum(weights[s] * inputs.betas[s] for s in symbols)
    sectors = {sector: math.fsum(weights[s] for s in symbols if inputs.sectors[s] == sector) for sector in mandate.sector_net}
    tolerance = 1e-12
    def within(value: float, limits: ExposureRange) -> bool:
        return limits.lower - tolerance <= value <= limits.upper + tolerance
    if gross > mandate.gross_max + tolerance:
        violations.append("gross_limit")
    if not within(net, mandate.net):
        violations.append("net_limit")
    if not within(beta, mandate.beta):
        violations.append("beta_limit")
    violations.extend("name_limit:" + s for s, w in weights.items() if abs(w) > mandate.per_name_max + tolerance)
    violations.extend("sector_limit:" + sector for sector, weight in sectors.items() if not within(weight, mandate.sector_net[sector]))
    if mandate.cash_min is not None and cash / nav < mandate.cash_min - tolerance:
        violations.append("cash_limit")
    return {**evidence, "accepted": not violations, "violations": sorted(violations),
            "measures": {"nav": nav, "cash": cash, "cash_weight": cash / nav, "gross": gross,
                         "net": net, "beta": beta, "name_weights": weights, "sector_net": sectors}}
