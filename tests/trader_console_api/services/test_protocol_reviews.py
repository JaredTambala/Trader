"""Owner decisions on exact prospective Research proposals.

Subject: Console protocol review authority, identity and immutable decision semantics.
Level: Application service contract.
Collaborators: Real Research proposal/approval contracts; in-memory repository double.
Guarantees: Exact owner/pins, approve/deny/revise separation and immutable replay.
Non-goals: PostgreSQL transactions, browser workflows, experiment execution or scientific validity.
"""

import asyncio
from contextlib import asynccontextmanager

import pytest

from trader_console_api.contracts import TraderPrincipal
from trader_console_api.protocol_review_contracts import ProtocolDecisionRequest
from trader_console_api.repositories.protocol_reviews import ProtocolReviewConflict, RetainedProtocolDecision
from trader_console_api.services.protocol_reviews import ProtocolReviewAuthorityError, ProtocolReviewService
from trader_research.governance import create_experiment_protocol_proposal
from tests.trader_research.governance.test_experiment_protocol_design import _prepared_design


class ReviewRepository:
    """Retain real canonical fixture records and decisions across service instances."""

    def __init__(self):
        self.store, objective, design = _prepared_design()
        result = create_experiment_protocol_proposal(objective=objective.to_dict(), design_request=design.to_dict(),
            task_id="protocol-review", requested_by="manual-workflow", actor="Experiment Design Agent", artifact_store=self.store)
        self.proposal_id = result.data["experiment_protocol_proposal"]["proposal_id"]
        self.retained = None
        self.protocol = None

    @asynccontextmanager
    async def session(self, *, write=False):
        """Yield one test-owned transaction facade."""
        yield self

    async def require_storage(self):
        """The test ledger is installed."""

    async def artifact(self, kind, identity):
        """Read exact canonical fixture evidence."""
        return self.store.load_artifact_record(kind, identity)

    async def validate_inputs(self, proposal):
        """Use the production Research input validator on fixture evidence."""
        from trader_research.governance.orchestration.services import revalidate_experiment_protocol_inputs
        revalidate_experiment_protocol_inputs(proposal, artifact_store=self.store)

    async def has_protocol(self, protocol_id):
        """Detect canonical decisions retained outside the test ledger."""
        return any(record.artifact_id == protocol_id for record in self.store.list_artifacts(artifact_type="experiment_protocol"))

    async def decision(self, proposal_id, key=None):
        """Return the single immutable retained decision."""
        return self.retained

    async def save(self, receipt, *, request_digest, idempotency_key, protocol):
        """Capture the one atomic domain protocol and receipt."""
        self.retained = RetainedProtocolDecision(request_digest, idempotency_key, receipt)
        self.protocol = protocol
        if protocol is not None:
            self.store.save_artifact(artifact_type="experiment_protocol", artifact_id=protocol.protocol_id,
                domain_owner="Experiments", producer_tool="console_decide_experiment_protocol",
                payload=protocol.to_dict(), status=protocol.status.value)


@pytest.mark.parametrize("decision,status", [("approve", "approved"), ("deny", "blocked"), ("revise", None)])
def test_decision_preserves_exact_design_and_replays_after_service_reopen(decision, status):
    """Human decisions keep canonical design, owner and durable replay; revise grants nothing."""
    async def scenario():
        repository = ReviewRepository()
        service = ProtocolReviewService(repository)
        principal = TraderPrincipal(principal_id="operator:jared")
        review = await service.get(repository.proposal_id, principal)
        request = ProtocolDecisionRequest(**review.pins.model_dump(), idempotency_key="one-decision",
                                          decision=decision, rationale="Use the bounded assumptions stated here.")
        receipt = await service.decide(repository.proposal_id, request, principal)
        assert receipt == await ProtocolReviewService(repository).decide(repository.proposal_id, request, principal)
        assert receipt.operator_id == "operator:jared"
        assert (repository.protocol.status.value if repository.protocol else None) == status
        assert (await service.get(repository.proposal_id, principal)).permitted_decisions == ()
        if repository.protocol:
            assert all(item.decided_by == principal.principal_id for item in repository.protocol.approvals)
        with pytest.raises(ProtocolReviewConflict):
            await service.decide(repository.proposal_id, request.model_copy(update={"rationale": "Changed"}), principal)
    asyncio.run(scenario())


@pytest.mark.parametrize("operator", ["agent:data", "operator:other"])
def test_only_actual_owner_can_read_or_decide(operator):
    """An unrelated human or agent cannot inspect or approve another owner's proposal."""
    async def scenario():
        repository = ReviewRepository()
        service = ProtocolReviewService(repository)
        owner = TraderPrincipal(principal_id="operator:jared")
        review = await service.get(repository.proposal_id, owner)
        principal = TraderPrincipal(principal_id=operator)
        request = ProtocolDecisionRequest(**review.pins.model_dump(), idempotency_key="deny-spoof",
                                          decision="approve", rationale="Approve")
        for operation in (service.get(repository.proposal_id, principal),
                          service.decide(repository.proposal_id, request, principal)):
            with pytest.raises(ProtocolReviewAuthorityError):
                await operation
        assert repository.retained is None
    asyncio.run(scenario())


@pytest.mark.parametrize("field,value", [("proposal_sha256", "0" * 64), ("design_digest", "0" * 64),
                                         ("session_id", "unrelated"), ("session_digest", "0" * 64)])
def test_changed_displayed_pins_cannot_authorize_decision(field, value):
    """Proposal and nullable session pins must exactly match the freshly reopened canonical record."""
    async def scenario():
        repository = ReviewRepository()
        service = ProtocolReviewService(repository)
        owner = TraderPrincipal(principal_id="operator:jared")
        review = await service.get(repository.proposal_id, owner)
        request = ProtocolDecisionRequest(**{**review.pins.model_dump(), field: value},
            idempotency_key="stale", decision="approve", rationale="Approve")
        with pytest.raises(ProtocolReviewConflict):
            await service.decide(repository.proposal_id, request, owner)
        assert repository.retained is None
    asyncio.run(scenario())


def test_changed_canonical_input_is_blocked_before_decision():
    """An approval cannot rely on stale Data or implementation payload hashes."""
    async def scenario():
        repository = ReviewRepository()
        service = ProtocolReviewService(repository)
        owner = TraderPrincipal(principal_id="operator:jared")
        review = await service.get(repository.proposal_id, owner)
        record = repository.store.load_artifact_record("implementation_version", "strategy_v1")
        repository.store.save_artifact(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
            domain_owner=record.domain_owner, producer_tool=record.producer_tool,
            payload={**record.payload, "name": "changed"}, status=record.status)
        request = ProtocolDecisionRequest(**review.pins.model_dump(), idempotency_key="stale-input",
                                          decision="approve", rationale="Approve")
        with pytest.raises(ValueError, match="payload drift"):
            await service.decide(repository.proposal_id, request, owner)
        assert repository.retained is None
    asyncio.run(scenario())


def test_reference_bodies_and_arbitrary_metadata_are_not_disclosed():
    """Review keeps exact public hashes while omitting referenced Data or implementation bodies."""
    async def scenario():
        repository = ReviewRepository()
        review = await ProtocolReviewService(repository).get(repository.proposal_id, TraderPrincipal(principal_id="operator:jared"))
        assert "payload_sha256" in review.model_dump_json()
        assert "producer_tool" not in review.model_dump_json()
        assert "implementation_kind" not in review.model_dump_json()
        assert "captured" not in review.model_dump_json()
    asyncio.run(scenario())


def test_transport_rejects_caller_actor_and_scope_overrides():
    """Human authority and configured scope cannot be set in a browser request body."""
    from pydantic import ValidationError
    for key in ("operator_id", "actor", "scope_id", "session_ref", "replacement_protocol"):
        with pytest.raises(ValidationError):
            ProtocolDecisionRequest.model_validate({"proposal_sha256": "a" * 64, "design_digest": "b" * 64,
                "idempotency_key": "one", "decision": "approve", "rationale": "Approve", key: "spoofed"})
