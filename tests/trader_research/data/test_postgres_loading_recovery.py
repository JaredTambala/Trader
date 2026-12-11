"""Adapter-integration test for fresh-connection Data mutation recovery.

Subject: Durable prepared and terminal loading evidence across independent Postgres store connections.
Level: Adapter integration.
Collaborators: Real guarded Postgres artifact store, shared DuckDB, sample CSV, and injected loader.
Guarantees: Shared coverage does not establish operation completion after a lost terminal write.
Non-goals: Agent reasoning, MCP transport, real provider access, or database qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Barrier, Event
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from tests.support.duckdb_store import DuckDBEventStore
from trader.event_store import EventStore, NoOpEventStore
from trader.market_data.ingestion.sample import load_sample_market_data_csv
from trader_research.data import (
    DataEnsureLoadedPolicy,
    DataEnsureLoadedRequest,
    data_ensure_loaded,
)
from trader_research.foundation import ResearchArtifactNotFound, ResearchArtifactStoreError
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection


_SAMPLE_CSV = Path("examples/data/demo_stock_1min.csv")


class _FailTerminalEvidenceOnceStore:
    """Delegate to Postgres while simulating one lost terminal write."""

    def __init__(self, delegate: PostgresResearchArtifactStore) -> None:
        """Retain the exact Postgres delegate and arm one terminal failure."""
        self._delegate = delegate
        self._fail_terminal_once = True

    def save_artifact(self, **kwargs: Any) -> Any:
        """Fail one terminal Data evidence write after prepared state persists."""
        if (
            kwargs.get("artifact_type") == "data_load_evidence"
            and self._fail_terminal_once
        ):
            self._fail_terminal_once = False
            raise ResearchArtifactStoreError("simulated lost terminal response")
        return self._delegate.save_artifact(**kwargs)

    def save_immutable_artifact(self, record):
        """Keep the production atomic preparation before the injected failure."""
        return self._delegate.save_immutable_artifact(record)

    def load_artifact_record(self, artifact_type: str, artifact_id: str) -> Any:
        """Load exact canonical state through the Postgres delegate."""
        return self._delegate.load_artifact_record(artifact_type, artifact_id)


@pytest.mark.postgres
@pytest.mark.parametrize("overlap", [False, True], ids=["single-writer", "distinct-operation"])
def test_interrupted_load_remains_unresolved_after_reconnect(tmp_path: Path, overlap: bool) -> None:
    """A fresh connection replays only the operation whose attributable receipt survived."""
    dsn = str(os.environ.get("TRADER_AGENTS_ARTIFACT_TEST_DSN") or "").strip()
    if not dsn:
        pytest.skip("TRADER_AGENTS_ARTIFACT_TEST_DSN is required")
    operation_a = f"load-a-{uuid4().hex}"
    operation_b = f"load-b-{uuid4().hex}"
    calls = []

    def runner(request: DataEnsureLoadedRequest, events: EventStore) -> Mapping[str, Any]:
        rows = 0 if overlap and request.operation_id == operation_a else load_sample_market_data_csv(events, _SAMPLE_CSV)
        calls.append((request.operation_id, rows))
        return {"rows_loaded": rows}

    policy = DataEnsureLoadedPolicy(allow_data_loading=True, backfill_runner=runner)
    with closing(DuckDBEventStore(str(tmp_path / "events.duckdb"))) as events:
        plan = data_ensure_loaded(events, _request(), policy=policy)
        request_a = _request(
            dry_run=False, acquisition_plan_id=plan.data["load_result"]["backfill_plan"]["plan_id"],
            operation_id=operation_a,
        )
        request_b = replace(request_a, operation_id=operation_b)
        with closing(PostgresResearchArtifactStore(dsn=dsn, ensure_schema=True)) as first:
            interrupted = data_ensure_loaded(
                events, request_a, policy=policy, artifact_store=_FailTerminalEvidenceOnceStore(first),
            )
            assert interrupted.errors[0]["code"] == "data_load_evidence_persistence_failed"
            if overlap:
                accepted = data_ensure_loaded(events, request_b, policy=policy, artifact_store=first)
                assert accepted.ok and accepted.data["load_result"]["rows_loaded"] == 12

        expected_calls = [(operation_a, 0), (operation_b, 12)] if overlap else [(operation_a, 12)]
        assert calls == expected_calls
        for _ in range(2):
            with closing(PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)) as reopened:
                unresolved = data_ensure_loaded(events, request_a, policy=policy, artifact_store=reopened)
                assert unresolved.errors[0]["code"] == "data_load_reconciliation_required"
                assert unresolved.data["dataset_manifest"]["total_rows"] == 12
                assert unresolved.data["data_quality_report"]["complete"] is True
                assert "load_result" not in unresolved.data
                assert not unresolved.artifacts
                with pytest.raises(ResearchArtifactNotFound):
                    reopened.load_artifact_record("data_load_evidence", operation_a)
                if overlap:
                    replay = data_ensure_loaded(events, request_b, policy=policy, artifact_store=reopened)
                    assert replay.ok and replay.artifacts == accepted.artifacts
                    assert replay.data["load_result"] == {**accepted.data["load_result"], "idempotent_replay": True}
            assert calls == expected_calls

        market_connection = psycopg.connect(dsn)
        market_connection.close()

        class DisconnectedMarketData(NoOpEventStore):
            """Expose the closed driver connection used by inventory queries."""

            def connection(self):
                return market_connection

        with closing(PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)) as journal:
            lost_connection = data_ensure_loaded(DisconnectedMarketData(), request_a, policy=policy, artifact_store=journal)
        assert lost_connection.errors[0]["code"] == "data_load_reconciliation_required"
        assert lost_connection.data == {"operation_id": operation_a}
        assert calls == expected_calls


@pytest.mark.postgres
def test_simultaneous_preparations_admit_only_one_provider(development_postgres_settings, tmp_path):
    """Both connections see no prepared row, and the losing claimant never dispatches."""
    schema = "data_claim_" + uuid4().hex
    operation = "same-load-operation"
    both_observed_absent = Barrier(2, timeout=5)
    release_provider = Event()
    provider_calls = []

    class RacingStore(PostgresResearchArtifactStore):
        """Rendezvous only when observing the first missing prepared record."""

        def load_artifact_record(self, artifact_type, artifact_id):
            try:
                return super().load_artifact_record(artifact_type, artifact_id)
            except ResearchArtifactNotFound:
                if artifact_type == "data_load_operation" and artifact_id == operation:
                    both_observed_absent.wait()
                raise

    def provider(request, events):
        provider_calls.append(request.operation_id)
        assert release_provider.wait(timeout=8), "finish the competing preparation before loading"
        return {"rows_loaded": load_sample_market_data_csv(events, _SAMPLE_CSV)}

    path = str(tmp_path / "concurrent.duckdb")
    policy = DataEnsureLoadedPolicy(allow_data_loading=True, backfill_runner=provider)
    with psycopg.connect(**development_postgres_settings, autocommit=True) as admin:
        assert_selected_development_connection(admin)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            first = RacingStore(dsn=dsn, ensure_schema=True)
            second = RacingStore(dsn=dsn, ensure_schema=False)
            first_events, second_events = DuckDBEventStore(path), DuckDBEventStore(path)
            try:
                plan = data_ensure_loaded(first_events, _request(), policy=policy)
                request = _request(
                    dry_run=False, acquisition_plan_id=plan.data["load_result"]["backfill_plan"]["plan_id"],
                    operation_id=operation,
                )
                with ThreadPoolExecutor(max_workers=2) as executor:
                    futures = [
                        executor.submit(data_ensure_loaded, events, request, policy=policy, artifact_store=store)
                        for events, store in ((first_events, first), (second_events, second))
                    ]
                    try:
                        done, pending = wait(futures, timeout=5, return_when=FIRST_COMPLETED)
                        loser, = done
                        winner, = pending
                        blocked = loser.result()
                        assert not blocked.ok and blocked.errors[0]["code"] == "data_load_reconciliation_required"
                    finally:
                        release_provider.set()
                    accepted = winner.result(timeout=5)
                assert accepted.ok
                assert provider_calls == [operation]
                replay = data_ensure_loaded(first_events, request, policy=policy, artifact_store=first)
                assert replay.ok and replay.data["load_result"]["idempotent_replay"] is True
                assert replay.artifacts == accepted.artifacts
                assert provider_calls == [operation]
            finally:
                first_events.close()
                second_events.close()
                first.close()
                second.close()
        finally:
            assert_selected_development_connection(admin)
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _request(
    *,
    dry_run: bool = True,
    acquisition_plan_id: str | None = None,
    operation_id: str | None = None,
) -> DataEnsureLoadedRequest:
    """Build one exact bounded Data loading request."""
    return DataEnsureLoadedRequest(
        symbols=("DEMO",),
        asset_class="stocks",
        timeframe="1Min",
        start=datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc),
        end=datetime(2026, 1, 20, 12, 11, tzinfo=timezone.utc),
        mode="backfill",
        dry_run=dry_run,
        acquisition_plan_id=acquisition_plan_id,
        operation_id=operation_id,
        requested_by="agent-data-postgres-recovery",
        actor="Data Research Agent",
    )
