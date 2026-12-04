"""Read pending conversation identities without creating another execution queue."""

from psycopg import Connection
from psycopg.rows import DictRow, TupleRow, dict_row


class ConversationWorkRepository:
    """Bound discovery to one trusted human owner and configured Console scope."""

    def __init__(self, connection: Connection[DictRow] | Connection[TupleRow], *, requested_by: str, scope_id: str) -> None:
        """Borrow a host-owned connection; normal construction performs no DDL."""
        self.connection = connection
        self.requested_by = requested_by
        self.scope_id = scope_id

    def pending(self, *, after: str = "", limit: int = 100, held: tuple[str, ...] = ()) -> tuple[str, ...]:
        """Read a keyset page of dispatchable work, recoverable attempts or explanations.

        Discovery does not claim work. The existing conversation reservation and
        session writer arbitrate concurrent hosts. Ambiguous candidates require
        the worker's exact terminal-evidence proof before any further tool/model
        call; an explanation of their retained state remains available.
        """
        if not 1 <= limit <= 100:
            raise ValueError("conversation discovery limit must be between 1 and 100")
        with self.connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute("""
                SELECT c.conversation_id FROM research_conversations c
                WHERE c.requested_by = %s AND c.scope_id = %s AND c.conversation_id > %s
                  AND NOT (c.conversation_id = ANY(%s::text[]))
                  AND (
                    (c.projection->>'active_attempt_id' IS NULL AND EXISTS (
                        SELECT 1 FROM jsonb_array_elements(c.projection->'dispatches') d
                        WHERE d->>'status' IN ('ready', 'queued')))
                    OR EXISTS (
                        SELECT 1 FROM jsonb_array_elements(c.projection->'attempts') a
                        WHERE a->>'attempt_id' = c.projection->>'active_attempt_id'
                          AND a->>'status' IN ('reserved', 'running', 'ambiguous'))
                    OR EXISTS (
                        SELECT 1 FROM research_conversation_turns t
                        WHERE t.conversation_id = c.conversation_id AND t.payload->>'intent' = 'explain'
                          AND t.payload->>'role' = 'human' AND NOT EXISTS (
                            SELECT 1 FROM research_conversation_turns r
                            WHERE r.conversation_id = c.conversation_id
                              AND r.payload->>'in_reply_to_turn_id' = t.turn_id
                              AND r.payload->>'role' <> 'human'))
                  ) ORDER BY c.conversation_id LIMIT %s
                """, [self.requested_by, self.scope_id, after, list(held), limit]).fetchall()
        return tuple(row["conversation_id"] for row in rows)
