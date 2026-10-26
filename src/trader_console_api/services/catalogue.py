"""Catalogue discovery and side-effect-free backtest preflight services."""

from __future__ import annotations

from inspect import isawaitable
from collections.abc import Awaitable
from datetime import datetime, timedelta, timezone
import math
from typing import Literal, Mapping, Protocol, cast
from uuid import UUID

from trader_standard.catalogue import (
    Catalogue,
    CatalogueValidationError,
    ProfileDefinition,
    canonicalize_datetime,
    fingerprint_definition,
    normalize_asset_class,
    normalize_symbols,
    normalize_timeframe,
    maintained_catalogue,
)

from ..contracts import (
    BacktestCatalogueResponse,
    BacktestCoverageCheck,
    BacktestDefinition,
    BacktestPreflightRequest,
    BacktestPreflightResponse,
    CatalogueParameter,
    CatalogueProfile,
    ImplementationLineage,
    PreflightIssue,
)
from ..data_scope_contracts import BacktestDataScopeHandoff, DataScopeEvidenceStatus, SavedDataScope
from ..repositories.database import ConsoleDatabaseUnavailable
from ..repositories.resources import ConsoleResourceRepository


CatalogueDatabaseUnavailable = ConsoleDatabaseUnavailable
AssetClass = Literal["stock", "crypto"]


class ImplementationLineageResolver(Protocol):
    """Research-owned adapter used to resolve and revalidate exact lineage."""

    def resolve(
        self,
        lineage: ImplementationLineage,
        *,
        profile_id: str,
        expected_kind: Literal["strategy", "risk_manager"],
    ) -> ImplementationLineage | Awaitable[ImplementationLineage]:
        """Return the canonical lineage or raise when the admission has drifted."""


class SavedScopeLookup(Protocol):
    """Read-only saved-scope lookup used to qualify an authoring handoff."""

    async def get(self, saved_scope_id: UUID) -> SavedDataScope:
        """Resolve one saved scope in the server-owned Console scope."""


class SnapshotReplayReader(Protocol):
    """Verify exact retained inputs and expose their completed replay coverage."""

    async def coverage(
        self, handoff: BacktestDataScopeHandoff, *, lookback_bars: int,
    ) -> tuple[BacktestCoverageCheck, ...]:
        """Return retained coverage or raise when the snapshot cannot be verified."""


class CatalogueService:
    """Expose immutable allowlisted profile metadata."""

    def __init__(self, catalogue: Catalogue) -> None:
        """Bind a catalogue snapshot to the service."""
        self._catalogue = catalogue

    @classmethod
    def default(cls) -> "CatalogueService":
        """Build the current maintained catalogue snapshot."""
        return cls(maintained_catalogue())

    def describe(self) -> BacktestCatalogueResponse:
        """Return the typed strategy and risk profile catalogue."""
        return BacktestCatalogueResponse(
            catalogue_version=self._catalogue.version,
            strategy_profiles=tuple(_profile(item) for item in self._catalogue.strategies),
            risk_profiles=tuple(_profile(item) for item in self._catalogue.risks),
        )


class PreflightService:
    """Normalize and validate definitions before persistence or execution."""

    def __init__(
        self,
        repository: ConsoleResourceRepository,
        catalogue: Catalogue,
        saved_scope_lookup: SavedScopeLookup | None = None,
        lineage_resolver: ImplementationLineageResolver | None = None,
        snapshot_replay_reader: SnapshotReplayReader | None = None,
    ) -> None:
        """Bind read-only coverage access and an immutable catalogue snapshot."""
        self._repository = repository
        self._catalogue = catalogue
        self._lineage_resolver = lineage_resolver
        self._saved_scope_lookup = saved_scope_lookup
        self._snapshot_replay_reader = snapshot_replay_reader

    @classmethod
    def default(
        cls,
        repository: ConsoleResourceRepository,
        saved_scope_lookup: SavedScopeLookup | None = None,
        lineage_resolver: ImplementationLineageResolver | None = None,
        snapshot_replay_reader: SnapshotReplayReader | None = None,
    ) -> "PreflightService":
        """Bind the current maintained catalogue to a resource repository."""
        return cls(repository, maintained_catalogue(), saved_scope_lookup, lineage_resolver, snapshot_replay_reader)

    async def preflight(self, request: BacktestPreflightRequest) -> BacktestPreflightResponse:
        """Return normalized definition, coverage and issues from one verified input view."""
        from ..equity_snapshot_replay import request_snapshot_verification
        with request_snapshot_verification():
            return await self._preflight(request)

    async def _preflight(self, request: BacktestPreflightRequest) -> BacktestPreflightResponse:
        issues: list[PreflightIssue] = []
        normalized_symbols: tuple[str, ...] | None = None
        asset_class: AssetClass | None = None
        timeframe: str | None = None
        start: datetime | None = None
        end: datetime | None = None
        strategy: ProfileDefinition | None = None
        risk: ProfileDefinition | None = None
        strategy_parameters: dict[str, object] = {}
        risk_parameters: dict[str, object] = {}
        strategy_lineage: ImplementationLineage | None = None
        risk_lineage: ImplementationLineage | None = None

        await self._qualify_data_scope(request, issues)

        try:
            normalized_symbols = normalize_symbols(request.symbols)
        except CatalogueValidationError as exc:
            issues.append(_error("symbols", "invalid_symbols", str(exc)))
        try:
            asset_class = cast(AssetClass, normalize_asset_class(request.asset_class))
        except CatalogueValidationError as exc:
            issues.append(_error("asset_class", "unsupported_asset_class", str(exc)))
        try:
            timeframe = normalize_timeframe(request.timeframe)
        except CatalogueValidationError as exc:
            issues.append(_error("timeframe", "unsupported_timeframe", str(exc)))
        try:
            start = canonicalize_datetime(request.start, field_name="start")
            end = canonicalize_datetime(request.end, field_name="end")
            if end <= start:
                issues.append(_error("end", "invalid_window", "end must be after start"))
            elif end - start > timedelta(days=365) and request.data_scope.source_policy.equity_snapshot_id is None:
                issues.append(_error("end", "window_too_large", "Replay windows are limited to 365 days"))
        except CatalogueValidationError as exc:
            issues.append(_error("start", "invalid_timestamp", str(exc)))

        registered = request.strategy_profile_id.startswith("registered:")
        if registered:
            from .registered_strategies import REGISTERED_CATALOGUE_VERSION
            try:
                if request.strategy_catalogue_version != REGISTERED_CATALOGUE_VERSION:
                    raise ValueError("Registered strategy selection version is unsupported")
                if request.strategy_implementation_lineage is None:
                    raise ValueError("Select an exact admitted registered strategy")
                if request.strategy_implementation_lineage.profile_id != request.strategy_profile_id:
                    raise ValueError("Registered strategy key differs from the selected canonical lineage")
                if not normalized_symbols or asset_class is None or timeframe is None:
                    raise ValueError("Valid symbols, asset class and timeframe are required")
                resolve_profile = getattr(self._lineage_resolver, "resolve_registered_profile", None)
                if resolve_profile is None:
                    raise ValueError("Registered strategy admission resolver is unavailable")
                strategy, strategy_parameters = await resolve_profile(
                    request.strategy_implementation_lineage, parameters=request.strategy_parameters,
                    symbols=normalized_symbols, asset_class=asset_class, timeframe=timeframe,
                )
                issues.append(_warning("strategy_profile_id", "registered_strategy_declarations",
                    f"{strategy.description}; required lookback {strategy.lookback_bars} bars."))
            except Exception as exc:
                issues.append(_error("strategy_profile_id", "registered_strategy_unavailable", str(exc)))
        else:
            try:
                strategy = self._catalogue.get(
                    "strategy", request.strategy_profile_id, request.strategy_catalogue_version
                )
            except CatalogueValidationError as exc:
                issues.append(_error("strategy_profile_id", "unsupported_strategy_profile", str(exc)))
        try:
            risk = self._catalogue.get(
                "risk", request.risk_profile_id, request.risk_catalogue_version
            )
        except CatalogueValidationError as exc:
            issues.append(_error("risk_profile_id", "unsupported_risk_profile", str(exc)))

        if strategy is not None and not registered:
            try:
                strategy_parameters = self._catalogue.normalize_parameters(
                    "strategy",
                    strategy.profile_id,
                    request.strategy_parameters,
                    version=strategy.version,
                )
            except CatalogueValidationError as exc:
                issues.append(_error("strategy_parameters", "invalid_strategy_parameters", str(exc)))
        if risk is not None:
            try:
                risk_parameters = self._catalogue.normalize_parameters(
                    "risk",
                    risk.profile_id,
                    request.risk_parameters,
                    version=risk.version,
                )
            except CatalogueValidationError as exc:
                issues.append(_error("risk_parameters", "invalid_risk_parameters", str(exc)))

        strategy_lineage = await _resolve_lineage(
            request.strategy_implementation_lineage,
            profile_id=strategy.profile_id if strategy is not None else request.strategy_profile_id,
            expected_kind="strategy",
            path="strategy_implementation_lineage",
            resolver=self._lineage_resolver,
            issues=issues,
        )
        risk_lineage = await _resolve_lineage(
            request.risk_implementation_lineage,
            profile_id=risk.profile_id if risk is not None else request.risk_profile_id,
            expected_kind="risk_manager",
            path="risk_implementation_lineage",
            resolver=self._lineage_resolver,
            issues=issues,
        )

        if asset_class is not None and strategy is not None and asset_class not in strategy.supported_asset_classes:
            issues.append(_error("asset_class", "strategy_asset_class_unsupported", f"{strategy.profile_id} does not support {asset_class}"))
        if timeframe is not None and strategy is not None and timeframe not in strategy.supported_timeframes:
            issues.append(_error("timeframe", "strategy_timeframe_unsupported", f"{strategy.profile_id} does not support {timeframe}"))
        if asset_class is not None and risk is not None and asset_class not in risk.supported_asset_classes:
            issues.append(_error("asset_class", "risk_asset_class_unsupported", f"{risk.profile_id} does not support {asset_class}"))
        if timeframe is not None and risk is not None and timeframe not in risk.supported_timeframes:
            issues.append(_error("timeframe", "risk_timeframe_unsupported", f"{risk.profile_id} does not support {timeframe}"))

        if normalized_symbols is not None:
            configured = set(normalized_symbols)
            for position in request.initial_positions:
                try:
                    position_symbol = normalize_symbols((position.symbol,))[0]
                except CatalogueValidationError as exc:
                    issues.append(_error("initial_positions", "invalid_initial_position_symbol", str(exc)))
                    continue
                if position_symbol not in configured:
                    issues.append(_error("initial_positions", "initial_position_outside_scope", f"{position_symbol} is not in symbols"))
                if not math.isfinite(position.qty):
                    issues.append(_error("initial_positions", "invalid_initial_position_qty", f"{position_symbol} qty must be finite"))

        lookback_bars = _lookback_bars(strategy, strategy_parameters)
        coverage: list[BacktestCoverageCheck] = []
        normalized_definition: BacktestDefinition | None = None
        if not any(issue.severity == "error" for issue in issues) and all(
            value is not None for value in (normalized_symbols, asset_class, timeframe, start, end, strategy, risk)
        ) and strategy_lineage is not None and risk_lineage is not None:
            assert normalized_symbols is not None
            assert asset_class is not None
            assert timeframe is not None
            assert start is not None
            assert end is not None
            assert strategy is not None
            assert risk is not None
            normalized_definition = BacktestDefinition(
                display_name=request.display_name.strip(),
                strategy_profile_id=strategy.profile_id,
                strategy_catalogue_version=strategy.version,
                strategy_parameters=strategy_parameters,
                strategy_implementation_lineage=strategy_lineage,
                risk_profile_id=risk.profile_id,
                risk_catalogue_version=risk.version,
                risk_parameters=risk_parameters,
                risk_implementation_lineage=risk_lineage,
                asset_class=asset_class,
                symbols=normalized_symbols,
                timeframe=timeframe,
                start=start,
                end=end,
                initial_cash=request.initial_cash,
                initial_positions=tuple(
                    position.model_copy(update={"symbol": normalize_symbols((position.symbol,))[0]})
                    for position in request.initial_positions
                ),
                assumptions=request.assumptions,
                benchmark_id=request.benchmark_id,
                resource_limits=request.resource_limits,
                data_scope=request.data_scope,
            )
            if request.assumptions.allow_price_carry_forward:
                issues.append(
                    _warning(
                        "assumptions.allow_price_carry_forward",
                        "price_carry_forward_enabled",
                        "Missing marks may use the latest prior bar during replay valuation",
                    )
                )
            frozen_scope = request.data_scope.source_policy.equity_snapshot_id is not None
            if frozen_scope:
                coverage.extend(await self._snapshot_coverage(request.data_scope, lookback_bars, issues))
                coverage_rows = []
                # Retained counts include warmup: a conservative cycle bound for both scopes.
                # Closed exchange hours contain no scheduled strategy evaluations.
                estimated_bars = sum(check.bar_count for check in coverage)
                estimated_cycles = estimated_bars
            else:
                estimated_cycles = _estimate_cycles(start, end, timeframe, len(normalized_symbols))
                estimated_bars = estimated_cycles + lookback_bars * len(normalized_symbols)
                coverage_rows = await self._repository.backtest_coverage(
                    asset_class=asset_class,
                    symbols=normalized_symbols,
                    timeframe=timeframe,
                )
            if estimated_cycles > request.resource_limits.max_cycles:
                issues.append(_error("resource_limits.max_cycles", "cycle_budget_exceeded", f"Estimated cycles {estimated_cycles} exceed the configured limit"))
            if estimated_bars > request.resource_limits.max_bars:
                issues.append(_error("resource_limits.max_bars", "bar_budget_exceeded", f"Estimated bars {estimated_bars} exceed the configured limit"))
            required_start = start - _timeframe_delta(timeframe) * lookback_bars
            for row in coverage_rows:
                first_ts = _as_utc(row.get("first_ts"))
                last_ts = _as_utc(row.get("last_ts"))
                available = first_ts is not None and last_ts is not None and last_ts >= start
                warmup_satisfied = (
                    available and first_ts is not None and first_ts <= required_start
                )
                coverage.append(
                    BacktestCoverageCheck(
                        symbol=str(row["symbol"]),
                        asset_class=asset_class,
                        timeframe=timeframe,
                        first_ts=first_ts,
                        last_ts=last_ts,
                        bar_count=int(row.get("bar_count", 0) or 0),
                        required_start=required_start,
                        requested_end=end,
                        warmup_bars=lookback_bars,
                        available=available,
                        warmup_satisfied=warmup_satisfied,
                    )
                )
            for check in coverage:
                if not check.available:
                    issues.append(_error(f"coverage.{check.symbol}", "data_coverage_missing", "No bars cover the requested replay window"))
                else:
                    if check.last_ts is not None and check.last_ts < end:
                        if frozen_scope and request.assumptions.allow_price_carry_forward:
                            issues.append(_warning(
                                f"coverage.{check.symbol}", "retained_window_ends_after_last_bar",
                                f"Last retained {check.symbol} observation is {check.last_ts.isoformat()}; "
                                "the selected window remains unchanged and valuation uses the configured latest-prior price policy",
                            ))
                        else:
                            issues.append(_error(f"coverage.{check.symbol}", "data_coverage_incomplete", "Bars do not reach the requested end"))
                    if not check.warmup_satisfied:
                        issues.append(_error(f"coverage.{check.symbol}", "warmup_unavailable", f"At least {lookback_bars} warmup bars are required"))

            if not coverage:
                issues.append(_error("coverage", "data_coverage_missing", "No coverage rows were returned"))

        definition_fingerprint = (
            fingerprint_definition(normalized_definition.model_dump(mode="json"))
            if normalized_definition is not None
            else None
        )
        return BacktestPreflightResponse(
            valid=not any(issue.severity == "error" for issue in issues),
            catalogue_version=self._catalogue.version,
            definition_fingerprint=definition_fingerprint,
            normalized_definition=normalized_definition,
            coverage=tuple(coverage),
            issues=tuple(issues),
        )

    async def _snapshot_coverage(
        self, handoff: BacktestDataScopeHandoff, lookback_bars: int,
        issues: list[PreflightIssue],
    ) -> tuple[BacktestCoverageCheck, ...]:
        if self._snapshot_replay_reader is None:
            issues.append(_error("data_scope", "equity_snapshot_unavailable", "No retained equity replay reader is configured"))
            return ()
        try:
            return await self._snapshot_replay_reader.coverage(handoff, lookback_bars=lookback_bars)
        except Exception as exc:
            issues.append(_error("data_scope", "equity_snapshot_unavailable", str(exc)))
            return ()

    async def _qualify_data_scope(
        self,
        request: BacktestPreflightRequest,
        issues: list[PreflightIssue],
    ) -> None:
        """Require the selected saved scope and reject drift or non-active evidence."""
        handoff = request.data_scope
        request_mismatches = _request_scope_mismatches(request, handoff)
        if request_mismatches:
            issues.append(
                _error(
                    "data_scope",
                    "data_scope_mismatch",
                    "Backtest fields do not match the selected saved scope: "
                    + ", ".join(request_mismatches),
                )
            )
        if handoff.evidence_status is not DataScopeEvidenceStatus.ACTIVE:
            code = (
                "data_scope_stale"
                if handoff.evidence_status is DataScopeEvidenceStatus.STALE
                else "data_scope_unavailable"
            )
            issues.append(
                _error(
                    "data_scope.evidence_status",
                    code,
                    handoff.evidence_reason or f"Selected data scope evidence is {handoff.evidence_status.value}.",
                )
            )
        if self._saved_scope_lookup is None:
            issues.append(
                _error(
                    "data_scope.saved_scope_id",
                    "data_scope_unavailable",
                    "No server-owned saved-scope lookup is configured",
                )
            )
            return
        try:
            saved = await self._saved_scope_lookup.get(handoff.saved_scope_id)
        except Exception as exc:
            issues.append(_error("data_scope.saved_scope_id", "data_scope_unavailable", str(exc)))
            return
        mismatches = _scope_mismatches(handoff, saved)
        if mismatches:
            issues.append(
                _error(
                    "data_scope",
                    "data_scope_mismatch",
                    "Selected saved scope does not match the server-owned evidence: "
                    + ", ".join(mismatches),
                )
            )
        if saved.evidence_status is not DataScopeEvidenceStatus.ACTIVE:
            code = (
                "data_scope_stale"
                if saved.evidence_status is DataScopeEvidenceStatus.STALE
                else "data_scope_unavailable"
            )
            issues.append(
                _error(
                    "data_scope.evidence_status",
                    code,
                    saved.evidence_reason or f"Saved data scope evidence is {saved.evidence_status.value}.",
                )
            )


def _profile(profile: ProfileDefinition) -> CatalogueProfile:
    return CatalogueProfile(
        kind=profile.kind,
        profile_id=profile.profile_id,
        version=profile.version,
        name=profile.name,
        description=profile.description,
        parameters=tuple(CatalogueParameter.model_validate(item.to_record()) for item in profile.parameters),
        supported_asset_classes=profile.supported_asset_classes,
        supported_timeframes=profile.supported_timeframes,
        lookback_bars=profile.lookback_bars,
        evidence_requirements=profile.evidence_requirements,
        manager_ids=profile.manager_ids,
        reason_codes=profile.reason_codes,
    )


def _error(path: str, code: str, message: str) -> PreflightIssue:
    return PreflightIssue(severity="error", code=code, path=path, message=message)


def _warning(path: str, code: str, message: str) -> PreflightIssue:
    return PreflightIssue(severity="warning", code=code, path=path, message=message)


async def _resolve_lineage(
    lineage: ImplementationLineage | None,
    *,
    profile_id: str,
    expected_kind: Literal["strategy", "risk_manager"],
    path: str,
    resolver: ImplementationLineageResolver | None,
    issues: list[PreflightIssue],
) -> ImplementationLineage | None:
    """Validate one typed admission projection before definition creation."""
    if lineage is None:
        issues.append(_error(path, "implementation_lineage_missing", "An admitted implementation lineage is required"))
        return None
    if lineage.profile_id != profile_id:
        issues.append(
            _error(path, "implementation_profile_mismatch", f"Lineage profile {lineage.profile_id} does not match {profile_id}")
        )
    if lineage.implementation_kind != expected_kind:
        issues.append(
            _error(path, "implementation_kind_mismatch", f"Lineage kind must be {expected_kind}")
        )
    report = lineage.validation_report
    if report.status != "passed" or not report.valid:
        blockers = "; ".join(report.blockers) or "validation report is blocked"
        issues.append(
            _error(path, "implementation_validation_blocked", f"{report.validation_id}: {blockers}")
        )
    if resolver is not None:
        try:
            resolved = resolver.resolve(lineage, profile_id=profile_id, expected_kind=expected_kind)
            if isawaitable(resolved):
                resolved = await resolved
        except Exception as exc:  # adapter failures become actionable preflight evidence
            issues.append(_error(path, "implementation_lineage_unavailable", str(exc)))
        else:
            if resolved != lineage:
                issues.append(
                    _error(path, "implementation_lineage_drifted", "The admitted implementation lineage changed since authoring")
                )
            return resolved
    return lineage


def _scope_mismatches(handoff: BacktestDataScopeHandoff, saved: SavedDataScope) -> list[str]:
    """Return immutable handoff fields that differ from persisted scope identity."""
    comparisons = (
        ("fingerprint", handoff.fingerprint, saved.fingerprint),
        ("asset_class", handoff.asset_class, saved.asset_class),
        ("symbols", handoff.symbols, saved.symbols),
        ("universe", handoff.universe, saved.universe),
        ("timeframe", handoff.timeframe, saved.timeframe),
        ("interval", handoff.interval, saved.interval),
        ("start", handoff.start, saved.start),
        ("end", handoff.end, saved.end),
        ("source_policy", handoff.source_policy, saved.source_policy),
        ("manifest_artifact_id", handoff.manifest_artifact_id, saved.manifest_artifact_id),
        ("quality_artifact_id", handoff.quality_artifact_id, saved.quality_artifact_id),
        ("evidence_status", handoff.evidence_status, saved.evidence_status),
        ("evidence_reason", handoff.evidence_reason, saved.evidence_reason),
    )
    return [name for name, selected, persisted in comparisons if selected != persisted]


def _request_scope_mismatches(
    request: BacktestPreflightRequest,
    handoff: BacktestDataScopeHandoff,
) -> list[str]:
    """Compare editable draft scope fields to the immutable handoff payload."""
    try:
        request_timeframe = normalize_timeframe(request.timeframe)
    except CatalogueValidationError:
        request_timeframe = request.timeframe
    request_start = request.start.astimezone(timezone.utc)
    request_end = request.end.astimezone(timezone.utc)
    values = (
        ("asset_class", request.asset_class.lower(), handoff.asset_class),
        ("symbols", tuple(sorted({symbol.strip().upper() for symbol in request.symbols})), handoff.symbols),
        ("timeframe", request_timeframe, handoff.timeframe),
        ("start", request_start, handoff.start),
        ("end", request_end, handoff.end),
    )
    return [name for name, request_value, handoff_value in values if request_value != handoff_value]


def _lookback_bars(profile: ProfileDefinition | None, parameters: Mapping[str, object]) -> int:
    if profile is None:
        return 0
    if profile.profile_id == "bollinger_band":
        period = parameters.get("period", profile.lookback_bars - 1)
        if isinstance(period, (int, float, str, bytes, bytearray)):
            return int(period) + 1
        return profile.lookback_bars
    return profile.lookback_bars


def _timeframe_delta(timeframe: str) -> timedelta:
    return {"1Min": timedelta(minutes=1), "1Hour": timedelta(hours=1), "1Day": timedelta(days=1)}[timeframe]


def _estimate_cycles(start: datetime, end: datetime, timeframe: str, symbol_count: int) -> int:
    periods = math.ceil((end - start) / _timeframe_delta(timeframe))
    return max(1, periods) * symbol_count


def _as_utc(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


__all__ = [
    "CatalogueDatabaseUnavailable",
    "CatalogueService",
    "ImplementationLineageResolver",
    "PreflightService",
    "SavedScopeLookup",
]
