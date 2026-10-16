"""Producer provenance and semantic checks shared by research and model outputs."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Mapping


RETURN_SEMANTICS = frozenset({"expected_return", "expected_gross_return", "expected_residual_return"})
NUMERIC_SEMANTICS = RETURN_SEMANTICS | {"score", "rank_score", "rank", "target_weight", "probability", "class_probability"}


@dataclass(frozen=True)
class ObservationProvenance:
    """Closed producer evidence; references identify evidence, not proof of model quality.

    Attributes:
        subject: Ordered instruments or named non-instrument subjects (for example
            a retained universe identity); no implicit tradability is granted.
        decision_ts: Exact decision at which the output was produced.
        available_at: Earliest time the producer declares this information usable.
        source_refs: Immutable input evidence identities retained by the producer.
        fit_ref: Optional retained calibration/fit identity, required for custom
            expected-return outputs. Its existence does not certify calibration.
    """

    subject: tuple[str, ...]
    decision_ts: datetime
    available_at: datetime
    source_refs: tuple[str, ...]
    fit_ref: str | None = None

    def __post_init__(self) -> None:
        """Normalize clocks and freeze bounded, nonempty evidence identities."""
        for name in ("subject", "source_refs"):
            values = getattr(self, name)
            if isinstance(values, (str, bytes)):
                raise ValueError(f"observation {name} must be a sequence")
            values = tuple(values)
            if (not values or len(values) > 256 or any(not isinstance(v, str) or not v.strip() or len(v) > 2048 for v in values)
                    or len(set(values)) != len(values)):
                raise ValueError(f"observation {name} requires bounded unique identities")
            object.__setattr__(self, name, values)
        for name in ("decision_ts", "available_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.tzinfo is None:
                raise ValueError("observation provenance requires timezone-aware clocks")
            object.__setattr__(self, name, value.astimezone(timezone.utc))
        if self.available_at > self.decision_ts:
            raise ValueError("observation availability exceeds decision cutoff")
        if self.fit_ref is not None and (not isinstance(self.fit_ref, str)
                or not self.fit_ref.strip() or len(self.fit_ref) > 2048):
            raise ValueError("observation fit_ref must be a bounded identity")

    def to_dict(self) -> dict[str, object]:
        """Return explicit clocks and evidence suitable for host persistence."""
        return {"subject": list(self.subject), "decision_ts": self.decision_ts.isoformat(),
                "available_at": self.available_at.isoformat(), "source_refs": list(self.source_refs),
                "fit_ref": self.fit_ref}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ObservationProvenance":
        """Revalidate retained producer evidence without resolving external references."""
        if set(value) != {"subject", "decision_ts", "available_at", "source_refs", "fit_ref"}:
            raise ValueError("observation provenance fields differ from the closed contract")
        return cls(subject=value["subject"], decision_ts=datetime.fromisoformat(value["decision_ts"]),
                   available_at=datetime.fromisoformat(value["available_at"]),
                   source_refs=value["source_refs"], fit_ref=value["fit_ref"])


def validate_observation_semantics(semantics: str, value: object, units: str | None) -> None:
    """Reject malformed values for maintained meanings; descriptive vocabularies stay open.

    Structured numeric outputs retain their shape; consumers own shape contracts.
    Missing units remain explicit for generic model adapters. Custom research
    results require units at their host boundary. No rank/score-to-return or
    forecast-to-target conversion is performed here.
    """
    if semantics not in NUMERIC_SEMANTICS:
        return
    allowed_units = {
        "rank": {"ordinal"}, "target_weight": {"weight", "fraction", "portfolio_weight"},
        "probability": {"probability", "fraction"}, "class_probability": {"probability", "fraction"},
        **{name: {"return", "simple_return", "log_return"} for name in RETURN_SEMANTICS},
    }.get(semantics)
    if units is not None and allowed_units is not None and units not in allowed_units:
        raise ValueError(f"{semantics} has incompatible units: {units}")
    if value is None:
        return
    if isinstance(value, Mapping):
        for item in value.values():
            validate_observation_semantics(semantics, item, units)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for item in value:
            validate_observation_semantics(semantics, item, units)
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{semantics} requires a finite numeric scalar")
    if semantics == "rank" and (value < 1 or int(value) != value):
        raise ValueError("rank requires a positive integer ordinal")
    if semantics in {"probability", "class_probability"} and not 0 <= value <= 1:
        raise ValueError("probability must lie between zero and one")
