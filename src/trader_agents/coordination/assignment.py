"""Resolve a specialist continuation from the owning Coordinator checkpoint."""

from collections.abc import Mapping
from typing import Any

from trader_agents.contracts.domain import (
    AssignmentResult,
    SpecialistDelegation,
    SpecialistReturn,
)


def selected_result(checkpoint: Mapping[str, Any], request_id: str) -> AssignmentResult:
    """Return the exact accepted result, rejecting stale or ambiguous assignment history."""
    grants = {
        row["delegation_id"]: SpecialistDelegation.model_validate(row)
        for row in checkpoint["delegations"]
    }
    grant = grants.get(request_id)
    returns = [
        SpecialistReturn.model_validate(row)
        for row in checkpoint["specialist_returns"]
        if row["delegation_id"] == request_id
    ]
    if grant is None or len(returns) != 1:
        raise ValueError(
            "Select one retained specialist result from this research session"
        )
    result = returns[0].for_follow_up(grant)
    if checkpoint["accepted_return_digests"].get(request_id) != result.result_digest:
        raise ValueError(
            "The selected specialist return does not match its accepted content"
        )
    if any(
        item.previous_result and item.previous_result.request_id == request_id
        for item in grants.values()
    ):
        raise ValueError(
            "A newer request already continued this result; select the current result"
        )
    return result
