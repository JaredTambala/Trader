"""Restart-safe execution worker seam for Console backtest commands.

The worker owns leases and durable command transitions. A deployment composes a
real executor that resolves the frozen definition through the maintained
catalogue and invokes the canonical ``BacktestRunner``; this module never
pretends that an absent executor produced evidence.
"""

from __future__ import annotations

import asyncio
from .diagnostics import WorkerProgress, console_logging, correlate, emit, job_event

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from contextlib import suppress
from datetime import datetime
import hashlib
from typing import Generic, Literal, Protocol, TypeVar
from uuid import UUID

from trader_research.governance import (
    ArtifactReportRef,
    ResearchIssue,
    ResearchJob,
    ResearchJobStatus,
)

from .contracts import BacktestDefinition
from .named_experiment_contracts import NamedExperiment
from .repositories.backtest_executions import BacktestExecutionRepository


ProgressSink = Callable[[int, int | None, datetime | None], Awaitable[None]]
TerminalStatus = Literal["completed", "partial", "failed", "reconciliation_required"]


@dataclass(frozen=True)
class ExecutionOutcome:
    """Executor result mapped to one durable terminal command state."""

    status: TerminalStatus
    processed_cycles: int
    total_cycles: int | None
    warnings: tuple[str, ...] = ()
    error_code: str | None = None
    error_message: str | None = None


class BacktestExecutor(Protocol):
    """Injected canonical runner adapter owned by worker composition."""

    async def execute(
        self,
        definition: BacktestDefinition,
        *,
        run_id: str,
        progress: ProgressSink,
        experiment: NamedExperiment | None = None,
    ) -> ExecutionOutcome:
        """Execute one frozen definition through the internal backtest broker."""
        ...


class AmbiguousExecutionError(RuntimeError):
    """The worker cannot prove whether producer execution reached a terminal state."""


ResearchJobProgressSink = Callable[[datetime | None], Awaitable[None]]
ResearchJobOutcomeStatus = Literal[
    "succeeded", "partial", "failed", "ambiguous", "reconciliation_required"
]


@dataclass(frozen=True)
class ResearchJobExecutionOutcome:
    """Bounded producer outcome returned by a ResearchJob executor adapter."""

    status: ResearchJobOutcomeStatus
    produced_artifact_refs: tuple[ArtifactReportRef, ...] = ()
    warnings: tuple[ResearchIssue, ...] = ()
    blockers: tuple[ResearchIssue, ...] = ()
    retryable: bool = False


class ResearchJobExecutor(Protocol):
    """Injected adapter that resolves a job into the canonical BacktestRunner."""

    async def execute(
        self,
        job: ResearchJob,
        *,
        run_id: str,
        progress: ResearchJobProgressSink,
    ) -> ResearchJobExecutionOutcome:
        """Execute one admitted job under its deterministic producer run ID."""
        ...


class LeaseCapableResearchJobStore(Protocol):
    """Persistence contract required by the research worker."""

    def claim_next(
        self,
        *,
        worker_id: str,
        lease_seconds: int,
        max_attempts: int,
    ) -> ResearchJob | None:
        """Claim one queued job or return no work."""
        ...

    def heartbeat(
        self,
        job_id: str,
        *,
        worker_id: str,
        lease_id: str,
        lease_seconds: int,
    ) -> bool:
        """Renew one active lease."""
        ...

    def finish(
        self,
        job_id: str,
        *,
        worker_id: str,
        lease_id: str,
        status: ResearchJobStatus,
        produced_artifact_refs: Sequence[ArtifactReportRef] = (),
        warnings: Sequence[ResearchIssue] = (),
        blockers: Sequence[ResearchIssue] = (),
        retryable: bool = False,
    ) -> ResearchJob | None:
        """Persist one outcome when the worker still owns the lease."""
        ...


Outcome = TypeVar("Outcome")


@dataclass(frozen=True)
class _ClaimedBacktest(Generic[Outcome]):
    """Prepared authority-specific work consumed by the shared backtest loop."""

    execute: Callable[[], Awaitable[Outcome]]
    failed: Callable[[Exception, bool], Outcome]
    finish: Callable[[Outcome], Awaitable[None]]
    identities: dict[str, str]


@dataclass(frozen=True)
class _BacktestPreparation(Generic[Outcome]):
    """Distinguish an empty queue from a claim already terminated during preparation."""

    claimed: bool
    work: _ClaimedBacktest[Outcome] | None = None


async def _run_backtest_once(
    prepare: Callable[[], Awaitable[_BacktestPreparation[Outcome]]],
) -> bool:
    """Execute one prepared backtest and require a durable terminal receipt.

    Admission/claim failures propagate before invoking a producer. Only producer
    failures are classified here; a rejected terminal write remains ambiguous.
    """
    with console_logging():
        try:
            prepared = await prepare()
        except BaseException:
            emit("console.job.claim_failed", "Job preparation failed", level="ERROR", reason="claim_or_reservation_failed")
            raise
        if prepared.work is None:
            return prepared.claimed
        work = prepared.work
        with correlate(work.identities):
            emit("console.job.executing", "Claimed job execution started")
            try:
                try:
                    outcome = await work.execute()
                except AmbiguousExecutionError as exc:
                    emit("console.job.producer_ambiguous", "Producer outcome requires reconciliation", level="ERROR")
                    outcome = work.failed(exc, True)
                except Exception as exc:
                    emit("console.job.producer_failed", "Producer execution failed", level="ERROR")
                    outcome = work.failed(exc, False)
                await work.finish(outcome)
            except asyncio.CancelledError:
                emit("console.job.cancelled", "Worker task cancelled; producer stop is not established", level="WARNING",
                     reason="inspect_durable_lease_and_evidence")
                raise
            except BaseException:
                emit("console.job.finish_failed", "Terminal receipt was not confirmed", level="ERROR", reason="reconciliation_required")
                raise
        return True


def _validate_worker_parameters(worker_id: str, lease_seconds: int, max_attempts: int) -> None:
    if not worker_id.strip():
        raise ValueError("worker_id must not be blank")
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be positive")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")


class ResearchJobWorker:
    """Adapt approved ResearchJobs to the shared backtest lifecycle."""

    def __init__(self, store: LeaseCapableResearchJobStore, executor: ResearchJobExecutor, *,
                 worker_id: str, lease_seconds: int = 60, max_attempts: int = 3) -> None:
        """Bind admitted-job storage, producer and bounded worker lease settings."""
        _validate_worker_parameters(worker_id, lease_seconds, max_attempts)
        self._store, self._executor = store, executor
        self._worker_id, self._lease_seconds, self._max_attempts = worker_id, lease_seconds, max_attempts

    async def run_once(self) -> bool:
        """Process one claim through the canonical backtest lifecycle."""
        return await _run_backtest_once(self._prepare)

    async def _prepare(self) -> _BacktestPreparation[ResearchJobExecutionOutcome]:
        job = self._store.claim_next(worker_id=self._worker_id, lease_seconds=self._lease_seconds,
                                    max_attempts=self._max_attempts)
        if job is None:
            return _BacktestPreparation(False)

        run_id = deterministic_research_run_id(job.job_id, job.request_digest)
        identities = {"job_id": job.job_id, "attempt_id": str(job.attempt), "run_id": run_id}
        job_event("console.job.claimed", "Research job claim committed", job_id=job.job_id,
                  attempt=job.attempt, run_id=run_id, kind="research", lease_seconds=self._lease_seconds)
        budget = WorkerProgress()

        async def progress(last_decision_at: datetime | None = None) -> None:
            renewed = self._store.heartbeat(job.job_id, worker_id=self._worker_id,
                lease_id=job.lease_id or "", lease_seconds=self._lease_seconds)
            if not renewed:
                emit("console.job.lease_lost", "Research job lease renewal rejected", level="ERROR")
                raise AmbiguousExecutionError("The worker lost its ResearchJob lease during BacktestRunner execution")
            budget.renewed(historical_ts=last_decision_at.isoformat() if last_decision_at else None)

        async def execute() -> ResearchJobExecutionOutcome:
            if job.operation_kind.value != "backtest":
                return ResearchJobExecutionOutcome(status="failed", blockers=(ResearchIssue(
                    code="unsupported_research_operation", message="This worker only executes admitted backtest jobs.",
                    details={"operation_kind": job.operation_kind.value}),))
            return await self._executor.execute(job,
                run_id=run_id, progress=progress)

        def failed(exc: Exception, ambiguous: bool) -> ResearchJobExecutionOutcome:
            return ResearchJobExecutionOutcome(status="reconciliation_required" if ambiguous else "failed",
                blockers=(ResearchIssue(code="ambiguous_producer_outcome" if ambiguous else "worker_execution_failed",
                    message=str(exc), details={"job_id": job.job_id}),))

        async def finish(outcome: ResearchJobExecutionOutcome) -> None:
            if outcome.status in {"partial", "failed", "ambiguous", "reconciliation_required"} and not outcome.blockers:
                outcome = replace(outcome, blockers=(ResearchIssue(code="missing_outcome_blocker",
                    message="Non-success research outcomes require a blocker.", details={"job_id": job.job_id}),))
            finished = self._store.finish(job.job_id, worker_id=self._worker_id, lease_id=job.lease_id or "",
                status=ResearchJobStatus(outcome.status), produced_artifact_refs=outcome.produced_artifact_refs,
                warnings=outcome.warnings, blockers=outcome.blockers, retryable=outcome.retryable)
            if finished is None:
                raise AmbiguousExecutionError("The worker could not retain the ResearchJob terminal receipt")
            job_event("console.job.finished", "Research job terminal receipt committed", job_id=job.job_id,
                      attempt=job.attempt, run_id=run_id, status=outcome.status, warning_count=len(outcome.warnings))

        return _BacktestPreparation(True, _ClaimedBacktest(execute, failed, finish, identities))


class BacktestExecutionWorker:
    """Adapt scoped saved definitions to the shared backtest lifecycle."""

    def __init__(self, repository: BacktestExecutionRepository, executor: BacktestExecutor, *,
                 worker_id: str, lease_seconds: int = 60, max_attempts: int = 3) -> None:
        """Bind scoped command storage, producer and bounded worker lease settings."""
        _validate_worker_parameters(worker_id, lease_seconds, max_attempts)
        self._repository, self._executor = repository, executor
        self._worker_id, self._lease_seconds, self._max_attempts = worker_id, lease_seconds, max_attempts

    async def run_once(self) -> bool:
        """Process one claim through the canonical backtest lifecycle."""
        return await _run_backtest_once(self._prepare)

    async def _prepare(self) -> _BacktestPreparation[ExecutionOutcome]:
        async with self._repository.session(write=True) as session:
            command = await session.claim_next(worker_id=self._worker_id, lease_seconds=self._lease_seconds,
                                               max_attempts=self._max_attempts)
            if command is None:
                return _BacktestPreparation(False)
            definition = await session.load_definition(UUID(command.definition_id), command.definition_revision)
            experiment = await session.load_experiment(command.experiment_id) if command.experiment_id is not None else None
            run_id = deterministic_execution_run_id(command.execution_id, command.definition_fingerprint)
            if definition is None:
                finished = await session.finish(UUID(command.execution_id), worker_id=self._worker_id,
                    attempt=command.attempt, status="failed", run_id=None, processed_cycles=0, total_cycles=None,
                    warning_summary=[], error_code="definition_revision_missing",
                    error_message="The immutable definition revision is unavailable")
                if not finished:
                    raise AmbiguousExecutionError("The worker could not retain the missing-definition receipt")
            else:
                reserved = await session.reserve_run_id(UUID(command.execution_id), worker_id=self._worker_id,
                                                        attempt=command.attempt, run_id=run_id)
                if not reserved:
                    raise AmbiguousExecutionError("The worker could not reserve its producer run identity")
        job_event("console.job.claimed", "Saved backtest claim committed", job_id=command.execution_id,
                  attempt=command.attempt, run_id=run_id if definition else None,
                  kind="saved_backtest", lease_seconds=self._lease_seconds)
        if definition is None:
            job_event("console.job.finished", "Missing-definition receipt committed", job_id=command.execution_id,
                      attempt=command.attempt, status="failed", reason="definition_revision_missing")
            return _BacktestPreparation(True)
        identities = {"job_id": command.execution_id, "attempt_id": str(command.attempt), "run_id": run_id}
        budget = WorkerProgress()

        progress_state = (command.processed_cycles, command.total_cycles, command.last_decision_at)
        progress_lock = asyncio.Lock()
        lease_error: AmbiguousExecutionError | None = None

        async def renew_progress(update: tuple[int, int | None, datetime | None] | None = None) -> None:
            nonlocal progress_state
            async with progress_lock:
                if lease_error is not None:
                    raise lease_error
                if update is not None:
                    progress_state = update
                processed_cycles, total_cycles, last_decision_at = progress_state
                async with self._repository.session(write=True) as session:
                    renewed = await session.heartbeat(UUID(command.execution_id), worker_id=self._worker_id,
                        attempt=command.attempt, processed_cycles=processed_cycles, total_cycles=total_cycles,
                        last_decision_at=last_decision_at, lease_seconds=self._lease_seconds)
                    if not renewed:
                        emit("console.job.lease_lost", "Saved backtest lease renewal rejected", level="ERROR")
                        raise AmbiguousExecutionError("The worker lost its lease while producer execution was active")
                budget.renewed(processed=processed_cycles, total=total_cycles,
                               historical_ts=last_decision_at.isoformat() if last_decision_at else None)

        async def progress(processed_cycles: int, total_cycles: int | None, last_decision_at: datetime | None) -> None:
            await renew_progress((processed_cycles, total_cycles, last_decision_at))

        async def heartbeat() -> None:
            nonlocal lease_error
            while True:
                await asyncio.sleep(self._lease_seconds / 3)
                try:
                    await renew_progress()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    emit("console.job.heartbeat_failed", "Saved backtest heartbeat failed", level="ERROR")
                    lease_error = exc if isinstance(exc, AmbiguousExecutionError) else AmbiguousExecutionError(
                        "The worker could not renew its saved backtest lease")
                    return

        async def execute() -> ExecutionOutcome:
            heartbeat_task = asyncio.create_task(heartbeat())
            try:
                if experiment is not None:
                    outcome = await self._executor.execute(definition, run_id=run_id, progress=progress, experiment=experiment)
                else:
                    outcome = await self._executor.execute(definition, run_id=run_id, progress=progress)
                if lease_error is not None:
                    raise lease_error
                return outcome
            except Exception as exc:
                if lease_error is not None and exc is not lease_error:
                    raise lease_error from exc
                raise
            finally:
                heartbeat_task.cancel()
                with suppress(asyncio.CancelledError):
                    await heartbeat_task

        def failed(exc: Exception, ambiguous: bool) -> ExecutionOutcome:
            return ExecutionOutcome(status="reconciliation_required" if ambiguous else "failed",
                processed_cycles=0, total_cycles=None,
                error_code="ambiguous_producer_outcome" if ambiguous else "worker_execution_failed",
                error_message=str(exc))

        async def finish(outcome: ExecutionOutcome) -> None:
            async with self._repository.session(write=True) as session:
                finished = await session.finish(UUID(command.execution_id), worker_id=self._worker_id,
                    attempt=command.attempt, status=outcome.status, run_id=run_id,
                    processed_cycles=outcome.processed_cycles, total_cycles=outcome.total_cycles,
                    warning_summary=list(outcome.warnings), error_code=outcome.error_code,
                    error_message=outcome.error_message)
                if not finished:
                    raise AmbiguousExecutionError("The worker could not retain its terminal execution receipt")
            job_event("console.job.finished", "Saved backtest terminal receipt committed", job_id=command.execution_id,
                      attempt=command.attempt, run_id=run_id, status=outcome.status,
                      processed_cycles=outcome.processed_cycles, total_cycles=outcome.total_cycles,
                      warning_count=len(outcome.warnings))

        return _BacktestPreparation(True, _ClaimedBacktest(execute, failed, finish, identities))


def deterministic_execution_run_id(execution_id: str, fingerprint: str) -> str:
    """Derive one stable producer run identity from command identity and content."""
    return hashlib.sha256(
        f"console-backtest:{execution_id}:{fingerprint}".encode()
    ).hexdigest()


def deterministic_research_run_id(job_id: str, request_digest: str) -> str:
    """Derive one stable producer run ID from an admitted research request."""
    return hashlib.sha256(
        f"research-backtest:{job_id}:{request_digest}".encode()
    ).hexdigest()


__all__ = [
    "AmbiguousExecutionError",
    "BacktestExecutionWorker",
    "BacktestExecutor",
    "ExecutionOutcome",
    "ProgressSink",
    "ResearchJobExecutionOutcome",
    "ResearchJobExecutor",
    "ResearchJobProgressSink",
    "ResearchJobWorker",
    "LeaseCapableResearchJobStore",
    "deterministic_execution_run_id",
    "deterministic_research_run_id",
]
