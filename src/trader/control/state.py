"""Host-owned control authority with immutable, monotonic freshness decisions."""

from dataclasses import dataclass
from math import isfinite
from threading import Lock
from time import monotonic
from typing import Callable


@dataclass(frozen=True)
class ControlSnapshot:
    """Detached authority at one admission boundary.

    Attributes:
        scope: Global paper authority or explicit replay-local authority.
        version: Host-local observation version, not a database revision.
        halted: Last successfully observed halt; retained across read failures.
        age_seconds: Age since the authoritative read began; None before startup.
        reason: None permits admission; otherwise a stable blocking reason code.
    """

    scope: str
    version: int
    halted: bool
    age_seconds: float | None
    reason: str | None


class ControlState:
    """Keep control facts separate from strategies, risk workers and persistence.

    Global state starts unavailable. Only a successful authoritative read renews
    freshness; failures preserve the last halt and immediately block admission.
    Replay-local state has no wall-clock expiry and never reads global authority.
    """

    def __init__(self, *, max_age_seconds: float = 5.0, clock: Callable[[], float] = monotonic,
                 replay: bool = False, halted: bool = False) -> None:
        if isinstance(max_age_seconds, bool) or not isfinite(max_age_seconds) or max_age_seconds <= 0:
            raise ValueError("Control maximum age must be positive and finite")
        if type(halted) is not bool or type(replay) is not bool:
            raise ValueError("Control halt must be a boolean")
        self.replay = replay
        self.max_age_seconds = max_age_seconds
        self._clock = clock
        self._lock = Lock()
        self._halted = halted
        self._available = replay
        self._observed_at: float | None = None
        self._version = 0
        self._retired = False

    def observe(self, halted: bool, *, observed_at: float) -> None:
        """Publish a successful host read; never accept a fabricated future clock."""
        if type(halted) is not bool or not isfinite(observed_at) or observed_at > self._clock():
            raise ValueError("Invalid control observation")
        with self._lock:
            if self._retired:
                return
            if self._observed_at is not None and observed_at < self._observed_at:
                raise ValueError("Control observations cannot move backwards")
            self._halted, self._available, self._observed_at = halted, True, observed_at
            self._version += 1

    def unavailable(self) -> None:
        """Block immediately without clearing the last known halt or renewing its age."""
        with self._lock:
            self._available = False
            self._version += 1

    def retire(self) -> None:
        """Permanently withdraw this owner's authority, including in-flight reads."""
        with self._lock:
            self._retired = True
            self._available = False
            self._version += 1

    def snapshot(self) -> ControlSnapshot:
        """Read current authority without SQL; age is evaluated at each boundary."""
        with self._lock:
            age = None if self._observed_at is None else self._clock() - self._observed_at
            reason = None
            if not self._available:
                reason = "control_unavailable"
            elif not self.replay and (age is None or not isfinite(age) or age < 0 or age >= self.max_age_seconds):
                reason = "control_stale"
            elif self._halted:
                reason = "global_halt" if not self.replay else "replay_halt"
            return ControlSnapshot("replay" if self.replay else "global", self._version,
                                   self._halted, age, reason)
