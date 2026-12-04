"""Immutable supplied forecasts and exact, point-in-time replay requests."""

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import datetime, timezone
import math

from trader.backtest import RecordedOpenPolicy
from trader.predictions import ObservationProvenance, ModelIdentity, PredictionBatch, PredictionObservation
from trader_research.foundation import ExecutableLabelRequest
from trader_research.foundation import stable_research_id


def aware_timestamp(value: datetime) -> datetime:
    """Normalize a declared aware clock without inventing a timezone."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Supplied forecast clocks must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class SuppliedForecast:
    """One scalar return forecast, its executable window and known input identities."""

    window: ExecutableLabelRequest
    symbol: str
    observation_cutoff: datetime
    available_at: datetime
    value: float
    input_id: str
    risk_input_id: str

    def __post_init__(self) -> None:
        """Reject unidentifiable, nonfinite or unavailable forecast information."""
        for name in ("symbol", "input_id", "risk_input_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Supplied forecast symbol and input/risk identities are required")
            object.__setattr__(self, name, value.strip().upper() if name == "symbol" else value.strip())
        for name in ("observation_cutoff", "available_at"):
            object.__setattr__(self, name, aware_timestamp(getattr(self, name)))
        if not self.observation_cutoff <= self.available_at <= self.window.decision_at:
            raise ValueError("Forecast cutoff and availability must precede its decision")
        if isinstance(self.value, bool) or not isinstance(self.value, (float, int)) or not math.isfinite(self.value):
            raise ValueError("Supplied forecast must be a finite scalar return")
        object.__setattr__(self, "value", float(self.value))

    def to_dict(self) -> dict[str, object]:
        """Return the complete supplied value and declared evidence lineage."""
        return {"window": self.window.to_dict(), "symbol": self.symbol,
                "observation_cutoff": self.observation_cutoff.isoformat(), "available_at": self.available_at.isoformat(),
                "value": self.value, "input_id": self.input_id, "risk_input_id": self.risk_input_id}

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "SuppliedForecast":
        """Reconstruct retained evidence through the same validation boundary."""
        if set(payload) != {field.name for field in fields(cls)}:
            raise ValueError("Supplied forecast fields differ from the retained contract")
        raw_window = payload["window"]
        if not isinstance(raw_window, Mapping):
            raise ValueError("Supplied forecast requires an executable window")
        window = dict(raw_window)
        for name in ("decision_at", "exit_at"):
            window[name] = datetime.fromisoformat(window[name])
        symbol, inputs, risk = payload["symbol"], payload["input_id"], payload["risk_input_id"]
        cutoff, available = payload["observation_cutoff"], payload["available_at"]
        value = payload["value"]
        if (not isinstance(symbol, str) or not isinstance(inputs, str) or not isinstance(risk, str)
                or not isinstance(cutoff, str) or not isinstance(available, str)
                or not isinstance(value, (int, float))):
            raise ValueError("Malformed supplied forecast identities, clocks or value")
        return cls(ExecutableLabelRequest(**window), symbol, datetime.fromisoformat(cutoff),
                   datetime.fromisoformat(available), value, inputs, risk)


@dataclass(frozen=True)
class ForecastReplayRequest:
    """Exact supplied windows and input/risk lineage expected by a policy consumer."""

    windows: tuple[ExecutableLabelRequest, ...]
    input_id: str
    risk_input_id: str
    execution_policy: RecordedOpenPolicy
    return_semantics: str

    def __post_init__(self) -> None:
        """Freeze one complete decision request; reject mixed clocks or duplicate labels."""
        windows = tuple(sorted(self.windows, key=lambda w: w.label_key))
        if (not windows or len({w.label_key for w in windows}) != len(windows)
                or len({w.decision_at for w in windows}) != 1):
            raise ValueError("Replay needs unique windows at exactly one decision")
        if not self.input_id.strip() or not self.risk_input_id.strip():
            raise ValueError("Replay input and risk identities are required")
        object.__setattr__(self, "windows", windows)


@dataclass(frozen=True)
class SuppliedForecastSequence:
    """A frozen supplied forecast stream; retention does not validate the estimator."""

    estimator: ModelIdentity
    execution_policy: RecordedOpenPolicy
    return_semantics: str
    classification: str
    forecasts: tuple[SuppliedForecast, ...]

    def __post_init__(self) -> None:
        """Validate sequence identity, uniform semantics and complete decision cuts."""
        if self.return_semantics not in {"expected_gross_return", "expected_residual_return"}:
            raise ValueError("Declare gross or residual expected simple-return semantics")
        if self.classification not in {"engineering_fixture", "supplied_unvalidated_forecast"}:
            raise ValueError("Supplied retention cannot assert validated model status")
        forecasts = tuple(sorted(self.forecasts, key=lambda f: (f.window.decision_at, f.window.label_key)))
        if not forecasts or len({f.window.label_key for f in forecasts}) != len(forecasts):
            raise ValueError("Supplied forecast windows must be nonempty and unique")
        security_symbols: dict[str, str] = {}
        decision_inputs: dict[datetime, tuple[str, str]] = {}
        output_keys = set()
        for forecast in forecasts:
            window = forecast.window
            if self.execution_policy.target_at(window.decision_at) >= window.exit_at:
                raise ValueError("Forecast execution delay leaves no holding horizon")
            old_symbol = security_symbols.setdefault(window.security_id, forecast.symbol)
            if old_symbol != forecast.symbol or len(set(security_symbols.values())) != len(security_symbols):
                raise ValueError("Supplied security/symbol identities must remain one-to-one")
            identities = (forecast.input_id, forecast.risk_input_id)
            if decision_inputs.setdefault(window.decision_at, identities) != identities:
                raise ValueError("One decision must identify one complete input/risk cut")
            key = (window.decision_at, window.security_id, window.exit_at)
            if key in output_keys:
                raise ValueError("Duplicate security/decision/horizon forecast")
            output_keys.add(key)
        object.__setattr__(self, "forecasts", forecasts)

    def to_dict(self) -> dict[str, object]:
        """Return the content identity including all supplied values and assumptions."""
        return {"schema_version": 1, "estimator": self.estimator.to_dict(),
                "execution_policy": self.execution_policy.to_dict(), "return_units": "simple_return",
                "return_semantics": self.return_semantics, "classification": self.classification,
                "forecasts": [forecast.to_dict() for forecast in self.forecasts]}

    @property
    def sequence_id(self) -> str:
        """Bind policy comparisons to the exact supplied sequence, never a mutable name."""
        return stable_research_id("supplied_forecast_sequence", self.to_dict())

    def read(self, request: ForecastReplayRequest) -> PredictionBatch:
        """Return a fresh core prediction batch for an exact compatible decision cut.

        Missing decisions, scope/horizon changes and revised input/risk policies
        fail explicitly. No closest-date fallback, future observation or implicit
        subset is returned. A new batch prevents consumer mutation of the stream.
        """
        if (request.execution_policy != self.execution_policy or request.return_semantics != self.return_semantics):
            raise ValueError("Forecast replay execution/return semantics are incompatible")
        decision = request.windows[0].decision_at
        selected = tuple(f for f in self.forecasts if f.window.decision_at == decision)
        if not selected:
            raise ValueError("Supplied forecast decision is missing")
        if tuple(f.window for f in selected) != request.windows:
            raise ValueError("Supplied forecast security/window coverage differs from the exact request")
        if any((f.input_id, f.risk_input_id) != (request.input_id, request.risk_input_id) for f in selected):
            raise ValueError("Supplied forecast input or risk identity differs")
        entry = self.execution_policy.target_at(decision)
        sequence_id = self.sequence_id
        observations = tuple(PredictionObservation(
            output_name=f.window.label_key, semantics=self.return_semantics, value=f.value,
            horizon=f"{(f.window.exit_at-entry).total_seconds():g}s", symbol=f.symbol, units="simple_return",
            provenance=ObservationProvenance((f.symbol,), decision, f.available_at,
                (sequence_id, f.input_id), self.estimator.model_version_id),
            metadata={"security_id": f.window.security_id, "observation_cutoff": f.observation_cutoff.isoformat(),
                      "available_at": f.available_at.isoformat(), "entry_at": entry.isoformat(),
                      "exit_at": f.window.exit_at.isoformat(), "risk_input_id": f.risk_input_id,
                      "sequence_id": sequence_id}) for f in selected)
        return PredictionBatch(self.estimator, request.input_id, decision, observations, "success", 0.0,
            coverage={"sequence_id": sequence_id, "classification": self.classification,
                      "forecast_count": len(observations)},
            warnings=("Supplied forecast replay; estimator validity is not assessed.",))
