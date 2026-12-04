"""Resolve model-selected component fields against the Supervisor’s scoped exact reads."""

from collections.abc import Sequence
import json
from pydantic import create_model, Field, JsonValue
from typing import Literal

from trader_agents.contracts.authoring import AuthoringDelegationChoice, SourceSelectionChoice, SourceSelectionTask, EngineeringAuthoringTask, _inline_role_schema
from trader_agents.contracts.domain import ToolObservation
from trader_agents.mcp.policy import PolicyViolation
from trader_research.foundation import json_payload_hash


_ObservedFields = dict[tuple[str, str], dict[str, tuple[JsonValue, str, str]]]


def observed_source_fields(observations: Sequence[ToolObservation]) -> _ObservedFields:
    """Group intact field assertions by component kind and path in read order."""
    fields: _ObservedFields = {}
    for observation in observations:
        if not observation.ok or observation.tool_name != "research_get_component_evidence":
            continue
        for chunk in observation.summary.get("chunks", ()):
            if chunk.get("hash_verified") is not True or chunk.get("text_truncated") is not False:
                continue
            for path, binding in chunk.get("field_bindings", {}).items():
                if path in chunk.get("field_values", {}):
                    fields.setdefault((chunk["binding_kind"], path), {})[binding] = (
                        chunk["field_values"][path], chunk["source_id"], chunk["chunk_id"])
    return fields


def bind_source_selection(arguments: dict, observations: Sequence[ToolObservation]) -> AuthoringDelegationChoice:
    """Pin selected values and preserve observed disagreement for specialist and human review."""
    selection = SourceSelectionChoice.model_validate(arguments)
    if not isinstance(selection.task, SourceSelectionTask):
        return AuthoringDelegationChoice.model_validate(arguments)
    task = selection.task
    fields = observed_source_fields(observations)
    chosen = set(task.source_fields)
    unresolved = list(task.unresolved_fields)
    notes = list(task.evidence_notes)
    rules = []
    for (kind, path), assertions in fields.items():
        if kind != task.component_kind:
            continue
        values = {json_payload_hash({"value": value}) for value, _, _ in assertions.values()}
        if len(values) > 1:
            unresolved.append(path)
            alternatives = [f"{source}/{chunk} gives {json.dumps(value, sort_keys=True)}"
                            for value, source, chunk in assertions.values()]
            note = f"Approved sources disagree on {path}: " + "; ".join(alternatives)
            if len(note) > 800:
                raise PolicyViolation("authoring_source_conflict", f"Conflicting evidence for {path} exceeds the review note limit.")
            notes.append(note)
        elif path in chosen:
            binding, (value, _, _) = next(iter(assertions.items()))
            rules.append({"field_path": path, "value": value, "source_binding": binding})
        chosen.discard(path)
    if chosen:
        raise PolicyViolation("authoring_source_unobserved", "No complete source read supports " + ", ".join(sorted(chosen)) + ".")
    payload = task.model_dump(exclude={"source_fields"})
    payload.update(source_rules=rules, unresolved_fields=list(dict.fromkeys(unresolved)), evidence_notes=list(dict.fromkeys(notes)))
    return AuthoringDelegationChoice.model_validate({"task": payload})

def source_selection_schema(observations: Sequence[ToolObservation]) -> type:
    """Expose only the field names actually observed for each component kind."""
    names = tuple(sorted({path for _, path in observed_source_fields(observations)}))
    # This provider schema is built from the current reads, so its allowed
    # literals only exist at runtime.
    observed_path = Literal.__getitem__(names)
    paths = tuple.__class_getitem__((observed_path, Ellipsis))
    methods = create_model("ObservedSourceTask", __base__=SourceSelectionTask,
                           source_fields=(paths, Field(default=(), max_length=16)))
    return create_model("ObservedSourceSelection", __base__=SourceSelectionChoice,
                        task=(methods | EngineeringAuthoringTask, Field(discriminator="role", json_schema_extra=_inline_role_schema)))


def source_review_context(observations: Sequence[ToolObservation]) -> list[dict]:
    """Present supported fields, alternatives and evidence gaps without hiding their origins."""
    return [{"component_kind": kind, "field": path,
             "alternatives": [{"value": value, "source_id": source, "chunk_id": chunk}
                              for value, source, chunk in assertions.values()]}
            for (kind, path), assertions in observed_source_fields(observations).items()]


def corpus_search_tool(tool):
    """Search the owner-selected corpus without asking the model to invent source IDs."""
    if tool.name != "research_search_component_evidence":
        return tool
    from copy import deepcopy

    schema = deepcopy(tool.args_schema)
    schema["properties"].pop("source_ids", None)
    schema["required"] = [name for name in schema.get("required", []) if name != "source_ids"]
    return tool.model_copy(update={"args_schema": schema, "description":
        "Search the approved notes by keyword. Start with one distinctive term; combining terms can hide relevant passages. "
        "If there are no matches, simplify or change the query. Read relevant hits with research_get_component_evidence."})
