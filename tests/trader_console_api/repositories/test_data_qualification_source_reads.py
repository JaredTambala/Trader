"""Bounded frozen-source reads preserve the complete retained capture identity.

Subject: Batched source reads and exact selected rows above the ingestion budget.
Level: Repository unit contracts with real snapshot validation and hashing.
Collaborators: In-memory query-page double; actual source, calendar and bar values.
Guarantees: Every page is bounded; missing/changed unselected inputs fail closed;
the full capture bound remains enforced independently of selected-row size.
Non-goals: SQL isolation, persistence receipts, durable jobs or quality policy.
"""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from trader.market_data.equity.sessions import ExchangeCalendar, ExchangeSession, NEW_YORK
from trader.market_data.equity.snapshots import bar_payload
from trader_console_api.data_qualification_contracts import DataQualificationRequest, DataQualificationResponse
from trader_console_api.data_scope_contracts import SavedDataScope
from trader_console_api.repositories.data_qualifications import DataQualificationSession
from trader_console_api.services.data_qualifications import DataQualificationService
from trader_research.data import build_replay_data_identity
from tests.trader_console_api.services.test_equity_snapshot_replay import _inputs


class _Cursor:
    def __init__(self, rows):
        self.rows = rows

    async def fetchone(self):
        return self.rows[0]

    async def fetchall(self):
        return self.rows


class _SourceConnection:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.metadata = snapshot.metadata()
        self.rows = [(index, bar_payload(row)) for index, row in enumerate(snapshot.bars)]
        self.page_limits = []

    async def execute(self, query, parameters):
        assert parameters[0] == self.snapshot.snapshot_id
        if "SELECT metadata,row_count" in query:
            return _Cursor([(self.metadata, len(self.snapshot.bars))])
        assert "ordinal>%s" in query and "ORDER BY ordinal LIMIT %s" in query
        _, after, limit = parameters
        self.page_limits.append(limit)
        return _Cursor([row for row in self.rows if row[0] > after][:limit])


def _selection():
    _, snapshot = _inputs()
    day = snapshot.start.astimezone(NEW_YORK).date()
    session = ExchangeSession(day, snapshot.start, snapshot.end)
    calendar = ExchangeCalendar("source-read-fixture", snapshot.end, day, day, (session,))
    request = DataQualificationRequest(name="Frozen selection", asset_class="stock", symbols=("AAPL",),
        timeframe="1Min", start=snapshot.start, end=snapshot.end, provider=snapshot.source.provider,
        source=snapshot.source.provider, equity_snapshot_id=snapshot.snapshot_id, idempotency_key="source-read")
    return snapshot, calendar, request


def test_daily_capture_without_calendar_reopens_only_while_content_matches():
    """A daily scope with no calendar retains its original digest on each revalidation."""
    definition, raw = _inputs()
    snapshot = replace(raw, timeframe="1Day", bars=(replace(raw.bars[0], timeframe="1Day"),))
    scope = definition.data_scope
    policy = scope.source_policy.model_copy(update={"calendar_id": None, "equity_snapshot_id": snapshot.snapshot_id})
    handoff = scope.model_copy(update={"source_policy": policy, "timeframe": "1Day", "interval": "1Day"})
    saved = SavedDataScope(**handoff.model_dump(), scope_id="scope", name="Daily", research_role="human_research",
        created_by="reader", created_at=snapshot.start, updated_at=snapshot.start, idempotency_key="test")
    identity = build_replay_data_identity(snapshot.bars, provider=policy.provider, source_policy=policy.source,
        asset_class="stocks", symbols=saved.symbols, timeframe="1Day", bar_type="trade_bar", inspected_at=snapshot.end)
    receipt = DataQualificationResponse(qualification_id=uuid4(), owner=saved.created_by, scope_id=saved.scope_id,
        status="qualified", saved_scope=saved, handoff=handoff, manifest={"replay_data_identity": identity.to_dict()},
        quality={}, created_at=snapshot.end)
    connection = _SourceConnection(snapshot)
    session = DataQualificationSession(connection, saved.scope_id, None)
    session.artifact_payload = AsyncMock(side_effect=[receipt.manifest, receipt.quality] * 2)
    session.scopes.get = AsyncMock(return_value=saved)
    session.scopes.update_evidence = AsyncMock(return_value=saved)
    service = DataQualificationService(Mock())
    assert asyncio.run(service._revalidate(session, receipt)).status == "qualified"
    session.scopes.update_evidence.assert_not_awaited()
    connection.rows[0][1]["volume"] += 1
    assert asyncio.run(service._revalidate(session, receipt)).status == "stale"
    session.scopes.update_evidence.assert_awaited_once()


def test_verified_frozen_selection_uses_bounded_pages_without_ingestion_row_limit(monkeypatch):
    """All selected observations survive pages even when they exceed the ingestion-only cap."""
    snapshot, calendar, request = _selection()
    connection = _SourceConnection(snapshot)
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.SOURCE_CAPTURE_BATCH_ROWS", 2)
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.MAX_QUALIFICATION_ROWS", 2)
    rows, actual, retained_calendar = asyncio.run(DataQualificationSession(connection, "scope", calendar).inputs(request))
    assert rows == snapshot.bars
    assert actual.snapshot_id == snapshot.snapshot_id
    assert retained_calendar == calendar
    assert connection.page_limits == [2, 2, 2]


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_unselected_parent_damage_cannot_be_hidden_by_requested_window(monkeypatch, damage):
    """Missing or changed rows outside the selection invalidate the complete capture."""
    snapshot, calendar, request = _selection()
    connection = _SourceConnection(snapshot)
    request = request.model_copy(update={"start": snapshot.bars[1].ts})
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.SOURCE_CAPTURE_BATCH_ROWS", 1)
    if damage == "missing":
        connection.rows.pop(0)
    else:
        ordinal, payload = connection.rows[0]
        connection.rows[0] = (ordinal, {**payload, "volume": payload["volume"] + 1})
    with pytest.raises(ValueError, match="row count|content differs"):
        asyncio.run(DataQualificationSession(connection, "scope", calendar).inputs(request))


def test_parent_capture_budget_is_checked_before_any_bar_page(monkeypatch):
    """A capture above the explicit full-source budget is rejected before reading payloads."""
    snapshot, calendar, request = _selection()
    connection = _SourceConnection(snapshot)
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.MAX_SOURCE_CAPTURE_ROWS", 2)
    with pytest.raises(ValueError, match="Source capture exceeds 2 rows"):
        asyncio.run(DataQualificationSession(connection, "scope", calendar).inputs(request))
    assert connection.page_limits == []


@pytest.mark.parametrize("field,value", [("schema_version", 2), ("asset_class", "crypto")])
def test_unsupported_parent_metadata_fails_before_reading_bars(field, value):
    """Qualification applies the core store's schema boundary before trusting source content."""
    snapshot, calendar, request = _selection()
    connection = _SourceConnection(snapshot)
    connection.metadata[field] = value
    with pytest.raises(ValueError, match="Unsupported frozen equity snapshot schema"):
        asyncio.run(DataQualificationSession(connection, "scope", calendar).inputs(request))
    assert connection.page_limits == []


def test_extra_parent_row_cannot_be_truncated_to_forged_manifest_count(monkeypatch):
    """The reader fetches beyond metadata count and rejects unexpected retained rows."""
    snapshot, calendar, request = _selection()
    connection = _SourceConnection(snapshot)
    connection.rows.append((3, bar_payload(replace(snapshot.bars[-1], volume=101))))
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.SOURCE_CAPTURE_BATCH_ROWS", 2)
    with pytest.raises(ValueError, match="row count"):
        asyncio.run(DataQualificationSession(connection, "scope", calendar).inputs(request))
