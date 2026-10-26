"""Adapter from Console authoring lineage to research-owned admission evidence."""

from __future__ import annotations

from typing import Any, Literal

from trader_standard.catalogue import ProfileDefinition

from trader_research.experiments.implementations import load_passed_implementation, maintained_implementation
from trader_research.foundation.artifacts import ResearchArtifactStore

from ..contracts import ImplementationLineage, ImplementationValidationReport


class ResearchArtifactLineageResolver:
    """Resolve exact passed implementation evidence without importing user code."""

    def __init__(self, store: ResearchArtifactStore) -> None:
        """Bind the already-composed research artifact store."""
        self._store = store

    def resolve(
        self,
        lineage: ImplementationLineage,
        *,
        profile_id: str,
        expected_kind: Literal["strategy", "risk_manager"],
    ) -> ImplementationLineage:
        """Re-read and compare version, kind, source digest, and report identity."""
        implementation, report = load_passed_implementation(
            self._store,
            lineage.implementation_validation_id,
            expected_kind=expected_kind,
        )
        for kind, identity in (("implementation_version", implementation.implementation_version_id),
                               ("implementation_validation_report", lineage.implementation_validation_id)):
            record = self._store.load_artifact_record(kind, identity)
            if (record.domain_owner != "Experiments" or record.status != record.payload.get("status")
                    or record.source_hash != implementation.source_hash):
                raise ValueError("Implementation admission record provenance differs from canonical evidence")
        if implementation.implementation_version_id != lineage.implementation_version_id:
            raise ValueError("implementation version ID drifted from research admission")
        if implementation.implementation_kind != lineage.implementation_kind:
            raise ValueError("implementation kind drifted from research admission")
        if implementation.source_hash != lineage.source_hash:
            raise ValueError("implementation source hash drifted from research admission")
        if implementation.name != lineage.implementation_name:
            raise ValueError("implementation name drifted from research admission")
        if implementation.version != lineage.implementation_version:
            raise ValueError("implementation version drifted from research admission")
        metadata_profile = str(implementation.metadata.get("profile_id") or "")
        if metadata_profile and metadata_profile != profile_id:
            raise ValueError("implementation profile drifted from selected catalogue profile")
        canonical_report = ImplementationValidationReport.model_validate(
            {
                "validation_id": report["validation_id"],
                "implementation_version_id": report["implementation_version_id"],
                "implementation_kind": report["implementation_kind"],
                "source_hash": report["source_hash"],
                "status": report["status"],
                "valid": report["valid"],
                "blockers": tuple(str(item) for item in report.get("blockers") or ()),
                "warnings": tuple(str(item) for item in report.get("warnings") or ()),
            }
        )
        return lineage.model_copy(update={"validation_report": canonical_report})


class MaintainedResearchArtifactLineageResolver(ResearchArtifactLineageResolver):
    """Require the actual current server-owned profile as well as canonical admission.

    Normal maintained definition preflight and execution use this stricter
    boundary. Generic researcher revisions retain their separate canonical
    resolver for custom Research specification consumers.
    """

    def resolve(self, lineage: ImplementationLineage, *, profile_id: str,
                expected_kind: Literal["strategy", "risk_manager"]) -> ImplementationLineage:
        """Reject a passed report that names another implementation of this profile."""
        resolved = super().resolve(lineage, profile_id=profile_id, expected_kind=expected_kind)
        implementation, _ = load_passed_implementation(self._store, lineage.implementation_validation_id,
                                                       expected_kind=expected_kind)
        expected = maintained_implementation(expected_kind, profile_id)
        if implementation.to_dict() != expected.to_dict():
            raise ValueError("Implementation admission differs from current server-owned maintained profile")
        return resolved


__all__ = ["ResearchArtifactLineageResolver", "MaintainedResearchArtifactLineageResolver", "PooledResearchArtifactLineageResolver"]


class PooledResearchArtifactLineageResolver:
    """Resolve canonical evidence through the normal asynchronous Console pool.

    SQL runs inside a bounded read-only repeatable snapshot. Current installed
    source checks run off the event loop; no pool, source execution or network
    client is created by the canonical synchronous resolver.
    """

    def __init__(self, database) -> None:
        self._database = database

    async def resolve(self, lineage: ImplementationLineage, *, profile_id: str,
                      expected_kind: Literal["strategy", "risk_manager"]) -> ImplementationLineage:
        """Re-read the exact version/report and verify current maintained source."""
        import asyncio
        from ..repositories.implementation_admissions import load_implementation_snapshot
        async with self._database.transaction(repeatable_read=True) as connection:
            snapshot = await load_implementation_snapshot(connection, (lineage.implementation_version_id,),
                                                          lineage.implementation_validation_id)
        return await asyncio.to_thread(resolve_console_lineage, snapshot, lineage, profile_id=profile_id, expected_kind=expected_kind)

    async def resolve_registered_profile(self, lineage: ImplementationLineage, *, parameters: dict[str, Any],
                                         symbols: tuple[str, ...], asset_class: str,
                                         timeframe: str) -> tuple[ProfileDefinition, dict[str, Any]]:
        """Inspect selected managed declarations without invoking a producer decision."""
        import asyncio
        from ..repositories.implementation_admissions import load_implementation_snapshot
        from .registered_strategies import resolve_registered_profile
        async with self._database.transaction(repeatable_read=True) as connection:
            snapshot = await load_implementation_snapshot(connection, (lineage.implementation_version_id,),
                                                          lineage.implementation_validation_id)
        return await asyncio.to_thread(resolve_registered_profile, snapshot, lineage, parameters=parameters,
                                       symbols=symbols, asset_class=asset_class, timeframe=timeframe)


def resolve_console_lineage(store: ResearchArtifactStore, lineage: ImplementationLineage, *, profile_id: str,
                            expected_kind: Literal["strategy", "risk_manager"]) -> ImplementationLineage:
    """Dispatch exact registered versions or existing maintained profiles through their real admission."""
    if profile_id.startswith("registered:"):
        if expected_kind != "strategy" or lineage.profile_id != profile_id:
            raise ValueError("Only exact registered strategy selections are supported")
        from .registered_strategies import load_registered_strategy
        load_registered_strategy(store, lineage)
        return lineage
    return MaintainedResearchArtifactLineageResolver(store).resolve(lineage, profile_id=profile_id, expected_kind=expected_kind)
