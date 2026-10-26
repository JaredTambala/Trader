"""Connect exact admitted Python versions to existing Console preflight and execution."""

from collections.abc import Mapping
import json
from typing import Any

from trader_research.experiments.implementations import (
    ImplementationVersion, close_runtime_instance, instantiate_strategy,
    load_passed_implementation, parameter_defaults, validate_parameters,
)
from trader_research.foundation.artifacts import ResearchArtifactStore
from trader_standard.catalogue import ProfileDefinition

from ..contracts import ImplementationLineage, ImplementationValidationReport

REGISTERED_CATALOGUE_VERSION = "registered-python-1"


def registered_profile_id(implementation_id: str) -> str:
    """Derive a Console selection key from a canonical registered version identity."""
    return "registered:" + implementation_id


def registered_lineage(implementation: ImplementationVersion, report: Mapping[str, Any]) -> ImplementationLineage:
    """Project the same canonical admission fields already retained by Console definitions."""
    return ImplementationLineage(
        profile_id=registered_profile_id(implementation.implementation_version_id),
        implementation_version_id=implementation.implementation_version_id,
        implementation_kind="strategy", implementation_name=implementation.name,
        implementation_version=implementation.version, source_hash=implementation.source_hash,
        implementation_validation_id=str(report["validation_id"]), decision="exact_reuse",
        validation_report=ImplementationValidationReport.model_validate({
            key: report[key] for key in ("validation_id", "implementation_version_id", "implementation_kind",
                                        "source_hash", "status", "valid", "blockers", "warnings")
        }),
    )


def load_registered_strategy(store: ResearchArtifactStore, lineage: ImplementationLineage) -> ImplementationVersion:
    """Require canonical identity, exact admission and managed execution before constructing code."""
    from .implementation_lineage import ResearchArtifactLineageResolver
    implementation, report = load_passed_implementation(store, lineage.implementation_validation_id, expected_kind="strategy")
    if lineage.profile_id != registered_profile_id(implementation.implementation_version_id):
        raise ValueError("Registered strategy selection does not match its exact implementation identity")
    if implementation.runtime_requirements["execution_profile"] != "linux_bwrap":
        raise ValueError("Console registered strategies require admitted linux_bwrap isolation")
    if implementation.runtime_requirements.get("prediction_requirements"):
        raise ValueError("Console registered strategies do not yet compose prediction bindings")
    resolved = ResearchArtifactLineageResolver(store).resolve(lineage, profile_id=lineage.profile_id, expected_kind="strategy")
    if resolved != lineage or registered_lineage(implementation, report) != lineage:
        raise ValueError("Registered strategy admission changed since selection")
    return implementation


def registered_parameters(implementation: ImplementationVersion, parameters: Mapping[str, Any]) -> dict[str, Any]:
    """Reuse canonical defaults and scalar schema validation without translating unsupported fields."""
    properties = implementation.parameter_schema.get("properties", {})
    if not isinstance(properties, Mapping) or any(
        not isinstance(spec, Mapping) or spec.get("type") not in {"integer", "number", "boolean", "string"}
        for spec in properties.values()
    ):
        raise ValueError("Console registered strategy parameters require declared scalar types")
    normalized = {**parameter_defaults(implementation.parameter_schema), **dict(parameters)}
    json.dumps(normalized, allow_nan=False)
    blockers = validate_parameters(implementation.parameter_schema, normalized)
    if blockers:
        raise ValueError("; ".join(blockers))
    return normalized


def resolve_registered_profile(store: ResearchArtifactStore, lineage: ImplementationLineage, *,
                               parameters: Mapping[str, Any], symbols: tuple[str, ...],
                               asset_class: str, timeframe: str) -> tuple[ProfileDefinition, dict[str, Any]]:
    """Read real factory declarations in the existing isolated host, then close it before replay.

    This bounded initialization executes no strategy decisions and receives no source,
    import path, broker or database authority from a browser.
    """
    implementation = load_registered_strategy(store, lineage)
    normalized = registered_parameters(implementation, parameters)
    strategy = instantiate_strategy(implementation, symbols=list(symbols), asset_class=asset_class,
                                    timeframe=timeframe, parameters=normalized)
    try:
        return ProfileDefinition(
            kind="strategy", profile_id=lineage.profile_id, version=REGISTERED_CATALOGUE_VERSION,
            name=implementation.name, description=f"Registered Python · {strategy.evaluation_scope}",
            parameters=(), supported_asset_classes=(asset_class,), supported_timeframes=(timeframe,),
            lookback_bars=strategy.required_lookback, evidence_requirements=("orders", "fills", "positions"),
        ), normalized
    finally:
        close_runtime_instance(strategy)
