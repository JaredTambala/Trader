"""Human component decisions, exact retries and bounded authoring recovery.

Subject: Governance's component working-state and authority boundary.
Level: Application integration and concurrent in-memory transactions.
Collaborators: Actual Methodology meaning/cases, real immutable artifacts and stores.
Guarantees: Authentic separate decisions, exact CAS, consumed budget, retained ambiguity.
Non-goals: Managed source conformance (Experiments tests) or Postgres durability.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from trader_research.foundation import ArtifactReference
from trader_research.governance.orchestration.component_decisions import (
    AuthoringBudget, ComponentDecisionCommand, ComponentDecisionConflict, ComponentDecisionDenied,
    ComponentDecisionNotFound, ComponentWorkingState,
)
from tests.trader_research.governance.support.component_decisions import (
    OWNER, SCOPE, authorize, command, context, decision_service, reservation_arguments,
)
from tests.trader_research.methodology.component_fixtures import definition_payload


def test_acceptance_authorization_and_adoption_are_distinct():
    """Formal success alone grants no worker authority or adoption."""
    ctx = context()
    assert ctx["human"].read(ctx["working_id"]).meaning_receipt_id is None
    with pytest.raises(ComponentDecisionDenied, match="no human meaning"):
        ctx["human"].decide(ctx["working_id"], command(ctx, "authorize_work", budget=AuthoringBudget(max_attempts=1, max_wall_time_seconds=30)))
    authority = authorize(ctx)
    state = ctx["human"].read(ctx["working_id"])
    assert [item.command.action for item in state.receipts] == ["accept_meaning", "authorize_work"]
    assert state.meaning_receipt_id != state.authorization_receipt_id
    assert state.adoption_receipt_id is None
    assert ctx["executor"].get_authoring_authority(state.working_id, authority.receipt_id) == authority
    assert ComponentWorkingState.model_validate_json(state.model_dump_json()) == state


def test_agent_and_body_supplied_identity_cannot_accept_meaning():
    """Trusted human composition is required; model request fields cannot confer it."""
    ctx = context()
    request = command(ctx, "accept_meaning", formal_report_ref=ctx["formal"])
    with pytest.raises(ComponentDecisionDenied, match="human principal"):
        ctx["executor"].decide(ctx["working_id"], request)
    with pytest.raises(ValidationError):
        ComponentDecisionCommand.model_validate({**request.model_dump(mode="json"), "actor": OWNER})
    assert ctx["human"].read(ctx["working_id"]).revision == 0


@pytest.mark.parametrize("owner,scope", [("human:other", SCOPE), (OWNER, "other")])
def test_scoped_read_does_not_disclose_another_owners_work(owner, scope):
    """Knowing a root ID does not cross owner or application-scope boundaries."""
    ctx = context()
    other = decision_service(ctx["store"], ctx["artifacts"], requested_by=owner, scope_id=scope, actor=owner)
    with pytest.raises(ComponentDecisionNotFound):
        other.read(ctx["working_id"])


def test_exact_retry_returns_original_receipt_after_revision_advances():
    """A lost response is resolved before stale-revision checking without a second fact."""
    ctx = context()
    request = command(ctx, "accept_meaning", formal_report_ref=ctx["formal"])
    first = ctx["human"].decide(ctx["working_id"], request)
    ctx["human"].decide(ctx["working_id"], command(ctx, "revoke_authority"))
    assert ctx["human"].decide(ctx["working_id"], request) == first
    changed = request.model_copy(update={"rationale": "Changed request"})
    with pytest.raises(ComponentDecisionConflict, match="retry changes"):
        ctx["human"].decide(ctx["working_id"], changed)
    assert ctx["human"].read(ctx["working_id"]).revision == 2


def test_concurrent_distinct_human_commands_have_one_cas_winner():
    """Two independently intended edits at one revision cannot silently overwrite."""
    ctx = context()
    requests = [command(ctx, "accept_meaning", str(index), formal_report_ref=ctx["formal"]) for index in range(2)]
    def write(request):
        try:
            return ctx["human"].decide(ctx["working_id"], request)
        except ComponentDecisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, requests))
    assert sum(item is not None for item in outcomes) == 1
    assert ctx["human"].read(ctx["working_id"]).revision == 1


def test_reserved_retries_never_create_dispatch_permission_twice():
    """One reservation consumes budget once and reports replay even after outcome changes."""
    ctx = context()
    authority = authorize(ctx)
    arguments = reservation_arguments(ctx, authority)
    first = ctx["executor"].reserve_attempt(**arguments)
    assert not first.replayed
    assert ctx["executor"].reserve_attempt(**arguments).replayed
    ctx["executor"].finish_attempt(ctx["working_id"], first.reservation.reservation_id,
        status="failed", reason="Source rejected before any worker launch")
    replay = ctx["executor"].reserve_attempt(**arguments)
    assert replay.replayed and replay.reservation.status == "failed"
    assert len(ctx["human"].read(ctx["working_id"]).attempts) == 1
    with pytest.raises(ComponentDecisionConflict, match="changes"):
        ctx["executor"].reserve_attempt(**{**arguments, "request_digest": "b" * 64})


def test_failed_attempt_consumes_budget_and_timeout_is_bounded():
    """Failures cannot refund attempts; deadlines cannot exceed authentic bounded authority."""
    ctx = context()
    authority = authorize(ctx, attempts=1)
    with pytest.raises(ComponentDecisionDenied, match="timeout"):
        ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority, timeout_seconds=31))
    outcome = ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority))
    ctx["executor"].finish_attempt(ctx["working_id"], outcome.reservation.reservation_id,
        status="failed", reason="Invalid source")
    with pytest.raises(ComponentDecisionDenied, match="budget is exhausted"):
        ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority, operation="worker-2"))


def test_ambiguous_effect_blocks_new_dispatch_and_cannot_be_silently_failed():
    """Process loss preserves uncertainty until exact actual evidence resolves it."""
    ctx = context()
    authority = authorize(ctx)
    outcome = ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority))
    reserved = outcome.reservation
    ctx["executor"].finish_attempt(ctx["working_id"], reserved.reservation_id,
        status="ambiguous", reason="Worker exit observed but report acknowledgement was lost")
    with pytest.raises(ComponentDecisionConflict, match="unresolved"):
        ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority, operation="another"))
    with pytest.raises(ComponentDecisionDenied, match="canonical evidence"):
        ctx["executor"].finish_attempt(ctx["working_id"], reserved.reservation_id, status="failed", reason="Assumed failed")
    with pytest.raises(ComponentDecisionDenied, match="technical evidence"):
        ctx["executor"].finish_attempt(ctx["working_id"], reserved.reservation_id, status="completed")


def test_manual_successor_invalidates_applicability_but_retains_old_outcome():
    """Editing while a worker runs never retargets that worker's accepted meaning."""
    ctx = context()
    authority = authorize(ctx)
    outcome = ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority))
    successor = ctx["methods"].define(definition_payload(name="Revised momentum", predecessor=ctx["definition"].to_dict()))
    reference = ArtifactReference(**successor.artifacts["definition"])
    with pytest.raises(ComponentDecisionConflict, match="existing working root"):
        ctx["human"].create(reference)
    ctx["human"].decide(ctx["working_id"], command(ctx, "select_version", definition_ref=reference))
    state = ctx["human"].read(ctx["working_id"])
    assert state.meaning_receipt_id is state.authorization_receipt_id is state.adoption_receipt_id is None
    assert state.attempts[0].pins.definition_ref == ctx["definition"]
    with pytest.raises(ComponentDecisionDenied):
        ctx["executor"].get_authoring_authority(state.working_id, authority.receipt_id)
    ctx["executor"].finish_attempt(state.working_id, outcome.reservation.reservation_id,
        status="failed", reason="Old source failed before dispatch")
    reopened = ctx["human"].create(ctx["definition"])
    assert reopened.definition_ref == reference and reopened.attempts[0].status == "failed"


def test_revoke_authority_preserves_inspectable_pending_effect():
    """Revocation prevents fresh work without pretending a running worker was cancelled."""
    ctx = context()
    authority = authorize(ctx)
    ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority))
    ctx["human"].decide(ctx["working_id"], command(ctx, "revoke_authority"))
    state = ctx["human"].read(ctx["working_id"])
    assert state.authorization_receipt_id is None and state.attempts[0].status == "reserved"
    with pytest.raises(ComponentDecisionDenied, match="revoked"):
        ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority, operation="fresh"))


def test_store_rejects_rewriting_human_receipts_and_terminal_outcomes():
    """Adapter transition validation prevents history replacement below the service."""
    ctx = context()
    authority = authorize(ctx)
    with pytest.raises(ComponentDecisionConflict, match="append-only"):
        ctx["store"].mutate(ctx["working_id"], lambda state: state.model_copy(update={"receipts": ()}))
    attempt = ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority)).reservation
    ctx["executor"].finish_attempt(ctx["working_id"], attempt.reservation_id, status="failed", reason="Import denied")
    with pytest.raises(ComponentDecisionConflict, match="terminal"):
        ctx["store"].mutate(ctx["working_id"], lambda state: state.model_copy(update={"attempts": (
            state.attempts[0].model_copy(update={"reason": "Replacement explanation"}),)}))


def test_another_executor_cannot_claim_a_reserved_outcome():
    """A sibling specialist cannot publish a terminal fact for another executor."""
    ctx = context()
    authority = authorize(ctx)
    attempt = ctx["executor"].reserve_attempt(**reservation_arguments(ctx, authority)).reservation
    with pytest.raises(ComponentDecisionDenied, match="reserved executor"):
        ctx["human"].finish_attempt(ctx["working_id"], attempt.reservation_id, status="failed", reason="Claimed completion")


def test_acceptance_rejects_another_versions_formal_report():
    """A formally successful sibling cannot certify the exact selected meaning."""
    ctx = context()
    sibling = ctx["methods"].define(definition_payload(name="Other rule"))
    sibling_ref = ArtifactReference(**sibling.artifacts["definition"])
    formal = ArtifactReference(**ctx["methods"].validate(sibling_ref).artifacts["formal_report"])
    with pytest.raises(ComponentDecisionDenied, match="formal checks"):
        ctx["human"].decide(ctx["working_id"], command(ctx, "accept_meaning", formal_report_ref=formal))
    assert ctx["human"].read(ctx["working_id"]).receipts == ()


def test_selecting_the_already_current_version_keeps_its_acceptance():
    """A harmless reselection does not revoke current meaning or budget authority."""
    ctx = context()
    authority = authorize(ctx)
    ctx["human"].decide(ctx["working_id"], command(ctx, "select_version"))
    assert ctx["executor"].get_authoring_authority(ctx["working_id"], authority.receipt_id) == authority


def test_composition_cannot_mix_evidence_from_another_scope():
    """Even a trusted caller must use one consistent resolver/store ownership boundary."""
    from trader.runtime.operator_control import is_human_operator_principal
    from trader_research.governance import ComponentDecisionService
    from trader_research.infrastructure import CanonicalComponentEvidence

    ctx = context()
    with pytest.raises(ValueError, match="owner/scope"):
        ComponentDecisionService(ctx["store"], ctx["artifacts"], requested_by=OWNER, scope_id=SCOPE, actor=OWNER,
            evidence=CanonicalComponentEvidence(ctx["artifacts"], requested_by=OWNER, scope_id="other", actor=OWNER),
            is_human=is_human_operator_principal)
