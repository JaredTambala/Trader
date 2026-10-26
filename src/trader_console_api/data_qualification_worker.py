"""Restart-safe qualification worker over retained existing data, never provider loading."""

import asyncio
from contextlib import suppress

from .diagnostics import console_logging, correlate, emit
from .repositories.data_qualification_jobs import ClaimedDataQualification
from .repositories.data_qualifications import DataQualificationConflict
from .services.data_qualifications import DataQualificationService


class DataQualificationWorker:
    """Own bounded leases while the canonical Data service computes and atomically retains.

    Worker loss before commit permits replay of the same qualification identity.
    Completion publishes the artifacts, saved scope, receipt and job in one transaction.
    """

    def __init__(self, service: DataQualificationService, *, worker_id: str,
                 lease_seconds: int = 60, max_attempts: int = 3) -> None:
        """Bind explicit worker identity, positive lease duration and bounded attempt count."""
        if not worker_id.strip() or lease_seconds < 1 or max_attempts < 1:
            raise ValueError("Worker identity, positive lease duration and attempt count are required")
        self.service, self.worker_id = service, worker_id
        self.lease_seconds, self.max_attempts = lease_seconds, max_attempts

    async def run_once(self) -> bool:
        """Claim at most one command, returning false when no eligible work remains."""
        async with self.service.jobs.session() as session:
            claim = await session.claim(self.worker_id, self.lease_seconds, self.max_attempts)
        if claim is None:
            return False
        with console_logging(), correlate({"job_id": str(claim.job.qualification_id), "attempt_id": str(claim.job.attempt)}):
            emit("console.job.claimed", "Data qualification claim committed", kind="data_qualification")
            await self._execute(claim)
        return True

    async def _execute(self, claim: ClaimedDataQualification) -> None:
        phase = "reading_source"
        lost = False
        finalizing = False
        heartbeat_lock = asyncio.Lock()

        async def renew(*, background: bool = False) -> None:
            nonlocal lost
            async with heartbeat_lock:
                if background and finalizing:
                    return
                async with self.service.jobs.session() as session:
                    if not await session.heartbeat(claim, self.lease_seconds, phase):
                        lost = True
                        raise DataQualificationConflict("Qualification worker lease was lost")

        async def progress(value: str) -> None:
            nonlocal phase, finalizing
            if lost:
                raise DataQualificationConflict("Qualification worker lease was lost")
            phase = value
            if value == "retaining":
                # Stop independent updates before the final repeatable-read write snapshot.
                finalizing = True
            await renew()

        async def heartbeat() -> None:
            nonlocal lost
            while True:
                await asyncio.sleep(max(0.1, self.lease_seconds / 3))
                try:
                    if not finalizing:
                        await renew(background=True)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    lost = True
                    emit("console.job.heartbeat_failed", "Qualification heartbeat failed", level="ERROR")
                    return

        heartbeat_task = asyncio.create_task(heartbeat())
        try:
            await self.service.execute_claim(claim, progress)
            emit("console.job.finished", "Qualification receipt committed", status="completed")
        except asyncio.CancelledError:
            emit("console.job.cancelled", "Qualification interrupted; lease recovery will retain the same identity", level="WARNING")
            raise
        except Exception as exc:
            async with self.service.jobs.session() as session:
                await session.fail(claim, str(exc))
            emit("console.job.finished", "Qualification failed or ownership expired", status="failed", level="ERROR")
        finally:
            heartbeat_task.cancel()
            with suppress(asyncio.CancelledError):
                await heartbeat_task
