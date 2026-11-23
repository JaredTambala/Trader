"""Pure-component lifecycle support for the existing Engineering specialist graph.

The model still chooses investigation, construction and repairs. These functions
bind its choices to canonical MCP evidence, durable source submissions and human
budget. They never compute an expected answer or call Research internals.
"""

from collections.abc import Mapping
from typing import Any, TYPE_CHECKING

from trader_research.foundation import json_payload_hash, stable_research_id

from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.contracts.domain import (
    SpecialistConclusion,
    SpecialistDelegation,
    SpecialistStatus,
    ToolCallProposal,
    ToolObservation,
)
from trader_agents.mcp.policy import PolicyContext, PolicyViolation

if TYPE_CHECKING:
    from trader_agents.mcp.runtime import McpExecutionResult, RoleScopedMcpRuntime
    from trader_agents.observability.tracing import TraceCorrelation


class ComponentSubmissionUncertain(Exception):
    """No acknowledged outcome exists; resume the retained command before model work."""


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
        "pending_submission": None,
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
    proposal: ToolCallProposal,
    request: ComponentEngineeringRequest,
    state: Mapping[str, Any],
) -> ToolCallProposal:
    """Bind trusted pins and replay identity before retaining a source-free command."""
    arguments = {
        **proposal.arguments,
        "name": state["component_name"],
        "implementation_kind": state["component_kind"],
        "definition_ref": request.pins.definition_ref.to_dict(),
        "formal_report_ref": request.pins.formal_report_ref.to_dict(),
        "expected_revision": state["expected_working_revision"],
        "operation_key": state["submission_operation_key"],
        "previous_implementation_ref": state.get("repair_predecessor"),
    }
    allowed = {
        "name",
        "version",
        "implementation_kind",
        "candidate_package_id",
        "factory_name",
        "definition_ref",
        "formal_report_ref",
        "expected_revision",
        "operation_key",
        "timeout_seconds",
        "previous_implementation_ref",
    }
    if set(arguments) != allowed:
        raise PolicyViolation(
            "component_submission_shape",
            "submit only the exact inert package and canonical component pins",
        )
    for field in ("version", "factory_name"):
        if (
            not isinstance(arguments[field], str)
            or not arguments[field].strip()
            or len(arguments[field]) > 200
        ):
            raise ValueError(f"component submission requires bounded {field}")
    return proposal.model_copy(update={"arguments": arguments})


def update_component_lifecycle(
    state: dict[str, Any],
    *,
    request: ComponentEngineeringRequest,
    proposal: ToolCallProposal,
    observation: ToolObservation,
) -> None:
    """Consume actual scoped MCP facts; a technical check never writes human adoption."""
    if not observation.ok:
        return
    name, summary = proposal.tool_name, observation.summary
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
        if any(actual.get(uri) != digest for uri, digest in required.items()):
            raise ValueError(
                "component brief does not pin its complete independent meaning evidence"
            )
        if definition.get("kind") not in {"signal", "composite", "allocation"}:
            raise ValueError("unsupported pure component meaning")
        state.update(
            component_name=definition["name"],
            component_kind=definition["kind"],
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
        state.update(
            component_authority_verified=True,
            remaining_attempts=remaining,
            max_wall_time_seconds=wall,
            effective_max_repairs=min(
                request.max_repairs,
                int(state.get("repair_count", 0)) + max(0, remaining - 1),
            ),
        )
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
        pending_submission=None,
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
        state.get("pending_submission")
        or not state.get("component_authority_verified")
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
    runtime: "RoleScopedMcpRuntime",
    context: PolicyContext,
    correlation: "TraceCorrelation",
    request: ComponentEngineeringRequest,
    state: dict[str, Any],
) -> list["McpExecutionResult"]:
    """Reconcile the retained operation before dispatch; preserve uncertain effects for recovery."""
    pending = state["pending_submission"]
    observations = []

    async def invoke(
        name: str, arguments: Mapping[str, Any], *, mutate: bool = False
    ) -> ToolObservation:
        proposal = ToolCallProposal(
            call_id=f"{name}-{state['submission_operation_key']}",
            tool_name=name,
            arguments=arguments,
            purpose="Resolve the exact retained component authoring operation.",
            expected_evidence=[
                "actual component reservation and exact checked artifact pins"
            ],
            mutation_reason="Execute the previously checkpointed authorized source submission."
            if mutate
            else None,
        )
        result = await runtime.execute(
            proposal, context=context, correlation=correlation
        )
        observations.append(result)
        return result.observation

    try:
        observed = await invoke(
            "research_get_component_attempt",
            {"operation_key": state["submission_operation_key"]},
        )
        if not observed.ok:
            if [item.code for item in observed.errors] != [
                "authoring_attempt_not_found"
            ]:
                raise PolicyViolation(
                    "component_recovery_read_failed",
                    "cannot establish whether the retained source operation already ran",
                )
            submitted = await invoke(
                "research_submit_python_revision", pending, mutate=True
            )
            if not submitted.ok and not submitted.evidence_refs:
                raise PolicyViolation(
                    "component_submission_rejected",
                    "; ".join(item.message for item in submitted.errors),
                )
            observed = await invoke(
                "research_get_component_attempt",
                {"operation_key": state["submission_operation_key"]},
            )
            if not observed.ok:
                raise ComponentSubmissionUncertain(
                    "source submission has no acknowledged retained outcome"
                )
        attempt = observed.summary.get("attempt", {})
        if not isinstance(attempt, Mapping):
            raise ValueError("retained component attempt must be an object")
        if attempt.get("implementation_ref") is not None:
            implementation = await invoke(
                "research_get_implementation",
                {"implementation_ref": attempt["implementation_ref"]["uri"]},
            )
            value = implementation.summary.get("implementation", {})
            if not isinstance(value, Mapping):
                raise ValueError("retained component implementation must be an object")
            if (
                not implementation.ok
                or value.get("source_hash") != state["package_source_hash"]
                or value.get("implementation_kind") != state["component_kind"]
                or value.get("component_pins") != request.pins.model_dump(mode="json")
            ):
                raise ValueError(
                    "retained component source differs from the checkpointed package or meaning"
                )
        record_component_attempt(state, request, observed)
        return observations
    except (OSError, RuntimeError) as exc:
        raise ComponentSubmissionUncertain(
            "source outcome is uncertain; resume the retained operation before model work"
        ) from exc
