"""Atomic qualification receipts, bounded stored-input reads and Data evidence retention."""

from collections.abc import AsyncIterator
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from trader.market_data.equity.sessions import ExchangeCalendar, NEW_YORK
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord
from trader_research.foundation import DATA_DOMAIN_OWNER, InMemoryResearchArtifactStore, json_payload_hash
from trader_research.infrastructure.postgres.projections import default_projection_registry

from ..data_qualification_contracts import (
    DataQualificationRequest, DataQualificationResponse, FrozenEquitySnapshot, FrozenEquitySnapshotsResponse,
)
from ..data_scope_contracts import SavedDataScope, SavedDataScopeCreate
from .database import ConsoleDatabase
from ..contracts import ConsoleDatabaseUnavailable
from .data_qualifications_schema import CATALOG_SQL, COLUMNS, DataQualificationStorageUnavailable
from .saved_data_scopes import SavedDataScopeSession

MAX_QUALIFICATION_ROWS = 250_000
MAX_SOURCE_CAPTURE_ROWS = 1_000_000
SOURCE_CAPTURE_BATCH_ROWS = 10_000


class DataQualificationConflict(ValueError):
    """A replay, concurrent command or retained identity is inconsistent."""


class DataQualificationNotFound(ValueError):
    """The qualification does not exist for this exact owner and Console scope."""


class DataQualificationAuthorityError(ValueError):
    """An explicit authenticated human identity is required."""


def qualification_request_digest(request: DataQualificationRequest) -> str:
    """Bind normalized intent while preserving the existing unacknowledged request identity.

    The optional acknowledgement contributes to identity only when enabled; its
    default false value denotes the original supported qualification intent.
    """
    excluded = {"accept_extended_hours"} if not request.accept_extended_hours else set()
    return json_payload_hash(request.model_dump(mode="json", exclude=excluded))


class _ProjectionStatements:
    def __init__(self) -> None:
        self.items: list[tuple[str, Any]] = []

    def execute(self, query: str, parameters: Any) -> None:
        self.items.append((query, parameters))


def _capture_rows(payloads: list[tuple[int, dict[str, Any]]]) -> list[BarRecord]:
    """Detach one bounded database batch before validating the complete capture."""
    rows = []
    for _, payload in payloads:
        fields = dict(payload)
        fields["ts"] = datetime.fromisoformat(fields["ts"])
        rows.append(BarRecord(**fields))
    return rows


def _verified_capture(metadata: dict[str, Any], source: EquitySnapshotSource,
                      rows: list[BarRecord], count: int,
                      request: DataQualificationRequest) -> tuple[tuple[BarRecord, ...], EquitySnapshot]:
    """Validate and hash every retained observation away from the HTTP event loop."""
    if len(rows) != count:
        raise ValueError("Frozen capture row count differs from its retained metadata")
    snapshot = EquitySnapshot(source=source, timeframe=metadata["timeframe"],
        start=datetime.fromisoformat(metadata["start"]), end=datetime.fromisoformat(metadata["end"]), bars=tuple(rows))
    if snapshot.snapshot_id != request.equity_snapshot_id:
        raise ValueError("Frozen capture content differs from its retained identity")
    bars = tuple(row for row in snapshot.bars if row.symbol in request.symbols and request.start <= row.ts <= request.end)
    return bars, snapshot


class DataQualificationSession:
    """One repeatable evidence snapshot and atomic command transaction."""

    def __init__(self, connection: Any, scope_id: str, calendar: ExchangeCalendar | None) -> None:
        self.connection = connection
        self.scope_id = scope_id
        self.calendar = calendar
        self.scopes = SavedDataScopeSession(connection, scope_id)

    async def require_storage(self) -> None:
        """Fail before computation if either required Console table is absent."""
        cursor = await self.connection.execute(CATALOG_SQL)
        if dict(await cursor.fetchall()) != COLUMNS:
            raise DataQualificationStorageUnavailable("Install Console data qualification storage explicitly")
        await self.scopes.require_storage()

    async def receipt(self, owner: str, *, identity: UUID | None = None,
                      key: str | None = None) -> tuple[str, DataQualificationResponse] | None:
        """Read only the exact authenticated owner's retained command."""
        column, value = ("qualification_id", identity) if identity is not None else ("idempotency_key", key)
        cursor = await self.connection.execute(
            f"SELECT request_digest,payload FROM console_app.data_qualifications WHERE scope_id=%s AND owner=%s AND {column}=%s",
            [self.scope_id, owner, value],
        )
        row = await cursor.fetchone()
        return (row[0], DataQualificationResponse.model_validate(row[1])) if row else None

    async def lock(self, owner: str) -> None:
        """Refuse overlapping qualification commands instead of queuing unbounded work."""
        cursor = await self.connection.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,395))",
                                               [self.scope_id + ":" + owner])
        if not (await cursor.fetchone())[0]:
            raise DataQualificationConflict("Another qualification is running; reopen or retry this same request")

    async def inputs(self, request: DataQualificationRequest) -> tuple[tuple[BarRecord, ...], EquitySnapshot | None, ExchangeCalendar | None]:
        """Read a bounded exact window; never fetch providers or infer equity source facts."""
        if request.equity_snapshot_id:
            return await self._equity_inputs(request)
        table = "stock_bar_events" if request.asset_class == "stock" else "crypto_bar_events"
        cursor = await self.connection.execute(
            f"SELECT symbol,COALESCE(timeframe,'1Min'),ts,open,high,low,close,volume,trade_count,vwap,source FROM {table} "
            "WHERE symbol=ANY(%s) AND COALESCE(timeframe,'1Min')=%s AND ts>=%s AND ts<=%s "
            "AND (%s::text IS NULL OR source=%s) ORDER BY ts,symbol,source LIMIT %s",
            [list(request.symbols), request.timeframe, request.start, request.end,
             request.source, request.source, MAX_QUALIFICATION_ROWS + 1],
        )
        rows = tuple(BarRecord(*row) for row in await cursor.fetchall())
        self._bound(rows)
        if any(row.source != request.provider for row in rows):
            raise ValueError("Requested provider does not match the stored bar provenance")
        return rows, None, None

    @staticmethod
    def _bound(rows: tuple[BarRecord, ...]) -> None:
        if len(rows) > MAX_QUALIFICATION_ROWS:
            raise ValueError(f"Selection exceeds {MAX_QUALIFICATION_ROWS:,} bars; select a smaller cohort or UTC window")

    async def _equity_inputs(self, request: DataQualificationRequest) -> tuple[tuple[BarRecord, ...], EquitySnapshot, ExchangeCalendar]:
        cursor = await self.connection.execute(
            "SELECT metadata,row_count FROM equity_snapshot_manifests WHERE snapshot_id=%s", [request.equity_snapshot_id],
        )
        record = await cursor.fetchone()
        if record is None:
            raise ValueError("Selected frozen equity snapshot is unavailable")
        metadata, count = record
        if metadata.get("schema_version") != 1 or metadata.get("asset_class") != "stocks":
            raise ValueError("Unsupported frozen equity snapshot schema")
        if count > MAX_SOURCE_CAPTURE_ROWS:
            raise ValueError(f"Source capture exceeds {MAX_SOURCE_CAPTURE_ROWS:,} rows; retain a smaller source capture first")
        source = EquitySnapshotSource.from_dict(metadata["source"])
        if (source.provider != request.provider or request.source not in (None, source.provider)
                or metadata["timeframe"] != request.timeframe
                or request.start < datetime.fromisoformat(metadata["start"])
                or request.end > datetime.fromisoformat(metadata["end"])):
            raise ValueError("Selection provider/source/timeframe/window differs from the frozen capture")
        identities = tuple(pair for pair in source.security_ids if pair[0] in request.symbols)
        if {symbol for symbol, _ in identities} != set(request.symbols):
            raise ValueError("Selected symbols are outside the frozen cohort")
        if self.calendar is None and (request.timeframe == "1Min" or request.equity_policy is not None):
            raise DataQualificationStorageUnavailable("Configure a retained exchange calendar for frozen equity qualification")
        if self.calendar is None:
            rows = []
            last_ordinal = -1
            while True:
                remaining = MAX_SOURCE_CAPTURE_ROWS + 1 - len(rows)
                cursor = await self.connection.execute(
                    "SELECT ordinal,payload FROM equity_snapshot_bars WHERE snapshot_id=%s AND ordinal>%s "
                    "ORDER BY ordinal LIMIT %s", [request.equity_snapshot_id, last_ordinal, remaining])
                batch = await cursor.fetchall()
                if not batch:
                    break
                for ordinal, payload in batch:
                    last_ordinal = int(ordinal)
                    if payload.get("symbol") in request.symbols:
                        payload = dict(payload)
                        payload["ts"] = datetime.fromisoformat(payload["ts"])
                        rows.append(BarRecord(**payload))
                if len(batch) < remaining:
                    break
            selected = tuple(row for row in rows if request.start <= row.ts <= request.end)
            self._bound(selected)
            return selected, EquitySnapshot(source, metadata["timeframe"], datetime.fromisoformat(metadata["start"]), datetime.fromisoformat(metadata["end"]), tuple(rows)), None
        start_date = request.start.astimezone(NEW_YORK).date()
        end_date = request.end.astimezone(NEW_YORK).date()
        if start_date < self.calendar.start_date or end_date > self.calendar.end_date:
            raise ValueError("Selected window is outside the retained exchange calendar coverage")
        calendar = replace(self.calendar, start_date=start_date, end_date=end_date,
                           sessions=tuple(s for s in self.calendar.sessions if start_date <= s.session_date <= end_date))
        if request.equity_policy and len(calendar.sessions) * len(request.symbols) > 32:
            raise ValueError("Explicit equity eligibility supports at most 32 symbol/session assessments per command; select a smaller window")
        rows: list[BarRecord] = []
        last_ordinal = -1
        while True:
            remaining = MAX_SOURCE_CAPTURE_ROWS + 1 - len(rows)
            cursor = await self.connection.execute(
                "SELECT ordinal,payload FROM equity_snapshot_bars WHERE snapshot_id=%s AND ordinal>%s "
                "ORDER BY ordinal LIMIT %s",
                [request.equity_snapshot_id, last_ordinal, min(SOURCE_CAPTURE_BATCH_ROWS, remaining)],
            )
            payloads = await cursor.fetchall()
            if not payloads:
                break
            rows.extend(await asyncio.to_thread(_capture_rows, payloads))
            last_ordinal = payloads[-1][0]
            if len(rows) > MAX_SOURCE_CAPTURE_ROWS:
                raise ValueError(f"Source capture exceeds {MAX_SOURCE_CAPTURE_ROWS:,} rows; retain a smaller source capture first")
        bars, snapshot = await asyncio.to_thread(_verified_capture, metadata, source, rows, count, request)
        from ..equity_snapshot_replay import remember_verified_snapshot
        remember_verified_snapshot(snapshot)
        return bars, snapshot, calendar

    async def persist_artifacts(self, store: InMemoryResearchArtifactStore) -> None:
        """Insert canonical Data records and projections in the receipt's transaction."""
        for record in store.list_artifacts():
            cursor = await self.connection.execute("SELECT payload,metadata,domain_owner,status FROM research_artifacts "
                                                   "WHERE artifact_type=%s AND artifact_id=%s",
                                                   [record.artifact_type, record.artifact_id])
            prior = await cursor.fetchone()
            if prior:
                if prior != (dict(record.payload), dict(record.metadata), record.domain_owner, record.status):
                    raise DataQualificationConflict("Canonical Data artifact identity conflicts with retained content")
                continue
            await self.connection.execute(
                "INSERT INTO research_artifacts(artifact_type,artifact_id,domain_owner,producer_tool,requested_by,actor,status,"
                "schema_version,source_hash,metadata,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [record.artifact_type, record.artifact_id, record.domain_owner, record.producer_tool, record.requested_by,
                 record.actor, record.status, record.schema_version, record.source_hash, Jsonb(dict(record.metadata)), Jsonb(dict(record.payload))],
            )
            statements = _ProjectionStatements()
            default_projection_registry().write(statements, record, json_value=Jsonb)
            for query, parameters in statements.items:
                await self.connection.execute(query, parameters)

    async def save_scope(self, request: SavedDataScopeCreate) -> SavedDataScope:
        """Use the existing scope fingerprint contract without passing caller evidence IDs."""
        digest = json_payload_hash(request.model_dump(mode="json", exclude={"evidence_status", "evidence_reason", "created_by", "idempotency_key"}))
        return await self.scopes.create(request, fingerprint=digest)

    async def retain(self, request: DataQualificationRequest, response: DataQualificationResponse) -> None:
        """Keep one exact owner/idempotency request with its immutable produced evidence."""
        await self.connection.execute(
            "INSERT INTO console_app.data_qualifications(scope_id,owner,qualification_id,idempotency_key,request_digest,payload) "
            "VALUES(%s,%s,%s,%s,%s,%s)",
            [self.scope_id, response.owner, response.qualification_id, request.idempotency_key,
             qualification_request_digest(request), Jsonb(response.model_dump(mode="json"))],
        )

    async def artifact_payload(self, kind: str, identity: str) -> dict[str, Any] | None:
        """Resolve exact canonical records for stale or altered evidence detection."""
        cursor = await self.connection.execute("SELECT payload,domain_owner,status FROM research_artifacts WHERE artifact_type=%s AND artifact_id=%s",
                                               [kind, identity])
        row = await cursor.fetchone()
        if row is None or row[1] != DATA_DOMAIN_OWNER or row[2] != "captured":
            return None
        return row[0]


class DataQualificationRepository:
    """Use the normal bounded pool and explicit owner/scope predicates for every receipt."""

    def __init__(self, database: ConsoleDatabase, scope_id: str, calendar: ExchangeCalendar | None = None) -> None:
        self.database, self.scope_id, self.calendar = database, scope_id, calendar

    @asynccontextmanager
    async def session(self, *, write: bool = False) -> AsyncIterator[DataQualificationSession]:
        """Roll back canonical evidence, saved scope and receipt together on any failure."""
        transaction = self.database.command_transaction() if write else self.database.transaction(repeatable_read=True)
        try:
            async with transaction as connection:
                session = DataQualificationSession(connection, self.scope_id, self.calendar)
                await session.require_storage()
                yield session
        except ConsoleDatabaseUnavailable as exc:
            if isinstance(exc.__cause__, (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure)):
                raise DataQualificationConflict("Concurrent qualification changed evidence; retry the same request") from exc
            raise

    async def snapshots(self, *, limit: int, offset: int) -> FrozenEquitySnapshotsResponse:
        """Read a metadata-only page; source bars remain on the server."""
        async with self.database.transaction() as connection:
            cursor = await connection.execute("SELECT to_regclass('equity_snapshot_manifests')")
            if (await cursor.fetchone())[0] is None:
                rows, total = [], 0
            else:
                cursor = await connection.execute("SELECT count(*) FROM equity_snapshot_manifests")
                total = (await cursor.fetchone())[0]
                cursor = await connection.execute("SELECT snapshot_id,metadata,row_count FROM equity_snapshot_manifests ORDER BY snapshot_id LIMIT %s OFFSET %s", [limit, offset])
                rows = await cursor.fetchall()
        items = tuple(FrozenEquitySnapshot(snapshot_id=identity, row_count=count, timeframe=data["timeframe"],
                                          start=data["start"], end=data["end"], symbols=tuple(pair[0] for pair in data["source"]["security_ids"]),
                                          source=EquitySnapshotSource.from_dict(data["source"]).to_dict())
                      for identity, data, count in rows)
        return FrozenEquitySnapshotsResponse(items=items, total=total, limit=limit, offset=offset,
                                             calendar_id=self.calendar.calendar_id if self.calendar else None,
                                             calendar_status="available" if self.calendar else "unavailable")
