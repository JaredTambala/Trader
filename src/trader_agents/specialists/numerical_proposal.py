"""Present a numerical proposal to Methods and bind it to the admitted research interface."""

from collections.abc import Mapping
from typing import Any

from pydantic import Field

from trader_agents.contracts.methods import MethodsRequest
from trader_agents.specialists.methods_policy import tool_reference
from trader_research.methodology.components import MATERIAL_FIELDS
from trader_research.methodology.numerical_review import NumericalReview, OPERATION, ReviewValue


class NumericalProposal(ReviewValue):
    """Math and examples the specialist must supply for this exact review."""

    name: str = Field(min_length=1, max_length=120)
    purpose: str = Field(min_length=1, max_length=1500)
    history_sessions: int = Field(ge=1, le=4096)
    horizon_sessions: int = Field(ge=1, le=4096)
    parameters: NumericalReview
    mutation_reason: str = Field(alias="_trader_mutation_reason", min_length=1, max_length=500)


def bind_numerical_proposal(arguments: Mapping[str, Any], request: MethodsRequest) -> dict:
    """Bind host-owned contract and provenance before the unchanged MCP policy runs."""
    proposal = NumericalProposal.model_validate(arguments)
    interface = request.interface_contract
    origins = {key: {"origin": "trader_proposed", "reference": request.request_id} for key in sorted(MATERIAL_FIELDS)}
    for rule in request.entry.known_rules:
        if rule.origin == "operator_specified":
            origins[rule.field_path] = {"origin": rule.origin, "reference": rule.public_event_id}
    return {"_trader_mutation_reason": proposal.mutation_reason, "definition": {
        "kind": "signal", "operation": OPERATION, "name": proposal.name, "purpose": proposal.purpose,
        "parameters": proposal.parameters.model_dump(), "field_origins": origins,
        "input_contract": {"kind": interface.input_kind, "clock": "completed_session_close",
                           "history_sessions": proposal.history_sessions, "horizon_sessions": proposal.horizon_sessions},
        "output_contract": {"kind": interface.output_kind, "units": "dimensionless"},
        "numeric_policy": interface.numerical_profile, "missing_policy": "required_input_unavailable",
        "unresolved_fields": list(request.entry.unresolved_fields), "children": [],
        "predecessor": tool_reference(request.predecessor_ref) if request.predecessor_ref else None,
    }}
