"""Atomic working revisions, human receipts and authoring outcomes in Postgres.

One locked root row serializes commands. Receipts are insert-only; attempts may
gain actual terminal evidence without rewriting their reserved source or pins.
Schema installation is explicit and construction never performs DDL.
"""

from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from trader_research.governance.orchestration.component_decisions import (
    AuthoringReservation, ComponentDecisionConflict, ComponentDecisionNotFound,
    ComponentDecisionReceipt, ComponentMutation, ComponentWorkingState, validate_component_transition,
)


COMPONENT_DECISION_SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS research_component_working (
        working_id TEXT PRIMARY KEY,
        scope_id TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        revision BIGINT NOT NULL CHECK (revision >= 0),
        projection JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS research_component_decision_receipts (
        receipt_id TEXT PRIMARY KEY,
        working_id TEXT NOT NULL REFERENCES research_component_working(working_id),
        revision BIGINT NOT NULL CHECK (revision > 0),
        operation_key TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL,
        recorded_txid BIGINT NOT NULL DEFAULT txid_current(),
        payload JSONB NOT NULL,
        UNIQUE (working_id, operation_key),
        UNIQUE (working_id, revision)
    )""",
    """CREATE TABLE IF NOT EXISTS research_component_authoring_attempts (
        reservation_id TEXT PRIMARY KEY,
        working_id TEXT NOT NULL REFERENCES research_component_working(working_id),
        revision BIGINT NOT NULL CHECK (revision > 0),
        operation_key TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL,
        recorded_txid BIGINT NOT NULL DEFAULT txid_current(),
        payload JSONB NOT NULL,
        UNIQUE (working_id, operation_key),
        UNIQUE (working_id, revision)
    )""",
    """CREATE INDEX IF NOT EXISTS research_component_working_owner
        ON research_component_working (scope_id, requested_by, working_id)""",
    """CREATE OR REPLACE FUNCTION protect_component_decision_receipt() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'immutable component decision receipt cannot be changed';
        END;
        $$""",
    """CREATE OR REPLACE TRIGGER component_decision_receipt_immutable_guard
        BEFORE UPDATE OR DELETE ON research_component_decision_receipts
        FOR EACH ROW EXECUTE FUNCTION protect_component_decision_receipt()""",
)


class PostgresComponentDecisionStore:
    """Atomic adapter over a caller-owned psycopg connection.

    Connections use autocommit outside explicit transactions. Separate callers
    use separate connections. Only the trusted application service receives this
    adapter; it is not a direct agent or HTTP mutation surface.
    """

    def __init__(self, connection: Any) -> None:
        """Bind the connection without schema changes or execution recovery."""
        self._connection = connection

    def ensure_schema(self) -> None:
        """Install the sole current operational schema during explicit setup."""
        with self._connection.transaction():
            for statement in COMPONENT_DECISION_SCHEMA_STATEMENTS:
                self._connection.execute(statement)

    def create(self, state: ComponentWorkingState) -> ComponentWorkingState:
        """Create an empty lineage once; reopening never resets its working revision."""
        if state.revision or state.receipts or state.attempts or state.definition_ref != state.initial_definition_ref:
            raise ComponentDecisionConflict("create requires an empty exact working root")
        with self._connection.transaction():
            self._connection.execute(
                "INSERT INTO research_component_working (working_id, scope_id, requested_by, revision, projection) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (working_id) DO NOTHING",
                [state.working_id, state.scope_id, state.requested_by, state.revision, Jsonb(_projection(state))],
            )
            current = self._load(state.working_id)
            if (current.requested_by, current.scope_id, current.initial_definition_ref) != (
                state.requested_by, state.scope_id, state.initial_definition_ref
            ):
                raise ComponentDecisionConflict("working root belongs to another owner or definition")
            return current

    def load(self, working_id: str) -> ComponentWorkingState:
        """Read a consistent working projection and its append-only decision history."""
        with self._connection.transaction():
            return self._load(working_id)

    def mutate(self, working_id: str, mutation: ComponentMutation) -> ComponentWorkingState:
        """Commit receipt, budget reservation and revision as one locked transaction."""
        with self._connection.transaction():
            previous = self._load(working_id)
            proposed = mutation(previous)
            validate_component_transition(previous, proposed)
            if proposed == previous:
                return previous
            for receipt in proposed.receipts[len(previous.receipts):]:
                self._connection.execute(
                    "INSERT INTO research_component_decision_receipts "
                    "(receipt_id,working_id,revision,operation_key,created_at,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                    [receipt.receipt_id, working_id, receipt.revision, receipt.command.operation_key,
                     receipt.created_at, Jsonb(receipt.model_dump(mode="json"))],
                )
            for index, attempt in enumerate(proposed.attempts):
                if index >= len(previous.attempts):
                    self._connection.execute(
                        "INSERT INTO research_component_authoring_attempts "
                        "(reservation_id,working_id,revision,operation_key,created_at,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                        [attempt.reservation_id, working_id, attempt.revision, attempt.operation_key,
                         attempt.created_at, Jsonb(attempt.model_dump(mode="json"))],
                    )
                elif attempt != previous.attempts[index]:
                    self._connection.execute(
                        "UPDATE research_component_authoring_attempts SET payload=%s WHERE reservation_id=%s AND working_id=%s",
                        [Jsonb(attempt.model_dump(mode="json")), attempt.reservation_id, working_id],
                    )
            self._connection.execute(
                "UPDATE research_component_working SET revision=%s, projection=%s WHERE working_id=%s",
                [proposed.revision, Jsonb(_projection(proposed)), working_id],
            )
            return proposed

    def _load(self, working_id: str) -> ComponentWorkingState:
        with self._connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT working_id, scope_id, requested_by, revision, projection "
                "FROM research_component_working WHERE working_id=%s FOR UPDATE", [working_id],
            ).fetchone()
            if row is None:
                raise ComponentDecisionNotFound("component working state not found")
            receipts = cursor.execute(
                "SELECT payload FROM research_component_decision_receipts WHERE working_id=%s ORDER BY revision",
                [working_id],
            ).fetchall()
            attempts = cursor.execute(
                "SELECT payload FROM research_component_authoring_attempts WHERE working_id=%s ORDER BY revision",
                [working_id],
            ).fetchall()
        state = ComponentWorkingState.model_validate({
            **row["projection"],
            "receipts": tuple(ComponentDecisionReceipt.model_validate(item["payload"]) for item in receipts),
            "attempts": tuple(AuthoringReservation.model_validate(item["payload"]) for item in attempts),
        })
        if any(getattr(state, key) != row[key] for key in ("working_id", "scope_id", "requested_by", "revision")):
            raise ComponentDecisionConflict("stored working projection disagrees with canonical identity")
        return state


def _projection(state: ComponentWorkingState) -> dict:
    return state.model_dump(mode="json", exclude={"receipts", "attempts"})
