"""Human qualification of an exact stored selection through canonical Data services."""

import asyncio
from functools import partial
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, TypeVar
from collections.abc import Awaitable, Callable
from uuid import UUID

from trader.market_data.equity.quality import EquityQualityPolicy
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.runtime.operator_control import is_human_operator_principal
from trader_research.data import (
    DataInventoryRequest, DataQualityRequest, build_replay_data_identity, create_data_research_snapshot,
)
from trader_research.foundation import InMemoryResearchArtifactStore

from .qualification_findings import accepts_retained_extended_hours

from ..contracts import TraderPrincipal
from ..data_qualification_contracts import DataQualificationJob, DataQualificationJobsResponse, DataQualificationRequest, DataQualificationResponse, FrozenEquitySnapshotsResponse
from ..data_scope_contracts import BacktestDataScopeHandoff, DataScopeEvidenceStatus, DataScopeSourcePolicy, SavedDataScopeCreate, SavedDataScope
from ..repositories.data_qualifications import (
    DataQualificationAuthorityError, DataQualificationConflict, DataQualificationNotFound,
    DataQualificationRepository, DataQualificationSession,
)
from ..repositories.data_qualification_jobs import (
    ClaimedDataQualification, DataQualificationJobRepository, DataQualificationJobSession,
)
from ..repositories.data_qualifications_schema import DataQualificationStorageUnavailable as DataQualificationStorageUnavailable


_DataRequest = TypeVar("_DataRequest", DataInventoryRequest, DataQualityRequest)


def _selection(kind: type[_DataRequest], request: DataQualificationRequest) -> _DataRequest:
    return kind(symbols=request.symbols, asset_class="stocks", timeframe=request.timeframe,
                start=request.start, end=request.end, source=request.source,
                provider=request.provider, configured_provider=request.provider)


class _VerifiedSnapshotStore:
    """Acknowledge a pre-existing capture already verified in this transaction."""

    def __init__(self, identity: str | None) -> None:
        self.identity = identity

    def save(self, snapshot: EquitySnapshot) -> str:
        if self.identity is None:
            raise ValueError("Existing retained capture identity is required")
        return self.identity


def _owner(principal: TraderPrincipal) -> str:
    if not is_human_operator_principal(principal.principal_id):
        raise DataQualificationAuthorityError("Data qualification requires an authenticated human operator")
    return principal.principal_id


def _handoff(saved: Any) -> BacktestDataScopeHandoff:
    return BacktestDataScopeHandoff.model_validate({key: getattr(saved, key) for key in BacktestDataScopeHandoff.model_fields})


class DataQualificationService:
    """Retain actual findings, exact source content and a usable scope without manual references."""

    def __init__(self, repository: DataQualificationRepository) -> None:
        self.repository = repository
        self._active = False
        self.jobs = DataQualificationJobRepository(repository.database, repository.scope_id)

    @asynccontextmanager
    async def _operation(self):
        if self._active:
            raise DataQualificationConflict("A data qualification or revalidation is running; retry the same request shortly")
        self._active = True
        try:
            async with asyncio.timeout(60):
                yield
        finally:
            self._active = False

    async def snapshots(self, *, limit: int, offset: int, principal: TraderPrincipal) -> FrozenEquitySnapshotsResponse:
        """Expose bounded source metadata only to an authenticated human."""
        _owner(principal)
        return await self.repository.snapshots(limit=limit, offset=offset)

    async def submit(self, request: DataQualificationRequest, principal: TraderPrincipal) -> DataQualificationJob:
        """Admit normalized intent durably before returning; computation belongs to the worker."""
        owner = _owner(principal)
        async with self.jobs.session() as session:
            return await session.admit(request, owner)

    async def status(self, identity: UUID, principal: TraderPrincipal) -> DataQualificationJob:
        """Return committed status only, without source reads or fresh quality assertions."""
        async with self.jobs.session() as session:
            return await session.get(identity, _owner(principal))

    async def list_jobs(self, *, limit: int, offset: int, principal: TraderPrincipal) -> DataQualificationJobsResponse:
        """Recover this human's bounded command list after navigation or API restart."""
        async with self.jobs.session() as session:
            return await session.list(_owner(principal), limit=limit, offset=offset)

    async def execute_claim(self, claim: ClaimedDataQualification,
                            progress: Callable[[str], Awaitable[None]]) -> DataQualificationResponse:
        """Compute on one evidence snapshot, then atomically publish under current lease ownership.

        The read transaction ends before the final command-row lock so independent
        heartbeat commits cannot invalidate a long repeatable-read write snapshot.
        Failure before final commit leaves no artifacts, saved scope or receipt.
        """
        request, owner, qualification_id = claim.request, claim.job.owner, claim.job.qualification_id
        await progress("reading_source")
        async with self.repository.session() as session:
            rows, snapshot, calendar = await session.inputs(request)
            await progress("qualifying")
            store = InMemoryResearchArtifactStore()

            policy = EquityQualityPolicy(**request.equity_policy.model_dump()) if request.equity_policy else None
            result = await asyncio.to_thread(partial(create_data_research_snapshot,
                event_store=None, inventory_request=_selection(DataInventoryRequest, request),
                quality_request=_selection(DataQualityRequest, request),
                records=rows, requested_by=f"console:{session.scope_id}:{qualification_id}", actor=owner,
                artifact_store=store, retained_snapshot=snapshot, snapshot_store=_VerifiedSnapshotStore(request.equity_snapshot_id),
                equity_calendar=calendar, equity_policy=policy,
                require_equity_source=True,
            ))
            if not result.ok:
                raise ValueError(str(result.errors[0].get("message", "Data qualification failed")))
            manifest_id = result.artifacts["dataset_manifest"]["metadata"]["id"]
            quality_id = result.artifacts["data_quality_report"]["metadata"]["id"]
            manifest = dict(store.load_artifact("dataset_manifest", manifest_id))
            quality = dict(store.load_artifact("data_quality_report", quality_id))
            limitations = []
            if snapshot:
                limitations.append("Raw execution bars only. Corporate-action completeness, total returns and historical universe membership remain unqualified.")
            else:
                limitations.append("Ingestion rows do not establish equity feed, adjustment, calendar or corporate-action identity; select a frozen source-aware capture for equity qualification.")
            if request.equity_policy is None:
                limitations.append("No study-specific decision or whole-session eligibility policy was requested; qualified means exact stored coverage, not scientific suitability or permission to trade.")
            warnings = tuple(dict.fromkeys((*result.warnings, *quality.get("warnings", ()))))
            complete = bool(quality.get("complete")) and bool(rows)
            if snapshot is None:
                complete = False
            accepted_extended_hours = bool(snapshot) and accepts_retained_extended_hours(request, quality)
            if accepted_extended_hours:
                limitations.append("Extended-hours observations were explicitly accepted and remain replay inputs; regular-session coverage findings are unchanged.")
            status = DataScopeEvidenceStatus.ACTIVE if (complete and not quality.get("warnings")) or accepted_extended_hours else DataScopeEvidenceStatus.STALE
            reason = None if status is DataScopeEvidenceStatus.ACTIVE else (
                "Selected Data evidence has incomplete coverage or quality warnings."
                if snapshot else limitations[0]
            )
        await progress("retaining")
        async with self.repository.session(write=True) as session:
            commands = DataQualificationJobSession(session.connection, session.scope_id)
            await commands.require_storage()
            await commands.fence(claim)
            await session.persist_artifacts(store)
            saved = await session.save_scope(SavedDataScopeCreate(
                name=request.name, asset_class=request.asset_class, symbols=request.symbols, timeframe=request.timeframe,
                interval=request.timeframe, start=request.start, end=request.end,
                source_policy=DataScopeSourcePolicy.model_validate(dict(
                    provider=request.provider, source=request.source,
                    equity_snapshot_id=request.equity_snapshot_id if snapshot else None,
                    equity_source=snapshot.source.to_dict() if snapshot else None,
                    calendar_id=calendar.calendar_id if calendar else None,
                    corporate_actions_status="unqualified" if snapshot else None,
                    accept_extended_hours=request.accept_extended_hours,
                )), research_role="human_research", manifest_artifact_id=manifest_id, quality_artifact_id=quality_id,
                evidence_status=status, evidence_reason=reason, created_by=owner,
                idempotency_key=f"qualification:{qualification_id}", qualification_id=qualification_id,
            ))
            response = DataQualificationResponse(
                qualification_id=qualification_id, scope_id=session.scope_id, owner=owner,
                status="qualified" if status is DataScopeEvidenceStatus.ACTIVE else "blocked",
                saved_scope=saved, handoff=_handoff(saved), manifest=manifest, quality=quality,
                equity_quality=quality.get("equity_observation_quality"), policy=request.equity_policy,
                warnings=warnings, limitations=tuple(limitations), created_at=datetime.now(UTC),
            )
            await session.retain(request, response)
            await commands.complete(claim, response)
            return response

    async def get(self, identity: UUID, principal: TraderPrincipal) -> DataQualificationResponse:
        """Reopen exact owner/scope evidence and fail closed on changed source content."""
        async with self._operation():
            return await self._get(identity, principal)

    async def _get(self, identity: UUID, principal: TraderPrincipal) -> DataQualificationResponse:
        owner = _owner(principal)
        async with self.repository.session(write=True) as session:
            retained = await session.receipt(owner, identity=identity)
            if retained is None:
                raise DataQualificationNotFound("Qualification not found for this owner and Console scope")
            return await self._revalidate(session, retained[1])

    async def revalidate_saved_scope(self, scope: SavedDataScope) -> SavedDataScope:
        """Recheck a server-owned saved scope whenever downstream preflight resolves it."""
        async with self._operation():
            return await self._revalidate_saved_scope(scope)

    async def _revalidate_saved_scope(self, scope: SavedDataScope) -> SavedDataScope:
        if scope.qualification_id is None:
            raise DataQualificationConflict("Saved scope has no qualification receipt")
        async with self.repository.session(write=True) as session:
            retained = await session.receipt(scope.created_by, identity=scope.qualification_id)
            if retained is None or retained[1].saved_scope.saved_scope_id != scope.saved_scope_id:
                raise DataQualificationConflict("Saved scope does not match its owner-bound qualification receipt")
            return (await self._revalidate(session, retained[1])).saved_scope

    async def _revalidate(self, session: DataQualificationSession, receipt: DataQualificationResponse) -> DataQualificationResponse:
        saved = await session.scopes.get(receipt.saved_scope.saved_scope_id)
        if saved is None or _handoff(saved).model_copy(update={"evidence_status": receipt.handoff.evidence_status,
                                                              "evidence_reason": receipt.handoff.evidence_reason}) != receipt.handoff:
            raise DataQualificationConflict("Saved qualification scope changed or is unavailable")
        current_manifest = await session.artifact_payload("dataset_manifest", saved.manifest_artifact_id)
        current_quality = await session.artifact_payload("data_quality_report", saved.quality_artifact_id)
        reason = None
        if current_manifest != receipt.manifest or current_quality != receipt.quality:
            reason = "Canonical Data evidence changed, is missing, or is no longer captured."
        if receipt.equity_quality is not None:
            report_id = str(receipt.equity_quality.get("report_id") or "")
            if await session.artifact_payload("data_quality_report", report_id) != receipt.equity_quality:
                reason = "Canonical equity eligibility evidence changed or is unavailable."
        if reason is None:
            request = DataQualificationRequest(
                name=saved.name, asset_class=saved.asset_class, symbols=saved.symbols,
                timeframe=saved.timeframe, start=saved.start, end=saved.end,
                provider=saved.source_policy.provider, source=saved.source_policy.source,
                equity_snapshot_id=saved.source_policy.equity_snapshot_id, idempotency_key="revalidate",
                equity_policy=receipt.policy,
                accept_extended_hours=saved.source_policy.accept_extended_hours,
            )
            try:
                rows, snapshot, calendar = await session.inputs(request)
                expected = receipt.manifest.get("replay_data_identity")
                inspected_at = expected.get("inspected_at") if isinstance(expected, dict) else None
                if not isinstance(inspected_at, str):
                    raise ValueError("Missing replay inspection time")
                calendar_id = calendar.calendar_id if calendar else None
                actual = (await asyncio.to_thread(partial(build_replay_data_identity, rows, provider=request.provider,
                    source_policy=request.source or "observed", asset_class="stocks",
                    symbols=request.symbols, timeframe=request.timeframe, bar_type="trade_bar",
                    inspected_at=datetime.fromisoformat(inspected_at)))).to_dict()
                if actual != expected:
                    reason = "Stored observations differ from the qualified content identity."
                elif snapshot and (snapshot.source.to_dict() != saved.source_policy.equity_source
                                   or calendar_id != saved.source_policy.calendar_id):
                    reason = "Frozen source content or retained exchange calendar changed."
            except ValueError:
                reason = "The exact qualified source capture is missing or changed."
        if reason:
            saved = await session.scopes.update_evidence(saved.saved_scope_id, status=DataScopeEvidenceStatus.STALE, reason=reason)
            return receipt.model_copy(update={"saved_scope": saved, "handoff": _handoff(saved), "status": "stale"})
        status = "stale" if receipt.status == "qualified" and saved.evidence_status is not DataScopeEvidenceStatus.ACTIVE else receipt.status
        return receipt.model_copy(update={"saved_scope": saved, "handoff": _handoff(saved), "status": status})
