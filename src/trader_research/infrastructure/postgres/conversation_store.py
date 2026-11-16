"""Persist continuing conversations separately from research artifacts/checkpoints.

One locked projection row serializes each conversation. Public turns and command
receipts have separate append-only rows, committed in that same transaction.
Loading or reconnecting never invokes an executor. Schema installation is an
explicit deployment operation; normal construction performs no DDL.
"""

from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from trader_research.governance.agentic.conversation import (
    ConversationConflict,
    ConversationMutation,
    ConversationNotFound,
    PublicConversation,
    PublicTurn,
    validate_conversation_transition,
)


CONVERSATION_SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS research_conversations (
        conversation_id TEXT PRIMARY KEY,
        scope_id TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        revision BIGINT NOT NULL CHECK (revision >= 0),
        projection JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS research_conversation_turns (
        conversation_id TEXT NOT NULL REFERENCES research_conversations(conversation_id),
        sequence BIGINT NOT NULL CHECK (sequence > 0),
        turn_id TEXT NOT NULL UNIQUE,
        payload JSONB NOT NULL,
        PRIMARY KEY (conversation_id, sequence)
    )""",
    """CREATE TABLE IF NOT EXISTS research_conversation_receipts (
        conversation_id TEXT NOT NULL REFERENCES research_conversations(conversation_id),
        operation_key TEXT NOT NULL,
        turn_id TEXT NOT NULL REFERENCES research_conversation_turns(turn_id),
        payload JSONB NOT NULL,
        PRIMARY KEY (conversation_id, operation_key)
    )""",
)


class PostgresConversationStore:
    """Atomic adapter over a caller-owned psycopg connection.

    The connection should use autocommit outside explicit transaction scopes.
    Separate workers use separate connections. Ownership checks are application
    policy; this adapter is not exposed directly to untrusted clients.
    """

    def __init__(self, connection: Any) -> None:
        """Bind the connection without schema changes or execution recovery."""
        self._connection = connection

    def ensure_schema(self) -> None:
        """Install the operational tables during explicit deployment/setup."""
        with self._connection.transaction():
            for statement in CONVERSATION_SCHEMA_STATEMENTS:
                self._connection.execute(statement)

    def create(self, conversation: PublicConversation) -> PublicConversation:
        """Idempotently create an empty identity; never replace existing history."""
        if conversation.revision or conversation.turns or conversation.attempts:
            raise ConversationConflict("create requires an empty conversation")
        with self._connection.transaction():
            self._connection.execute(
                "INSERT INTO research_conversations "
                "(conversation_id, scope_id, requested_by, revision, projection) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (conversation_id) DO NOTHING",
                [
                    conversation.conversation_id,
                    conversation.scope_id,
                    conversation.requested_by,
                    conversation.revision,
                    Jsonb(_projection(conversation)),
                ],
            )
            current = self._load(conversation.conversation_id, lock=True)
            if (current.scope_id, current.requested_by) != (
                conversation.scope_id,
                conversation.requested_by,
            ):
                raise ConversationConflict(
                    "conversation identity belongs to another owner"
                )
            return current

    def load(self, conversation_id: str) -> PublicConversation:
        """Reload a consistent projection and history, including reserved attempts."""
        with self._connection.transaction():
            return self._load(conversation_id, lock=True)

    def mutate(
        self, conversation_id: str, mutation: ConversationMutation
    ) -> PublicConversation:
        """Serialize one revision check, public append and receipt atomically."""
        with self._connection.transaction():
            previous = self._load(conversation_id, lock=True)
            proposed = mutation(previous)
            validate_conversation_transition(previous, proposed)
            if proposed == previous:
                return previous
            for turn in proposed.turns[len(previous.turns) :]:
                self._connection.execute(
                    "INSERT INTO research_conversation_turns (conversation_id, sequence, turn_id, payload) "
                    "VALUES (%s, %s, %s, %s)",
                    [
                        conversation_id,
                        turn.sequence,
                        turn.turn_id,
                        Jsonb(turn.model_dump(mode="json")),
                    ],
                )
            for receipt in proposed.receipts[len(previous.receipts) :]:
                self._connection.execute(
                    "INSERT INTO research_conversation_receipts (conversation_id, operation_key, turn_id, payload) "
                    "VALUES (%s, %s, %s, %s)",
                    [
                        conversation_id,
                        receipt.operation_key,
                        receipt.turn_id,
                        Jsonb(receipt.model_dump(mode="json")),
                    ],
                )
            self._connection.execute(
                "UPDATE research_conversations SET revision = %s, projection = %s WHERE conversation_id = %s",
                [proposed.revision, Jsonb(_projection(proposed)), conversation_id],
            )
            return proposed

    def history(
        self, conversation_id: str, after_sequence: int, limit: int
    ) -> tuple[PublicTurn, ...]:
        """Return ordered rows using the sequence index and a bounded SQL page."""
        with self._connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                "SELECT payload FROM research_conversation_turns "
                "WHERE conversation_id = %s AND sequence > %s ORDER BY sequence LIMIT %s",
                [conversation_id, after_sequence, limit],
            ).fetchall()
        return tuple(PublicTurn.model_validate(row["payload"]) for row in rows)

    def owner(self, conversation_id: str) -> tuple[str, str]:
        """Read immutable scope/requester for bounded history authorization."""
        with self._connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT scope_id, requested_by FROM research_conversations WHERE conversation_id = %s",
                [conversation_id],
            ).fetchone()
        if row is None:
            raise ConversationNotFound("conversation not found")
        return row["scope_id"], row["requested_by"]

    def _load(self, conversation_id: str, *, lock: bool) -> PublicConversation:
        with self._connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT projection FROM research_conversations WHERE conversation_id = %s"
                + (" FOR UPDATE" if lock else ""),
                [conversation_id],
            ).fetchone()
            if row is None:
                raise ConversationNotFound("conversation not found")
            turns = cursor.execute(
                "SELECT payload FROM research_conversation_turns WHERE conversation_id = %s ORDER BY sequence",
                [conversation_id],
            ).fetchall()
            receipts = cursor.execute(
                "SELECT payload FROM research_conversation_receipts WHERE conversation_id = %s "
                "ORDER BY (payload->>'revision')::BIGINT",
                [conversation_id],
            ).fetchall()
        return PublicConversation.model_validate(
            {
                **row["projection"],
                "turns": [item["payload"] for item in turns],
                "receipts": [item["payload"] for item in receipts],
            }
        )


def _projection(conversation: PublicConversation) -> dict:
    return conversation.model_dump(mode="json", exclude={"turns", "receipts"})
