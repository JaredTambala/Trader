"""Present a numerical proposal to Methods and bind it to the admitted research interface."""

from collections.abc import Mapping
from typing import Any

from trader_agents.contracts.methods import BarProposal, MethodsRequest, NumericalProposal
from trader_agents.specialists.methods_policy import tool_reference


def bind_numerical_proposal(arguments: Mapping[str, Any], request: MethodsRequest) -> dict:
    """Bind host-owned contract and provenance before the unchanged MCP policy runs."""
    interface = request.interface_contract
    bar_input = interface.input_kind == "ohlcv_bars"
    proposal = BarProposal.model_validate(arguments) if bar_input else NumericalProposal.model_validate(arguments)
    origins = {key: {"origin": "trader_proposed", "reference": request.request_id} for key in sorted(proposal.material_fields)}
    for rule in request.entry.known_rules:
        if rule.origin == "operator_specified":
            if not rule.public_event_id:
                raise ValueError("An operator rule must cite its saved public event.")
            origins[rule.field_path] = {"origin": rule.origin, "reference": rule.public_event_id}
    return {"_trader_mutation_reason": proposal.mutation_reason, "definition": {
        "kind": "signal", "operation": proposal.operation, "name": proposal.name, "purpose": proposal.purpose,
        "parameters": proposal.parameters.model_dump(mode="json"), "field_origins": origins,
        "input_contract": {"kind": interface.input_kind, "clock": "completed_session_close",
                           "history_sessions": proposal.history_sessions, "horizon_sessions": proposal.horizon_sessions},
        "output_contract": {"kind": interface.output_kind, "units": proposal.output_units if isinstance(proposal, BarProposal) else "dimensionless"},
        "numeric_policy": interface.numerical_profile, "missing_policy": "insufficient_bars" if bar_input else "required_input_unavailable",
        "unresolved_fields": list(request.entry.unresolved_fields), "children": [],
        "predecessor": tool_reference(request.predecessor_ref) if request.predecessor_ref else None,
    }}
