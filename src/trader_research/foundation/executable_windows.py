"""Explicit observation cutoffs and scheduled executable outcome windows."""

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class ExecutableLabelRequest:
    """Name one security and predeclared decision/exit, independently of its outcome.

    Entry is derived from the series execution policy. Multiple horizons require
    distinct keys; exit is an exact scheduled open, never the next available bar.
    """

    label_key: str
    security_id: str
    decision_at: datetime
    exit_at: datetime

    def __post_init__(self) -> None:
        """Normalize aware timestamps and reject ambiguous identities or chronology."""
        for name in ("label_key", "security_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Label and security identities must be nonempty strings")
            object.__setattr__(self, name, value.strip())
        for name in ("decision_at", "exit_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Executable label timestamps must be timezone-aware")
            object.__setattr__(self, name, value.astimezone(timezone.utc))
        if self.exit_at <= self.decision_at:
            raise ValueError("Label exit must follow its decision")

    def to_dict(self) -> dict[str, str]:
        """Return the immutable request, including the supplied observation cutoff."""
        return {"label_key": self.label_key, "security_id": self.security_id,
                "decision_at": self.decision_at.isoformat(), "exit_at": self.exit_at.isoformat()}
