"""Maintained strategy consumers for host-provided model prediction inputs."""

from __future__ import annotations

import math
from typing import Mapping, Sequence

from trader.portfolio import Position
from trader.predictions import RuntimePredictionBinding, StrategyPrediction, canonical_json_hash
from trader.strategies import SignalObservation, Strategy, StrategyContext, StrategyOutput
from trader.strategy_metadata import StrategyInfo


class PredictionDrivenStrategy(Strategy):
    """Interpret bounded prediction inputs through one declared consumer policy."""

    def __init__(
        self,
        *,
        symbols: Sequence[str],
        asset_class: str,
        timeframe: str,
        prediction_bindings: Sequence[RuntimePredictionBinding],
        prediction_binding_name: str,
        input_name: str,
        consumer_kind: str = "directional",
        order_qty: float = 1.0,
        decision_threshold: float = 0.0,
        long_count: int = 1,
        short_count: int = 1,
        long_regime: str = "risk_on",
        short_regime: str = "risk_off",
        active_regime: str = "active",
    ) -> None:
        self._symbols = tuple(str(item).strip().upper() for item in symbols if str(item).strip())
        self._asset_class = str(asset_class)
        self._timeframe = str(timeframe)
        by_name = {item.binding_name: item for item in prediction_bindings}
        try:
            self._binding = by_name[str(prediction_binding_name)]
        except KeyError as exc:
            raise ValueError(f"unknown runtime prediction binding: {prediction_binding_name}") from exc
        if set(by_name) != {str(prediction_binding_name)}:
            raise ValueError("maintained prediction strategy requires exactly its declared binding")
        self._input_name = str(input_name).strip()
        self._consumer_kind = str(consumer_kind)
        self._order_qty = _positive(order_qty, "order_qty")
        self._decision_threshold = _non_negative(decision_threshold, "decision_threshold")
        self._long_count = _positive_integer(long_count, "long_count")
        self._short_count = _positive_integer(short_count, "short_count")
        self._long_regime = str(long_regime)
        self._short_regime = str(short_regime)
        self._active_regime = str(active_regime)
        if not self._symbols or not self._input_name:
            raise ValueError("prediction strategy symbols and input_name are required")
        if self._consumer_kind not in {"directional", "ranking", "regime", "gating", "allocation"}:
            raise ValueError(f"unsupported prediction strategy consumer_kind: {self._consumer_kind}")
        if self._consumer_kind in {"ranking", "allocation"} and self._binding.decision_scope != "universe_snapshot":
            raise ValueError(f"{self._consumer_kind} prediction consumers require universe_snapshot scope")
        identity = {
            "symbols": self._symbols,
            "asset_class": self._asset_class,
            "timeframe": self._timeframe,
            "deployment_id": self._binding.deployment_id,
            "deployment_validation_id": self._binding.deployment_validation_id,
            "mapper_id": self._binding.mapper.mapper_id,
            "input_name": self._input_name,
            "consumer_kind": self._consumer_kind,
            "order_qty": self._order_qty,
            "decision_threshold": self._decision_threshold,
            "long_count": self._long_count,
            "short_count": self._short_count,
            "long_regime": self._long_regime,
            "short_regime": self._short_regime,
            "active_regime": self._active_regime,
        }
        self._strategy_id = f"prediction_driven:{canonical_json_hash(identity)[:20]}"

    @property
    def strategy_id(self) -> str:
        """Return the deterministic consumer identity."""
        return self._strategy_id

    @property
    def evaluation_scope(self) -> str:
        """Expose the binding's per-symbol or universe scope to the host."""
        return self._binding.decision_scope

    @property
    def required_lookback(self) -> int:
        """Return the provider warmup required before prediction inputs exist."""
        return self._binding.required_lookback

    @property
    def strategy_input_providers(self) -> tuple[RuntimePredictionBinding, ...]:
        """Return the host-owned prediction provider for context materialization."""
        return (self._binding,)

    @property
    def strategy_info(self) -> StrategyInfo:
        """Return stable prediction consumer metadata."""
        return StrategyInfo(
            strategy_id=self.strategy_id,
            name="prediction_driven",
            version="1",
            description="Consumes validated host-provided model predictions.",
            parameters={
                "symbols": list(self._symbols),
                "asset_class": self._asset_class,
                "timeframe": self._timeframe,
                "input_name": self._input_name,
                "consumer_kind": self._consumer_kind,
                "order_qty": self._order_qty,
            },
            author="trader_standard",
            source=f"{type(self).__module__}.{type(self).__qualname__}",
        )

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Consume immutable prediction inputs and return bounded orders/evidence."""
        raw = next((item for item in context.inputs.values if item.name == self._input_name), None)
        if raw is None:
            return StrategyOutput()
        payload = raw.to_dict()
        inputs = tuple(
            StrategyPrediction(
                name=self._input_name,
                value=record.get("value"),
                symbol=record.get("symbol"),
                source_output_names=tuple(str(name) for name in record.get("source_output_names", ())),
                metadata=record.get("metadata", {}),
            )
            for record in payload["value"]
        )
        if not inputs:
            return StrategyOutput()
        if self._consumer_kind == "directional":
            targets = {str(item.symbol): self._order_qty * _direction(item.value, self._decision_threshold)
                       for item in inputs if item.symbol}
        elif self._consumer_kind == "ranking":
            targets = self._ranking_targets(inputs)
        elif self._consumer_kind == "allocation":
            targets = self._allocation_targets(inputs, context)
        elif self._consumer_kind == "regime":
            targets = {str(item.symbol): self._order_qty if item.value == self._long_regime
                       else -self._order_qty if item.value == self._short_regime else 0.0
                       for item in inputs if item.symbol}
        else:
            targets = {str(item.symbol): self._order_qty if item.value is True or item.value == self._active_regime else 0.0
                       for item in inputs if item.symbol}
        positions = context.account.positions if context.account is not None else {}
        signals = tuple(
            SignalObservation(
                signal_name=self._input_name,
                symbol=item.symbol,
                evaluation_scope=self.evaluation_scope,
                value=_number(item.value, self._input_name),
                target_qty=targets.get(str(item.symbol)) if item.symbol else None,
                provenance={
                    "provider_id": payload["provider_id"],
                    "source_output_names": list(item.source_output_names),
                    "prediction_symbol": item.symbol,
                    **dict(payload["provenance"]),
                },
            )
            for item in inputs
            if item.symbol and _is_numeric(item.value)
        )
        orders = tuple(
            order
            for symbol, target in sorted(targets.items())
            if (order := _target_order(
                symbol=symbol,
                target_qty=target,
                current_qty=positions.get(symbol, Position(symbol, 0.0, None)).qty,
                decision_evidence=dict(payload["provenance"]),
            )) is not None
        )
        return StrategyOutput(orders=orders, signals=signals)

    def _ranking_targets(self, inputs: Sequence[StrategyPrediction]) -> dict[str, float]:
        ranked = sorted(
            ((str(item.symbol), _number(item.value, self._input_name)) for item in inputs if item.symbol),
            key=lambda item: (-item[1], item[0]),
        )
        targets = {symbol: 0.0 for symbol, _ in ranked}
        for symbol, _ in ranked[: self._long_count]:
            targets[symbol] = self._order_qty
        for symbol, _ in ranked[-self._short_count:]:
            targets[symbol] = -self._order_qty
        return targets

    def _allocation_targets(self, inputs: Sequence[StrategyPrediction], context: StrategyContext) -> dict[str, float]:
        prices = {
            symbol: float(context.windows[symbol][0].close)
            for symbol in context.symbols
            if context.windows.get(symbol)
        }
        account = context.account
        if account is None:
            raise ValueError("allocation prediction consumer requires an account snapshot")
        value = account.cash_balance + sum(
            position.qty * prices.get(symbol, position.avg_price or 0.0)
            for symbol, position in account.positions.items()
        )
        if value <= 0:
            raise ValueError("allocation prediction consumer requires positive portfolio value")
        targets: dict[str, float] = {}
        for item in inputs:
            if not item.symbol or item.symbol not in prices:
                raise ValueError(f"allocation prediction is missing a current price for {item.symbol}")
            targets[item.symbol] = value * _number(item.value, self._input_name) / prices[item.symbol]
        return targets


def build_prediction_driven_strategy(**kwargs: object) -> PredictionDrivenStrategy:
    """Factory entrypoint for canonical implementation registration."""
    return PredictionDrivenStrategy(**kwargs)  # type: ignore[arg-type]


def _target_order(*, symbol: str, target_qty: float, current_qty: float,
                  decision_evidence: Mapping[str, object]) -> Mapping[str, object] | None:
    delta = target_qty - current_qty
    if abs(delta) < 1e-12:
        return None
    return {
        "symbol": symbol,
        "side": "buy" if delta > 0 else "sell",
        "qty": abs(delta),
        "order_type": "market",
        "decision_evidence": dict(decision_evidence),
    }


def _is_numeric(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _direction(value: object, threshold: float) -> float:
    number = _number(value, "directional prediction")
    return 1.0 if number > threshold else -1.0 if number < -threshold else 0.0


def _number(value: object, label: str) -> float:
    if not _is_numeric(value):
        raise ValueError(f"{label} must be finite numeric content")
    return float(value)


def _positive(value: object, label: str) -> float:
    number = _number(value, label)
    if number <= 0:
        raise ValueError(f"{label} must be positive")
    return number


def _non_negative(value: object, label: str) -> float:
    number = _number(value, label)
    if number < 0:
        raise ValueError(f"{label} must be non-negative")
    return number


def _positive_integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value
