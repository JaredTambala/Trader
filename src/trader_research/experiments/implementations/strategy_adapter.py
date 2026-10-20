"""Host-owned bridge from closed research decisions to core execution.

The adapter alone receives the mutable account/store. User callbacks receive
materialized values; no store facade or compatibility translation is exposed.
"""

from datetime import datetime
import json

from typing import Mapping, Sequence

from trader.predictions.domain import canonical_json_hash

from trader.event_store import EventStore
from trader.identifiers import deterministic_signal_event_id
from trader.indicators import IndicatorObservation
from trader.market_data import RecentBarReader
from trader.market_data.recent_bars import StoredRecentBarReader
from trader.portfolio import Portfolio, PortfolioState
from trader.strategies import (
    Strategy,
    StrategyContext,
    StrategyInputProvider,
    StrategyInputs,
    StrategyOutput,
    materialize_strategy_context,
)
from trader.strategies.base import RuntimeStrategy


def validate_strategy_output(
    returned: StrategyOutput,
    context: StrategyContext,
    *,
    evaluation_scope: str | None = None,
) -> StrategyOutput:
    """Apply the same closed-scope output checks at admission and execution."""
    if not isinstance(returned, StrategyOutput):
        raise ValueError("Custom strategy must return StrategyOutput")
    # Reconstruct at the trust boundary: frozen dataclasses may contain mutable
    # nested producer values and must not bypass validation after construction.
    result = StrategyOutput.from_dict(returned.to_dict())
    for observation in result.observations:
        if observation.provenance is None or observation.provenance.decision_ts != context.as_of_ts:
            raise ValueError("observation clock differs from requested information cutoff")
    orders = tuple(dict(order) for order in result.orders)
    if any(
        str(order.get("symbol", "")).strip().upper() not in context.symbols
        for order in orders
    ):
        raise ValueError(
            "Research strategy returned an order outside its evaluation scope"
        )
    for signal in result.signals:
        if evaluation_scope is not None and signal.evaluation_scope != evaluation_scope:
            raise ValueError("strategy signal scope differs from the strategy evaluation scope")
        if signal.symbol is not None and signal.symbol.strip().upper() not in context.symbols:
            raise ValueError("strategy signal is outside the evaluated symbol scope")
        if signal.evaluation_scope == "per_symbol" and signal.symbol is None:
            raise ValueError("per-symbol strategy signals require a symbol")
    return result


class StrategyHost(RuntimeStrategy):
    """Host one freshly constructed portable strategy for exactly one run."""

    def __init__(
        self,
        strategy: Strategy,
        *,
        symbols: Sequence[str],
        asset_class: str,
        timeframe: str,
        implementation_ref: str | None = None,
        input_providers: Sequence[StrategyInputProvider] = (),
    ) -> None:
        """Bind fixed scope; reject implicit reuse or restored object state."""
        self._strategy = strategy
        self._implementation_ref = implementation_ref
        self._symbols = tuple(str(symbol).strip().upper() for symbol in symbols)
        if (
            not self._symbols
            or any(not symbol for symbol in self._symbols)
            or len(set(self._symbols)) != len(self._symbols)
        ):
            raise ValueError("Research symbols must be nonempty and unique")
        self._asset_class = asset_class
        self._timeframe = timeframe
        self._input_providers = tuple(input_providers)
        if any(provider.evaluation_scope != strategy.evaluation_scope for provider in self._input_providers):
            raise ValueError("strategy input provider scope must match strategy scope")
        if len({provider.provider_id for provider in self._input_providers}) != len(self._input_providers):
            raise ValueError("strategy input provider identities must be unique")
        for provider in self._input_providers:
            if isinstance(provider.required_lookback, bool) or not isinstance(provider.required_lookback, int) or provider.required_lookback < 0:
                raise ValueError("strategy input provider lookback must be a nonnegative integer")
        self._run_id: str | None = None
        if strategy.evaluation_scope not in {"per_symbol", "universe_snapshot"}:
            raise ValueError("Unsupported strategy evaluation scope")

    @property
    def strategy_id(self) -> str:
        """Return the user-defined identity."""
        return self._strategy.strategy_id

    @property
    def decision_scope(self) -> str:
        """Return the runtime scope name consumed by the existing cycle pipeline."""
        return self._strategy.evaluation_scope

    @property
    def required_lookback(self) -> int:
        """Return the declared materialized window size."""
        return self._strategy.required_lookback

    def generate_orders(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Use the host's stored completed-bar adapter outside retained replay."""
        return self.generate_orders_with_recent_bar_reader(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=None,
        )

    def generate_orders_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Evaluate the complete configured scope through closed user inputs."""
        return self._decide(
            run_id,
            cycle_id,
            decision_ts,
            event_store,
            portfolio,
            recent_bar_reader,
            self._symbols,
        )

    def generate_orders_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Keep stored-data calls scoped before evaluation, not after it."""
        return self.generate_orders_for_symbol_with_recent_bar_reader(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=None,
        )

    def generate_orders_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Evaluate only the requested symbol, not a batch followed by filtering."""
        if self.decision_scope != "per_symbol":
            raise ValueError("Universe research decisions require the complete scope")
        symbol = str(symbol).strip().upper()
        if symbol not in self._symbols:
            raise ValueError("Symbol is outside the research strategy scope")
        return self._decide(
            run_id, cycle_id, decision_ts, event_store, portfolio, recent_bar_reader, (symbol,)
        )

    def _decide(
        self,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        reader: RecentBarReader | None,
        symbols: Sequence[str],
    ) -> Sequence[Mapping[str, object]]:
        if self._run_id is not None and self._run_id != run_id:
            raise ValueError(
                "Research strategy instance cannot cross runs; construct a fresh instance and replay"
            )
        self._run_id = run_id
        context = materialize_strategy_context(
            decision_ts=decision_ts,
            symbols=symbols,
            asset_class=self._asset_class,
            timeframe=self._timeframe,
            lookback=max((self.required_lookback, *(provider.required_lookback for provider in self._input_providers))),
            reader=reader or StoredRecentBarReader(event_store),
            account=PortfolioState(portfolio.positions, portfolio.cash_balance),
        )
        if self._input_providers:
            supplied = []
            for provider in self._input_providers:
                produced = provider.build(context=context)
                if not isinstance(produced, StrategyInputs):
                    raise TypeError("strategy input provider must return StrategyInputs")
                if any(
                    value.provider_id != provider.provider_id
                    or value.evaluation_scope != provider.evaluation_scope
                    or value.as_of_ts != context.as_of_ts
                    for value in produced.values
                ):
                    raise ValueError("strategy input provider returned mismatched identity, scope or clock")
                supplied.extend(produced.values)
            context = StrategyContext(
                context.as_of_ts,
                context.symbols,
                context.asset_class,
                context.timeframe,
                context.account,
                context.windows,
                context.lookback,
                context.training_labels,
                StrategyInputs(tuple(supplied)),
            )
        returned = self._strategy.evaluate(context)
        result = validate_strategy_output(
            returned,
            context,
            evaluation_scope=self._strategy.evaluation_scope,
        )
        orders = self._record_signal_evidence(
            event_store, run_id, cycle_id, context.as_of_ts, result
        )
        self._record_result(event_store, run_id, cycle_id, context.as_of_ts, result)
        from trader.diagnostics import fact, public_code
        fact("strategy.evidence", "Strategy supplied decision evidence", detail=True,
             identities={"run_id": run_id, "cycle_id": cycle_id}, decision_ts=context.as_of_ts.isoformat(),
             observation_count=len(result.observations), diagnostic_count=len(result.diagnostics))
        for diagnostic in result.diagnostics:
            fact("strategy.diagnostic", "Strategy numeric diagnostic", detail=True,
                 identities={"run_id": run_id, "cycle_id": cycle_id}, decision_ts=context.as_of_ts.isoformat(),
                 diagnostic_name=public_code(diagnostic.name), diagnostic_value=diagnostic.value,
                 units=public_code(diagnostic.units))
        return orders

    def _record_signal_evidence(
        self,
        event_store: EventStore,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        result: StrategyOutput,
    ) -> tuple[Mapping[str, object], ...]:
        """Persist bounded signal/indicator evidence and link returned orders."""
        signal_ids: dict[tuple[str, str | None], str] = {}
        for signal in result.signals:
            symbol = signal.symbol.strip().upper() if signal.symbol is not None else None
            signal_event_id = deterministic_signal_event_id(
                run_id,
                cycle_id,
                symbol or "*",
                signal.signal_name,
            )
            signal_ids[(signal.signal_name, symbol)] = signal_event_id
            event_store.record_event(
                "signal_events",
                {
                    "signal_event_id": signal_event_id,
                    "run_id": run_id,
                    "session_id": run_id,
                    "cycle_id": cycle_id,
                    "symbol": symbol,
                    "signal_name": signal.signal_name,
                    "signal_value": float(signal.value),
                    "target_qty": signal.target_qty,
                    "generated_at": decision_ts,
                    "payload": json.dumps(signal.to_dict(), sort_keys=True),
                },
            )
            for indicator in signal.indicators:
                self._record_indicator_event(
                    event_store,
                    run_id=run_id,
                    cycle_id=cycle_id,
                    symbol=symbol,
                    signal_event_id=signal_event_id,
                    indicator=indicator,
                )

        linked_orders: list[Mapping[str, object]] = []
        for order in result.orders:
            candidate = dict(order)
            supplied_id = candidate.get("signal_event_id")
            if supplied_id is not None:
                if supplied_id not in signal_ids.values():
                    raise ValueError("order signal_event_id does not reference returned signal evidence")
            else:
                symbol = str(candidate.get("symbol", "")).strip().upper()
                matching = [
                    signal_id
                    for (signal_name, signal_symbol), signal_id in signal_ids.items()
                    if signal_symbol == symbol or signal_symbol is None
                ]
                if len(matching) == 1:
                    candidate["signal_event_id"] = matching[0]
            linked_orders.append(candidate)
        return tuple(linked_orders)

    @staticmethod
    def _record_indicator_event(
        event_store: EventStore,
        *,
        run_id: str,
        cycle_id: str,
        symbol: str | None,
        signal_event_id: str,
        indicator: IndicatorObservation,
    ) -> None:
        """Persist one indicator observation with its parent signal identity."""
        document = indicator.to_payload()
        metadata = dict(document.get("metadata", {}))
        metadata["signal_event_id"] = signal_event_id
        metadata.setdefault("series_id", indicator.indicator_name)
        metadata.setdefault("series_label", indicator.indicator_name)
        metadata.setdefault(
            "display",
            {"pane": "unknown", "scale_group": "unknown", "unit": "unknown", "series_kind": "line"},
        )
        event_store.record_event(
            "indicator_events",
            {
                "run_id": run_id,
                "session_id": run_id,
                "cycle_id": cycle_id,
                "symbol": symbol,
                "indicator_name": indicator.indicator_name,
                "value": indicator.scalar_value,
                "bar_ts": indicator.ts,
                "payload": json.dumps(
                    {"indicator_name": indicator.indicator_name, "ts": document["ts"],
                     "value": document["value"], "metadata": metadata},
                    sort_keys=True,
                ),
            },
        )

    def cancel(self) -> None:
        """Cancel only a managed worker; trusted callbacks have no cancellation hook."""
        from .isolation.adapters import ManagedStrategyWorker
        if isinstance(self._strategy, ManagedStrategyWorker):
            self._strategy.cancel()

    def close(self) -> None:
        """Release an isolated worker when this host strategy has finished its run."""
        from .isolation.adapters import ManagedStrategyWorker
        if isinstance(self._strategy, ManagedStrategyWorker):
            self._strategy.close()

    def _record_result(
        self, event_store: EventStore, run_id: str, cycle_id: str,
        decision_ts: datetime, result: StrategyOutput,
    ) -> None:
        if not result.observations and not result.diagnostics:
            return
        evidence = {
            "producer_kind": "custom_strategy", "strategy_id": self.strategy_id,
            "implementation_ref": self._implementation_ref,
            "diagnostics": [d.to_dict() for d in result.diagnostics],
        }
        for observation in result.observations or (None,):
            identity = {"run_id": run_id, "cycle_id": cycle_id, "producer": evidence,
                        "observation": observation.to_dict() if observation else None}
            event_store.record_event("prediction_events", {
                "prediction_event_id": "prediction_event_" + canonical_json_hash(identity)[:24],
                "run_id": run_id, "session_id": run_id, "cycle_id": cycle_id,
                "decision_ts": decision_ts,
                "symbol": observation.symbol if observation else None,
                "output_name": observation.output_name if observation else None,
                "semantics": observation.semantics if observation else None,
                "horizon": observation.horizon if observation else None,
                "value_payload": json.dumps(observation.to_dict(), sort_keys=True) if observation else None,
                "status": "success", "payload": json.dumps(evidence, sort_keys=True),
            })
