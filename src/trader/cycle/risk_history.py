"""Lifecycle adapter updating bounded replay or recovered paper risk state."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from typing import Mapping, Sequence

from trader.event_store import EventStore
from .admission import AccountAdmissionState
from trader.risk.history import OrderHistoryUpdate, RiskHistory, RiskHistoryView
from trader.risk.history.models import TERMINAL_STATUSES, utc


class RiskHistoryEventStore(EventStore):
    """Observe replay facts outside optional evidence filters, preserving transactions.

    The host supplies the economic clock independently of audit row offsets. The
    single most recent lifecycle record bridges a terminal row and its following
    fill when no manager retains terminal history. It is bounded scratch state,
    not a second history or durable checkpoint. Paper uses an observation clock after
    recovered history, independently of the strategy market timestamp.
    """

    def __init__(self, inner: EventStore, history: RiskHistory, *, strategy_id: str, effective_at: datetime,
                 admission_state: AccountAdmissionState | None = None) -> None:
        self.admission_state = admission_state
        self._inner = inner
        self.history = history
        self.strategy_id = strategy_id
        self.effective_at = utc(effective_at)
        self._last_order: OrderHistoryUpdate | None = None
        self._audit_times: dict[str, datetime] = {}

    def set_clock(self, timestamp: datetime) -> None:
        """Advance the explicit replay clock before a decision or recorded-open boundary."""
        timestamp = utc(timestamp)
        if timestamp < self.effective_at:
            raise ValueError("Replay risk clock cannot move backwards")
        self.effective_at = timestamp

    def latest_order_timestamp(self, client_order_id: str) -> datetime | None:
        """Resolve current-cycle lifecycle ordering from memory, without a SQL lookup."""
        current = self._audit_times.get(client_order_id)
        if current is not None:
            return current
        prior = self.history.latest(client_order_id)
        return prior.occurred_at if prior is not None else None

    def _update(self, event_type: str, payload: Mapping[str, object]) -> OrderHistoryUpdate | None:
        if event_type not in {"order_events", "fill_events"}:
            return None
        if payload.get("run_id") != self.history.run_id:
            raise ValueError("Replay lifecycle event belongs to another run")
        key = str(payload["client_order_id"])
        previous = self.history.latest(key)
        if previous is None and self._last_order is not None and self._last_order.client_order_id == key:
            previous = self._last_order
        if event_type == "order_events":
            update = OrderHistoryUpdate(
                self.history.account_id, self.history.run_id, self.history.version + 1,
                str(payload["order_event_id"]), self.effective_at, key, self.strategy_id,
                str(payload["symbol"]), str(payload["side"]), float(payload["qty"]),
                previous.filled_qty if previous else 0.0, str(payload["status"]),
                last_fill_id=previous.last_fill_id if previous else None,
                last_fill_qty=previous.last_fill_qty if previous else 0.0,
            )
            if previous is not None and update.event_id == previous.event_id:
                if replace(update, sequence=previous.sequence) != previous:
                    raise ValueError("Conflicting duplicate replay lifecycle event")
                return None
            return update
        if previous is None:
            raise ValueError("Fill has no known replay order; refusing incomplete risk state")
        if previous.last_fill_id == str(payload["fill_event_id"]):
            if previous.last_fill_qty != float(payload["fill_qty"]):
                raise ValueError("Conflicting duplicate replay fill")
            return None
        return replace(previous, sequence=self.history.version + 1, event_id=str(payload["fill_event_id"]),
                       occurred_at=self.effective_at, filled_qty=previous.filled_qty + float(payload["fill_qty"]),
                       last_fill_id=str(payload["fill_event_id"]), last_fill_qty=float(payload["fill_qty"]))

    def record_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Validate working state before writing; restore it on a failed write."""
        if event_type == "order_events" and payload.get("status") == "created":
            # An unadmitted proposal is evidence, not an active account obligation.
            self._inner.record_event(event_type, payload)
            self._audit_times[str(payload["client_order_id"])] = payload["created_at"]
            return
        update = self._update(event_type, payload)
        if update is None and event_type in {"order_events", "fill_events"}:
            return
        account_checkpoint = self.admission_state.checkpoint() if self.admission_state else None
        checkpoint = self.history.checkpoint()
        try:
            if update is not None:
                self.history.apply(update)
            if self.admission_state is not None:
                self.admission_state.observe(event_type, payload, self.effective_at)
            self._inner.record_event(event_type, payload)
        except BaseException:
            if account_checkpoint is not None:
                self.admission_state.restore(account_checkpoint)
            self.history.restore(checkpoint)
            raise
        if update is not None:
            self._last_order = update
        if event_type == "order_events":
            key = str(payload["client_order_id"])
            if payload["status"] in TERMINAL_STATUSES:
                self._audit_times.pop(key, None)
            else:
                self._audit_times[key] = payload["created_at"]

    @contextmanager
    def transaction(self):
        """Roll back memory with the outermost durable transaction, including nested baskets."""
        account_checkpoint = self.admission_state.checkpoint() if self.admission_state else None
        checkpoint = self.history.checkpoint()
        last_order, audit_times = self._last_order, self._audit_times.copy()
        try:
            with self._inner.transaction():
                yield
        except BaseException:
            if account_checkpoint is not None:
                self.admission_state.restore(account_checkpoint)
            self.history.restore(checkpoint)
            self._last_order, self._audit_times = last_order, audit_times
            raise

    @property
    def working_evidence(self):
        """Preserve the run-owned retention boundary through this adapter."""
        return self._inner.working_evidence

    @property
    def deferred(self) -> bool:
        """Preserve the inner store's admission/commit distinction."""
        return self._inner.deferred

    def persistence_fields(self) -> dict[str, object]:
        """Delegate progress facts without a database read."""
        return self._inner.persistence_fields()

    def supports_admitted_events(self, event_types: Sequence[str]) -> bool:
        """Preserve explicit transition retention capability."""
        return self._inner.supports_admitted_events(event_types)

    @contextmanager
    def admit_transition(self):
        """Restore history if the complete transition cannot be admitted."""
        account_checkpoint = self.admission_state.checkpoint() if self.admission_state else None
        checkpoint = self.history.checkpoint()
        last_order, audit_times = self._last_order, self._audit_times.copy()
        try:
            with self._inner.admit_transition():
                yield
        except BaseException:
            if account_checkpoint is not None:
                self.admission_state.restore(account_checkpoint)
            self.history.restore(checkpoint)
            self._last_order, self._audit_times = last_order, audit_times
            raise

    def supports_atomic_events(self, event_types: Sequence[str]) -> bool:
        """Preserve the inner store's synchronous transaction capability."""
        return self._inner.supports_atomic_events(event_types)

    def record_run_session_start(self, *args, **kwargs) -> None:
        """Preserve the backend's run upsert semantics rather than appending a duplicate row."""
        self._inner.record_run_session_start(*args, **kwargs)

    def record_run_session_finish(self, *args, **kwargs) -> None:
        """Preserve the backend's terminal run update semantics."""
        self._inner.record_run_session_finish(*args, **kwargs)

    def record_cycle_start(self, *args, **kwargs) -> None:
        """Delegate cycle identity creation to the existing persistence adapter."""
        self._inner.record_cycle_start(*args, **kwargs)

    def record_cycle_finish(self, *args, **kwargs) -> None:
        """Delegate cycle completion to the existing persistence adapter."""
        self._inner.record_cycle_finish(*args, **kwargs)

    def connection(self):
        """Expose existing read adapters; history decisions never call this connection."""
        connector = getattr(self._inner, "connection", None)
        return connector() if connector else None

    def flush(self) -> None:
        """Preserve the existing evidence flush boundary."""
        self._inner.flush()

    def close(self) -> None:
        """Close only when the caller owns the wrapped store."""
        self._inner.close()


def active_order_mappings(view: RiskHistoryView) -> tuple[Mapping[str, object], ...]:
    """Project the existing active-order context field from one typed host view."""
    return tuple({"client_order_id": row.client_order_id, "run_id": row.run_id,
                  "symbol": row.symbol, "side": row.side, "qty": row.qty, "status": row.status,
                  "created_at": row.occurred_at, "filled_qty": row.filled_qty}
                 for row in view.active)
