"""Command-line boundary helpers for decision cycles."""

from __future__ import annotations

def main() -> None:
    """Reject direct execution because cycles require injected dependencies."""
    raise SystemExit(
        "trader.cycle is a library module. "
        "Construct a Strategy and RiskManager in your own wrapper script and call run_cycle(...)."
    )


__all__ = ["main"]
