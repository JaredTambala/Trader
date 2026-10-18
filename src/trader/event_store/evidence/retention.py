"""Bounded working retention facts for fresh single-owner research replays.

These facts replace reads of lagging writes, not recovery from durable history.
Policies and interval cursors are constant-size; active plans and same-clock
identities are bounded. No event payload archive or strategy checkpoint is kept.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping
import json

from trader.risk.history import RiskHistory


@dataclass
class ReplayRetention:
    """Run-local write identities required by account and target producers.

    Attributes:
        run_id: Fresh attempt identity; historical rows are never imported.
        history: Existing bounded authority for active order exposure.
        capacity: Maximum retained plan/action identities at any one clock.
    """

    run_id: str
    history: RiskHistory
    capacity: int = 10000
    policies: dict[str, str] = field(default_factory=dict)
    intervals: dict[str, tuple[str, datetime, datetime]] = field(default_factory=dict)
    plans: dict[str, str] = field(default_factory=dict)
    plan_clock: datetime | None = None
    plan_ids: set[str] = field(default_factory=set)
    action_clock: datetime | None = None
    actions: dict[str, str] = field(default_factory=dict)

    def require_run(self, run_id: str) -> None:
        """Reject attempts to share a replay's retention facts across runs."""
        if run_id != self.run_id:
            raise ValueError("Working evidence belongs to another replay")

    def interval_seen(self, kind: str, identity: str, start: datetime, end: datetime) -> bool:
        """Accept only the current exact retry or the next contiguous interval."""
        previous = self.intervals.get(kind)
        if previous is None:
            return False
        if previous == (identity, start, end):
            return True
        if previous[2] != start:
            raise ValueError("Replay accrual intervals must be contiguous and ordered")
        return False

    def action_policy(self, identity: str, at: datetime) -> str | None:
        """Deduplicate same-clock actions; reject attempts to revisit an earlier clock."""
        if self.action_clock is not None and at < self.action_clock:
            raise ValueError("Replay corporate actions cannot move backwards")
        return self.actions.get(identity) if at == self.action_clock else None

    def plan_seen(self, cycle_id: str, at: datetime) -> bool:
        """Reject duplicate current-clock decisions or backwards replay clocks."""
        if self.plan_clock is not None and at < self.plan_clock:
            raise ValueError("Replay plan clock cannot move backwards")
        return cycle_id in self.plans or (at == self.plan_clock and cycle_id in self.plan_ids)

    def observe(self, kind: str, payload: Mapping[str, object]) -> None:
        """Retain only facts needed by subsequent decisions, within explicit bounds."""
        tracked = {"cash_financing_policies", "short_borrow_policies", "cash_accrual_events",
                   "borrow_charge_events", "account_action_events", "rebalance_plans"}
        if kind not in tracked:
            return
        self.require_run(str(payload["run_id"]))
        if kind.endswith("_policies"):
            self.policies[kind] = str(payload["policy_id"])
        elif kind in {"cash_accrual_events", "borrow_charge_events"}:
            self.intervals[kind] = (str(payload["event_id"]), payload["start_at"], payload["end_at"])
        elif kind == "account_action_events":
            if self.action_clock != payload["effective_at"]:
                self.actions.clear()
                self.action_clock = payload["effective_at"]
            self.actions[str(payload["event_id"])] = str(payload["policy_id"])
        else:
            if self.plan_clock != payload["decision_at"]:
                self.plan_ids.clear()
                self.plan_clock = payload["decision_at"]
            cycle = str(payload["cycle_id"])
            self.plan_ids.add(cycle)
            value = payload["plan"]
            self.plans[cycle] = value if isinstance(value, str) else json.dumps(value, allow_nan=False)
        if max(len(self.actions), len(self.plans), len(self.plan_ids)) > self.capacity:
            raise ValueError("Replay working-evidence identity capacity exceeded")

    def checkpoint(self) -> tuple:
        """Capture bounded retention facts for a tentative transition."""
        return (self.policies.copy(), self.intervals.copy(), self.plans.copy(), self.plan_clock,
                self.plan_ids.copy(), self.action_clock, self.actions.copy())

    def restore(self, checkpoint: tuple) -> None:
        """Restore all tentative retention facts after rejected admission."""
        (self.policies, self.intervals, self.plans, self.plan_clock,
         self.plan_ids, self.action_clock, self.actions) = checkpoint

    def retain_pending_plans(self, cycles: set[str]) -> None:
        """Release completed/no-order plans while retaining outstanding basket dependencies."""
        self.plans = {key: value for key, value in self.plans.items() if key in cycles}
