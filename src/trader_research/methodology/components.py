"""Canonical immutable meanings for reusable research components.

This boundary retains original operator rules without presenting them as sourced
methods. It describes meaning, not executable code, human approval or predictive
quality. Transport adapters use this same value and never keep an editable brief.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation, localcontext
import json
import re
from fractions import Fraction
from types import MappingProxyType
from typing import Any

from trader_research.foundation import ArtifactReference, BookLink, json_payload_hash, stable_research_id
from trader_research.foundation.artifacts import (
    ResearchArtifactStoreError, parse_research_artifact_uri, research_artifact_uri,
)


COMPONENT_SCHEMA = "2"
NUMERIC_POLICY = "decimal34_half_even_12"
MISSING_POLICY = "whole_snapshot_unavailable"
COMPONENT_KINDS = frozenset({"signal", "composite", "allocation"})
FORMAL_OPERATIONS = {
    "ranked_session_return": "signal",
    "weighted_score_sum": "composite",
    "capped_positive": "allocation",
}
MATERIAL_FIELDS = frozenset({
    "operation", "parameters", "input_contract", "output_contract",
    "numeric_policy", "missing_policy", "children",
})
_REQUEST_FIELDS = frozenset({
    "name", "purpose", "kind", "operation", "parameters", "input_contract",
    "output_contract", "numeric_policy", "missing_policy", "children",
    "field_origins", "unresolved_fields", "predecessor", "evidence_notes",
})
_RETAINED_FIELDS = _REQUEST_FIELDS | {"schema_version", "definition_id", "requested_by", "scope_id"}


def _text(value: object, label: str, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{label} requires nonempty text of at most {limit} characters")
    return value.strip()


def _freeze(value: Any, depth: int = 0) -> Any:
    if depth > 12:
        raise ValueError("component JSON nesting exceeds 12 levels")
    if isinstance(value, Mapping):
        if any(not isinstance(k, str) for k in value):
            raise ValueError("component JSON object keys must be strings")
        return MappingProxyType({k: _freeze(v, depth + 1) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v, depth + 1) for v in value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    raise ValueError("component JSON accepts integer counts and decimal strings, not floats or objects")


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value


def _pin(value: ArtifactReference) -> ArtifactReference:
    if not isinstance(value, ArtifactReference) or value.path is not None or not value.uri:
        raise ValueError("component pins require canonical artifact references, not filesystem paths")
    try:
        kind, identifier = parse_research_artifact_uri(value.uri)
    except ResearchArtifactStoreError as exc:
        raise ValueError("component pin requires a canonical research URI") from exc
    if value.uri != research_artifact_uri(kind, identifier) or not isinstance(value.metadata, Mapping):
        raise ValueError("component pin requires canonical URI and metadata")
    if set(value.metadata) != {"payload_sha256"}:
        raise ValueError("component pin metadata contains only the full payload_sha256")
    digest = value.metadata.get("payload_sha256")
    if kind != value.artifact_type or not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("component pin requires matching artifact kind and a full payload digest")
    if any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("component pin digest must be lowercase SHA-256")
    return ArtifactReference(artifact_type=value.artifact_type, uri=value.uri,
                             metadata=_freeze(value.metadata))


def _read_pin(value: Mapping[str, Any]) -> ArtifactReference:
    if not isinstance(value, Mapping) or set(value) != {"artifact_type", "path", "uri", "metadata"}:
        raise ValueError("component pin fields differ from the canonical artifact-reference contract")
    return _pin(ArtifactReference(**value))


def _decimal(value: object, label: str) -> Decimal:
    if (not isinstance(value, str) or len(value) > 64
            or re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value) is None):
        raise ValueError(f"{label} must be a bounded finite decimal string")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{label} is not a decimal") from exc
    if not parsed.is_finite() or abs(parsed.adjusted()) > 100 or len(parsed.as_tuple().digits) > 34:
        raise ValueError(f"{label} must be a bounded finite decimal")
    return parsed


@dataclass(frozen=True)
class ComponentDefinition:
    """One owner-scoped semantic/configured revision, independent of its code.

    Nested values are detached and frozen. Incomplete proposals can be retained,
    but ``formal_blockers`` prevents an unresolved or unsupported proposal from
    becoming an implementation brief. Human acceptance is a separate receipt.
    """

    name: str
    purpose: str
    kind: str
    requested_by: str
    scope_id: str
    operation: str | None = None
    parameters: Mapping[str, Any] = field(default_factory=dict)
    input_contract: Mapping[str, Any] = field(default_factory=dict)
    output_contract: Mapping[str, Any] = field(default_factory=dict)
    numeric_policy: str = NUMERIC_POLICY
    missing_policy: str = MISSING_POLICY
    children: tuple[ArtifactReference, ...] = ()
    field_origins: Mapping[str, Any] = field(default_factory=dict)
    unresolved_fields: tuple[str, ...] = ()
    evidence_notes: tuple[str, ...] = ()
    predecessor: ArtifactReference | None = None
    book_links: tuple[BookLink, ...] = ()

    def __post_init__(self) -> None:
        """Reject malformed boundary values and freeze all nested input state."""
        for key, limit in (("name", 120), ("purpose", 4000), ("requested_by", 200), ("scope_id", 200)):
            object.__setattr__(self, key, _text(getattr(self, key), key, limit))
        if not isinstance(self.kind, str) or self.kind not in COMPONENT_KINDS:
            raise ValueError("component kind must be signal, composite or allocation")
        if self.operation is not None:
            object.__setattr__(self, "operation", _text(self.operation, "operation", 100))
        for key in ("parameters", "input_contract", "output_contract", "field_origins"):
            value = getattr(self, key)
            if not isinstance(value, Mapping):
                raise ValueError(f"{key} must be an object")
            object.__setattr__(self, key, _freeze(value))
        for key in ("numeric_policy", "missing_policy"):
            object.__setattr__(self, key, _text(getattr(self, key), key, 100))
        if not isinstance(self.children, (list, tuple)) or len(self.children) > 32:
            raise ValueError("component children must be a bounded sequence")
        children = tuple(_pin(v) for v in self.children)
        if len({v.uri for v in children}) != len(children):
            raise ValueError("component children cannot repeat the same configured revision")
        object.__setattr__(self, "children", children)
        if self.predecessor is not None:
            object.__setattr__(self, "predecessor", _pin(self.predecessor))
        if not isinstance(self.unresolved_fields, (list, tuple)) or len(self.unresolved_fields) > 64:
            raise ValueError("unresolved_fields must be a bounded sequence")
        fields = tuple(_text(v, "unresolved field", 200) for v in self.unresolved_fields)
        if len(fields) != len(set(fields)):
            raise ValueError("unresolved field paths must be unique")
        object.__setattr__(self, "unresolved_fields", fields)
        if (not isinstance(self.book_links, tuple) or len(self.book_links) > 16
                or any(not isinstance(link, BookLink) for link in self.book_links)
                or len(set(self.book_links)) != len(self.book_links)):
            raise ValueError("Expected up to sixteen distinct book links")
        if not isinstance(self.evidence_notes, (list, tuple)) or len(self.evidence_notes) > 16:
            raise ValueError("evidence notes must be a bounded sequence")
        object.__setattr__(self, "evidence_notes", tuple(_text(note, "evidence note", 800) for note in self.evidence_notes))
        for path, origin in self.field_origins.items():
            _text(path, "origin field path", 200)
            if not isinstance(origin, Mapping) or set(origin) != {"origin", "reference"}:
                raise ValueError("field origin requires exactly origin and reference")
            if not isinstance(origin["origin"], str) or origin["origin"] not in {
                "operator_specified", "source_supported", "trader_proposed"
            }:
                raise ValueError("unknown semantic field origin")
            _text(origin["reference"], "origin reference", 2048)
        if len(json.dumps(self._payload(), allow_nan=False).encode()) > 128_000:
            raise ValueError("component definition exceeds 128000 bytes")

    @property
    def definition_id(self) -> str:
        """Return the content identity, including scope and immutable lineage."""
        return stable_research_id("component", self._payload())

    @property
    def configuration_digest(self) -> str:
        """Pin resolved parameters and child configurations without copying them."""
        return json_payload_hash({"parameters": _plain(self.parameters),
                                  "children": [v.to_dict() for v in self.children]})

    def _payload(self) -> dict[str, Any]:
        return {
            "schema_version": COMPONENT_SCHEMA, "name": self.name, "purpose": self.purpose,
            "kind": self.kind, "requested_by": self.requested_by, "scope_id": self.scope_id,
            "operation": self.operation, "parameters": _plain(self.parameters),
            "input_contract": _plain(self.input_contract), "output_contract": _plain(self.output_contract),
            "numeric_policy": self.numeric_policy, "missing_policy": self.missing_policy,
            "children": [v.to_dict() for v in self.children], "field_origins": _plain(self.field_origins),
            "unresolved_fields": list(self.unresolved_fields),
            "evidence_notes": list(self.evidence_notes),
            **({"book_links": [asdict(link) for link in self.book_links]} if self.book_links else {}),
            "predecessor": self.predecessor.to_dict() if self.predecessor else None,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return a detached closed retained representation."""
        return {**self._payload(), "definition_id": self.definition_id}

    @classmethod
    def from_request(cls, payload: Mapping[str, Any], *, requested_by: str, scope_id: str) -> ComponentDefinition:
        """Bind trusted ownership to a closed new-proposal request.

        The requester cannot submit retained identities or override the owner.
        Missing optional proposal fields remain explicit incomplete semantics.
        """
        if not isinstance(payload, Mapping) or set(payload) - _REQUEST_FIELDS - {"book_links"}:
            raise ValueError("unknown component request fields or caller-supplied identity")
        values = dict(payload)
        if "book_links" in values:
            links = values["book_links"]
            if not isinstance(links, (list, tuple)) or len(links) > 16:
                raise ValueError("Invalid book link collection")
            try:
                values["book_links"] = tuple(BookLink(**link) for link in links)
            except TypeError as exc:
                raise ValueError("Invalid book link") from exc
        children = values.get("children", ())
        if not isinstance(children, (list, tuple)):
            raise ValueError("children must be an array of exact references")
        values["children"] = tuple(_read_pin(v) for v in children)
        if values.get("predecessor") is not None:
            values["predecessor"] = _read_pin(values["predecessor"])
        if not {"name", "purpose", "kind"} <= values.keys():
            raise ValueError("component proposal requires name, purpose and kind")
        return cls(**values, requested_by=requested_by, scope_id=scope_id)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> ComponentDefinition:
        """Revalidate the sole current retained contract and its content identity."""
        if not isinstance(payload, Mapping) or set(payload) - {"book_links"} != _RETAINED_FIELDS:
            raise ValueError("retained component fields differ from the current contract")
        if payload["schema_version"] != COMPONENT_SCHEMA:
            raise ValueError("unsupported component schema version")
        result = cls.from_request({k: payload[k] for k in payload if k in _REQUEST_FIELDS or k == "book_links"},
                                  requested_by=payload["requested_by"], scope_id=payload["scope_id"])
        if payload["definition_id"] != result.definition_id:
            raise ValueError("component content differs from its retained identity")
        return result


def component_formal_blockers(definition: ComponentDefinition) -> tuple[str, ...]:
    """Check declared supported mathematics; never infer human acceptance.

    This checks the formal structure and parameter invariants. Canonical child,
    source and independent case evidence are resolved by the application service.
    """
    blockers = [f"unresolved: {p}" for p in definition.unresolved_fields]
    if definition.operation is None or FORMAL_OPERATIONS.get(definition.operation) != definition.kind:
        blockers.append("operation is missing, unsupported or incompatible with the component kind")
    if definition.numeric_policy != NUMERIC_POLICY or definition.missing_policy != MISSING_POLICY:
        blockers.append("numeric or missingness policy has no admitted formal validator")
    blockers.extend(f"missing field origin: {f}" for f in sorted(MATERIAL_FIELDS - definition.field_origins.keys()))
    required_input = {"kind", "universe", "horizon_sessions", "clock", "history_sessions"}
    inputs, outputs, params = definition.input_contract, definition.output_contract, definition.parameters
    if set(inputs) != required_input:
        blockers.append("input contract requires kind, universe, horizon_sessions, clock and history_sessions")
    else:
        universe = inputs["universe"]
        if (not isinstance(universe, Sequence) or isinstance(universe, str) or not 1 <= len(universe) <= 256
                or any(not isinstance(v, str) or not v.strip() or len(v) > 2048 for v in universe)
                or len(set(universe)) != len(universe)):
            blockers.append("universe must contain bounded unique instrument identities")
        if type(inputs["horizon_sessions"]) is not int or not 1 <= inputs["horizon_sessions"] <= 512:
            blockers.append("horizon_sessions must be an integer from 1 to 512")
        if inputs["clock"] != "completed_session_close":
            blockers.append("unsupported observation clock")
        if type(inputs["history_sessions"]) is not int or not 0 <= inputs["history_sessions"] <= 4096:
            blockers.append("history_sessions must be an integer from 0 to 4096")
    expected_output = {"kind": "target_weights", "units": "fraction"} if definition.kind == "allocation" else {
        "kind": "signed_score_snapshot", "units": "dimensionless"}
    if dict(outputs) != expected_output:
        blockers.append("output kind or units differ from the component contract")
    try:
        if definition.operation == "ranked_session_return":
            if set(params) != {"lookback_sessions", "negate"} or type(params.get("lookback_sessions")) is not int:
                raise ValueError("ranked_session_return requires lookback_sessions and negate")
            if not 1 <= params["lookback_sessions"] <= 4095 or type(params["negate"]) is not bool:
                raise ValueError("invalid return lookback or sign")
            if inputs.get("history_sessions") != params["lookback_sessions"] + 1:
                raise ValueError("return intervals require lookback plus one completed close levels")
            universe = inputs.get("universe", ())
            if (inputs.get("kind") != "session_total_return_index"
                    or not isinstance(universe, (tuple, list)) or len(universe) < 2):
                raise ValueError("signed ranks require at least two instruments and session total-return levels")
            if definition.children:
                raise ValueError("a return leaf cannot depend on child score definitions")
        elif definition.operation == "weighted_score_sum":
            if set(params) != {"weights"} or not isinstance(params["weights"], tuple):
                raise ValueError("weighted_score_sum requires an ordered weights array")
            weights = tuple(_decimal(v, "weight") for v in params["weights"])
            if not 2 <= len(weights) <= 32 or len(weights) != len(definition.children):
                raise ValueError("every composite child requires one weight")
            with localcontext() as context:
                context.prec = 140
                total_weight = sum(weights)
            if any(v < 0 or v > 1 for v in weights) or total_weight != 1:
                raise ValueError("composite weights must be nonnegative and sum exactly to one")
            if inputs.get("kind") != "signed_score_snapshot" or inputs.get("history_sessions") != 0:
                raise ValueError("composites consume complete score snapshots rather than price history")
        elif definition.operation == "capped_positive":
            if set(params) != {"sizing", "max_positions", "cap", "redistribute"}:
                raise ValueError("capped_positive requires sizing, max_positions, cap and redistribute")
            if params["sizing"] not in {"equal", "proportional"} or type(params["max_positions"]) is not int:
                raise ValueError("unsupported allocation sizing or position count")
            cap = _decimal(params["cap"], "cap")
            if not 1 <= params["max_positions"] <= 256 or not 0 < cap <= 1:
                raise ValueError("invalid allocation count or cap")
            if (Fraction(cap) * 10**12).denominator != 1:
                raise ValueError("allocation cap must be exactly representable at 12 decimal places")
            if params["redistribute"] is not False or definition.children:
                raise ValueError("allocation does not redistribute excess or pin one particular signal producer")
            if inputs.get("kind") != "signed_score_snapshot" or inputs.get("history_sessions") != 0:
                raise ValueError("allocation requires complete score snapshots")
    except (ValueError, TypeError, KeyError) as exc:
        blockers.append(str(exc))
    return tuple(blockers)
