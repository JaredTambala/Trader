"""Semantic and outcome-isolation checks for the Methods model/tool loop.

The model chooses its questions and mathematical proposals. These checks only
enforce the attributed request, exact observed resources, truthful provenance
and existing session/delegation policy before an MCP effect is possible.
"""

from collections.abc import Mapping
import json
from typing import Any

from trader_research.foundation import ArtifactReference, json_payload_hash

from trader_agents.contracts.domain import AgentRole, CanonicalEvidenceRef
from trader_agents.contracts.methods import MethodsRequest, ComponentResearchEntry
from trader_agents.mcp.policy import PolicyContext, PolicyViolation, ToolPolicy


METHODS_TOOLS = frozenset({
    "research_define_component", "research_validate_component", "research_get_component",
    "research_get_component_brief", "research_get_component_work", "research_get_component_receipt",
    "research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence",
})


def tool_reference(reference: CanonicalEvidenceRef) -> dict[str, Any]:
    """Serialize an already admitted exact reference in the canonical MCP shape."""
    return ArtifactReference(artifact_type=reference.artifact_type, uri=reference.uri,
                             metadata={"payload_sha256": reference.payload_sha256}).to_dict()


def request_references(request: MethodsRequest) -> tuple[CanonicalEvidenceRef, ...]:
    """Return only explicitly pinned semantic inputs, never ambient conversation refs."""
    refs = list(request.delegation.required_input_refs)
    if request.predecessor_ref is not None:
        refs.append(request.predecessor_ref)
    if isinstance(request.entry, ComponentResearchEntry):
        refs.extend(request.entry.ingredient_refs)
    return tuple(refs)


def validate_proposal(definition: Mapping[str, Any], request: MethodsRequest) -> None:
    """Keep a proposed meaning inside the attributed semantic request and provenance."""
    if not request.authority.definition_work_authorized:
        raise PolicyViolation("methods_definition_authority_required", "definition work was not authorized")
    if definition.get("kind") != request.component_kind:
        raise PolicyViolation("methods_kind_changed", "proposal changes the delegated component kind")
    predecessor = tool_reference(request.predecessor_ref) if request.predecessor_ref else None
    if definition.get("predecessor") != predecessor:
        raise PolicyViolation("methods_predecessor_changed", "proposal must preserve its exact semantic predecessor")
    for key, expected in (("input_contract", request.interface_contract.input_kind),
                          ("output_contract", request.interface_contract.output_kind)):
        contract = definition.get(key, {})
        if not isinstance(contract, Mapping) or contract.get("kind") not in {None, expected}:
            raise PolicyViolation("methods_interface_changed", "proposal changes the pinned input/output contract")
    if definition.get("numeric_policy", "decimal34_half_even_12") != request.interface_contract.numerical_profile:
        raise PolicyViolation("methods_numeric_policy_changed", "proposal changes the pinned numerical profile")
    allowed_children = [tool_reference(reference) for reference in request.entry.ingredient_refs]
    if any(child not in allowed_children for child in definition.get("children", ())):
        raise PolicyViolation("methods_unknown_child", "proposal cites an ingredient outside the exact delegation")
    origins = definition.get("field_origins", {})
    if not isinstance(origins, Mapping):
        raise ValueError("field_origins must be an object")
    rules = {rule.field_path: rule for rule in request.entry.known_rules}
    if list(definition.get("book_links", ())) != request.entry.model_dump(mode="json")["book_links"]:
        raise PolicyViolation("methods_book_links_changed", "Proposal must retain the selected book links")
    if list(definition.get("evidence_notes", ())) != list(request.entry.evidence_notes):
        raise PolicyViolation("methods_evidence_notes_changed", "proposal must retain the delegated source conflicts and gaps")
    for field, rule in rules.items():
        value: Any = definition
        for part in field.split("."):
            value = value.get(part) if isinstance(value, Mapping) else None
        if rule.origin == "source_supported" and origins.get(field) != {"origin": rule.origin, "reference": rule.source_binding}:
            raise PolicyViolation("methods_source_gap", "proposal must preserve the exact delegated source attribution")
        if json_payload_hash({"value": value}) != json_payload_hash({"value": rule.value}):
            raise PolicyViolation("methods_known_rule_changed", f"proposal changes the attributed rule at {field}")
    for field, origin in origins.items():
        if not isinstance(origin, Mapping):
            raise ValueError("each field origin must be an object")
        if origin.get("origin") == "source_supported":
            known_rule = rules.get(field)
            if known_rule is None or known_rule.origin != "source_supported" or origin.get("reference") != known_rule.source_binding:
                raise PolicyViolation("methods_source_gap", "source provenance must match an exact observed field binding")
        if origin.get("origin") == "operator_specified":
            known_rule = rules.get(field)
            if known_rule is None or known_rule.origin != "operator_specified" or origin.get("reference") != known_rule.public_event_id:
                raise PolicyViolation("methods_fabricated_operator_rule", "operator provenance must match an exact known field and event")
        elif origin.get("origin") == "trader_proposed" and origin.get("reference") != request.request_id:
            raise PolicyViolation("methods_proposal_origin_invalid", "new proposed fields cite their exact Methods request")
    if len(json.dumps(definition).encode()) > min(16_000, request.budget.max_artifact_bytes):
        raise PolicyViolation("methods_artifact_budget_exhausted", "semantic proposal exceeds the delegated byte budget")


class MethodsToolPolicy(ToolPolicy):
    """Apply Methods resource checks in addition to the shared role/budget policy."""

    def __init__(self, request: MethodsRequest) -> None:
        """Bind one immutable trusted request; a model cannot replace this value."""
        self.request = request

    def _validate_role_scope(self, proposal, definition, context: PolicyContext) -> None:
        super()._validate_role_scope(proposal, definition, context)
        if context.role is not AgentRole.QUANTITATIVE_METHODS:
            raise PolicyViolation("methods_role_mismatch", "Methods policy cannot authorize another specialist")
        if context.runtime_state.get("methods_request_id") != self.request.request_id:
            raise PolicyViolation("methods_request_changed", "active request identity changed after delegation")
        if proposal.tool_name not in METHODS_TOOLS:
            raise PolicyViolation("methods_tool_forbidden", "Methods has no source, outcome, conversation or coding authority")
        if proposal.tool_name == "research_define_component":
            if set(proposal.arguments) != {"definition"} or not isinstance(proposal.arguments["definition"], Mapping):
                raise ValueError("definition tool accepts exactly one canonical definition request")
            validate_proposal(proposal.arguments["definition"], self.request)
        elif proposal.tool_name in {"research_get_component", "research_validate_component", "research_get_component_brief"}:
            allowed = context.runtime_state.get("methods_allowed_refs", ())
            for key in ("definition_ref", "formal_report_ref"):
                if key in proposal.arguments and proposal.arguments[key] not in allowed:
                    raise PolicyViolation("methods_resource_not_admitted", "exact resource was neither delegated nor observed")
            if proposal.tool_name == "research_validate_component" and not self.request.authority.definition_work_authorized:
                raise PolicyViolation("methods_definition_authority_required", "retaining formal evidence requires definition-work authority")
        elif proposal.tool_name in {"research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence"}:
            if definition.side_effect.value != "read_only":
                raise PolicyViolation("methods_source_read_only", "Source investigation is read-only")
        elif self.request.authority.working_id is None:
            raise PolicyViolation("methods_working_context_required", "this idea has no selected working receipt ledger")
        if definition.side_effect.value != "read_only" and not proposal.mutation_reason:
            raise PolicyViolation("mutation_reason_required", "semantic writes require a bounded public reason")


def corpus_search_tool(tool, source_ids: tuple[str, ...] = ()):
    """Offer a search filter only for editions listed in this assignment."""
    if tool.name != "research_search_component_evidence":
        return tool
    from copy import deepcopy

    schema = deepcopy(tool.args_schema)
    schema["required"] = [name for name in schema.get("required", []) if name != "source_ids"]
    if source_ids:
        schema["properties"]["source_ids"] = {
            "type": "array", "items": {"type": "string", "enum": list(source_ids)},
            "minItems": 1, "maxItems": min(16, len(source_ids)), "uniqueItems": True,
            "description": "Optionally restrict the search to listed editions.",
        }
    else:
        schema["properties"].pop("source_ids", None)
    return tool.model_copy(update={"args_schema": schema})
