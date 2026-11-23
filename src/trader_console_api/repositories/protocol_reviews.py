"""Atomic canonical protocol persistence and Console human decision receipts."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from trader_research.foundation import InMemoryResearchArtifactStore, ResearchArtifactRecord
from trader_research.governance.orchestration.proposals import ExperimentProtocolProposal
from trader_research.governance.orchestration.protocols import ExperimentProtocol
from trader_research.governance.orchestration.services import revalidate_experiment_protocol_inputs
from trader_research.governance.orchestration.session_lineage import session_lineage_metadata

from ..protocol_review_contracts import ProtocolDecisionReceipt
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .protocol_reviews_schema import CATALOG_SQL, COLUMNS, ProtocolReviewStorageUnavailable
from .resources import _row_dicts


class ProtocolReviewNotFound(RuntimeError):
    """The exact proposal is absent from this database."""


class ProtocolReviewConflict(RuntimeError):
    """The immutable proposal decision or requested evidence no longer matches."""


@dataclass(frozen=True)
class RetainedProtocolDecision:
    """Persisted request identity and public receipt used for exact replay."""

    request_digest: str
    idempotency_key: str
    receipt: ProtocolDecisionReceipt


class ProtocolReviewSession:
    """One repeatable database snapshot for prospective evidence and decisions."""

    def __init__(self, connection: Any, scope_id: str) -> None:
        """Bind trusted database connection and scope to all ledger writes."""
        self._connection = connection
        self._scope_id = scope_id

    async def require_storage(self) -> None:
        """Fail closed unless the explicit ledger has the expected shape."""
        cursor = await self._connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise ProtocolReviewStorageUnavailable("Install Console protocol decision storage explicitly")

    async def artifact(self, kind: str, identity: str) -> ResearchArtifactRecord:
        """Read one canonical record without expanding references into public output."""
        cursor = await self._connection.execute(
            "SELECT * FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s",
            [kind, identity],
        )
        rows = _row_dicts(cursor, await cursor.fetchall())
        if not rows:
            raise ProtocolReviewNotFound("Canonical proposal or referenced evidence is missing")
        row = rows[0]
        return ResearchArtifactRecord(
            artifact_type=row["artifact_type"], artifact_id=row["artifact_id"],
            domain_owner=row["domain_owner"], producer_tool=row["producer_tool"],
            requested_by=row["requested_by"], actor=row["actor"], status=row["status"],
            schema_version=row["schema_version"], source_hash=row["source_hash"],
            metadata=row["metadata"], payload=row["payload"],
        )

    async def validate_inputs(self, proposal: ExperimentProtocolProposal) -> None:
        """Delegate canonical input and session validation to Research ownership."""
        store = InMemoryResearchArtifactStore()
        references = (*proposal.input_refs, *((proposal.protocol.session_ref,) if proposal.protocol.session_ref else ()))
        for reference in references:
            record = await self.artifact(reference.artifact_type, reference.artifact_id)
            if record.schema_version != "1":
                raise ProtocolReviewConflict("Canonical evidence schema is incompatible")
            store.save_artifact(
                artifact_type=record.artifact_type, artifact_id=record.artifact_id,
                domain_owner=record.domain_owner, producer_tool=record.producer_tool,
                payload=record.payload, requested_by=record.requested_by, actor=record.actor,
                status=record.status,
                source_hash=record.source_hash, metadata=record.metadata,
            )
        revalidate_experiment_protocol_inputs(proposal, artifact_store=store)

    async def has_protocol(self, protocol_id: str) -> bool:
        """Detect prior canonical decisions outside this Console receipt ledger."""
        cursor = await self._connection.execute(
            "SELECT 1 FROM research_artifacts WHERE artifact_type = 'experiment_protocol' AND artifact_id = %s",
            [protocol_id],
        )
        return bool(await cursor.fetchall())

    async def decision(self, proposal_id: str, key: str | None = None) -> RetainedProtocolDecision | None:
        """Read the immutable proposal decision or a colliding idempotency key."""
        cursor = await self._connection.execute(
            "SELECT request_digest, idempotency_key, payload FROM console_app.protocol_decisions "
            "WHERE scope_id = %s AND (proposal_id = %s OR idempotency_key = %s)",
            [self._scope_id, proposal_id, key],
        )
        rows = _row_dicts(cursor, await cursor.fetchall())
        if len(rows) > 1:
            raise ProtocolReviewConflict("Idempotency key belongs to another proposal decision")
        if not rows:
            return None
        row = rows[0]
        return RetainedProtocolDecision(row["request_digest"], row["idempotency_key"],
                                        ProtocolDecisionReceipt.model_validate(row["payload"]))

    async def save(self, receipt: ProtocolDecisionReceipt, *, request_digest: str,
                   idempotency_key: str, protocol: ExperimentProtocol | None) -> None:
        """Atomically retain the human receipt and optional canonical decided protocol."""
        if protocol is not None:
            cursor = await self._connection.execute(
                "SELECT payload FROM research_artifacts WHERE artifact_type = 'experiment_protocol' AND artifact_id = %s",
                [protocol.protocol_id],
            )
            rows = _row_dicts(cursor, await cursor.fetchall())
            if rows and rows[0]["payload"] != protocol.to_dict():
                raise ProtocolReviewConflict("Protocol already has a different canonical decision")
            if not rows:
                await self._connection.execute(
                    "INSERT INTO research_artifacts (artifact_type, artifact_id, domain_owner, producer_tool, "
                    "requested_by, actor, status, schema_version, metadata, payload) "
                    "VALUES ('experiment_protocol', %s, 'Experiments', 'console_decide_experiment_protocol', "
                    "%s, %s, %s, '1', %s, %s)",
                    [protocol.protocol_id, protocol.requested_by, receipt.operator_id, protocol.status.value,
                     Jsonb(session_lineage_metadata(protocol.session_ref)), Jsonb(protocol.to_dict())],
                )
            await self._connection.execute(
                "INSERT INTO research_experiment_protocols "
                "(protocol_id, objective_id, status, requested_by, proposed_by, payload) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (protocol_id) DO NOTHING",
                [protocol.protocol_id, protocol.objective_id, protocol.status.value,
                 protocol.requested_by, protocol.proposed_by, Jsonb(protocol.to_dict())],
            )
        await self._connection.execute(
            "INSERT INTO console_app.protocol_decisions "
            "(scope_id, proposal_id, decision_id, idempotency_key, request_digest, payload) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [self._scope_id, receipt.proposal_id, receipt.decision_id, idempotency_key,
             request_digest, Jsonb(receipt.model_dump(mode="json"))],
        )


class ProtocolReviewRepository:
    """Separate explicit command transactions from repeatable read-only inspection."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind the configured database and immutable Console scope."""
        self._database = database
        self._scope_id = scope_id

    @asynccontextmanager
    async def session(self, *, write: bool = False) -> AsyncIterator[ProtocolReviewSession]:
        """Yield one atomic snapshot and translate concurrent immutable-write conflicts."""
        transaction = self._database.command_transaction() if write else self._database.transaction(repeatable_read=True)
        try:
            async with transaction as connection:
                yield ProtocolReviewSession(connection, self._scope_id)
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise ProtocolReviewConflict("Concurrent decision changed; reopen or replay the exact request") from exc
            raise
