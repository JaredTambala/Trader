"""Explicit funded-account boundaries and scheduled terminal-position handling."""

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import math
from typing import Mapping

from trader.event_store import EventStore
from trader.portfolio import Portfolio, PortfolioState
from .pending import PendingOrder, PendingRecordedOpenBroker


@dataclass(frozen=True)
class TerminalPositionPolicy:
    """Declare whether final holdings remain marked or close at the exact end open.

    Liquidation is scheduled before replay, independently of a final strategy
    signal. Missing opens either fail the run or retain all terminal holdings;
    no carried price or next available open may substitute for an exit.
    """

    mode: str
    missing_exit: str

    def __post_init__(self) -> None:
        """Require an explicit supported position and missing-reference policy."""
        if self.mode not in {"retain", "liquidate_at_end_open"} or self.missing_exit not in {"fail", "retain_all"}:
            raise ValueError("Declare retain/liquidate_at_end_open and fail/retain_all missing-exit policy")

    def to_dict(self) -> dict[str, object]:
        """Retain terminal semantics as part of the run comparison scope."""
        return {**asdict(self), "reference": "recorded_open", "timing": "predeclared_replay_end"}


def funded_nav(portfolio: Portfolio, prices: Mapping[str, float]) -> float:
    """Value initial funded holdings from eligible marks before any entry costs."""
    if any(symbol not in prices or not math.isfinite(prices[symbol]) or prices[symbol] <= 0
           for symbol, position in portfolio.positions.items() if position.qty != 0):
        raise ValueError("Funded account requires an eligible initial mark for every holding")
    nav = math.fsum([portfolio.cash_balance, *(position.qty * prices[symbol]
        for symbol, position in portfolio.positions.items() if position.qty != 0)])
    if not math.isfinite(nav) or nav <= 0:
        raise ValueError("Initial funded account NAV must be finite and positive")
    return nav


def record_account_boundary(store: EventStore, *, run_id: str, kind: str, timestamp: datetime,
                            portfolio: Portfolio, policy: TerminalPositionPolicy,
                            details: Mapping[str, object]) -> None:
    """Retain pre-entry capital or actual terminal outcome in the account ledger."""
    evidence = {"policy": policy.to_dict(), "cash": portfolio.cash_balance,
                "positions": [asdict(p) for _, p in sorted(portfolio.positions.items())], **details}
    store.record_event("backtest_account_boundaries", {"run_id": run_id, "kind": kind, "occurred_at": timestamp,
        "evidence": json.dumps(evidence, sort_keys=True, allow_nan=False)})


def apply_terminal_policy(*, broker: PendingRecordedOpenBroker, portfolio: Portfolio,
                          policy: TerminalPositionPolicy, run_id: str, timestamp: datetime,
                          replay_end: datetime) -> str:
    """Apply the predeclared end policy atomically, including all closing costs.

    All eligible references are checked first. The enclosing transaction covers
    closing fills, complete snapshots and terminal evidence; memory is restored
    on failure. Already-flat positions generate no order or extra cost. A
    truncated replay retains positions and explicitly records an unapplied exit.
    """
    outcome = "retained"
    references = {}
    failures = {}
    if timestamp < replay_end:
        outcome = "truncated_policy_not_applied"
    elif policy.mode == "liquidate_at_end_open":
        for symbol, position in sorted(portfolio.positions.items()):
            if position.qty == 0:
                continue
            reference = broker.prices.at(symbol=symbol, timestamp=timestamp)
            if reference.price is None:
                failures[symbol] = reference.reason
            else:
                references[symbol] = reference.price
        if failures:
            if policy.missing_exit == "fail":
                raise ValueError("Missing eligible terminal exits: " + json.dumps(failures, sort_keys=True))
            outcome = "retained_missing_exit"
        else:
            outcome = "liquidated" if references else "already_flat"
    positions_before, cash_before, marks_before = dict(portfolio.positions), portfolio.cash_balance, dict(broker.marks)
    outcomes = []
    try:
        with broker.store.admit_transition():
            if outcome == "liquidated":
                for symbol, price in references.items():
                    position = portfolio.positions[symbol]
                    order = {"client_order_id": "terminal:" + hashlib.sha256(f"{run_id}:{symbol}".encode()).hexdigest(),
                             "run_id": run_id, "cycle_id": run_id + ":terminal", "strategy_id": "declared_terminal_policy",
                             "symbol": symbol, "side": "sell" if position.qty > 0 else "buy", "qty": abs(position.qty),
                             "order_type": "market", "created_at": timestamp,
                             "decision_evidence": json.dumps({"terminal_policy": policy.to_dict()})}
                    pending = PendingOrder(order, timestamp, timestamp)
                    response = broker.fill_broker.submit_orders([{**order, "price": price, "created_at": timestamp}])[0]
                    broker._finish(pending, portfolio, timestamp, price=price, check_account=False,
                                   prepared_response=response, publish_diagnostics=False)
                    outcomes.append((pending, response))
            if outcome == "liquidated" and broker._account_guard is not None:
                reason = broker._account_guard(PortfolioState(portfolio.positions, portfolio.cash_balance), timestamp, references)
                if reason is not None:
                    raise ValueError("Terminal account rejected: " + reason)
            record_account_boundary(broker.store, run_id=run_id, kind="terminal", timestamp=timestamp,
                portfolio=portfolio, policy=policy, details={"outcome": outcome, "missing_exits": failures,
                                                          "execution_references": references})
    except BaseException:
        portfolio.positions, portfolio.cash_balance, broker.marks = positions_before, cash_before, marks_before
        raise
    for pending, response in outcomes:
        broker._log_outcome(pending, portfolio, timestamp, response=response)
    return outcome
