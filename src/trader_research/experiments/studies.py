"""Retain prospective study designs and enforce their canonical execution choices."""

from collections.abc import Mapping
from typing import Any

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import ResearchArtifactStore, json_payload_hash, stable_research_id
from trader_research.governance.studies import StudyDesign, StudyBinding
from trader_research.governance.artifacts import STUDY_PROTOCOL, DOMAIN_OWNER_BY_ARTIFACT_TYPE



def _implementation_pins(design: StudyDesign, store: ResearchArtifactStore) -> dict[str, object]:
    from trader_research.experiments.specifications import load_passed_strategy_specification, load_passed_risk_stack_specification
    pins: dict[str, object] = {}
    for variant in (design.primary, *design.alternatives):
        strategy, strategy_check = load_passed_strategy_specification(store, variant.strategy_validation_ref)
        risk, risk_check = load_passed_risk_stack_specification(store, variant.risk_validation_ref)
        pins[variant.name] = {"strategy": json_payload_hash(strategy), "strategy_validation": json_payload_hash(strategy_check),
                              "risk": json_payload_hash(risk), "risk_validation": json_payload_hash(risk_check)}
    return pins


def freeze_study_protocol(*, design: StudyDesign, owner: str, artifact_store: ResearchArtifactStore,
                          parent_protocol_id: str | None = None, amendment_reason: str | None = None) -> dict[str, Any]:
    """Freeze complete choices and admitted code identities before data acquisition.

    A revision requires a retained parent owned by the same human and an explicit
    reason. The old protocol remains immutable. This is an attributed research
    declaration, not operator approval, a job submission or a scientific verdict.
    """
    if not is_human_operator_principal(owner):
        raise ValueError("Study freezing requires an authenticated human owner")
    design = StudyDesign.model_validate(design.model_dump(mode="json"))
    if parent_protocol_id is not None:
        parent = load_study_protocol(protocol_id=parent_protocol_id, artifact_store=artifact_store)
        if parent["owner"] != owner or not amendment_reason or not amendment_reason.strip():
            raise ValueError("A study amendment requires the same owner and an explicit reason")
    elif amendment_reason is not None:
        raise ValueError("An amendment reason requires a parent protocol")
    identity = {"design": design.model_dump(mode="json"), "owner": owner,
                "implementation_pins": _implementation_pins(design, artifact_store),
                "parent_protocol_id": parent_protocol_id, "amendment_reason": amendment_reason}
    protocol_id = stable_research_id(STUDY_PROTOCOL, identity)
    payload = {"artifact_type": STUDY_PROTOCOL, "schema_version": "1", "protocol_id": protocol_id,
               "status": "frozen", **identity}
    record = artifact_store.save_artifact(artifact_type=STUDY_PROTOCOL, artifact_id=protocol_id,
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[STUDY_PROTOCOL], producer_tool="research_freeze_study_protocol", payload=payload,
        requested_by=owner, actor=owner, status="frozen", source_hash=json_payload_hash(payload))
    return {"study_protocol": dict(record.payload), "artifact_reference": record.reference().to_dict()}


def load_study_protocol(*, protocol_id: str, artifact_store: ResearchArtifactStore) -> dict[str, Any]:
    """Reopen immutable choices and reject altered content or admitted implementation drift."""
    payload = dict(artifact_store.load_artifact_record(STUDY_PROTOCOL, protocol_id).payload)
    identity = {k: payload[k] for k in ("design", "owner", "implementation_pins", "parent_protocol_id", "amendment_reason")}
    if payload.get("protocol_id") != protocol_id or stable_research_id(STUDY_PROTOCOL, identity) != protocol_id:
        raise ValueError("Study protocol identity or content differs")
    if payload.get("status") != "frozen":
        raise ValueError("Study protocol must be frozen")
    design = StudyDesign.model_validate(payload["design"])
    if _implementation_pins(design, artifact_store) != payload["implementation_pins"]:
        raise ValueError("Study implementation evidence drifted")
    return payload


def validate_study_binding(*, assumptions: Mapping[str, Any], manifest: Mapping[str, Any],
                           strategy_validation_ref: str, risk_validation_ref: str | None,
                           initial_cash: float, initial_positions: object,
                           artifact_store: ResearchArtifactStore) -> None:
    """Block a study-tagged canonical run when frozen choices or qualified inputs differ.

    Exploratory runs without a study binding retain their existing semantics.
    Final evaluation is deliberately blocked until the dedicated single-use
    evaluation receipt gate is available; a generic run is not confirmation.
    """
    if "study" not in assumptions:
        return
    binding = StudyBinding.model_validate(assumptions["study"])
    payload = load_study_protocol(protocol_id=binding.protocol_id, artifact_store=artifact_store)
    design = StudyDesign.model_validate(payload["design"])
    variants = {v.name: v for v in (design.primary, *design.alternatives)}
    if binding.variant not in variants:
        raise ValueError("Study comparison is outside the frozen budget")
    variant = variants[binding.variant]
    if strategy_validation_ref != variant.strategy_validation_ref or risk_validation_ref != variant.risk_validation_ref:
        raise ValueError("Study strategy/risk revision differs from frozen variant")
    if binding.partition == "final_evaluation":
        raise ValueError("Final evaluation requires the single-use evaluation receipt gate")
    if not manifest.get("equity_snapshot_id") or not manifest.get("replay_data_identity"):
        raise ValueError("Study execution requires a qualified retained equity snapshot")
    if set(manifest["symbols"]) != set(design.symbols) or manifest["timeframe"] != design.timeframe or manifest["asset_class"] != "stocks":
        raise ValueError("Study data scope differs from the frozen design")
    from trader_research.experiments.specifications.common import parse_datetime
    period = getattr(design, binding.partition)
    start, end = (parse_datetime(manifest["time_range"][key], key) for key in ("start", "end"))
    if not period.start <= start <= end <= period.end:
        raise ValueError("Study run crosses its frozen date partition")
    expected = {"fees": {"fixed_per_order": design.commission_per_order}, "slippage": {"bps": design.slippage_bps},
                "recorded_open_policy": {"convention": design.execution_convention, "delay_intervals": design.delay_intervals}}
    if any(assumptions.get(key) != value for key, value in expected.items()):
        raise ValueError("Study execution timing or base costs differ from the frozen design")
    if initial_cash != design.initial_cash or initial_positions:
        raise ValueError("Study requires its frozen initial cash and an empty initial portfolio")
