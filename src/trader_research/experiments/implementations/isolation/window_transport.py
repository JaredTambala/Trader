"""Bounded causal market-window transport for one managed strategy worker.

The host alone selects bars. Both ends retain only the previous bounded window;
account and training facts are sent afresh for every decision.
"""

from dataclasses import asdict, replace
from datetime import datetime
from typing import Any, Mapping

from trader.market_data.availability import bar_available_at
from trader.signals import Bar
from trader.strategies import DecisionContext

from .codec import decision_context, decision_payload


class WindowEncoder:
    """Encode ordered changes against the last context sent to one worker."""

    def __init__(self) -> None:
        self._previous_windows: dict[str, tuple[Bar, ...]] = {}
        self._scope: tuple[object, ...] | None = None
        self._sequence = 0

    def encode(self, context: DecisionContext) -> dict[str, object]:
        """Send a complete reset or exact changed bars with deterministic eviction."""
        scope = (context.symbols, context.timeframe, context.asset_class, context.lookback)
        reset = self._scope != scope
        if set(context.windows) != set(context.symbols):
            raise ValueError("Decision windows differ from declared symbols")
        payload = decision_payload(replace(context, windows={s: () for s in context.symbols}))
        windows: dict[str, object] = {}
        for symbol in context.symbols:
            bars = context.windows[symbol]
            if len(bars) > context.lookback or any(
                (bar_available_at(bar) if bar.timing is not None else bar.ts) > context.decision_ts
                for bar in bars
            ):
                raise ValueError("Delta input exceeds the causal window")
            old = {} if reset else {bar.ts: bar for bar in self._previous_windows[symbol]}
            if len({bar.ts for bar in bars}) != len(bars):
                raise ValueError("Decision window contains duplicate bar timestamps")
            windows[symbol] = {
                "order": [bar.ts.isoformat() for bar in bars],
                "changed": [asdict(bar) for bar in bars if old.get(bar.ts) != bar],
            }
        self._sequence += 1
        payload["windows"] = windows
        payload["window_delta"] = {"sequence": self._sequence, "base": 0 if reset else self._sequence - 1}
        self._previous_windows = {symbol: tuple(context.windows[symbol]) for symbol in context.symbols}
        self._scope = scope
        return payload


class WindowDecoder:
    """Reconstruct a validated context before committing bounded worker state."""

    def __init__(self) -> None:
        self.sequence = 0
        self.windows: dict[str, dict[str, Mapping[str, Any]]] = {}
        self.scope: tuple[object, ...] | None = None

    def decode(self, received: Mapping[str, Any]) -> DecisionContext:
        """Fail closed for skipped/replayed deltas, missing rows or future data."""
        payload = dict(received)
        delta = payload.pop("window_delta")
        if set(delta) != {"sequence", "base"} or any(type(v) is not int for v in delta.values()):
            raise ValueError("Invalid delta version")
        base, sequence = delta["base"], delta["sequence"]
        if sequence != self.sequence + 1 or base not in {0, self.sequence} or (self.sequence == 0 and base != 0):
            raise ValueError("Delta predecessor mismatch; require a fresh reset")
        scope = (tuple(payload["symbols"]), payload["timeframe"], payload["asset_class"], payload["lookback"])
        if base and scope != self.scope:
            raise ValueError("Delta scope changed without reset")
        if type(payload["lookback"]) is not int or not 0 <= payload["lookback"] <= 200_000:
            raise ValueError("Invalid bounded lookback")
        if not payload["symbols"] or len(set(payload["symbols"])) != len(payload["symbols"]):
            raise ValueError("Invalid delta symbols")
        if set(payload["windows"]) != set(payload["symbols"]):
            raise ValueError("Delta windows differ from declared universe")
        reconstructed: dict[str, list[Mapping[str, Any]]] = {}
        for symbol in payload["symbols"]:
            window = payload["windows"][symbol]
            if set(window) != {"order", "changed"}:
                raise ValueError("Invalid delta window fields")
            order = window["order"]
            if len(order) > payload["lookback"] or len(set(order)) != len(order):
                raise ValueError("Delta exceeds bounded unique window")
            rows = {} if base == 0 else dict(self.windows[symbol])
            changed = window["changed"]
            if len(changed) > len(order) or len({row["ts"] for row in changed}) != len(changed):
                raise ValueError("Delta contains duplicate or excess revisions")
            for row in changed:
                if row["ts"] not in order:
                    raise ValueError("Delta supplies a bar outside the requested window")
                rows[row["ts"]] = row
            if any(key not in rows for key in order):
                raise ValueError("Delta references missing history; require a fresh reset")
            reconstructed[symbol] = [rows[key] for key in order]
        payload["windows"] = reconstructed
        context = decision_context(payload)
        if any(
            (bar_available_at(bar) if bar.timing is not None else bar.ts) > context.decision_ts
            for bars in context.windows.values() for bar in bars
        ):
            raise ValueError("Delta contains a future observation")
        if any(datetime.fromisoformat(row["ts"]) > context.decision_ts
               for rows in reconstructed.values() for row in rows):
            raise ValueError("Delta contains a future timestamp")
        self.sequence, self.scope = sequence, scope
        self.windows = {s: {row["ts"]: row for row in rows} for s, rows in reconstructed.items()}
        return context
