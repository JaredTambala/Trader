"""Actual component definitions and explicit synthetic operator decisions for tests."""

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
from trader_research.governance.orchestration.component_decision_services import ComponentDecisionService
from trader_research.governance.orchestration.component_decisions import AuthoringBudget, ComponentDecisionCommand
from trader_research.infrastructure.component_decisions import InMemoryComponentDecisionStore
from trader_research.infrastructure.component_evidence import CanonicalComponentEvidence
from trader_research.methodology import ComponentServices
from tests.trader_research.methodology.component_fixtures import definition_payload


OWNER = "human:decision-test"
SCOPE = "synthetic-decisions"


def decision_service(store, artifacts, *, requested_by=OWNER, scope_id=SCOPE, actor=OWNER):
    """Compose actual evidence and principal policy without weakening either domain port."""
    return ComponentDecisionService(store, artifacts, requested_by=requested_by, scope_id=scope_id, actor=actor,
        evidence=CanonicalComponentEvidence(artifacts, requested_by=requested_by, scope_id=scope_id, actor=actor),
        is_human=is_human_operator_principal)


def context(artifacts=None, store=None):
    """Create a real scoped meaning, formal cases and an unaccepted working root."""
    artifacts = artifacts or InMemoryResearchArtifactStore()
    store = store or InMemoryComponentDecisionStore()
    methods = ComponentServices(artifacts, requested_by=OWNER, scope_id=SCOPE, actor="quantitative_methods")
    definition = methods.define(definition_payload())
    assert definition.ok, definition
    reference = ArtifactReference(**definition.artifacts["definition"])
    formal = methods.validate(reference)
    assert formal.ok, formal
    human = decision_service(store, artifacts)
    executor = decision_service(store, artifacts, actor="strategy_engineering")
    state = human.create(reference)
    return {"artifacts": artifacts, "store": store, "methods": methods, "human": human,
            "executor": executor, "working_id": state.working_id, "definition": reference,
            "formal": ArtifactReference(**formal.artifacts["formal_report"])}


def command(ctx, action, operation=None, **values):
    """Build one explicit human command using the actual current revision."""
    state = ctx["human"].read(ctx["working_id"])
    return ComponentDecisionCommand(**{
        "operation_key": operation or action, "expected_revision": state.revision,
        "action": action, "definition_ref": state.definition_ref,
        "rationale": "Explicit synthetic operator instruction; no real human approval claimed",
        **values,
    })


def authorize(ctx, *, attempts=2, timeout=30):
    """Record distinct actual meaning acceptance and bounded work receipts."""
    ctx["human"].decide(ctx["working_id"], command(ctx, "accept_meaning", formal_report_ref=ctx["formal"]))
    return ctx["human"].decide(ctx["working_id"], command(ctx, "authorize_work",
        budget=AuthoringBudget(max_attempts=attempts, max_wall_time_seconds=timeout)))


def reservation_arguments(ctx, authority, *, operation="worker-1", **overrides):
    """Return a complete source request identity without invoking any worker."""
    return {"working_id": ctx["working_id"], "expected_revision": ctx["human"].read(ctx["working_id"]).revision,
            "operation_key": operation, "authorization_receipt_id": authority.receipt_id,
            "definition_ref": authority.pins.definition_ref, "formal_report_ref": authority.pins.formal_report_ref,
            "case_set_ref": authority.pins.case_set_ref, "request_digest": "a" * 64,
            "timeout_seconds": 30, **overrides}
