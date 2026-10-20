"""Bounded custom strategy outputs without storage or execution authority."""

from dataclasses import dataclass, field
from datetime import datetime
import json
import math
from typing import Any, Mapping

from trader.indicators import IndicatorObservation
from trader.predictions.domain import PredictionObservation
from trader.predictions.observations import NUMERIC_SEMANTICS, RETURN_SEMANTICS


@dataclass(frozen=True)
class StrategyDiagnostic:
    """One named finite scalar diagnostic, its units and optional observation link."""

    name: str
    value: float
    units: str
    observation_name: str | None = None

    def __post_init__(self) -> None:
        """Reject anonymous, nonnumeric and nonfinite diagnostics."""
        import math
        if (not isinstance(self.name, str) or not isinstance(self.units, str)
                or not self.name.strip() or not self.units.strip() or len(self.name) > 128 or len(self.units) > 128):
            raise ValueError("diagnostic requires bounded name and units")
        if self.observation_name is not None and (not isinstance(self.observation_name, str)
                or not self.observation_name.strip() or len(self.observation_name) > 128):
            raise ValueError("diagnostic observation_name must be a bounded name")
        if isinstance(self.value, bool) or not isinstance(self.value, (float, int)) or not math.isfinite(self.value):
            raise ValueError("diagnostic value must be finite numeric content")

    def to_dict(self) -> dict[str, object]:
        """Return the closed host-persistence payload."""
        return {"name": self.name, "value": self.value, "units": self.units,
                "observation_name": self.observation_name}


@dataclass(frozen=True)
class SignalObservation:
    """One finite strategy signal and its optional indicator evidence."""

    signal_name: str
    symbol: str | None
    evaluation_scope: str
    value: float
    target_qty: float | None = None
    provenance: Mapping[str, object] = field(default_factory=dict)
    indicators: tuple[IndicatorObservation, ...] = ()

    def __post_init__(self) -> None:
        """Validate bounded signal evidence before the host persists it."""
        if not self.signal_name.strip() or self.evaluation_scope not in {"per_symbol", "universe_snapshot"}:
            raise ValueError("signal observation requires a name and supported evaluation scope")
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)) or not math.isfinite(self.value):
            raise ValueError("signal observation value must be finite numeric content")
        if self.target_qty is not None and (
            isinstance(self.target_qty, bool)
            or not isinstance(self.target_qty, (int, float))
            or not math.isfinite(self.target_qty)
        ):
            raise ValueError("signal observation target quantity must be finite numeric content")
        if any(not isinstance(item, IndicatorObservation) for item in self.indicators):
            raise TypeError("signal observation indicators must be IndicatorObservation values")

    def to_dict(self) -> dict[str, object]:
        """Return the bounded transport representation."""
        return {
            "signal_name": self.signal_name,
            "symbol": self.symbol,
            "evaluation_scope": self.evaluation_scope,
            "value": float(self.value),
            "target_qty": self.target_qty,
            "provenance": dict(self.provenance),
            "indicators": [item.to_payload() for item in self.indicators],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SignalObservation":
        """Reconstruct and validate one transported signal."""
        indicators = tuple(
            IndicatorObservation(
                indicator_name=str(item["indicator_name"]),
                ts=datetime.fromisoformat(str(item["ts"])),
                value=item.get("value"),
                payload=item.get("metadata", {}),
            )
            for item in payload.get("indicators", ())
        )
        return cls(
            signal_name=str(payload["signal_name"]),
            symbol=payload.get("symbol"),
            evaluation_scope=str(payload["evaluation_scope"]),
            value=float(payload["value"]),
            target_qty=None if payload.get("target_qty") is None else float(payload["target_qty"]),
            provenance=payload.get("provenance", {}),
            indicators=indicators,
        )


@dataclass(frozen=True)
class StrategyOutput:
    """Candidate orders plus independent producer evidence, including no-trade decisions.

    Attributes:
        orders: Ordinary order intents; host risk and execution remain authoritative.
        signals: Finite strategy signals and indicator evidence for host persistence.
        observations: Existing typed prediction values with explicit producer provenance.
        diagnostics: Up to 128 named finite scalars for host persistence. No log streams,
            arbitrary object serialization or hidden agent reasoning are accepted.

    The complete result must fit 100,000 JSON bytes and 256 observations. This is
    an output contract, not a process memory/CPU supervisor or security sandbox.
    """

    orders: tuple[Mapping[str, object], ...] = ()
    signals: tuple[SignalObservation, ...] = ()
    observations: tuple[PredictionObservation, ...] = ()
    diagnostics: tuple[StrategyDiagnostic, ...] = ()

    def __post_init__(self) -> None:
        """Freeze collection boundaries and reject incomplete or unbounded evidence."""
        for name in ("orders", "signals", "observations", "diagnostics"):
            values = getattr(self, name)
            if isinstance(values, (str, bytes, Mapping)):
                raise ValueError("strategy output collections must be sequences")
            object.__setattr__(self, name, tuple(values))
        if len(self.signals) > 256 or len(self.observations) > 256 or len(self.diagnostics) > 128 or len(self.orders) > 1024:
            raise ValueError("strategy output exceeds collection limits")
        if any(not isinstance(signal, SignalObservation) for signal in self.signals):
            raise ValueError("strategy signals must be SignalObservation values")
        signal_keys = [
            (signal.signal_name, signal.evaluation_scope, signal.symbol)
            for signal in self.signals
        ]
        if len(signal_keys) != len(set(signal_keys)):
            raise ValueError("strategy signals require unique name, scope and symbol identities")
        keys = []
        for observation in self.observations:
            if not isinstance(observation, PredictionObservation):
                raise ValueError("strategy observations must be PredictionObservation")
            if observation.semantics in NUMERIC_SEMANTICS and observation.value is None:
                raise ValueError("research numeric observation cannot be null")
            if observation.provenance is None or not observation.units:
                raise ValueError("research observation requires provenance and units")
            if observation.semantics in RETURN_SEMANTICS and not observation.provenance.fit_ref:
                raise ValueError("expected-return observation requires fit_ref")
            if observation.symbol is not None and observation.symbol not in observation.provenance.subject:
                raise ValueError("observation symbol must belong to its provenance subject")
            keys.append((observation.provenance.subject, observation.output_name))
        if len(keys) != len(set(keys)):
            raise ValueError("decision observations require unique subject/output identities")
        names = set()
        outputs = {o.output_name for o in self.observations}
        for diagnostic in self.diagnostics:
            if not isinstance(diagnostic, StrategyDiagnostic):
                raise ValueError("strategy diagnostics must be StrategyDiagnostic")
            if diagnostic.name in names or (diagnostic.observation_name is not None and diagnostic.observation_name not in outputs):
                raise ValueError("diagnostic name is duplicated or observation link is missing")
            names.add(diagnostic.name)
        try:
            encoded = json.dumps(self.to_dict(), allow_nan=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValueError("strategy output must contain finite JSON values") from exc
        if len(encoded.encode()) > 100_000:
            raise ValueError("strategy output exceeds 100000-byte limit")

    def to_dict(self) -> dict[str, object]:
        """Return an inspectable value without serializing strategy instance state."""
        return {"orders": [dict(o) for o in self.orders],
                "signals": [signal.to_dict() for signal in self.signals],
                "observations": [o.to_dict() for o in self.observations],
                "diagnostics": [d.to_dict() for d in self.diagnostics]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StrategyOutput":
        """Revalidate a serialized result, including provenance and output bounds."""
        if set(payload) != {"orders", "signals", "observations", "diagnostics"}:
            raise ValueError("strategy output fields differ from the closed contract")
        return cls(orders=tuple(payload["orders"]),
                   signals=tuple(SignalObservation.from_dict(value) for value in payload["signals"]),
                   observations=tuple(PredictionObservation.from_dict(o) for o in payload["observations"]),
                   diagnostics=tuple(StrategyDiagnostic(**d) for d in payload["diagnostics"]))
