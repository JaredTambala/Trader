"""Read the origins of the material choices in a scoped Library revision."""

from hashlib import sha256
from typing import Any

from trader_research.methodology.components import MATERIAL_FIELDS

from ..component_library_contracts import ComponentSourceCheck, SourceCitation, SourceRule


def _value(definition: dict[str, Any], path: str) -> Any:
    value = definition
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def recorded_sources(definition: dict[str, Any]) -> ComponentSourceCheck:
    """Project recorded meaning without interpreting a prose note as documentary support."""
    origins = definition["field_origins"]
    identity = definition["definition_id"]
    rules = []
    fields = MATERIAL_FIELDS | {path for path in origins if path.split(".")[0] in MATERIAL_FIELDS}
    for path in sorted(fields):
        entry = origins.get(path, {})
        kind = entry.get("origin", "unknown")
        rule = SourceRule(field=path, value=_value(definition, path), origin=kind,
                          reference=None if kind == "source_supported" else entry.get("reference"), citations=[])
        if kind == "source_supported":
            rule.citations.append(SourceCitation(
                citation_id=sha256(f"{identity}/{path}".encode()).hexdigest(),
                title="Recorded source", edition=None, location="Unconfirmed", status="unverified",
                reason="The recorded field assertion could not be verified against an authorised edition.",
            ))
        rules.append(rule)
    return ComponentSourceCheck(definition_id=identity, rules=rules, notes=definition["evidence_notes"], context=[])
