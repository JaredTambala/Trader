"""Trusted human component decisions and exactly-once authoring reservations.

The service commits a receipt before returning it and checks retries before the
current revision. It never launches code, approves market research or places an
order. Experiments consumes a fresh reservation and reports actual evidence.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from trader_research.foundation import ArtifactReference, json_payload_hash, stable_research_id
from trader_research.foundation.artifacts import ResearchArtifactStore
from trader_research.governance.agentic.conversation import exact_reference

from .component_decisions import (
    AuthoringReservation, ComponentDecisionCommand, ComponentDecisionConflict,
    ComponentDecisionDenied, ComponentDecisionNotFound, ComponentDecisionReceipt,
    ComponentDecisionStore, ComponentEvidenceResolver, ComponentMeaning, ComponentPins,
    ComponentWorkingState, ReservationOutcome,
)


class ComponentDecisionService:
    """Serve one trusted owner/scope without accepting actor identity in a command.

    Args:
        store: Atomic operational working-state and receipt adapter.
        artifacts: Canonical immutable meaning and technical-evidence store.
        requested_by: Authenticated owning human, supplied by trusted composition.
        scope_id: Authorized application scope, never a request-body override.
        actor: Actual caller; human commands require the owner human principal.
        evidence: Required trusted resolver for exact scoped canonical evidence.
        is_human: Existing application principal predicate, injected by composition.
        clock: Injectable aware UTC clock for recorded decision facts.
    """

    def __init__(self, store: ComponentDecisionStore, artifacts: ResearchArtifactStore, *,
                 requested_by: str, scope_id: str, actor: str,
                 evidence: ComponentEvidenceResolver, is_human: Callable[[str], bool],
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.store = store
        self.artifacts = artifacts
        self.requested_by = _text(requested_by, "requested_by")
        self.scope_id = _text(scope_id, "scope_id")
        self.actor = _text(actor, "actor")
        if (evidence.artifacts is not artifacts or evidence.requested_by != self.requested_by
                or evidence.scope_id != self.scope_id):
            raise ValueError("evidence resolver must share the trusted artifact store and owner/scope")
        self.evidence = evidence
        self.is_human = is_human
        self.clock = clock

    def create(self, definition_ref: ArtifactReference) -> ComponentWorkingState:
        """Open one lineage root without accepting its meaning or authorizing work.

        Successors cannot create a second working record that bypasses the root's
        revision check. Reopening returns the existing current state.
        """
        definition_ref = exact_reference(definition_ref)
        definition = self._definition(definition_ref)
        if definition.predecessor is not None:
            raise ComponentDecisionConflict("open the existing working root to select a successor")
        state = self.store.create(ComponentWorkingState(
            working_id=definition.definition_id, requested_by=self.requested_by, scope_id=self.scope_id,
            initial_definition_ref=definition_ref, definition_ref=definition_ref,
        ))
        self._owner(state)
        return state

    def read(self, working_id: str) -> ComponentWorkingState:
        """Reopen actual working state and historical outcomes without dispatch."""
        state = self.store.load(working_id)
        self._owner(state)
        return state

    def decide(self, working_id: str, command: ComponentDecisionCommand) -> ComponentDecisionReceipt:
        """Atomically record one authentic human decision on an exact current version.

        Acceptance, authorization and adoption are separate facts. Changed
        content under a reused key conflicts; a lost acknowledgement returns
        the immutable original receipt even after the working revision advances.
        """
        self._human()
        digest = json_payload_hash(command.model_dump(mode="json"))

        def apply(state: ComponentWorkingState) -> ComponentWorkingState:
            self._owner(state)
            if self._receipt_replay(state, command.operation_key, digest):
                return state
            _revision(state, command.expected_revision)
            if command.action == "select_version":
                self._selectable(state, command.definition_ref)
                pins = None
                meaning_id = None
            else:
                if command.definition_ref != state.definition_ref:
                    raise ComponentDecisionConflict("decision targets a different working definition")
                pins = (self._current_meaning(state, for_coding=command.action == "authorize_work")
                        if command.action in {"authorize_work", "adopt"} else None)
                meaning_id = state.meaning_receipt_id
            if command.action == "accept_meaning":
                assert command.formal_report_ref is not None
                pins = self._meaning(command.definition_ref, command.formal_report_ref)
            if command.action in {"adopt", "reject"}:
                assert command.implementation_ref is not None and command.report_ref is not None
                attempt = self._checked(state, command.implementation_ref, command.report_ref,
                                        passed=command.action == "adopt")
                if attempt.pins.definition_ref != state.definition_ref:
                    raise ComponentDecisionConflict("checked candidate belongs to another exact definition")
                if command.action == "adopt":
                    if attempt.status != "completed" or attempt.implementation_ref != command.implementation_ref or attempt.report_ref != command.report_ref:
                        raise ComponentDecisionDenied("adoption requires the completed exact authoring outcome")
                    if pins != attempt.pins:
                        raise ComponentDecisionDenied("checked candidate does not match the accepted meaning and cases")
                pins = attempt.pins
            receipt = ComponentDecisionReceipt(
                receipt_id=stable_research_id("component_decision", {"working_id": working_id, "operation_key": command.operation_key}),
                working_id=working_id, revision=state.revision + 1, request_digest=digest,
                requested_by=self.requested_by, scope_id=self.scope_id, actor=self.actor,
                command=command, created_at=self._now(), pins=pins, meaning_receipt_id=meaning_id,
            )
            changes: dict = {"revision": receipt.revision, "receipts": (*state.receipts, receipt)}
            if command.action == "select_version" and command.definition_ref != state.definition_ref:
                changes.update(definition_ref=command.definition_ref, meaning_receipt_id=None,
                               authorization_receipt_id=None, adoption_receipt_id=None)
            elif command.action == "accept_meaning":
                changes.update(meaning_receipt_id=receipt.receipt_id, authorization_receipt_id=None,
                               adoption_receipt_id=None)
            elif command.action == "authorize_work":
                changes.update(authorization_receipt_id=receipt.receipt_id)
            elif command.action == "revoke_authority":
                changes.update(authorization_receipt_id=None)
            elif command.action == "adopt":
                changes.update(adoption_receipt_id=receipt.receipt_id)
            elif (command.action == "reject" and state.adoption_receipt_id
                  and _receipt(state, state.adoption_receipt_id).command.implementation_ref == command.implementation_ref):
                changes.update(adoption_receipt_id=None)
            return state.model_copy(update=changes)

        state = self.store.mutate(working_id, apply)
        return next(receipt for receipt in state.receipts if receipt.command.operation_key == command.operation_key)

    def reserve_attempt(self, *, working_id: str, expected_revision: int, operation_key: str,
                        authorization_receipt_id: str, definition_ref: ArtifactReference,
                        formal_report_ref: ArtifactReference, case_set_ref: ArtifactReference,
                        request_digest: str, timeout_seconds: int) -> ReservationOutcome:
        """Consume one authorized attempt before any possible worker effect.

        Experiments computes ``request_digest`` from the complete source/env/pin
        submission and enforces the aggregate timeout. A replay returns its old
        reservation and explicitly forbids a second launch, including an
        unresolved reserved/ambiguous outcome after process loss.
        """
        operation_key = _text(operation_key, "operation_key")
        pins = ComponentPins(definition_ref=definition_ref, formal_report_ref=formal_report_ref,
                             case_set_ref=case_set_ref)
        digest = json_payload_hash({
            "expected_revision": expected_revision, "operation_key": operation_key,
            "authorization_receipt_id": authorization_receipt_id, "pins": pins.model_dump(mode="json"),
            "request_digest": request_digest, "timeout_seconds": timeout_seconds, "actor": self.actor,
        })
        replayed = False

        def reserve(state: ComponentWorkingState) -> ComponentWorkingState:
            nonlocal replayed
            self._owner(state)
            if any(receipt.command.operation_key == operation_key for receipt in state.receipts):
                raise ComponentDecisionConflict("operation key already belongs to a human decision")
            existing = next((attempt for attempt in state.attempts if attempt.operation_key == operation_key), None)
            if existing is not None:
                if existing.command_digest != digest:
                    raise ComponentDecisionConflict("authoring retry changes its original request")
                replayed = True
                return state
            _revision(state, expected_revision)
            if state.definition_ref != pins.definition_ref or self._current_meaning(state) != pins:
                raise ComponentDecisionConflict("authoring pins differ from the accepted working meaning")
            if state.authorization_receipt_id != authorization_receipt_id:
                raise ComponentDecisionDenied("authoring authority is absent, revoked or belongs to an old revision")
            authority = _receipt(state, authorization_receipt_id)
            if authority.command.action != "authorize_work" or authority.pins != pins or authority.meaning_receipt_id != state.meaning_receipt_id:
                raise ComponentDecisionDenied("authoring authority does not bind this accepted meaning")
            assert authority.command.budget is not None
            used = sum(attempt.authorization_receipt_id == authorization_receipt_id for attempt in state.attempts)
            if used >= authority.command.budget.max_attempts:
                raise ComponentDecisionDenied("authorized authoring attempt budget is exhausted")
            if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= authority.command.budget.max_wall_time_seconds:
                raise ComponentDecisionDenied("requested authoring timeout exceeds the bounded authority")
            if any(attempt.status in {"reserved", "ambiguous"} for attempt in state.attempts):
                raise ComponentDecisionConflict("an authoring effect is unresolved; reconcile before dispatching another attempt")
            attempt = AuthoringReservation(
                reservation_id=stable_research_id("component_attempt", {"working_id": working_id, "operation_key": operation_key}),
                working_id=working_id, revision=state.revision + 1, operation_key=operation_key,
                command_digest=digest, request_digest=request_digest, authorization_receipt_id=authorization_receipt_id,
                requested_by=self.requested_by, scope_id=self.scope_id, actor=self.actor, pins=pins,
                timeout_seconds=timeout_seconds, created_at=self._now(),
            )
            return state.model_copy(update={"revision": attempt.revision, "attempts": (*state.attempts, attempt)})

        state = self.store.mutate(working_id, reserve)
        attempt = next(attempt for attempt in state.attempts if attempt.operation_key == operation_key)
        return ReservationOutcome(reservation=attempt, replayed=replayed)

    def get_attempt(self, working_id: str, reservation_id: str) -> AuthoringReservation:
        """Resolve the exact retained reservation without implying dispatch permission."""
        return _attempt(self.read(working_id), reservation_id)

    def get_authoring_authority(self, working_id: str, authorization_receipt_id: str) -> ComponentDecisionReceipt:
        """Read the active bounded grant after resolving its accepted exact brief.

        Specialist adapters use this receipt's pins and budget. Reading it does
        not reserve an attempt or confer permission to replay a worker effect.
        """
        state = self.read(working_id)
        pins = self._current_meaning(state)
        if state.authorization_receipt_id != authorization_receipt_id:
            raise ComponentDecisionDenied("authoring authority is absent, revoked or superseded")
        receipt = _receipt(state, authorization_receipt_id)
        if (receipt.command.action != "authorize_work" or receipt.pins != pins
                or receipt.meaning_receipt_id != state.meaning_receipt_id):
            raise ComponentDecisionDenied("authoring authority does not bind the current accepted meaning")
        return receipt

    def finish_attempt(self, working_id: str, reservation_id: str, *,
                       status: Literal["completed", "failed", "ambiguous"],
                       implementation_ref: ArtifactReference | None = None,
                       report_ref: ArtifactReference | None = None,
                       reason: str | None = None) -> AuthoringReservation:
        """Record actual checked evidence without adopting or retargeting the working item.

        A source/worker failure may have no report. Completion requires the real
        passed exact report. Ambiguity is never silently converted to a retry;
        a later completion must resolve canonical evidence for that reservation.
        """
        if status not in {"completed", "failed", "ambiguous"}:
            raise ValueError("unknown authoring outcome")
        if report_ref is not None and implementation_ref is None:
            raise ValueError("a technical report requires its exact implementation")
        if implementation_ref is not None and report_ref is None and status != "ambiguous":
            raise ValueError("only an ambiguous outcome can retain source without a technical report")
        if implementation_ref is not None:
            implementation_ref = exact_reference(implementation_ref)
        if report_ref is not None:
            report_ref = exact_reference(report_ref)
        if status == "completed" and report_ref is None:
            raise ComponentDecisionDenied("completion requires exact independent technical evidence")
        if status in {"failed", "ambiguous"} and not reason:
            raise ValueError("failed or ambiguous authoring requires an explanation")

        def finish(state: ComponentWorkingState) -> ComponentWorkingState:
            self._owner(state)
            attempt = _attempt(state, reservation_id)
            if attempt.actor != self.actor:
                raise ComponentDecisionDenied("only the reserved executor can publish this attempt outcome")
            if implementation_ref is not None and report_ref is not None:
                checked = self._checked(state, implementation_ref, report_ref, passed=status == "completed")
                if checked.reservation_id != reservation_id:
                    raise ComponentDecisionDenied("technical report belongs to another reserved attempt")
            elif implementation_ref is not None:
                checked = self.evidence.implementation(state, implementation_ref)
                if checked.reservation_id != reservation_id:
                    raise ComponentDecisionDenied("retained implementation belongs to another reserved attempt")
            updated = AuthoringReservation.model_validate({
                **attempt.model_dump(mode="json"), "status": status,
                "implementation_ref": implementation_ref.to_dict() if implementation_ref else None,
                "report_ref": report_ref.to_dict() if report_ref else None, "reason": reason,
            })
            if attempt.status in {"completed", "failed"}:
                if updated != attempt:
                    raise ComponentDecisionConflict("terminal outcome already records different evidence")
                return state
            if attempt.status == "ambiguous" and status == "failed" and report_ref is None:
                raise ComponentDecisionDenied("ambiguous effects require canonical evidence before resolution")
            return state.model_copy(update={"attempts": tuple(updated if item.reservation_id == reservation_id else item for item in state.attempts)})

        return _attempt(self.store.mutate(working_id, finish), reservation_id)

    def _owner(self, state: ComponentWorkingState) -> None:
        if (state.requested_by, state.scope_id) != (self.requested_by, self.scope_id):
            raise ComponentDecisionNotFound("component working state is unavailable in this owner/scope")

    def _human(self) -> None:
        if self.actor != self.requested_by or not self.is_human(self.actor):
            raise ComponentDecisionDenied("this command requires the authenticated owning human principal")

    def _now(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("component decision clock must return an aware instant")
        return value.astimezone(UTC)

    def _definition(self, reference: ArtifactReference) -> ComponentMeaning:
        return self.evidence.get_definition(reference)

    def _meaning(self, definition_ref: ArtifactReference, formal_report_ref: ArtifactReference) -> ComponentPins:
        return self.evidence.get_brief(definition_ref, formal_report_ref).pins

    def _current_meaning(self, state: ComponentWorkingState, *, for_coding: bool = False) -> ComponentPins:
        if not state.meaning_receipt_id:
            raise ComponentDecisionDenied("the current definition has no human meaning acceptance")
        receipt = _receipt(state, state.meaning_receipt_id)
        if receipt.command.action != "accept_meaning" or receipt.pins is None or receipt.pins.definition_ref != state.definition_ref:
            raise ComponentDecisionDenied("meaning acceptance belongs to a different exact definition")
        brief = self.evidence.get_brief(receipt.pins.definition_ref, receipt.pins.formal_report_ref)
        if for_coding and brief.reference_cases.get("implementation_check_available") is False:
            raise ComponentDecisionDenied("This definition has worked examples for meaning review. Independent implementation checks are still required.")
        if brief.pins != receipt.pins:
            raise ComponentDecisionDenied("accepted formal checks or independent cases have changed")
        return receipt.pins

    def _selectable(self, state: ComponentWorkingState, reference: ArtifactReference) -> None:
        definition = self._definition(reference)
        previous = {state.initial_definition_ref.uri, *(receipt.command.definition_ref.uri for receipt in state.receipts)}
        if reference != state.definition_ref and reference.uri not in previous and definition.predecessor != state.definition_ref:
            raise ComponentDecisionConflict("select an exact recorded version or a direct successor of the current definition")

    def _receipt_replay(self, state: ComponentWorkingState, operation_key: str, digest: str) -> bool:
        if any(attempt.operation_key == operation_key for attempt in state.attempts):
            raise ComponentDecisionConflict("operation key already belongs to an authoring attempt")
        existing = next((receipt for receipt in state.receipts if receipt.command.operation_key == operation_key), None)
        if existing is None:
            return False
        if existing.request_digest != digest or existing.actor != self.actor:
            raise ComponentDecisionConflict("decision retry changes its original request")
        return True

    def _checked(self, state: ComponentWorkingState, implementation_ref: ArtifactReference,
                 report_ref: ArtifactReference, *, passed: bool) -> AuthoringReservation:
        return self.evidence.check(state, implementation_ref, report_ref, passed=passed)


def _text(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValueError(f"{label} requires bounded nonempty text")
    return value.strip()


def _revision(state: ComponentWorkingState, expected: int) -> None:
    if type(expected) is not int or state.revision != expected:
        raise ComponentDecisionConflict("working revision changed; refresh before issuing a new command")


def _receipt(state: ComponentWorkingState, identity: str) -> ComponentDecisionReceipt:
    result = next((receipt for receipt in state.receipts if receipt.receipt_id == identity), None)
    if result is None:
        raise ComponentDecisionNotFound("component decision receipt not found")
    return result


def _attempt(state: ComponentWorkingState, identity: str) -> AuthoringReservation:
    result = next((attempt for attempt in state.attempts if attempt.reservation_id == identity), None)
    if result is None:
        raise ComponentDecisionNotFound("authoring reservation not found")
    return result
