"""Measure actual reservation operations with fixed retained-history sizes.

Subject: Refresh and unrelated observation scaling. Level: Local microbenchmark.
Collaborators: Production admission owner, synthetic typed terminal observations.
Guarantees: Retains individual samples and source identity with unchanged account facts.
Non-goals: Full backtest speed, PostgreSQL durability or scientific research acceptance.
"""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
from time import perf_counter

from trader.cycle.admission import AccountAdmissionState
from trader.portfolio import Portfolio, PortfolioState
from trader.portfolio.reservations import ReservationBook, ReservationOrder, ReservationPolicy, ReservationUpdate
from trader.portfolio.reservations.models import Reservation
import trader.portfolio.reservations.state as state_module

NOW = datetime(2026, 1, 5, tzinfo=UTC)


def retained_owner(count: int) -> AccountAdmissionState:
    """Construct validated completed orders once, outside the measured operations."""
    rows = tuple(Reservation(
        ReservationOrder(i, f"order-{i}", "DEMO", "buy" if i % 2 else "sell", 1, 1, 100),
        ReservationUpdate("account", "run", i, f"fill-{i}", f"order-{i}", NOW, "filled", 1, 100, 0),
    ) for i in range(1, count + 1))
    return AccountAdmissionState(ReservationBook(
        "account", "run", PortfolioState({}, 1000), {"DEMO": 100}, NOW, NOW,
        ReservationPolicy(capital="unconstrained", allow_unborrowed_shorts=True),
        terminal_capacity=10000, order_watermark=count, event_watermark=count, terminal=rows,
    ))


def main() -> None:
    """Write timed samples; assert each action preserves holdings and retained facts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = []
    for count in (0, 1000, 10000):
        owner = retained_owner(count)
        before = owner.book
        actions = (
            ("prepare", lambda: owner.prepare(Portfolio.empty(cash_balance=1000), {"DEMO": 100}, NOW)),
            ("non_lifecycle_observation", lambda: owner.observe("portfolio_snapshots", {"snapshot_id": "s"}, NOW)),
        )
        for name, action in actions:
            for _ in range(5):
                action()
            samples = []
            for _ in range(100):
                started = perf_counter()
                action()
                samples.append(perf_counter() - started)
            assert owner.book.portfolio == before.portfolio
            assert owner.book.terminal == before.terminal
            assert owner.book.order_watermark == before.order_watermark
            results.append({"terminal_records": count, "operation": name,
                            "mean_seconds": sum(samples) / len(samples), "samples_seconds": samples})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"source": state_module.__file__, "results": results,
        "classification": "Production-operation diagnostic; not full release timing"}, indent=2) + "\n")


if __name__ == "__main__":
    main()
