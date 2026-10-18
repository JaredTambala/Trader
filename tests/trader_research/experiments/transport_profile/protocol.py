"""Qualification-only causal window delta; never imported by production runtime.

This deliberately retains full account, labels and risk-history snapshots. Only
bars already selected by the host may be cached, with exact ordered identities,
revision upserts and a checked predecessor. A fresh worker requires a reset.
"""

from dataclasses import asdict, replace
from datetime import datetime

from trader.market_data.availability import bar_available_at
from trader_research.experiments.implementations.isolation.codec import decision_payload, decision_context


class WindowEncoder:
    """Retain at most the preceding bounded decision, scoped to one worker."""

    def __init__(self):
        self.previous = None
        self.sequence = 0

    def encode(self, context):
        """Send exact changed bars and ordering, including corrections and eviction."""
        previous = self.previous
        reset = previous is None or (
            context.symbols, context.timeframe, context.asset_class, context.lookback
        ) != (previous.symbols, previous.timeframe, previous.asset_class, previous.lookback)
        payload = decision_payload(replace(context, windows={s: () for s in context.symbols}))
        windows = {}
        for symbol in context.symbols:
            old = {} if reset else {bar.ts: bar for bar in previous.windows[symbol]}
            bars = context.windows[symbol]
            if len(bars) > context.lookback or any((bar_available_at(bar) if bar.timing is not None else bar.ts) > context.decision_ts for bar in bars):
                raise ValueError("Delta input exceeds the causal window")
            windows[symbol] = {
                "order": [bar.ts.isoformat() for bar in bars],
                "changed": [asdict(bar) for bar in bars if old.get(bar.ts) != bar],
            }
        self.sequence += 1
        payload["windows"] = windows
        payload["window_delta"] = {"sequence": self.sequence, "base": 0 if reset else self.sequence - 1}
        self.previous = context
        return payload


class WindowDecoder:
    """Rebuild exact bounded values without giving user code access to the cache."""

    def __init__(self):
        self.sequence = 0
        self.windows = {}
        self.scope = None

    def decode(self, payload):
        """Reject stale, missing, future or oversized state before changing the cache."""
        payload = dict(payload)
        delta = payload.pop("window_delta")
        if set(delta) != {"sequence", "base"} or any(type(v) is not int for v in delta.values()):
            raise ValueError("Invalid delta version")
        base, sequence = delta["base"], delta["sequence"]
        if base != self.sequence and base != 0 or sequence <= self.sequence or (base and sequence != base + 1):
            raise ValueError("Delta predecessor mismatch; require a fresh reset")
        scope = (tuple(payload["symbols"]), payload["timeframe"], payload["asset_class"], payload["lookback"])
        if base and scope != self.scope:
            raise ValueError("Delta scope changed without reset")
        if set(payload["windows"]) != set(payload["symbols"]):
            raise ValueError("Delta windows differ from declared universe")
        reconstructed = {}
        for symbol, window in payload["windows"].items():
            if set(window) != {"order", "changed"}:
                raise ValueError("Invalid delta window fields")
            order = window["order"]
            if len(order) > payload["lookback"] or len(set(order)) != len(order):
                raise ValueError("Delta exceeds bounded unique window")
            rows = {} if base == 0 else dict(self.windows.get(symbol, {}))
            for row in window["changed"]:
                if row["ts"] not in order:
                    raise ValueError("Delta supplies a bar outside the requested window")
                rows[row["ts"]] = row
            if any(key not in rows for key in order):
                raise ValueError("Delta references missing history; require a fresh reset")
            reconstructed[symbol] = [rows[key] for key in order]
        payload["windows"] = reconstructed
        context = decision_context(payload)
        if any((bar_available_at(bar) if bar.timing is not None else bar.ts) > context.decision_ts for bars in context.windows.values() for bar in bars):
            raise ValueError("Delta contains a future observation")
        # Validate clocks even when a malformed revision is evicted immediately.
        if any(datetime.fromisoformat(key) > context.decision_ts for rows in reconstructed.values() for key in (r["ts"] for r in rows)):
            raise ValueError("Delta contains a future timestamp")
        self.sequence, self.scope = sequence, scope
        self.windows = {s: {row["ts"]: row for row in rows} for s, rows in reconstructed.items()}
        return context
