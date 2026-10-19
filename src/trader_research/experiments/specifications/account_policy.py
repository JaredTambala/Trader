"""Normalize retained research admission policy using the core financial contract.

Research owns request and artifact validation. ReservationPolicy owns all capacity
semantics; this adapter never computes cash, exposure, collateral or fees.
"""

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from trader.portfolio.reservations import ReservationPolicy


_FIELDS = frozenset({"capital", "credit_limit", "max_gross_notional", "short_borrow", "allow_unborrowed_shorts"})


def normalize_reservation_policy(value: ReservationPolicy | Mapping[str, Any] | None) -> dict[str, Any]:
    """Materialize an explicit core policy at the new-specification boundary.

    Omission preserves the existing unconstrained research convention. Supplied
    mappings require a capital mode and reject unknown fields. Conditional short
    borrowing is unavailable here until research can retain its financing inputs.
    """
    if value is None:
        policy = ReservationPolicy(capital="unconstrained", allow_unborrowed_shorts=True)
    elif isinstance(value, ReservationPolicy):
        policy = value
    else:
        if not isinstance(value, Mapping) or "capital" not in value or set(value) - _FIELDS:
            raise ValueError("reservation_policy requires capital and only supported core policy fields")
        if not isinstance(value["capital"], str):
            raise ValueError("reservation_policy.capital must be funded, credit or unconstrained")
        if value.get("short_borrow") is not None:
            raise ValueError("Research reservation_policy does not support conditional short_borrow; retained financing inputs are required")
        policy = ReservationPolicy(**dict(value))
    if policy.short_borrow is not None:
        raise ValueError("Research reservation_policy does not support conditional short_borrow; retained financing inputs are required")
    return {**asdict(policy), "credit_limit": float(policy.credit_limit),
            "max_gross_notional": float(policy.max_gross_notional) if policy.max_gross_notional is not None else None}


def retained_reservation_policy(specification: Mapping[str, Any]) -> ReservationPolicy:
    """Resolve an exact canonical policy; missing or changed artifact fields fail closed.

    Defaults apply only when creating a new specification. Persisted specifications
    must contain the full normalized mapping and cannot silently acquire a policy.
    """
    value = specification.get("reservation_policy")
    if not isinstance(value, Mapping) or set(value) != _FIELDS:
        raise ValueError("Backtest specification requires a complete retained reservation_policy; create and validate a new specification")
    normalized = normalize_reservation_policy(value)
    if dict(value) != normalized:
        raise ValueError("Backtest specification reservation_policy is not canonical")
    policy = ReservationPolicy(**normalized)
    validate_initial_policy_positions(policy, specification.get("initial_positions") or ())
    return policy


def validate_initial_policy_positions(policy: ReservationPolicy, positions) -> None:
    """Reject initial short holdings without the selected core policy's short authority.

    This is an unsupported-input check, not a capacity calculation. Actual marked
    exposure, pending commitments and execution costs remain core responsibilities.
    """
    if not policy.allow_unborrowed_shorts and policy.short_borrow is None:
        if any(float(row["qty"]) < 0 for row in positions):
            raise ValueError("Initial short positions require explicit unborrowed-short research policy; conditional borrowing is unsupported here")
