"""Bounded scope comparisons for qualification, without raw tool payloads."""

from collections.abc import Mapping
from datetime import datetime, timezone
import re
from typing import Any

from trader_agents.contracts.domain import CompositeDataScope
from trader_agents.contracts.inputs import scope_timestamps_equal


def scope_comparisons(
    arguments: Mapping[str, Any], scope: CompositeDataScope
) -> list[dict[str, Any]]:
    """Describe each public scope field without deciding tool authorization.

    Only recognized timeframe labels, asset classes and parsed UTC instants are
    retained as values. Symbols are represented by counts against approved items.
    Unknown values, unrelated arguments and model prose are never copied.
    """
    comparisons = []
    for item in scope.items:
        fields = {}
        symbols = arguments.get("symbols")
        if isinstance(symbols, list) and all(isinstance(s, str) for s in symbols):
            selected = set(symbols)
            fields["symbols"] = {
                "present": True,
                "outside_count": len(selected - set(item.symbols)),
                "missing_count": len(set(item.symbols) - selected),
            }
        else:
            fields["symbols"] = {"present": symbols is not None, "valid_list": False}
        for key in ("asset_class", "timeframe", "start", "end"):
            value = arguments.get(key)
            approved = getattr(item, key)
            fields[key] = {
                "present": value is not None,
                "matches": (
                    scope_timestamps_equal(value, approved)
                    if key in {"start", "end"}
                    else value == approved
                ),
                "proposed": _safe_scope_value(key, value),
                "approved": _safe_scope_value(key, approved),
            }
        comparisons.append({"item_id": item.item_id, "fields": fields})
    return comparisons


def _safe_scope_value(key: str, value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 100:
        return "unrecognized_value"
    if key == "asset_class":
        return (
            value
            if value in {"crypto", "stock", "equity", "us_equity"}
            else "unrecognized_value"
        )
    if key == "timeframe":
        return (
            value
            if re.fullmatch(r"[1-9][0-9]{0,3}(Min|Hour|Day|Week|Month|m|h|d|w)", value)
            else "unrecognized_value"
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return "unrecognized_value"
    if parsed.tzinfo is None:
        return "timezone_missing"
    return parsed.astimezone(timezone.utc).isoformat()
