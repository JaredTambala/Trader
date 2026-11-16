"""Conversation storage adapters and exact canonical context resolution.

Production composition uses the Postgres adapter. The lock and append checks
match its atomic mutation contract; this adapter deliberately offers no restart
durability and no execution machinery.
"""

from threading import RLock

from trader_research.foundation import ResearchArtifactNotFound, ResearchArtifactStore, json_payload_hash
from trader_research.foundation.artifacts import parse_research_artifact_uri
from trader_research.governance.artifacts import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.governance.agentic.conversation import (
    ConversationContext,
    ConversationConflict,
    ConversationMutation,
    ConversationNotFound,
    PublicConversation,
    PublicTurn,
    validate_conversation_transition,
)


def validate_component_conversation_context(
    artifacts: ResearchArtifactStore, context: ConversationContext, *, requested_by: str, scope_id: str,
) -> None:
    """Resolve every selected or cited component ref under the trusted owner.

    Args:
        artifacts: Actual canonical artifact store supplied by host composition.
        context: Already normalized exact public selection and evidence pins.
        requested_by: Authenticated owner, never a model-supplied argument.
        scope_id: Server-configured research scope.

    Raises:
        ResearchArtifactNotFound: Evidence is absent or outside the owner/scope.
        ValueError: A type, domain owner or complete content pin is incompatible.
    """
    supported = {"component_definition", "component_formal_report", "component_reference_cases",
                 "implementation_version", "implementation_validation_report"}
    references = (*context.evidence_refs, *((context.selected_ref,) if context.selected_ref else ()))
    for reference in references:
        if reference.artifact_type not in supported:
            raise ValueError("This authoring conversation requires scoped reusable-component evidence")
        kind, identity = parse_research_artifact_uri(reference.uri)
        record = artifacts.load_artifact_record(kind, identity)
        if (record.requested_by != requested_by or record.metadata.get("scope_id") != scope_id
                or record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[kind]):
            raise ResearchArtifactNotFound("Selected research evidence is unavailable in this owner/scope")
        digest = json_payload_hash(record.payload)
        if record.source_hash != digest or reference.metadata["payload_sha256"] != digest:
            raise ValueError("Selected research evidence differs from its exact content pin")


class InMemoryConversationStore:
    """Hold immutable public values behind one process-local transaction lock."""

    def __init__(self) -> None:
        """Create an empty store without external effects."""
        self._states: dict[str, PublicConversation] = {}
        self._lock = RLock()

    def create(self, conversation: PublicConversation) -> PublicConversation:
        """Insert a new empty identity or return an existing matching owner."""
        if conversation.revision or conversation.turns or conversation.attempts:
            raise ConversationConflict("create requires an empty conversation")
        with self._lock:
            existing = self._states.setdefault(
                conversation.conversation_id, conversation
            )
            if (existing.scope_id, existing.requested_by) != (
                conversation.scope_id,
                conversation.requested_by,
            ):
                raise ConversationConflict(
                    "conversation identity belongs to another owner"
                )
            return existing

    def load(self, conversation_id: str) -> PublicConversation:
        """Read the latest immutable projection or fail explicitly."""
        with self._lock:
            try:
                return self._states[conversation_id]
            except KeyError as exc:
                raise ConversationNotFound("conversation not found") from exc

    def mutate(
        self, conversation_id: str, mutation: ConversationMutation
    ) -> PublicConversation:
        """Commit one append-only mutation with the same serialization as Postgres."""
        with self._lock:
            previous = self.load(conversation_id)
            proposed = mutation(previous)
            validate_conversation_transition(previous, proposed)
            self._states[conversation_id] = proposed
            return proposed

    def owner(self, conversation_id: str) -> tuple[str, str]:
        """Read immutable ownership without materializing history."""
        state = self.load(conversation_id)
        return state.scope_id, state.requested_by

    def history(
        self, conversation_id: str, after_sequence: int, limit: int
    ) -> tuple[PublicTurn, ...]:
        """Read an ordered sequence page; service validates its public bounds."""
        return self.load(conversation_id).turns[after_sequence : after_sequence + limit]
