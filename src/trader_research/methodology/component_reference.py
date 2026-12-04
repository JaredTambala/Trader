"""Independent synthetic full-output oracles for component meaning checks.

The oracle uses exact rational arithmetic and pairwise rank comparisons. It does
not import candidate code, maintained implementations or core numeric helpers.
Cases establish engineering meaning only, never historical or predictive quality.
"""

from __future__ import annotations

from copy import deepcopy
from collections.abc import Mapping
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

from trader.predictions.scoring import ScoreSnapshot, SessionCloseInput
from trader.portfolio.allocation import AllocationInput, AllocationResult
from trader_research.foundation import json_payload_hash, signal_interfaces

from .components import ComponentDefinition


REFERENCE_VALIDATOR = signal_interfaces.REFERENCE_VALIDATOR
_SCALE = 10**12


def _rounded(value: Fraction, *, down: bool = False) -> str:
    negative = value < 0
    magnitude = abs(value) * _SCALE
    integer, remainder = divmod(magnitude.numerator, magnitude.denominator)
    if not down and (2 * remainder > magnitude.denominator or (
        2 * remainder == magnitude.denominator and integer % 2
    )):
        integer += 1
    sign = "-" if negative and integer else ""
    return f"{sign}{integer // _SCALE}.{integer % _SCALE:012d}"


def _provenance(universe: tuple[str, ...]) -> dict[str, Any]:
    return {"subject": list(universe), "decision_ts": "2026-10-30T21:01:00+00:00",
            "available_at": "2026-10-30T21:01:00+00:00",
            "source_refs": ["fixture:independent-component-reference-v1"], "fit_ref": None}


def _score(universe: tuple[str, ...], horizon: int, values: list[Fraction]) -> dict[str, Any]:
    return {"provenance": _provenance(universe), "observed_through": "2026-10-30",
            "horizon_sessions": horizon, "status": "available",
            "scores": {key: _rounded(value) for key, value in zip(universe, values, strict=True)},
            "raw_values": {}, "ranked_values": {}, "constituent_digests": [], "reasons": []}


def _unavailable(snapshot: dict[str, Any], reason: str, *, invalid: bool = False) -> dict[str, Any]:
    return {**deepcopy(snapshot), "status": "invalid" if invalid else "unavailable",
            "scores": {}, "raw_values": {}, "ranked_values": {},
            "constituent_digests": [], "reasons": [reason]}


def _case(name: str, purpose: str, inputs: Any, expected: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "purpose": purpose, "input": inputs, "expected": expected}


def component_validator_digest() -> str:
    """Hash installed oracle, formal-definition and pure-contract source identities.

    This bounded source read pins the actual validator environment independently
    of candidate source. A validator edit requires a new formal report/case set.
    """
    from trader.predictions import scoring
    from trader.portfolio import allocation

    paths = {"oracle": Path(__file__), "definition": Path(__file__).with_name("components.py"),
             "caller": Path(signal_interfaces.__file__),
             "scores": Path(scoring.__file__), "allocation": Path(allocation.__file__)}
    return json_payload_hash({name: path.read_text() for name, path in paths.items()})


def _leaf_cases(definition: ComponentDefinition) -> list[dict[str, Any]]:
    universe = tuple(definition.input_contract["universe"])
    horizon = definition.input_contract["horizon_sessions"]
    lookback = definition.parameters["lookback_sessions"]
    if len(universe) * (lookback + 1) > 16384:
        raise ValueError("independent fixture observation budget exceeded; narrow the definition")
    end = date(2026, 10, 30)
    dates = [(end - timedelta(days=i)).isoformat() for i in range(lookback, -1, -1)]
    grid = [{"session": day, "close_at": day + "T21:00:00+00:00"} for day in dates]
    final_levels = (120, 100, 88) if definition.parameters["negate"] else (120, 90, 110)
    levels = {key: ["100"] * lookback + [str(final_levels[i % 3])]
              for i, key in enumerate(universe)}
    inputs = {"provenance": _provenance(universe), "observed_through": end.isoformat(),
              "session_grid": grid, "horizon_sessions": horizon, "levels": levels,
              "availability": {key: [day + "T21:01:00+00:00" for day in dates] for key in universe}}
    raw = {key: Fraction(levels[key][-1]) / Fraction(levels[key][0]) - 1 for key in universe}
    if definition.parameters["negate"]:
        raw = {key: -value for key, value in raw.items()}
    raw = {key: Fraction(_rounded(value)) for key, value in raw.items()}
    ranks = [Fraction(sum(value < raw[key] for value in raw.values())
                      - sum(value > raw[key] for value in raw.values()), len(universe) - 1)
             for key in universe]
    expected = _score(universe, horizon, ranks)
    expected["raw_values"] = {"return": {key: _rounded(value) for key, value in raw.items()}}
    expected["ranked_values"] = {"return": dict(expected["scores"])}
    cases = [_case("normal", "Completed total-return intervals and signed cross-sectional rank", inputs, expected)]
    ties = deepcopy(inputs)
    ties["levels"] = {key: ["100"] * (lookback + 1) for key in universe}
    zero = _score(universe, horizon, [Fraction(0)] * len(universe))
    zero["raw_values"] = {"return": dict(zero["scores"])}
    zero["ranked_values"] = {"return": dict(zero["scores"])}
    cases.append(_case("ties", "Equal observations yield valid zero, not unavailable", ties, zero))
    for name, reason in (("missing", "missing_observation"), ("future", "future_availability"),
                         ("history", "insufficient_history"), ("stale", "stale_session"),
                         ("unfinished_close", "incomplete_session"),
                         ("knowledge_before_close", "invalid_availability")):
        changed = deepcopy(inputs)
        if name == "missing":
            changed["levels"][universe[0]][-1] = None
        elif name == "future":
            changed["availability"][universe[0]][-1] = "2026-10-31T21:01:00+00:00"
        elif name == "history":
            changed["session_grid"] = changed["session_grid"][1:]
            for field in ("levels", "availability"):
                changed[field] = {key: rows[1:] for key, rows in changed[field].items()}
        elif name == "stale":
            changed["observed_through"] = "2026-10-31"
        elif name == "unfinished_close":
            changed["session_grid"][-1]["close_at"] = "2026-10-30T22:00:00+00:00"
        else:
            changed["availability"][universe[0]][-1] = "2026-10-30T20:59:00+00:00"
        unavailable = _unavailable(expected, reason, invalid=name == "knowledge_before_close")
        unavailable["observed_through"] = changed["observed_through"]
        cases.append(_case(name, "Required observation failure is explicit", changed, unavailable))
    return cases


def _composite_cases(definition: ComponentDefinition, children: list[dict[str, Any]]) -> list[dict[str, Any]]:
    universe = tuple(definition.input_contract["universe"])
    horizon = definition.input_contract["horizon_sessions"]
    weights = [Fraction(value) for value in definition.parameters["weights"]]
    expected = _score(universe, horizon, [sum((
        weight * Fraction(child["scores"][key]) for weight, child in zip(weights, children, strict=True)
    ), Fraction()) for key in universe])
    expected["constituent_digests"] = [json_payload_hash(child) for child in children]
    for field in ("raw_values", "ranked_values"):
        expected[field] = {f"{i}:{stage}": values for i, child in enumerate(children)
                           for stage, values in child[field].items()}
    cases = [_case("normal", "Conflicting complete signals retain their weighted contributions", children, expected)]
    missing = deepcopy(children)
    missing[0] = _unavailable(children[0], "missing_observation")
    missing_result = _unavailable(expected, "unavailable_component")
    missing_result["constituent_digests"] = [json_payload_hash(child) for child in missing]
    cases.append(_case("missing", "No redistribution across a missing required child", missing, missing_result))
    incompatible = deepcopy(children)
    incompatible[1]["horizon_sessions"] += 1
    incompatible_result = _unavailable(expected, "incompatible_components", invalid=True)
    incompatible_result["constituent_digests"] = [json_payload_hash(child) for child in incompatible]
    cases.append(_case("incompatible", "Different horizons cannot be silently combined", incompatible,
                       incompatible_result))
    return cases


def _allocation_expected(scores: dict[str, Any], definition: ComponentDefinition,
                         *, full: bool = False) -> dict[str, Any]:
    universe = scores["provenance"]["subject"]
    result = {key: deepcopy(scores[key]) for key in ("provenance", "observed_through", "horizon_sessions")}
    result.update(status="available", score_digest=json_payload_hash(scores), weights={}, cash=None,
                  decisions=[], reasons=[])
    if scores["status"] != "available":
        result.update(status="unavailable", reasons=["score_unavailable"])
        return result
    values = {key: Fraction(value) for key, value in scores["scores"].items()}
    selected = sorted((key for key in universe if values[key] > 0),
                      key=lambda key: (-values[key], key))[:definition.parameters["max_positions"]]
    total = sum(values[key] for key in selected)
    cap = Fraction(definition.parameters["cap"])
    allocated = {}
    for key in universe:
        pre = Fraction(0)
        if key in selected:
            pre = Fraction(1, len(selected)) if definition.parameters["sizing"] == "equal" else values[key] / total
        weight = min(pre, cap)
        allocated[key] = Fraction(_rounded(weight, down=True))
        result["weights"][key] = _rounded(allocated[key])
        result["decisions"].append({"security_id": key, "score": scores["scores"][key],
                                    "eligible": values[key] > 0, "selected": key in selected,
                                    "pre_cap_weight": _rounded(pre), "cap_reduction": _rounded(pre - weight),
                                    "reason": "not_positive" if values[key] <= 0 else (
                                        "outside_selection" if key not in selected else (
                                            "capped" if pre > cap else "selected"))})
    cash = Fraction(1) - sum(allocated.values())
    if full and cash:
        result.update(status="infeasible", weights={}, decisions=[], reasons=["full_investment_infeasible"])
    else:
        result["cash"] = _rounded(cash)
    return result


def _allocation_cases(definition: ComponentDefinition) -> list[dict[str, Any]]:
    universe = tuple(definition.input_contract["universe"])
    horizon = definition.input_contract["horizon_sessions"]
    values = [Fraction((1, -3, 2)[i % 3], 5) for i in range(len(universe))]
    cases = []
    for name, numbers, full in (
        ("normal", values, False), ("ties", [Fraction(1)] * len(universe), False),
        ("no_positive", [Fraction(0)] * len(universe), False),
        ("one_positive", [Fraction(1)] + [Fraction(0)] * (len(universe) - 1), False),
        ("full_investment", values, True),
    ):
        scores = _score(universe, horizon, numbers)
        cases.append(_case(name, "Positive selection, cap, cash and constraint result are explicit",
                           {"scores": scores, "require_full_investment": full},
                           _allocation_expected(scores, definition, full=full)))
    missing = _unavailable(_score(universe, horizon, values), "missing_observation")
    cases.append(_case("missing", "Missing scores produce no target, not all cash",
                       {"scores": missing, "require_full_investment": False},
                       _allocation_expected(missing, definition)))
    return cases


def build_component_reference_cases(
    definition: ComponentDefinition, *, dependencies: Mapping[str, ComponentDefinition] | None = None,
) -> dict[str, Any]:
    """Derive a bounded, reproducible complete-output synthetic case manifest.

    Args:
        definition: A definition that already passed structural formal checks.
        dependencies: Exact resolved child meanings keyed by definition ID.

    Returns:
        Plain JSON cases pinned to definition content, with oracle/provenance.

    Raises:
        ValueError: For unsupported operations or excessive fixture size.
    """
    resolved = dict(dependencies or {})
    cache: dict[str, dict[str, Any]] = {}

    def build(current: ComponentDefinition, active: frozenset[str]) -> list[dict[str, Any]]:
        identity = current.definition_id
        if len(active) > 32 or identity in active:
            raise ValueError("reference dependency graph is cyclic or too deep")
        if current.operation == "ranked_session_return":
            return _leaf_cases(current)
        if current.operation == "capped_positive":
            return _allocation_cases(current)
        if current.operation != "weighted_score_sum":
            raise ValueError("no independent reference oracle for this operation")
        children = []
        for pin in current.children:
            if not pin.uri:
                raise ValueError("reference dependency requires an exact child URI")
            child_id = pin.uri.rsplit("/", 1)[-1]
            child = resolved.get(child_id)
            if child is None or json_payload_hash(child.to_dict()) != pin.metadata["payload_sha256"]:
                raise ValueError("independent composite cases require exact resolved child meanings")
            if child_id not in cache:
                cache[child_id] = build(child, active | {identity})[0]["expected"]
            children.append(deepcopy(cache[child_id]))
        return _composite_cases(current, children)

    cases = build(definition, frozenset())
    input_contract = {"signal": "trader.predictions.SessionCloseInput",
                      "composite": "tuple[trader.predictions.ScoreSnapshot,...]",
                      "allocation": "trader.portfolio.AllocationInput"}[definition.kind]
    output_contract = ("trader.portfolio.AllocationResult" if definition.kind == "allocation"
                       else "trader.predictions.ScoreSnapshot")
    for case in cases:
        case.update(input_contract=input_contract, output_contract=output_contract)
        if definition.kind == "signal":
            SessionCloseInput.from_dict(case["input"])
        elif definition.kind == "composite":
            for child in case["input"]:
                ScoreSnapshot.from_dict(child)
        else:
            AllocationInput.from_dict(case["input"])
        result_type = AllocationResult if definition.kind == "allocation" else ScoreSnapshot
        result_type.from_dict(case["expected"])
    invalid = deepcopy(cases[0]["input"])
    instrument = definition.input_contract["universe"][0]
    if definition.kind == "signal":
        invalid["levels"][instrument][-1] = "NaN"
    elif definition.kind == "composite":
        invalid[0]["scores"][instrument] = "NaN"
    else:
        invalid["scores"]["scores"][instrument] = "NaN"
    return {"schema_version": "1", "validator": REFERENCE_VALIDATOR,
            "validator_sha256": component_validator_digest(), "numeric_policy": definition.numeric_policy,
            "definition_id": definition.definition_id,
            "definition_digest": json_payload_hash(definition.to_dict()),
            "provenance": "synthetic_engineering_fixture",
            "required_case_names": [case["name"] for case in cases] + ["nonfinite"],
            "cases": cases,
            "rejections": [{"name": "nonfinite", "input": invalid, "expected_error": "invalid_input",
                            "input_contract": input_contract}]}
