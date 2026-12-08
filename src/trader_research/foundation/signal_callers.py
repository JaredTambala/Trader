"""Resolve OHLCV authoring alongside source-pinned research calculation contracts."""

from collections.abc import Mapping

from . import signal_interfaces

BAR = "trader.signals.Signal"
BAR_VALIDATOR = "ohlcv_signal_conformance_v1"


def signal_contract(definition: Mapping) -> str | None:
    """Identify the caller from the selected signal's actual input and output."""
    if (definition.get("kind") == "signal" and definition.get("operation") == "bar_signal_v1"
            and definition.get("input_contract", {}).get("kind") == "ohlcv_bars"
            and definition.get("output_contract", {}).get("kind") == "signal_evaluation"):
        return BAR
    return signal_interfaces.signal_contract(definition)


def checked_signal_contract(validator: str) -> str:
    """Resolve the interface tested by this independent validator."""
    if validator == BAR_VALIDATOR:
        return BAR
    return signal_interfaces.checked_signal_contract(validator)
