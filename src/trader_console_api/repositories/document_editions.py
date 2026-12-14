"""Resolve a turn's complete set of saved PDF editions from the private journal."""

from __future__ import annotations

from typing import Any

from psycopg import Connection

from trader_research.governance.agentic import ConversationContext, ConversationNotFound
from trader_research.infrastructure import validate_component_conversation_context
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.knowledge.component_evidence import ComponentSourcePin

from .research_authoring_bridge import SynchronousConnectionBridge


def resolve_editions(
    connection: Connection[dict[str, Any]] | SynchronousConnectionBridge,
    context: ConversationContext, *, owner: str, scope: str,
) -> tuple[ComponentSourcePin, ...]:
    """Bind all selected file hashes to their owner's immutable indexed generations.

    Do not filter by current edition. Replacement retires a discovery entry, not
    an earlier citation or an explicit follow-up on that edition.
    """
    if not context.document_editions:
        return ()
    requested = [edition.source_id for edition in context.document_editions]
    rows = connection.execute(
        """SELECT source_id, content_sha256, generation_sha256
           FROM console_app.source_attachments
           WHERE owner_id = %s AND scope_id = %s AND status = 'indexed'
             AND source_id = ANY(%s)""",
        (owner, scope, requested),
    ).fetchall()
    grants = {(row["source_id"], row["content_sha256"]): row["generation_sha256"] for row in rows}
    pins = []
    for edition in context.document_editions:
        generation = grants.get((edition.source_id, edition.content_sha256))
        if not generation:
            raise ConversationNotFound("A selected PDF edition is unavailable in this research scope.")
        pins.append(ComponentSourcePin(edition.source_id, edition.content_sha256, generation))
    return tuple(pins)


def validate_turn_context(
    connection: Connection[dict[str, Any]] | SynchronousConnectionBridge,
    artifacts: PostgresResearchArtifactStore, context: ConversationContext, *, owner: str, scope: str,
) -> None:
    """Resolve both canonical artifacts and document grants in the caller's transaction."""
    validate_component_conversation_context(artifacts, context, requested_by=owner, scope_id=scope)
    resolve_editions(connection, context, owner=owner, scope=scope)
