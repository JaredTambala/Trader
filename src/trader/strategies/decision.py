"""Bounded strategy inputs for application-owned strategy and feature code.

Host adapters materialize bounded windows before calling user code. These values
contain no store, broker, mutable account or reference to the full replay reader.
They prevent accidental authority leakage; they are not an OS security boundary.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import TYPE_CHECKING, Mapping, Sequence

if TYPE_CHECKING:
    from .result import StrategyOutput
import math

from trader.market_data import RecentBarReader, RecentBarRequest
from trader.market_data.availability import bar_available_at
from trader.portfolio import PortfolioState
from trader.signals import Bar

from .inputs import StrategyInputs


@dataclass(frozen=True)
class TrainingLabel:
    """Host-supplied scalar training outcome with explicit maturity and identity."""

    label_id: str
    available_at: datetime
    value: float

    def __post_init__(self) -> None:
        """Normalize maturity and reject anonymous or nonfinite outcomes."""
        if not self.label_id or not math.isfinite(self.value):
            raise ValueError("Training label requires identity and finite value")
        object.__setattr__(self, "available_at", _utc(self.available_at))


@dataclass(frozen=True)
class StrategyContext:
    """Immutable information cutoff, scope, account and historical windows.

    Historical requests may move backwards within the materialized window; they
    cannot expand its declared scope, lookback or information cutoff. Training code
    must also check label outcome maturity with ``require_available``.
    """

    as_of_ts: datetime
    symbols: tuple[str, ...]
    asset_class: str
    timeframe: str
    account: PortfolioState | None
    windows: Mapping[str, tuple[Bar, ...]]
    lookback: int
    training_labels: tuple[TrainingLabel, ...] = ()
    inputs: StrategyInputs = StrategyInputs()

    def __post_init__(self) -> None:
        """Detach nested mutable mappings from their host-owned originals."""
        object.__setattr__(self, "as_of_ts", _utc(self.as_of_ts))
        object.__setattr__(self, "training_labels", tuple(self.training_labels))
        if not isinstance(self.inputs, StrategyInputs):
            raise TypeError("strategy inputs must be StrategyInputs")
        for label in self.training_labels:
            self.require_available(label.available_at)
        object.__setattr__(
            self,
            "windows",
            MappingProxyType({k: tuple(v) for k, v in self.windows.items()}),
        )
        if self.account is not None:
            object.__setattr__(
                self,
                "account",
                PortfolioState(
                    MappingProxyType(dict(self.account.positions)),
                    self.account.cash_balance,
                ),
            )

    def require_available(self, available_at: datetime) -> None:
        """Reject an observation or training label not mature at this decision."""
        if _utc(available_at) > self.as_of_ts:
            raise ValueError("Observation or training label exceeds the strategy information cutoff")

    def read(self, request: RecentBarRequest) -> Sequence[Bar]:
        """Read only the materialized scope; reject future and oversized requests."""
        if request.as_of_ts > self.as_of_ts:
            raise ValueError("Recent-bar request exceeds the strategy information cutoff")
        if (
            request.symbol not in self.symbols
            or request.asset_class != self.asset_class
            or request.timeframe != self.timeframe
        ):
            raise ValueError(
                "Recent-bar request is outside the declared strategy scope"
            )
        if request.limit > self.lookback:
            raise ValueError("Recent-bar request exceeds the declared lookback")
        return tuple(
            bar
            for bar in self.windows[request.symbol]
            if bar_available_at(bar) <= request.as_of_ts
        )[: request.limit]


def materialize_strategy_context(
    *,
    decision_ts: datetime,
    symbols: Sequence[str],
    asset_class: str,
    timeframe: str,
    lookback: int,
    reader: RecentBarReader,
    account: PortfolioState | None = None,
    training_labels: Sequence[TrainingLabel] = (),
) -> StrategyContext:
    """Read bounded windows on the host and discard the reader before dispatch.

    Validate returned availability as well as the request: a faulty adapter must
    not introduce a future observation into a closed user-code input.
    """
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 0:
        raise ValueError("Strategy lookback must be a nonnegative integer")
    cutoff = _utc(decision_ts)
    requests = tuple(
        RecentBarRequest(symbol, asset_class, timeframe, cutoff, max(lookback, 1))
        for symbol in symbols
    )
    if not requests or len({r.symbol for r in requests}) != len(requests):
        raise ValueError("Strategy symbols must be nonempty and unique")
    windows = {}
    for request in requests:
        bars = tuple(reader.read(request)) if lookback else ()
        if len(bars) > lookback or any(bar_available_at(bar) > cutoff for bar in bars):
            raise ValueError(
                "Reader returned bars outside the bounded strategy request"
            )
        windows[request.symbol] = bars
    return StrategyContext(
        cutoff,
        tuple(r.symbol for r in requests),
        requests[0].asset_class,
        requests[0].timeframe,
        account,
        windows,
        lookback,
        tuple(training_labels),
    )


class Strategy(ABC):
    """Portable strategy consuming closed inputs and returning bounded output.

    A fresh instance is constructed per run/trial. Instance state may persist
    between that run's decisions. Restart requires a fresh instance and replay;
    arbitrary object deserialization or implicit state restoration is unsupported.
    """

    evaluation_scope = "per_symbol"
    required_lookback = 0

    @property
    @abstractmethod
    def strategy_id(self) -> str:
        """Identify the strategy implementation and version."""

    @abstractmethod
    def evaluate(self, context: StrategyContext) -> "StrategyOutput":
        """Return candidate intents and bounded producer evidence."""


def _utc(value: datetime) -> datetime:
    return (
        value.replace(tzinfo=timezone.utc)
        if value.tzinfo is None
        else value.astimezone(timezone.utc)
    )
