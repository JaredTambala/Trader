"""Compose actual authoring services inside the Console's borrowed pool transaction."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from psycopg import errors
from psycopg.rows import dict_row

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import ArtifactReference
from trader_research.governance import (
    AttemptStatus, AuthoringReservation, ComponentDecisionNotFound, ComponentDecisionReceipt, ComponentDecisionService,
)
from trader_research.governance.agentic import (
    ConversationAttempt, ConversationContext, ConversationNotFound, ConversationService,
    PublicSnapshot, PublicTurn, TurnDispatch,
)
from trader_research.infrastructure import CanonicalComponentEvidence
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresKnowledgeStore, PostgresResearchArtifactStore,
)
from trader_research.methodology import ComponentServices
from trader_research.knowledge.component_evidence import configured_component_evidence

from ..research_authoring_contracts import (
    ComponentAttemptPage, ComponentReceiptPage, ComponentWorkingView,
    ConversationActivity, ConversationHistoryItem, ConversationHistoryPage, ConversationView, ObservedAgentActivity,
)
from .database import ConsoleDatabase
from .document_editions import validate_turn_context
from ..contracts import ConsoleDatabaseUnavailable
from .research_authoring_bridge import SynchronousConnectionBridge, run_transaction_service

T = TypeVar("T")


class ResearchAuthoringStorageUnavailable(RuntimeError):
    """Explicit Research schema installation is missing or incompatible."""


class ResearchAuthoringConflict(RuntimeError):
    """A concurrent transaction changed the exact state being commanded."""


@dataclass(frozen=True)
class ResearchAuthoringSession:
    """Actual domain services sharing one owner and one outer transaction."""

    methods: ComponentServices
    decisions: ComponentDecisionService
    conversations: ConversationService


class ResearchAuthoringRepository:
    """Borrow the existing bounded pool; never install schemas or launch a worker.

    Canonical current-state readers use row locks for consistent projections, so
    this explicit command slice uses the write-capable transaction policy for
    both reads and mutations. Read operations perform no writes. Connection
    lifetime and final commit remain entirely with ConsoleDatabase.
    """

    def __init__(self, database: ConsoleDatabase, scope_id: str, *, component_corpus_path: Path | None = None) -> None:
        """Bind server-owned scope and the existing process pool."""
        self._database = database
        self._scope_id = scope_id
        self._component_corpus_path = component_corpus_path

    async def component(self, working_id: str, owner: str) -> ComponentWorkingView:
        """Read only current projection and latest selected-version attempt, without its ledgers."""
        async with self._database.transaction(repeatable_read=True) as connection:
            cursor = await connection.execute(
                "SELECT working.projection, (SELECT attempt.payload FROM research_component_authoring_attempts attempt "
                "WHERE attempt.working_id=working.working_id AND attempt.payload->'pins'->'definition_ref'->>'uri'="
                "working.projection->'definition_ref'->>'uri' ORDER BY attempt.revision DESC LIMIT 1), "
                "meaning.payload->'pins'->'formal_report_ref'->'metadata'->>'payload_sha256', "
                "(permission.payload->'command'->'budget'->>'max_attempts')::int - "
                "(SELECT count(*) FROM research_component_authoring_attempts used "
                "WHERE used.working_id=working.working_id AND used.payload->>'authorization_receipt_id'=permission.receipt_id) "
                "FROM research_component_working working LEFT JOIN research_component_decision_receipts meaning "
                "ON meaning.working_id=working.working_id AND meaning.receipt_id=working.projection->>'meaning_receipt_id' "
                "LEFT JOIN research_component_decision_receipts permission ON permission.working_id=working.working_id "
                "AND permission.receipt_id=working.projection->>'authorization_receipt_id' "
                "AND permission.payload->'pins'->'definition_ref'=working.projection->'definition_ref' "
                "WHERE working.working_id=%s AND working.requested_by=%s AND working.scope_id=%s",
                [working_id, owner, self._scope_id])
            row = await cursor.fetchone()
            if row is None:
                raise ComponentDecisionNotFound("Component working state is unavailable in this owner/scope")
            projection, latest, accepted_report_sha256, remaining = row
            reference = ArtifactReference(**projection["definition_ref"])
            original_rows = connection.row_factory
            connection.row_factory = dict_row
            try:
                def resolve_definition() -> dict:
                    artifacts = PostgresResearchArtifactStore.from_connection(SynchronousConnectionBridge(connection))
                    evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=self._scope_id, actor=owner)
                    try:
                        return evidence.get_definition(reference).to_dict()
                    finally:
                        artifacts.close()
                definition = await run_transaction_service(resolve_definition)
            finally:
                connection.row_factory = original_rows
            return ComponentWorkingView(working_id=working_id, revision=projection["revision"],
                definition_ref=reference, definition=definition,
                meaning_receipt_id=projection["meaning_receipt_id"], accepted_formal_report_sha256=accepted_report_sha256,
                authorization_receipt_id=projection["authorization_receipt_id"],
                remaining_checks=max(0, remaining) if remaining is not None else None,
                adoption_receipt_id=projection["adoption_receipt_id"],
                latest_attempt=AuthoringReservation.model_validate(latest) if latest is not None else None)

    async def conversation(self, conversation_id: str, owner: str) -> ConversationView:
        """Read bounded public state without loading its transcript or historical attempts."""
        async with self._database.transaction(repeatable_read=True) as connection:
            cursor = await connection.execute(
                "SELECT conversation.revision, conversation.projection->'context', conversation.projection->>'active_attempt_id', "
                "(SELECT attempt FROM jsonb_array_elements(conversation.projection->'attempts') attempt "
                "WHERE attempt->>'attempt_id'=conversation.projection->>'active_attempt_id' LIMIT 1), "
                "(SELECT COALESCE(max(sequence),0) FROM research_conversation_turns WHERE conversation_id=conversation.conversation_id) "
                "FROM research_conversations conversation WHERE conversation_id=%s AND requested_by=%s AND scope_id=%s",
                [conversation_id, owner, self._scope_id])
            row = await cursor.fetchone()
            if row is None:
                raise ConversationNotFound("Conversation is unavailable in this owner/scope")
            revision, selected, active_id, active_payload, last_sequence = row
            context = ConversationContext.model_validate(selected)
            active = ConversationAttempt.model_validate(active_payload) if active_payload is not None else None
            activity = None
            agents: tuple[ObservedAgentActivity, ...] = ()
            if active is not None and active.session_id is not None and active.status is AttemptStatus.RUNNING:
                cursor = await connection.execute(
                    "SELECT state.public_state->'conversation_activity', state.public_state->'agent_activities' "
                    "FROM console_app.agent_session_public_states state JOIN research_agent_sessions session "
                    "ON session.session_id=state.session_id AND session.operator_id=state.operator_id "
                    "AND session.payload->>'session_digest'=state.session_digest "
                    "WHERE state.scope_id=%s AND state.operator_id=%s AND state.session_id=%s",
                    [self._scope_id, owner, active.session_id])
                observed = await cursor.fetchone()
                if observed is not None and observed[0] is not None:
                    activity = ConversationActivity.model_validate(observed[0])
                if observed is not None and observed[1]:
                    agents = tuple(sorted((ObservedAgentActivity.model_validate(item) for item in observed[1].values()),
                                          key=lambda item: item.observed_at, reverse=True))
            return ConversationView(conversation_id=conversation_id, revision=revision, context=context,
                snapshot=PublicSnapshot(revision=revision, active_attempt_id=active_id,
                    attempt_status=active.status if active is not None else None,
                    selected=context, last_turn_sequence=last_sequence), active_attempt=active,
                activity=activity, agent_activities=agents)

    async def receipts(self, working_id: str, owner: str, after: int, limit: int) -> ComponentReceiptPage:
        """Authorize the root, then load at most one bounded immutable receipt page."""
        rows = await self._component_page(working_id, owner, after, limit, attempts=False)
        items = tuple(ComponentDecisionReceipt.model_validate(row[0]) for row in rows[:limit])
        return ComponentReceiptPage(items=items,
            next_after_revision=items[-1].revision if len(rows) > limit else None)

    async def attempts(self, working_id: str, owner: str, after: int, limit: int) -> ComponentAttemptPage:
        """Read bounded reservation membership with live observed attempt outcomes."""
        rows = await self._component_page(working_id, owner, after, limit, attempts=True)
        items = tuple(AuthoringReservation.model_validate(row[0]) for row in rows[:limit])
        return ComponentAttemptPage(items=items,
            next_after_revision=items[-1].revision if len(rows) > limit else None)

    async def _component_page(self, working_id: str, owner: str, after: int, limit: int, *, attempts: bool) -> list:
        table = "research_component_authoring_attempts" if attempts else "research_component_decision_receipts"
        async with self._database.transaction(repeatable_read=True) as connection:
            row = await (await connection.execute(
                "SELECT 1 FROM research_component_working WHERE working_id=%s AND requested_by=%s AND scope_id=%s",
                [working_id, owner, self._scope_id])).fetchone()
            if row is None:
                raise ComponentDecisionNotFound("Component working state is unavailable in this owner/scope")
            cursor = await connection.execute(
                f"SELECT payload FROM {table} WHERE working_id=%s AND revision>%s ORDER BY revision LIMIT %s",
                [working_id, after, limit + 1])
            return await cursor.fetchall()

    async def history(self, conversation_id: str, owner: str, after: int, limit: int) -> ConversationHistoryPage:
        """Read only the authorized public turn page and its actual dispatch projections."""
        async with self._database.transaction(repeatable_read=True) as connection:
            found = await (await connection.execute(
                "SELECT 1 FROM research_conversations WHERE conversation_id=%s AND requested_by=%s AND scope_id=%s",
                [conversation_id, owner, self._scope_id])).fetchone()
            if found is None:
                raise ConversationNotFound("Conversation is unavailable in this owner/scope")
            cursor = await connection.execute(
                "SELECT turns.payload, (SELECT dispatch FROM jsonb_array_elements(conversations.projection->'dispatches') dispatch "
                "WHERE dispatch->>'turn_id'=turns.turn_id LIMIT 1), "
                "CASE WHEN turns.payload->>'role'='human' OR turns.payload->'question' IS NULL "
                "OR turns.payload->'question'='null'::jsonb THEN NULL "
                "WHEN EXISTS (SELECT 1 FROM research_conversation_turns answers "
                "WHERE answers.conversation_id=turns.conversation_id AND answers.sequence>turns.sequence "
                "AND answers.payload->>'role'='human' AND answers.payload->>'intent'='answer' "
                "AND answers.payload->'question'=turns.payload->'question' "
                "AND answers.payload->'context'->'selected_ref' IS NOT DISTINCT FROM "
                "turns.payload->'context'->'selected_ref') THEN 'answered' "
                "WHEN conversations.projection->'context'->'selected_ref' IS DISTINCT FROM "
                "turns.payload->'context'->'selected_ref' THEN 'stale' ELSE 'open' END, "
                "(SELECT entry->>'status' FROM jsonb_array_elements(conversations.projection->'attempts') "
                "WITH ORDINALITY AS attempts(entry, ordinal) WHERE entry->>'turn_id'=turns.turn_id "
                "ORDER BY ordinal DESC LIMIT 1) "
                "FROM research_conversation_turns turns JOIN research_conversations conversations USING(conversation_id) "
                "WHERE turns.conversation_id=%s AND turns.sequence>%s ORDER BY turns.sequence LIMIT %s",
                [conversation_id, after, limit + 1])
            rows = await cursor.fetchall()
            items = tuple(ConversationHistoryItem(turn=PublicTurn.model_validate(row[0]),
                dispatch=TurnDispatch.model_validate(row[1]) if row[1] is not None else None,
                question_status=row[2], attempt_status=row[3]) for row in rows[:limit])
            return ConversationHistoryPage(items=items,
                next_after_sequence=items[-1].turn.sequence if len(rows) > limit else None)

    async def execute(self, owner: str, operation: Callable[[ResearchAuthoringSession], T]) -> T:
        """Commit the complete domain operation before returning an acknowledgement.

        Any exception, including cancellation after thread drain, rolls back the
        shared transaction. A lost response after commit is recovered by the
        canonical operation key. There is no automatic request retry here.
        """
        try:
            async with self._database.command_transaction() as connection:
                cursor = await connection.execute(
                    "SELECT to_regclass('research_artifacts'), to_regclass('research_component_working'), "
                    "to_regclass('research_component_decision_receipts'), to_regclass('research_component_authoring_attempts'), "
                    "to_regclass('research_conversations'), to_regclass('research_conversation_turns'), "
                    "to_regclass('research_conversation_receipts')"
                )
                relations = await cursor.fetchone()
                if any(value is None for value in (relations.values() if isinstance(relations, Mapping) else relations)):
                    raise ResearchAuthoringStorageUnavailable("Install canonical Research authoring and conversation storage explicitly")
                original_rows = connection.row_factory
                connection.row_factory = dict_row
                try:
                    def apply() -> T:
                        bridge = SynchronousConnectionBridge(connection)
                        artifacts = PostgresResearchArtifactStore.from_connection(bridge)
                        evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=self._scope_id, actor=owner)
                        decisions = ComponentDecisionService(PostgresComponentDecisionStore(bridge), artifacts,
                            requested_by=owner, scope_id=self._scope_id, actor=owner,
                            evidence=evidence, is_human=is_human_operator_principal)
                        conversations = ConversationService(PostgresConversationStore(bridge),
                            requested_by=owner, scope_id=self._scope_id,
                            validate_context=lambda context: validate_turn_context(
                                bridge, artifacts, context, owner=owner, scope=self._scope_id))
                        try:
                            return operation(ResearchAuthoringSession(
                                ComponentServices(artifacts, requested_by=owner, scope_id=self._scope_id, actor=owner,
                                    evidence=configured_component_evidence(self._component_corpus_path,
                                        PostgresKnowledgeStore.from_connection(bridge), requested_by=owner, scope_id=self._scope_id)),
                                decisions, conversations))
                        finally:
                            artifacts.close()

                    return await run_transaction_service(apply)
                finally:
                    connection.row_factory = original_rows
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, errors.SerializationFailure):
                raise ResearchAuthoringConflict("Research state changed concurrently; refresh or retry the exact command") from exc
            if isinstance(exc.__cause__, (errors.UndefinedTable, errors.UndefinedColumn)):
                raise ResearchAuthoringStorageUnavailable("Canonical authoring storage is missing or incompatible") from exc
            raise
