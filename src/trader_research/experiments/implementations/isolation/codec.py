"""Plain JSON values crossing the managed worker boundary; never pickle objects."""

from dataclasses import asdict
from datetime import datetime
from typing import Any, Mapping

from trader.portfolio import PortfolioState, Position
from trader.risk import RiskContext
from trader.risk.context import RiskAccountSnapshot
from trader.risk.history.serialization import history_payload, history_from_payload
from trader.signals import Bar, BarTiming
from trader.strategies import StrategyContext, StrategyInputs, TrainingLabel
from trader.predictions import ScoreSnapshot, SessionCloseInput
from trader.portfolio import AllocationInput, AllocationResult


def json_default(value: object) -> object:
    """Encode clocks and immutable mappings; reject arbitrary executable objects."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return dict(value)
    raise TypeError(f"Unsupported worker JSON value: {type(value).__name__}")


def component_input(kind: str, payload: object) -> SessionCloseInput | tuple[ScoreSnapshot, ...] | AllocationInput:
    """Parse complete pure inputs without strategy/account context or executable objects."""
    if kind == "composite":
        if not isinstance(payload, list) or not 2 <= len(payload) <= 32:
            raise ValueError("composite input requires two to 32 ordered complete score snapshots")
        return tuple(ScoreSnapshot.from_dict(item) for item in payload)
    if not isinstance(payload, Mapping):
        raise ValueError("signal and allocation inputs require a complete object")
    if kind == "signal":
        return SessionCloseInput.from_dict(payload)
    if kind == "allocation":
        return AllocationInput.from_dict(payload)
    raise ValueError("unknown pure component kind")


def component_output(kind: str, payload: object) -> ScoreSnapshot | AllocationResult:
    """Revalidate the entire returned vector/book rather than a scalar projection."""
    if not isinstance(payload, Mapping):
        raise ValueError("component output requires a complete object")
    if kind in {"signal", "composite"}:
        return ScoreSnapshot.from_dict(payload)
    if kind == "allocation":
        return AllocationResult.from_dict(payload)
    raise ValueError("unknown pure component kind")


def strategy_payload(context: StrategyContext) -> dict[str, object]:
    """Detach the bounded materialized context without exposing its host collaborators."""
    return {"as_of_ts": context.as_of_ts.isoformat(), "symbols": list(context.symbols),
            "asset_class": context.asset_class, "timeframe": context.timeframe, "lookback": context.lookback,
            "windows": {s: [asdict(b) for b in bars] for s, bars in context.windows.items()},
            "training_labels": [asdict(label) for label in context.training_labels],
            "inputs": context.inputs.to_dict(),
            "account": None if context.account is None else {
                "cash_balance": context.account.cash_balance,
                "positions": {s: asdict(p) for s, p in context.account.positions.items()}}}


def strategy_context(payload: Mapping[str, Any]) -> StrategyContext:
    """Reconstruct value-only strategy inputs inside the isolated process."""
    windows = {}
    for symbol, values in payload["windows"].items():
        bars = []
        for value in values:
            fields = dict(value)
            fields["ts"] = datetime.fromisoformat(fields["ts"])
            if fields["timing"] is not None:
                fields["timing"] = BarTiming(**{k: datetime.fromisoformat(v) for k, v in fields["timing"].items()})
            bars.append(Bar(**fields))
        windows[symbol] = tuple(bars)
    account = payload["account"]
    return StrategyContext(
        datetime.fromisoformat(payload["as_of_ts"]), tuple(payload["symbols"]),
        payload["asset_class"], payload["timeframe"],
        None if account is None else PortfolioState(
            {s: Position(**p) for s, p in account["positions"].items()}, account["cash_balance"]),
        windows, payload["lookback"], tuple(TrainingLabel(
            value["label_id"], datetime.fromisoformat(value["available_at"]), value["value"])
            for value in payload["training_labels"]),
        StrategyInputs.from_dict(payload.get("inputs", {"values": []})))


def risk_payload(context: RiskContext) -> dict[str, object]:
    """Serialize risk facts only, with no store, broker or connection references."""
    return {"positions": {s: asdict(p) for s, p in context.positions.items()},
            "open_orders": [dict(o) for o in context.open_orders], "price_lookup": dict(context.price_lookup),
            "run_id": context.run_id, "cycle_id": context.cycle_id,
            "decision_ts": context.decision_ts.isoformat(), "halted": context.halted,
            "history": history_payload(context.history),
            "account": asdict(context.account) if context.account is not None else None,
            "admitted_count": context.admitted_count}


def risk_context(payload: Mapping[str, Any]) -> RiskContext:
    """Reconstruct independent risk facts; mutation cannot affect the host account."""
    return RiskContext(positions={s: Position(**p) for s, p in payload["positions"].items()},
                       open_orders=tuple(payload["open_orders"]), price_lookup=dict(payload["price_lookup"]),
                       run_id=payload["run_id"], cycle_id=payload["cycle_id"],
                       decision_ts=datetime.fromisoformat(payload["decision_ts"]), halted=payload["halted"],
                       history=history_from_payload(payload["history"]),
                       account=RiskAccountSnapshot(**payload["account"]) if payload["account"] else None,
                       admitted_count=payload["admitted_count"])
