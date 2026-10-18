"""Replay-owned evidence admission with bounded working retention facts."""

from contextlib import contextmanager
from typing import Mapping

from trader.event_store import EventStore, FilteredEventStore
from trader.event_store.evidence.retention import ReplayRetention
from trader.event_store.schema import POSTGRES_EVENT_TABLES


class ReplayEventStore(FilteredEventStore):
    """Coordinate tentative retention facts with whole transition admission.

    The owner is one fresh replay. Transactions remain synchronous; only explicit
    transition scopes permit state to advance before a buffered commit. This
    adapter does not own or close an externally supplied underlying store.
    """

    def __init__(self, inner: EventStore, retention: ReplayRetention) -> None:
        """Bind the run's bounded retention state without importing prior SQL rows."""
        super().__init__(inner, allowed_event_types=set(POSTGRES_EVENT_TABLES))
        self._retention = retention

    @property
    def working_evidence(self) -> ReplayRetention:
        """Expose the current run's explicit working facts to account producers."""
        return self._retention

    @contextmanager
    def admit_transition(self):
        """Publish retention state only when the entire transition is admitted."""
        checkpoint = self._retention.checkpoint()
        try:
            with self._inner.group():
                yield
        except BaseException:
            self._retention.restore(checkpoint)
            raise

    def record_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Observe bounded retention facts in the same admission scope as their rows."""
        checkpoint = self._retention.checkpoint()
        try:
            self._retention.observe(event_type, payload)
            self._inner.record_event(event_type, payload)
        except BaseException:
            self._retention.restore(checkpoint)
            raise
