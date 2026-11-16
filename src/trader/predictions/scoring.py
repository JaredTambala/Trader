"""Closed, detached session inputs and signed-score outcomes for pure components.

These values carry portable observation provenance, never research artifact
objects, provider clients, executable expressions or order authority. Decimal
wire values are finite plain strings; malformed shapes fail at this boundary.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
import re
from types import MappingProxyType
from typing import Any, Literal, Protocol, runtime_checkable

from .domain import canonical_json_hash
from .observations import ObservationProvenance


SCORE_PRECISION = 34
SCORE_QUANTUM = Decimal("0.000000000001")
MAX_SCORE_INSTRUMENTS = 256
MAX_SESSION_CLOSES = 4096
MAX_CLOSE_CELLS = 65_536
_DECIMAL_PATTERN = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}\Z")


def score_decimal_context() -> Context:
    """Return an independent 34-digit half-even context for component arithmetic."""
    return Context(prec=SCORE_PRECISION, rounding=ROUND_HALF_EVEN)


def parse_decimal_string(value: object, name: str) -> Decimal:
    """Parse a bounded finite plain decimal string, rejecting JSON numbers.

    Args:
        value: Untrusted wire value; floats, exponents and nonfinite names reject.
        name: Public field name included in a validation error.

    Returns:
        An exact finite Decimal before the component's calculation rounding.
    """
    if not isinstance(value, str) or len(value) > 96 or not _DECIMAL_PATTERN.fullmatch(value):
        raise ValueError(f"{name} requires a bounded plain decimal string")
    result = Decimal(value)
    _finite_decimal(result, name)
    return result


def canonical_score_decimal(value: Decimal, *, rounding: str = ROUND_HALF_EVEN) -> Decimal:
    """Normalize a finite component result to 12 places under the declared context.

    Allocation callers explicitly use ROUND_DOWN for nonnegative target weights.
    Values outside the 34-digit arithmetic profile raise ValueError rather than
    leaking an infinite or silently rounded-overflow result.
    """
    _finite_decimal(value, "component value")
    try:
        with localcontext(score_decimal_context()):
            normalized = value.quantize(SCORE_QUANTUM, rounding=rounding)
    except InvalidOperation as exc:
        raise ValueError("component value exceeds the decimal precision profile") from exc
    return abs(normalized) if not normalized else normalized


def score_decimal_string(value: Decimal) -> str:
    """Serialize an already normalized score or weight with exactly 12 places."""
    return format(canonical_score_decimal(value), ".12f")


def parse_score_decimal(value: object, name: str) -> Decimal:
    """Reject wire outputs that hide extra precision beyond the declared 12 places."""
    parsed = parse_decimal_string(value, name)
    normalized = canonical_score_decimal(parsed)
    if normalized != parsed:
        raise ValueError(f"{name} violates the declared 12-place output precision")
    return normalized


def parse_score_provenance(value: object) -> ObservationProvenance:
    """Revalidate shared provenance and return actionable errors for malformed wire data."""
    if not isinstance(value, Mapping):
        raise ValueError("score provenance requires the closed observation mapping")
    for name in ("subject", "source_refs"):
        _sequence(value.get(name), f"provenance {name}", MAX_SCORE_INSTRUMENTS)
    try:
        return ObservationProvenance.from_dict(value)
    except (TypeError, AttributeError) as exc:
        raise ValueError("score provenance contains malformed identities or clocks") from exc


@dataclass(frozen=True)
class SessionClose:
    """One expected exchange-session label and its actual scheduled close.

    Attributes:
        session: Exchange-local session date supplied by the qualified calendar.
        close_at: Aware actual close instant, including declared early closes.
    """

    session: date
    close_at: datetime

    def __post_init__(self) -> None:
        """Require a date label and normalize an aware close instant to UTC."""
        _session_date(self.session, "session")
        object.__setattr__(self, "close_at", _aware(self.close_at, "close_at"))

    def to_dict(self) -> dict[str, object]:
        """Return the closed calendar value without implying calendar qualification."""
        return {"session": self.session.isoformat(), "close_at": self.close_at.isoformat()}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> SessionClose:
        """Reject unknown fields and parse an exact declared session close."""
        _fields(value, {"session", "close_at"}, "session close")
        return cls(_date_wire(value["session"]), _clock_wire(value["close_at"]))


@dataclass(frozen=True)
class SessionCloseInput:
    """Complete expected calendar with explicit missing cells for each instrument.

    Attributes:
        provenance: Exact universe, decision cutoff and portable source identities.
        observed_through: Requested session; an older grid is explicitly stale.
        session_grid: Complete expected ordered session closes, oldest first.
        horizon_sessions: Intended research horizon, independent of lookback.
        levels: Positive total-return-index levels or explicit missing cells.
        availability: Per-cell knowledge instants or explicit missing cells.
    """

    provenance: ObservationProvenance
    observed_through: date
    session_grid: tuple[SessionClose, ...]
    horizon_sessions: int
    levels: Mapping[str, tuple[Decimal | None, ...]]
    availability: Mapping[str, tuple[datetime | None, ...]]

    def __post_init__(self) -> None:
        """Detach the complete scope and reject ambiguous or oversized input shapes."""
        _metadata(self.provenance, self.observed_through, self.horizon_sessions)
        if len(self.provenance.subject) < 2:
            raise ValueError("cross-sectional input requires at least two instruments")
        grid = _sequence(self.session_grid, "session_grid", MAX_SESSION_CLOSES)
        if not grid or any(not isinstance(item, SessionClose) for item in grid):
            raise ValueError("session_grid requires typed session closes")
        if any(a.session >= b.session or a.close_at >= b.close_at for a, b in zip(grid, grid[1:])):
            raise ValueError("session_grid labels and close instants must strictly increase")
        if len(grid) * len(self.provenance.subject) > MAX_CLOSE_CELLS:
            raise ValueError("session input exceeds the bounded cell limit")
        _scope_mapping(self.levels, self.provenance.subject, "levels")
        _scope_mapping(self.availability, self.provenance.subject, "availability")
        levels: dict[str, tuple[Decimal | None, ...]] = {}
        availability: dict[str, tuple[datetime | None, ...]] = {}
        for instrument in self.provenance.subject:
            row = _sequence(self.levels[instrument], "levels row", MAX_SESSION_CLOSES)
            clocks = _sequence(self.availability[instrument], "availability row", MAX_SESSION_CLOSES)
            if len(row) != len(grid) or len(clocks) != len(grid):
                raise ValueError("each instrument must explicitly cover the complete session grid")
            for level in row:
                if level is not None:
                    _finite_decimal(level, "level")
                    if level <= 0:
                        raise ValueError("total-return index levels must be positive")
            levels[instrument] = row
            availability[instrument] = tuple(
                None if clock is None else _aware(clock, "availability") for clock in clocks
            )
        object.__setattr__(self, "session_grid", grid)
        object.__setattr__(self, "levels", MappingProxyType(levels))
        object.__setattr__(self, "availability", MappingProxyType(availability))

    def to_dict(self) -> dict[str, object]:
        """Return a closed JSON value with explicit missing levels and clocks."""
        return {
            "provenance": self.provenance.to_dict(),
            "observed_through": self.observed_through.isoformat(),
            "session_grid": [item.to_dict() for item in self.session_grid],
            "horizon_sessions": self.horizon_sessions,
            "levels": {key: [None if item is None else format(item, "f") for item in row]
                       for key, row in self.levels.items()},
            "availability": {key: [None if item is None else item.isoformat() for item in row]
                             for key, row in self.availability.items()},
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> SessionCloseInput:
        """Normalize one closed wire input without filling or dropping observations."""
        _fields(value, {"provenance", "observed_through", "session_grid", "horizon_sessions",
                        "levels", "availability"}, "session close input")
        provenance = parse_score_provenance(value["provenance"])
        _scope_mapping(value["levels"], provenance.subject, "levels")
        _scope_mapping(value["availability"], provenance.subject, "availability")
        levels = {
            key: tuple(None if item is None else parse_decimal_string(item, "level")
                       for item in _sequence(row, "levels row", MAX_SESSION_CLOSES))
            for key, row in value["levels"].items()
        }
        availability = {
            key: tuple(None if item is None else _clock_wire(item)
                       for item in _sequence(row, "availability row", MAX_SESSION_CLOSES))
            for key, row in value["availability"].items()
        }
        return cls(provenance, _date_wire(value["observed_through"]),
                   tuple(SessionClose.from_dict(item) for item in
                         _sequence(value["session_grid"], "session_grid", MAX_SESSION_CLOSES)),
                   value["horizon_sessions"], levels, availability)


@dataclass(frozen=True)
class ScoreSnapshot:
    """One complete signed preference vector, or an explicit nonconsumable outcome.

    Attributes:
        provenance: Exact subject, decision/availability clocks and input identities.
        observed_through: Requested exchange-session date.
        horizon_sessions: Declared intended future horizon, not a return forecast.
        status: Available, unavailable input, or invalid computation/compatibility.
        scores: Complete dimensionless signed vector only when available.
        raw_values: Complete raw component-stage values retained for inspection.
        ranked_values: Complete signed ranked stages retained for inspection.
        constituent_digests: Ordered exact content digests of consumed child results.
        reasons: Bounded codes for a nonavailable result; never implicit zero scores.
    """

    provenance: ObservationProvenance
    observed_through: date
    horizon_sessions: int
    status: Literal["available", "unavailable", "invalid"]
    scores: Mapping[str, Decimal] = field(default_factory=dict)
    raw_values: Mapping[str, Mapping[str, Decimal]] = field(default_factory=dict)
    ranked_values: Mapping[str, Mapping[str, Decimal]] = field(default_factory=dict)
    constituent_digests: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Freeze detached values and prevent partial or missing vectors being consumed."""
        _metadata(self.provenance, self.observed_through, self.horizon_sessions)
        if not isinstance(self.status, str) or self.status not in {"available", "unavailable", "invalid"}:
            raise ValueError("unknown score status")
        if any(not isinstance(value, Mapping) for value in (self.scores, self.raw_values, self.ranked_values)):
            raise ValueError("score values and stages require mappings")
        reasons = _codes(self.reasons)
        digests = _sequence(self.constituent_digests, "constituent_digests", 32)
        if any(not isinstance(item, str) or not _DIGEST_PATTERN.fullmatch(item) for item in digests):
            raise ValueError("constituent digests require exact SHA256 hex values")
        if self.status == "available":
            if reasons:
                raise ValueError("available scores cannot carry failure reasons")
            scores = _vector(self.scores, self.provenance.subject, signed=True)
            raw = _stages(self.raw_values, self.provenance.subject, signed=False)
            ranked = _stages(self.ranked_values, self.provenance.subject, signed=True)
        else:
            if not reasons or self.scores or self.raw_values or self.ranked_values:
                raise ValueError("nonavailable scores require reasons and no consumable values")
            scores, raw, ranked = MappingProxyType({}), MappingProxyType({}), MappingProxyType({})
        object.__setattr__(self, "scores", scores)
        object.__setattr__(self, "raw_values", raw)
        object.__setattr__(self, "ranked_values", ranked)
        object.__setattr__(self, "constituent_digests", digests)
        object.__setattr__(self, "reasons", reasons)

    @property
    def digest(self) -> str:
        """Return the canonical content digest of this exact complete result."""
        return canonical_json_hash(self.to_dict())

    def to_dict(self) -> dict[str, object]:
        """Serialize complete typed results with fixed-scale finite decimal strings."""
        return {
            "provenance": self.provenance.to_dict(),
            "observed_through": self.observed_through.isoformat(),
            "horizon_sessions": self.horizon_sessions,
            "status": self.status,
            "scores": {key: score_decimal_string(item) for key, item in self.scores.items()},
            "raw_values": {stage: {key: score_decimal_string(item) for key, item in row.items()}
                           for stage, row in self.raw_values.items()},
            "ranked_values": {stage: {key: score_decimal_string(item) for key, item in row.items()}
                              for stage, row in self.ranked_values.items()},
            "constituent_digests": list(self.constituent_digests),
            "reasons": list(self.reasons),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> ScoreSnapshot:
        """Revalidate exact score shape, semantics, scope, clocks and decimal values."""
        _fields(value, {"provenance", "observed_through", "horizon_sessions", "status", "scores",
                        "raw_values", "ranked_values", "constituent_digests", "reasons"}, "score snapshot")
        return cls(
            parse_score_provenance(value["provenance"]),
            _date_wire(value["observed_through"]), value["horizon_sessions"], value["status"],
            _wire_vector(value["scores"]),
            _wire_stages(value["raw_values"]), _wire_stages(value["ranked_values"]),
            value["constituent_digests"], value["reasons"],
        )


@runtime_checkable
class SessionSignal(Protocol):
    """Pure configured signal over an explicit complete session-close input."""

    def evaluate(self, inputs: SessionCloseInput) -> ScoreSnapshot:
        """Return complete signed scores or an explicit nonconsumable result."""
        ...


@runtime_checkable
class CompositeSignal(Protocol):
    """Pure configured composition over pinned child results in declared order."""

    def evaluate(self, inputs: tuple[ScoreSnapshot, ...]) -> ScoreSnapshot:
        """Return the complete composition without retrieving or substituting children."""
        ...


def _metadata(provenance: ObservationProvenance, session: date, horizon: int) -> None:
    if not isinstance(provenance, ObservationProvenance):
        raise ValueError("typed observation provenance is required")
    _session_date(session, "observed_through")
    if type(horizon) is not int or not 1 <= horizon <= MAX_SESSION_CLOSES:
        raise ValueError("horizon_sessions requires a positive bounded integer")


def _fields(value: object, names: set[str], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != names:
        raise ValueError(f"{label} fields differ from the closed contract")


def _scope_mapping(value: object, subject: tuple[str, ...], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != set(subject):
        raise ValueError(f"{label} must cover the exact declared universe")


def _sequence(value: object, name: str, bound: int) -> tuple:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) > bound:
        raise ValueError(f"{name} requires a bounded sequence")
    return tuple(value)


def _codes(value: object) -> tuple[str, ...]:
    values = _sequence(value, "reasons", 32)
    if any(not isinstance(item, str) or not item.strip() or len(item) > 128 for item in values):
        raise ValueError("reason codes require bounded nonempty strings")
    if len(set(values)) != len(values):
        raise ValueError("reason codes must be unique")
    return values


def _session_date(value: object, name: str) -> None:
    if type(value) is not date:
        raise ValueError(f"{name} requires an exchange-session date")


def _aware(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} requires a timezone-aware instant")
    return value.astimezone(timezone.utc)


def _date_wire(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("session date requires an ISO date string")
    return date.fromisoformat(value)


def _clock_wire(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("clock requires an ISO timestamp string")
    return _aware(datetime.fromisoformat(value), "clock")


def _finite_decimal(value: object, name: str) -> None:
    if (not isinstance(value, Decimal) or not value.is_finite() or abs(value.adjusted()) > 64
            or len(value.as_tuple().digits) > 96):
        raise ValueError(f"{name} requires a bounded finite Decimal")


def _vector(value: object, subject: tuple[str, ...], *, signed: bool) -> Mapping[str, Decimal]:
    _scope_mapping(value, subject, "score vector")
    result = {key: canonical_score_decimal(value[key]) for key in subject}
    if signed and any(item < -1 or item > 1 for item in result.values()):
        raise ValueError("signed scores must lie in [-1, 1]")
    return MappingProxyType(result)


def _stages(value: object, subject: tuple[str, ...], *, signed: bool) -> Mapping[str, Mapping[str, Decimal]]:
    if not isinstance(value, Mapping) or len(value) > 64:
        raise ValueError("score stages require a bounded mapping")
    result = {}
    for key, row in value.items():
        if not isinstance(key, str) or not key.strip() or len(key) > 128:
            raise ValueError("score stage names require bounded nonempty strings")
        result[key] = _vector(row, subject, signed=signed)
    return MappingProxyType(result)


def _wire_vector(value: object) -> dict[str, Decimal]:
    if not isinstance(value, Mapping) or len(value) > MAX_SCORE_INSTRUMENTS:
        raise ValueError("wire score values require a bounded mapping")
    return {key: parse_score_decimal(item, "score") for key, item in value.items()}


def _wire_stages(value: object) -> dict[str, dict[str, Decimal]]:
    if not isinstance(value, Mapping) or len(value) > 64:
        raise ValueError("wire score stages require a bounded mapping")
    return {key: _wire_vector(row) for key, row in value.items()}
