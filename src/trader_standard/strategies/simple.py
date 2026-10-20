"""Portable simple strategy built from maintained signal implementations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from trader.signal_generators import SignalGenerator
from trader.strategies import SignalObservation, Strategy, StrategyContext, StrategyOutput
from trader.strategy_metadata import StrategyInfo

from trader_standard.bar_signals import compute_signal_evaluations, max_window_for_signals


@dataclass(frozen=True)
class SimpleStrategy(Strategy):
    """Map a primary scalar signal to bounded buy/sell order intents.

    Signal calculations are pure. The host persists the returned signal and
    indicator observations and applies risk and broker policy after evaluation.
    """

    signal_generator: SignalGenerator
    primary_signal: str
    target_qty_when_positive: float = 1.0

    @property
    def strategy_id(self) -> str:
        """Return the stable simple strategy identifier."""
        return "simple"

    @property
    def required_lookback(self) -> int:
        """Return the largest signal window required by this strategy."""
        return max_window_for_signals(self.signal_generator.signals)

    @property
    def strategy_info(self) -> StrategyInfo:
        """Return serializable strategy provenance and configuration."""
        return StrategyInfo(
            strategy_id=self.strategy_id,
            name="simple",
            version="1",
            description="Portfolio-unaware signal-to-order strategy.",
            parameters={
                "primary_signal": self.primary_signal,
                "target_qty_when_positive": self.target_qty_when_positive,
                "signals": [signal.name for signal in self.signal_generator.signals],
            },
            author="trader_standard",
            source=f"{type(self).__module__}.{type(self).__qualname__}",
        )

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Evaluate each context symbol and return orders plus signal evidence."""
        signals: list[SignalObservation] = []
        orders: list[Mapping[str, object]] = []
        evidence_scope = "universe_snapshot" if len(context.symbols) > 1 else "per_symbol"
        for symbol in context.symbols:
            evaluations = compute_signal_evaluations(
                signals=self.signal_generator.signals,
                bars=context.windows.get(symbol, ()),
                symbol=symbol,
            )
            for name, evaluation in evaluations.items():
                value = float(evaluation.value)
                target_qty = None
                if name == self.primary_signal:
                    target_qty = float(self.target_qty_when_positive) if value != 0.0 else 0.0
                signals.append(
                    SignalObservation(
                        signal_name=name,
                        symbol=symbol,
                        evaluation_scope=evidence_scope,
                        value=value,
                        target_qty=target_qty,
                        provenance={"strategy_id": self.strategy_id},
                        indicators=tuple(evaluation.observations),
                    )
                )
            primary = evaluations.get(self.primary_signal)
            if primary is None or primary.value == 0.0 or self.target_qty_when_positive <= 0.0:
                continue
            orders.append({
                "symbol": symbol,
                "side": "buy" if primary.value > 0.0 else "sell",
                "qty": float(self.target_qty_when_positive),
                "order_type": "market",
            })
        return StrategyOutput(orders=tuple(orders), signals=tuple(signals))
