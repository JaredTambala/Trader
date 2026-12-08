"""Pure-component lifecycle support for the existing Engineering specialist graph.

The model still chooses investigation, construction and repairs. These functions
bind its choices to canonical MCP evidence, durable source submissions and human
budget. They never compute an expected answer or call Research internals.
"""

from collections.abc import Awaitable, Callable, Mapping
from hashlib import sha256
from typing import Any

from trader_research.foundation import json_payload_hash, stable_research_id

from trader_agents.contracts.component_engineering import (
    COMPONENT_SUBMISSION_MODEL_FIELDS,
    ComponentEngineeringRequest,
)
from trader_agents.contracts.domain import (
    SpecialistConclusion,
    SpecialistDelegation,
    SpecialistStatus,
    ToolObservation,
)
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.middleware import NativeEffectUncertain


def initial_component_lifecycle(
    request: ComponentEngineeringRequest, delegation: SpecialistDelegation
) -> dict[str, Any]:
    """Bind operational state to one request, without retaining its semantic contents."""
    return {
        "component_request_digest": json_payload_hash(request.model_dump(mode="json")),
        "expected_working_revision": request.expected_revision,
        "component_brief_verified": False,
        "component_authority_verified": False,
        "component_kind": None,
        "component_name": None,
        "remaining_attempts": 0,
        "max_wall_time_seconds": 0,
        "effective_max_repairs": 0,
        "candidate_attempt_id": delegation.attempt_id,
        "submission_operation_key": component_operation_key(delegation, 0),
        "submission_history": [],
        "repair_predecessor": None,
        "component_disposition": None,
        "checked_implementation": None,
        "checked_report": None,
    }


def component_operation_key(delegation: SpecialistDelegation, repair_count: int) -> str:
    """Derive one source operation per exact specialist invocation and bounded repair."""
    return stable_research_id(
        "component_submission",
        {
            "delegation_id": delegation.delegation_id,
            "attempt_id": delegation.attempt_id,
            "repair_count": repair_count,
        },
    )


def validate_component_request(
    request: ComponentEngineeringRequest, lifecycle: Mapping[str, Any]
) -> None:
    """Reject meaning or authority changes when reopening a specialist checkpoint."""
    if lifecycle.get("component_request_digest") != json_payload_hash(
        request.model_dump(mode="json")
    ):
        raise ValueError(
            "component Engineering request differs from its retained invocation"
        )


def prepare_submission(
    model_fields: Mapping[str, Any],
    request: ComponentEngineeringRequest,
    state: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind trusted pins and replay identity before retaining a source-free command."""
    if set(model_fields) != set(COMPONENT_SUBMISSION_MODEL_FIELDS):
        raise PolicyViolation(
            "component_submission_shape",
            "choose only version, factory_name and timeout_seconds; Trader supplies package and authority identities",
        )
    arguments = {
        **model_fields,
        "candidate_package_id": state["package_id"],
        "name": state["component_name"],
        "implementation_kind": state["component_kind"],
        "definition_ref": request.pins.definition_ref.to_dict(),
        "formal_report_ref": request.pins.formal_report_ref.to_dict(),
        "expected_revision": state["expected_working_revision"],
        "operation_key": state["submission_operation_key"],
        "previous_implementation_ref": state.get("repair_predecessor"),
    }
    for field in ("version", "factory_name"):
        if (
            not isinstance(arguments[field], str)
            or not arguments[field].strip()
            or len(arguments[field]) > 200
        ):
            raise ValueError(f"component submission requires bounded {field}")
    return arguments


def update_component_lifecycle(
    state: dict[str, Any],
    *,
    request: ComponentEngineeringRequest,
    name: str,
    observation: ToolObservation,
) -> None:
    """Consume actual scoped MCP facts; a technical check never writes human adoption."""
    if not observation.ok:
        return
    summary = observation.summary
    if name == "research_get_component_brief":
        definition = summary.get("definition")
        if (
            not isinstance(definition, Mapping)
            or json_payload_hash(definition)
            != request.pins.definition_ref.metadata["payload_sha256"]
        ):
            raise ValueError(
                "component brief does not contain the exact canonical definition"
            )
        required = {
            pin.uri: pin.metadata["payload_sha256"]
            for pin in (
                request.pins.definition_ref,
                request.pins.formal_report_ref,
                request.pins.case_set_ref,
            )
        }
        actual = {pin.uri: pin.payload_sha256 for pin in observation.evidence_refs}
        if any(uri is None or actual.get(uri) != digest for uri, digest in required.items()):
            raise ValueError(
                "component brief does not pin its complete independent meaning evidence"
            )
        if definition.get("kind") not in {"signal", "composite", "allocation"}:
            raise ValueError("unsupported pure component meaning")
        if definition["kind"] == "signal":
            interface = summary.get("signal_interface")
            if (not isinstance(interface, Mapping) or not interface.get("contract") or not interface.get("example")
                    or not isinstance(interface.get("source"), str) or not interface["source"]
                    or sha256(interface["source"].encode()).hexdigest() != interface.get("source_sha256")):
                raise ValueError("Engineering requires the installed signal interface and example before writing")
            state["signal_interface"] = dict(interface)
        if definition.get("operation") == "bar_signal_v1":
            if definition["kind"] != "signal" or state["signal_interface"]["contract"] != "trader.signals.Signal":
                raise ValueError("Bar signal authoring requires the installed Trader Signal interface")
            inputs = definition["input_contract"]
            state["bar_assignment"] = {
                "calculation": definition["parameters"]["calculation"],
                "window": inputs["history_sessions"],
                "output_units": definition["output_contract"]["units"],
                "score_comparison": definition["parameters"]["score_comparison"],
                "horizon_sessions": inputs["horizon_sessions"],
            }
        if definition.get("operation") == "numerical_signal_v1":
            parameters = definition["parameters"]
            choice = next(row for row in parameters["variants"] if row["key"] == parameters["selected"])
            state["numerical_assignment"] = {"selected": choice, "observations": parameters["observations"],
                "precision": (
                    "Use fractions.Fraction(decimal_string) and exact fractions for every intermediate, "
                    "including raw in score and zero checks. For each final fraction x, compute "
                    "k = round(x * 10**12) to round half-even exactly once. Format the sign of k "
                    "and whole, part = divmod(abs(k), 10**12) as fixed point with 12 fractional "
                    "digits, trimming trailing fractional zeros and the dot. Return '0' for k == 0. "
                    "Do not convert a fraction to float or Decimal before rounding."
                ),
                "candidate_interface": summary["operation_meaning"]["candidate_interface"]}
        state.update(
            component_name=definition["name"],
            component_kind=definition["kind"],
            child_definition_refs=definition["children"] if definition["kind"] == "composite" else [],
            component_brief_verified=True,
        )
    elif name == "research_get_component_work":
        work = summary.get("working", {})
        if not isinstance(work, Mapping):
            raise ValueError("component work must be an object")
        if (
            work.get("working_id") != request.working_id
            or work.get("definition_ref") != request.pins.definition_ref.to_dict()
            or work.get("authorization_receipt_id") != request.authorization_receipt_id
            or work.get("revision") != state["expected_working_revision"]
        ):
            raise PolicyViolation(
                "component_work_stale",
                "working meaning, revision or human authority changed; return to the Coordinator",
            )
        budget = work.get("authorization_budget")
        if (
            not isinstance(budget, Mapping)
            or budget.get("authorization_receipt_id")
            != request.authorization_receipt_id
        ):
            raise PolicyViolation(
                "component_authority_missing",
                "the exact bounded authoring grant is unavailable",
            )
        remaining, wall = (
            budget.get("remaining_attempts"),
            budget.get("max_wall_time_seconds"),
        )
        if (
            type(remaining) is not int
            or remaining < 0
            or type(wall) is not int
            or wall <= 0
        ):
            raise ValueError("component work contains invalid authoring bounds")
        latest = work.get("latest_attempt")
        if latest is not None and not isinstance(latest, Mapping):
            raise ValueError("latest component attempt must be an object or absent")
        if latest and latest.get("status") in {"reserved", "ambiguous"}:
            raise PolicyViolation(
                "component_attempt_unresolved",
                "an earlier source attempt must be reconciled before new construction",
            )
        if (not state.get("component_authority_verified") and not state.get("submission_history") and remaining and latest
                and latest.get("status") == "failed" and latest.get("implementation_ref") and latest.get("report_ref")
                and latest.get("authorization_receipt_id") == request.authorization_receipt_id):
            state["prior_failure"] = dict(latest)
        state.update(
            component_authority_verified=True,
            remaining_attempts=remaining,
            max_wall_time_seconds=wall,
            effective_max_repairs=min(
                request.max_repairs,
                int(state.get("repair_count", 0)) + max(0, remaining - 1),
            ),
        )
    elif (name == "research_get_component_attempt" and state.get("prior_failure")
          and not state.get("repair_predecessor")):
        failed = state["prior_failure"]
        attempt = summary.get("attempt", {})
        if (attempt.get("pins") != request.pins.model_dump(mode="json")
                or attempt.get("working_id") != request.working_id
                or any(attempt.get(key) != value for key, value in failed.items())
                or evidence_pin(observation, "implementation_version") != failed["implementation_ref"]
                or evidence_pin(observation, "implementation_validation_report") != failed["report_ref"]):
            raise PolicyViolation("component_repair_mismatch", "The failed check does not match the current assignment.")
        state["repair_predecessor"] = failed["implementation_ref"]
        report = summary["implementation_validation_report"]
        state["failed_cases"] = [row["name"] for row in report["fixture"]["case_results"] if row["status"] != "passed"]
    elif name == "research_compare_implementation":
        disposition = summary.get("component_disposition")
        if disposition not in {"direct_reuse", "human_review", "adapt_or_author"}:
            raise ValueError("component comparison lacks a canonical reuse disposition")
        state["component_disposition"] = disposition
        if disposition in {"direct_reuse", "human_review"}:
            state["checked_implementation"] = evidence_pin(
                observation, "implementation_version"
            )
            state["checked_report"] = evidence_pin(
                observation, "implementation_validation_report"
            )


def evidence_pin(observation: ToolObservation, kind: str) -> dict[str, Any]:
    """Project an actually observed full payload pin back to its canonical wire shape."""
    matches = [item for item in observation.evidence_refs if item.artifact_type == kind]
    if len(matches) != 1:
        raise ValueError(f"component result requires one observed {kind} pin")
    item = matches[0]
    return {
        "artifact_type": item.artifact_type,
        "path": None,
        "uri": item.uri,
        "metadata": {"payload_sha256": item.payload_sha256},
    }


def record_component_attempt(
    state: dict[str, Any],
    request: ComponentEngineeringRequest,
    observation: ToolObservation,
) -> None:
    """Join one actual terminal reservation to its retained submission and exact result refs."""
    attempt = observation.summary.get("attempt", {})
    if not isinstance(attempt, Mapping):
        raise ValueError("retained component attempt must be an object")
    if (
        attempt.get("operation_key") != state["submission_operation_key"]
        or attempt.get("working_id") != request.working_id
        or attempt.get("authorization_receipt_id") != request.authorization_receipt_id
        or attempt.get("pins") != request.pins.model_dump(mode="json")
        or attempt.get("revision") != state["expected_working_revision"] + 1
    ):
        raise ValueError(
            "recovered component attempt differs from its exact retained invocation"
        )
    if attempt.get("status") not in {"completed", "failed"}:
        raise PolicyViolation(
            "component_attempt_reconciliation_required",
            "source effect remains reserved or ambiguous; no redispatch is permitted",
        )
    for field, kind in (
        ("implementation_ref", "implementation_version"),
        ("report_ref", "implementation_validation_report"),
    ):
        if attempt.get(field) is not None and attempt[field] != evidence_pin(
            observation, kind
        ):
            raise ValueError(
                "component result references differ from the actual reserved outcome"
            )
    passed = attempt["status"] == "completed"
    if passed and (
        not attempt.get("implementation_ref") or not attempt.get("report_ref")
    ):
        raise ValueError(
            "completed component attempt has no independent checked artifacts"
        )
    state.update(
        expected_working_revision=attempt["revision"],
        remaining_attempts=max(0, state["remaining_attempts"] - 1),
        admission_passed=passed,
        admission_failed=not passed,
        checked_implementation=attempt.get("implementation_ref"),
        checked_report=attempt.get("report_ref"),
        implementation_ref=(attempt.get("implementation_ref") or {}).get("uri"),
    )


def validate_component_conclusion(
    conclusion: SpecialistConclusion, state: Mapping[str, Any]
) -> None:
    """Allow checked candidates for review, requiring exact observed implementation/report pins."""
    if conclusion.status is not SpecialistStatus.READY:
        return
    if (
        not state.get("component_authority_verified")
        or not state.get("component_brief_verified")
    ):
        raise ValueError(
            "ready component conclusion requires current meaning, authority and a resolved source outcome"
        )
    reused = (
        state.get("build_decision") == "reuse"
        and state.get("component_disposition") == "direct_reuse"
    )
    reviewable = (
        state.get("build_decision") is None
        and state.get("component_disposition") == "human_review"
    )
    built = state.get("build_decision") in {"adapt", "author"} and state.get(
        "admission_passed"
    )
    if not (reused or reviewable or built):
        raise ValueError(
            "ready component conclusion requires independently checked exact code"
        )
    actual = {pin.uri: pin.payload_sha256 for pin in conclusion.evidence_refs}
    for key in ("checked_implementation", "checked_report"):
        pin = state.get(key)
        if not pin or actual.get(pin["uri"]) != pin["metadata"]["payload_sha256"]:
            raise ValueError(
                "component conclusion must cite its exact checked implementation and report"
            )


async def execute_pending_component(
    invoke: Callable[[str, Mapping[str, Any]], Awaitable[ToolObservation]],
    request: ComponentEngineeringRequest,
    state: dict[str, Any],
    pending: Mapping[str, Any],
    *,
    recovering: bool,
    actor: str,
) -> ToolObservation:
    """Submit one sealed package or recover the exact canonical source reservation."""
    key = pending["operation_key"]
    if recovering:
        observed = await invoke("research_get_component_attempt", {"operation_key": key})
        if not observed.ok and [item.code for item in observed.errors] != ["authoring_attempt_not_found"]:
            raise NativeEffectUncertain(requires_source_reconciliation=True)
    else:
        observed = None
    if observed is None or not observed.ok:
        submitted = await invoke("research_submit_python_revision", pending)
        observed = await invoke("research_get_component_attempt", {"operation_key": key})
        if not observed.ok:
            if not submitted.ok and not submitted.evidence_refs and [item.code for item in observed.errors] == ["authoring_attempt_not_found"]:
                raise PolicyViolation("component_submission_rejected", "The exact source submission was denied before reservation.")
            raise NativeEffectUncertain(requires_source_reconciliation=True)
    attempt = observed.summary.get("attempt", {})
    if not isinstance(attempt, Mapping):
        raise NativeEffectUncertain(requires_source_reconciliation=True)
    if attempt.get("actor") != actor or attempt.get("timeout_seconds") != pending["timeout_seconds"]:
        raise PolicyViolation("component_reservation_identity_changed", "The source reservation differs from its actor or deadline.")
    if attempt.get("status") not in {"completed", "failed"}:
        raise NativeEffectUncertain(requires_source_reconciliation=True)
    if attempt.get("implementation_ref") is not None:
        value = observed.summary.get("implementation_identity")
        if (not isinstance(value, Mapping) or value.get("source_hash") != state["package_source_hash"]
                or value.get("implementation_kind") != state["component_kind"]
                or value.get("component_pins") != request.pins.model_dump(mode="json")):
            raise PolicyViolation("component_source_mismatch", "The retained implementation differs from the exact package or meaning.")
    record_component_attempt(state, request, observed)
    state["submission_history"] = [*state["submission_history"], {
        "arguments": dict(pending), "source_sha256": state["package_source_hash"],
        "attempt_digest": json_payload_hash(attempt),
    }]
    return observed
