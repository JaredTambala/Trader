"""Public validation details for model decisions without persisting their arguments."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from trader_agents.contracts.authoring import AuthoringDelegationChoice
from trader_agents.contracts.responsibilities import task_work_kinds
from trader_agents.mcp.policy import PolicyViolation


def schema_field_path(schema: dict[str, Any], location: tuple[str | int, ...], *, include_indices: bool = False) -> str:
    """Return only the path segments declared by the trusted schema."""
    def children(node: dict[str, Any], part: str | int, depth: int = 0) -> list[dict[str, Any]]:
        if depth >= 8:
            return []
        ref = node.get("$ref", "")
        if ref.startswith("#/$defs/"):
            return children(schema.get("$defs", {}).get(ref.removeprefix("#/$defs/"), {}), part, depth + 1)
        if type(part) is int:
            items = node.get("items")
            direct = [items] if isinstance(items, dict) else []
        else:
            field = node.get("properties", {}).get(part)
            direct = [field] if isinstance(field, dict) else []
        for variant in (*node.get("anyOf", ()), *node.get("oneOf", ()), *node.get("allOf", ())):
            direct.extend(children(variant, part, depth + 1))
        return direct

    path: list[str] = []
    candidates = [schema]
    for part in location[:6]:
        if type(part) is str and not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,31}", part):
            break
        candidates = [child for node in candidates for child in children(node, part)]
        if not candidates:
            break
        if include_indices and type(part) is int and path:
            path[-1] += f"[{part}]"
        else:
            path.append(part if isinstance(part, str) else "item")
    return ".".join(path)[:120] or "response"


class DelegationSchemaViolation(PolicyViolation):
    """A terminal specialist-task rejection whose explanation can reach the researcher's Console."""

    def __init__(self, error: ValidationError, description: object) -> None:
        """Project validator findings to declared paths, contract rules and received JSON types."""
        issues = error.errors(include_url=False)
        code = "authoring_delegation_choice_invalid"
        if any("unresolved_fields" in issue["loc"] or
               issue["msg"] == "Value error, field path is outside the semantic request contract" for issue in issues):
            code = "authoring_delegation_semantic_fields_invalid"
        elif any(issue["loc"][:1] == ("task",) for issue in issues):
            code = "authoring_delegation_task_invalid"

        schema = AuthoringDelegationChoice.model_json_schema()
        task = description.get("task") if isinstance(description, dict) else None
        task = task if isinstance(task, dict) else {}
        role = task.get("role")
        permitted = task_work_kinds("component_authoring")
        kinds = next((values for name, values in permitted.items() if name == role), None)
        details = []
        for issue in issues:
            location = issue["loc"]
            # Pydantic inserts the union tag between the public object and its field.
            if kinds and location[:2] == ("task", role):
                location = ("task", *location[2:])
            path = schema_field_path(schema, location, include_indices=True)
            requirement = _field_requirement(issue)
            if issue["type"] in {"union_tag_invalid", "union_tag_not_found"}:
                path = "task.role"
                requirement = "expected one of " + ", ".join(permitted)
                if isinstance(role, str) and role in task_work_kinds(None):
                    requirement += f", received {role}"
            elif location == ("task", "work_kind") and kinds:
                work = task.get("work_kind")
                if isinstance(work, str) and any(work in choices for choices in task_work_kinds(None).values()):
                    requirement = f"expected one of {', '.join(kinds)} for {role}, received {work}"
                else:
                    requirement += ". Allowed for " + str(role) + " are " + ", ".join(kinds)
            elif issue["type"] == "value_error":
                suffix, requirement = _semantic_requirement(issue, location, requirement)
                if suffix:
                    path += "." + suffix
            detail = f"{path} — {requirement}"
            if detail not in details:
                details.append(detail)
            if len(details) == 4:
                break
        target = f" for {role}" if kinds else ""
        super().__init__(code, f"Invalid specialist task{target}. " + ". ".join(details) + ".",
                         details={"undispatched_role": role} if kinds else {})


def _semantic_requirement(issue: ErrorDetails, location: tuple, fallback: str) -> tuple[str, str]:
    # Match fixed validator rules. A validator message can also contain user input and must never be echoed.
    message = issue["msg"]
    if message == "Value error, field path is outside the semantic request contract":
        field = "field_path" if location != ("task",) else "unresolved_fields"
        return field, "expected a documented semantic field path"
    if message == "Value error, Source evidence notes must be bounded":
        return "evidence_notes", "expected at most 800 characters per note"
    return "", fallback


def _field_requirement(issue: ErrorDetails) -> str:
    # Input is untrusted. Retain its JSON type only, even for unknown keys and enum values.
    kind = issue["type"]
    if kind == "missing":
        return "required field was missing"
    if kind == "extra_forbidden":
        return "contains an unexpected field"
    received = {dict: "object", list: "array", str: "string", bool: "boolean",
                int: "number", float: "number", type(None): "null"}.get(type(issue["input"]), "unknown type")
    expected = {"model_type": "object", "list_type": "array", "tuple_type": "array",
                "dict_type": "object", "string_type": "string", "bool_type": "boolean",
                "literal_error": "a permitted value"}.get(kind)
    if expected:
        return f"expected {expected}, received {received}"
    if kind in {"too_short", "too_long", "string_too_short", "string_too_long"}:
        short = kind.endswith("short")
        limit = issue.get("ctx", {}).get("min_length" if short else "max_length")
        if type(limit) is int:
            unit = "character" if received == "string" else "item"
            if limit != 1:
                unit += "s"
            return f"expected {'at least' if short else 'at most'} {limit} {unit}"
    return f"failed a validation rule for this {received}"
