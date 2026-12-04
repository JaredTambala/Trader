"""Host-owned evaluation of the portable strategy contract.

The host materializes bounded context values and turns validated strategy output
into candidate order intents. Strategy code never receives the event store,
broker, mutable portfolio or replay reader.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import json
from typing import AsyncIterator, Mapping, Sequence

from trader.event_store import EventStore
from trader.identifiers import deterministic_signal_event_id
from trader.indicators import IndicatorObservation
from trader.market_data import RecentBarReader
from trader.market_data.recent_bars import StoredRecentBarReader
from trader.portfolio import Portfolio, PortfolioState
from trader.predictions.domain import canonical_json_hash
from .decision import Strategy, StrategyContext, materialize_strategy_context
from .inputs import StrategyInput, StrategyInputProvider, StrategyInputs
from .result import StrategyOutput


def validate_strategy_output(
    returned: StrategyOutput,
    context: StrategyContext,
    *,
    evaluation_scope: str,
) -> StrategyOutput:
    """Revalidate output and scope before any event or risk write."""
    if not isinstance(returned, StrategyOutput):
        raise ValueError("Strategy must return StrategyOutput")
    result = StrategyOutput.from_dict(returned.to_dict())
    for observation in result.observations:
        if observation.provenance is None or observation.provenance.decision_ts != context.as_of_ts:
            raise ValueError("observation clock differs from requested information cutoff")
    if any(
        str(order.get("symbol", "")).strip().upper() not in context.symbols
        for order in result.orders
    ):
        raise ValueError("strategy returned an order outside its evaluation scope")
    for signal in result.signals:
        if signal.evaluation_scope != evaluation_scope:
            raise ValueError("strategy signal scope differs from the strategy evaluation scope")
        if signal.symbol is not None and signal.symbol.strip().upper() not in context.symbols:
            raise ValueError("strategy signal is outside the evaluated symbol scope")
        if signal.evaluation_scope == "per_symbol" and signal.symbol is None:
            raise ValueError("per-symbol strategy signals require a symbol")
    return result


class StrategyHost:
    """Run one portable strategy instance through the core execution ports."""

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
        """Bind a fresh strategy to one run's declared market scope."""
        if not isinstance(strategy, Strategy):
            raise TypeError("StrategyHost requires a portable Strategy")
        normalized = tuple(str(symbol).strip().upper() for symbol in symbols)
        if any(not symbol for symbol in normalized) or len(set(normalized)) != len(normalized):
            raise ValueError("StrategyHost symbols must be unique when configured")
        if self._scope_for(strategy) not in {"per_symbol", "universe_snapshot"}:
            raise ValueError("StrategyHost evaluation scope is unsupported")
        self._strategy = strategy
        self._symbols = normalized
        self._asset_class = str(asset_class)
        self._timeframe = str(timeframe)
        self._implementation_ref = implementation_ref
        self._evaluation_scope = self._scope_for(strategy)
        providers = tuple(input_providers) or tuple(getattr(strategy, "strategy_input_providers", ()))
        self._input_providers = providers
        if any(not isinstance(provider, StrategyInputProvider) for provider in self._input_providers):
            raise TypeError("strategy input providers must implement StrategyInputProvider")
        self._run_id: str | None = None

    @staticmethod
    def _scope_for(strategy: Strategy) -> str:
        """Resolve the canonical strategy evaluation scope."""
        return str(strategy.evaluation_scope)

    @property
    def strategy_id(self) -> str:
        """Return the portable strategy identity."""
        return self._strategy.strategy_id

    @property
    def decision_scope(self) -> str:
        """Expose the persisted runtime scope while callers migrate."""
        return self._evaluation_scope

    @property
    def evaluation_scope(self) -> str:
        """Expose the canonical scope to host-aware callers."""
        return self._evaluation_scope

    @property
    def strategy_info(self) -> object:
        """Forward maintained strategy provenance through the host boundary."""
        return getattr(self._strategy, "strategy_info", None)

    @property
    def required_lookback(self) -> int:
        """Return the bounded context warmup requested by the strategy."""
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
        """Evaluate the complete configured scope using stored bars."""
        return self.generate_orders_with_recent_bar_reader(
            run_id=run_id, cycle_id=cycle_id, decision_ts=decision_ts,
            event_store=event_store, portfolio=portfolio, recent_bar_reader=None,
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
        """Evaluate one symbol through the per-symbol streaming boundary."""
        return self.generate_orders_for_symbol_with_recent_bar_reader(
            symbol,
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
        """Materialize and evaluate the complete configured scope."""
        return self._evaluate(
            run_id, cycle_id, decision_ts, event_store, portfolio,
            recent_bar_reader, self._symbols,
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
        """Materialize one symbol for a per-symbol strategy."""
        if self.evaluation_scope != "per_symbol":
            raise ValueError("universe_snapshot strategies require complete scope")
        normalized = str(symbol).strip().upper()
        # A legacy cycle may omit configured symbols and discover them from a
        # streamed market-data event. Bind that one event into the bounded
        # context while keeping the host instance run-scoped. Configured
        # universes still reject symbols outside their declared scope.
        if self._symbols and normalized not in self._symbols:
            raise ValueError("symbol is outside the StrategyHost scope")
        return self._evaluate(
            run_id, cycle_id, decision_ts, event_store, portfolio,
            recent_bar_reader, (normalized,),
        )

    async def order_stream(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield validated candidate orders for a complete host evaluation."""
        for order in self.generate_orders(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield complete-scope orders through a supplied replay reader."""
        for order in self.generate_orders_with_recent_bar_reader(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order

    async def order_stream_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield validated candidate orders for one per-symbol evaluation."""
        for order in self.generate_orders_for_symbol(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield one-symbol orders through a supplied replay reader."""
        for order in self.generate_orders_for_symbol_with_recent_bar_reader(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order

    def _evaluate(
        self,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        reader: RecentBarReader | None,
        symbols: Sequence[str],
    ) -> tuple[Mapping[str, object], ...]:
        if self._run_id is not None and self._run_id != run_id:
            raise ValueError("StrategyHost instance cannot cross runs; construct a fresh instance")
        self._run_id = run_id
        self._prepare_strategy_state(event_store, run_id)
        context = materialize_strategy_context(
            decision_ts=decision_ts,
            symbols=symbols,
            asset_class=self._asset_class,
            timeframe=self._timeframe,
            lookback=self.required_lookback,
            reader=reader or StoredRecentBarReader(event_store),
            account=PortfolioState(portfolio.positions, portfolio.cash_balance),
        )
        context = self._with_provider_inputs(context)
        result = validate_strategy_output(
            self._strategy.evaluate(context), context,
            evaluation_scope=self._evaluation_scope,
        )
        self._persist_strategy_plan(event_store, run_id, cycle_id)
        prediction_event_ids = self._record_input_evidence(
            event_store, run_id, cycle_id, context.as_of_ts, context.inputs
        )
        orders = self._record_signals(
            event_store, run_id, cycle_id, context.as_of_ts, result, prediction_event_ids
        )
        self._record_observations(event_store, run_id, cycle_id, context.as_of_ts, result)
        return orders

    def _prepare_strategy_state(self, event_store: EventStore, run_id: str) -> None:
        """Provide host-owned pending-order state to maintained target strategies."""
        setter = getattr(self._strategy, "set_pending_symbols", None)
        if setter is None:
            return
        from trader.portfolio.targets import pending_account_symbols

        setter(pending_account_symbols(event_store, run_id=run_id))

    def _persist_strategy_plan(self, event_store: EventStore, run_id: str, cycle_id: str) -> None:
        """Persist optional maintained target evidence after output validation."""
        consumer = getattr(self._strategy, "consume_rebalance_plan", None)
        if consumer is None:
            return
        plan = consumer()
        if plan is None:
            return
        from trader.portfolio.targets import persist_rebalance_plan

        persist_rebalance_plan(event_store, plan, run_id=run_id, cycle_id=cycle_id)

    def _with_provider_inputs(self, context: StrategyContext) -> StrategyContext:
        """Build all configured provider inputs before strategy code runs."""
        if not self._input_providers:
            return context
        values: list[StrategyInput] = []
        for provider in self._input_providers:
            if provider.evaluation_scope != self._evaluation_scope:
                raise ValueError("strategy input provider scope differs from strategy scope")
            produced = provider.build(context=context)
            if not isinstance(produced, StrategyInputs):
                raise ValueError("strategy input provider must return StrategyInputs")
            values.extend(produced.values)
        return replace(context, inputs=StrategyInputs(tuple(values)))

    def _record_signals(
        self,
        event_store: EventStore,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        result: StrategyOutput,
        prediction_event_ids: Mapping[tuple[str, str | None, str], str] | None = None,
    ) -> tuple[Mapping[str, object], ...]:
        signal_ids: dict[tuple[str, str | None], str] = {}
        for signal in result.signals:
            symbol = signal.symbol.strip().upper() if signal.symbol is not None else None
            signal_id = deterministic_signal_event_id(run_id, cycle_id, symbol or "*", signal.signal_name)
            signal_ids[(signal.signal_name, symbol)] = signal_id
            provenance = dict(signal.provenance)
            provider_id = str(provenance.get("provider_id") or "")
            names = provenance.get("source_output_names", ())
            if not isinstance(names, (list, tuple)):
                raise ValueError("Signal provenance must name a sequence of provider outputs")
            source_names = tuple(str(item) for item in names)
            prediction_refs = tuple(
                prediction_event_ids.get((provider_id, symbol, name))
                for name in source_names
                if prediction_event_ids and prediction_event_ids.get((provider_id, symbol, name))
            )
            event_store.record_event("signal_events", {
                "signal_event_id": signal_id, "run_id": run_id, "session_id": run_id,
                "cycle_id": cycle_id, "symbol": symbol, "signal_name": signal.signal_name,
                "signal_value": float(signal.value), "target_qty": signal.target_qty,
                "generated_at": decision_ts, "payload": json.dumps(signal.to_dict(), sort_keys=True),
                "prediction_event_refs": json.dumps(prediction_refs, sort_keys=True) if prediction_refs else None,
                "mapper_id": provenance.get("mapper_id"),
            })
            for indicator in signal.indicators:
                self._record_indicator(event_store, run_id, cycle_id, symbol, signal_id, indicator)

        orders: list[Mapping[str, object]] = []
        for order in result.orders:
            candidate = dict(order)
            supplied = candidate.get("signal_event_id")
            if supplied is not None and supplied not in signal_ids.values():
                raise ValueError("order signal_event_id does not reference returned signal evidence")
            if supplied is None:
                symbol = str(candidate.get("symbol", "")).strip().upper()
                matches = [event_id for (_, signal_symbol), event_id in signal_ids.items()
                           if signal_symbol == symbol or signal_symbol is None]
                if len(matches) == 1:
                    candidate["signal_event_id"] = matches[0]
            orders.append(candidate)
        return tuple(orders)

    def _record_input_evidence(
        self,
        event_store: EventStore,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        inputs: StrategyInputs,
    ) -> dict[tuple[str, str | None, str], str]:
        """Persist provider prediction observations and return link identities."""
        event_ids: dict[tuple[str, str | None, str], str] = {}
        written: set[str] = set()
        for item in inputs.values:
            item_payload = item.to_dict()
            provenance = item_payload["provenance"]
            if not isinstance(provenance, Mapping):
                raise ValueError("Serialized strategy input provenance must be a mapping")
            model_identity = dict(provenance.get("model_identity") or {})
            observations = provenance.get("prediction_observations") or ()
            for raw in observations:
                observation = dict(raw)
                symbol = observation.get("symbol")
                output_name = str(observation.get("output_name") or "")
                identity = {
                    "run_id": run_id,
                    "cycle_id": cycle_id,
                    "deployment_id": provenance.get("deployment_id"),
                    "feature_batch_hash": provenance.get("feature_batch_hash"),
                    "symbol": symbol,
                    "output_name": output_name,
                    "status": provenance.get("status", "success"),
                }
                event_id = "prediction_event_" + canonical_json_hash(identity)[:24]
                if event_id not in written:
                    event_store.record_event("prediction_events", {
                        "prediction_event_id": event_id,
                        "run_id": run_id,
                        "session_id": run_id,
                        "cycle_id": cycle_id,
                        "deployment_id": provenance.get("deployment_id"),
                        "deployment_validation_id": provenance.get("deployment_validation_id"),
                        "model_version_id": model_identity.get("model_version_id"),
                        "feature_set_id": provenance.get("feature_set_id"),
                        "feature_batch_hash": provenance.get("feature_batch_hash"),
                        "decision_ts": decision_ts,
                        "symbol": symbol,
                        "output_name": output_name,
                        "semantics": observation.get("semantics"),
                        "horizon": observation.get("horizon"),
                        "value_payload": json.dumps(observation, sort_keys=True),
                        "latency_ms": provenance.get("latency_ms", 0.0),
                        "status": provenance.get("status", "success"),
                        "error_message": None,
                        "payload": json.dumps(
                            {"model_identity": model_identity, "mapper_id": provenance.get("mapper_id")},
                            sort_keys=True,
                        ),
                    })
                    written.add(event_id)
                event_ids[(str(item_payload["provider_id"]), symbol, output_name)] = event_id
        return event_ids

    @staticmethod
    def _record_indicator(
        event_store: EventStore,
        run_id: str,
        cycle_id: str,
        symbol: str | None,
        signal_id: str,
        indicator: IndicatorObservation,
    ) -> None:
        document = indicator.to_payload()
        raw_metadata = document["metadata"]
        if not isinstance(raw_metadata, Mapping):
            raise ValueError("Serialized indicator metadata must be a mapping")
        metadata = dict(raw_metadata)
        metadata["signal_event_id"] = signal_id
        metadata.setdefault("series_id", indicator.indicator_name)
        metadata.setdefault("series_label", indicator.indicator_name)
        metadata.setdefault("display", {"pane": "unknown", "scale_group": "unknown", "unit": "unknown", "series_kind": "line"})
        event_store.record_event("indicator_events", {
            "run_id": run_id, "session_id": run_id, "cycle_id": cycle_id, "symbol": symbol,
            "indicator_name": indicator.indicator_name, "value": indicator.scalar_value,
            "bar_ts": indicator.ts,
            "payload": json.dumps({"indicator_name": indicator.indicator_name, "ts": document["ts"],
                                    "value": document["value"], "metadata": metadata}, sort_keys=True),
        })

    def _record_observations(
        self,
        event_store: EventStore,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        result: StrategyOutput,
    ) -> None:
        if not result.observations and not result.diagnostics:
            return
        evidence = {
            "producer_kind": "custom_strategy", "strategy_id": self.strategy_id,
            "implementation_ref": self._implementation_ref,
            "diagnostics": [item.to_dict() for item in result.diagnostics],
        }
        for observation in result.observations or (None,):
            identity = {"run_id": run_id, "cycle_id": cycle_id, "producer": evidence,
                        "observation": observation.to_dict() if observation else None}
            event_store.record_event("prediction_events", {
                "prediction_event_id": "prediction_event_" + canonical_json_hash(identity)[:24],
                "run_id": run_id, "session_id": run_id, "cycle_id": cycle_id,
                "decision_ts": decision_ts, "symbol": observation.symbol if observation else None,
                "output_name": observation.output_name if observation else None,
                "semantics": observation.semantics if observation else None,
                "horizon": observation.horizon if observation else None,
                "value_payload": json.dumps(observation.to_dict(), sort_keys=True) if observation else None,
                "status": "success", "payload": json.dumps(evidence, sort_keys=True),
            })
        from trader.diagnostics import fact, public_code

        fact(
            "strategy.evidence",
            "Strategy supplied decision evidence",
            detail=True,
            identities={"run_id": run_id, "cycle_id": cycle_id},
            decision_ts=decision_ts.isoformat(),
            observation_count=len(result.observations),
            diagnostic_count=len(result.diagnostics),
        )
        for diagnostic in result.diagnostics:
            fact(
                "strategy.diagnostic",
                "Strategy numeric diagnostic",
                detail=True,
                identities={"run_id": run_id, "cycle_id": cycle_id},
                decision_ts=decision_ts.isoformat(),
                diagnostic_name=public_code(diagnostic.name),
                diagnostic_value=diagnostic.value,
                units=public_code(diagnostic.units),
            )

    def cancel(self) -> None:
        """Cancel a wrapped worker when it exposes the optional lifecycle hook."""
        callback = getattr(self._strategy, "cancel", None)
        if callback is not None:
            callback()

    def close(self) -> None:
        """Close a wrapped worker when it exposes the optional lifecycle hook."""
        callback = getattr(self._strategy, "close", None)
        if callback is not None:
            callback()
