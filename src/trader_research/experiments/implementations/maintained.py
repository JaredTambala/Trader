"""Pin maintained runtime code to canonical implementation admission.

Only the declared profiles are executable through this boundary. Source manifests
include the maintained package and the core runtime package, so importing a stable factory name cannot hide installed-code drift.
"""

from importlib import import_module
from pathlib import Path
from typing import Literal

from trader_standard.catalogue import maintained_catalogue
from trader_research.foundation import json_payload_hash, source_hash

from .domain import ImplementationVersion, build_implementation_version

MaintainedKind = Literal["strategy", "risk_manager"]
MAINTAINED_PROFILES: tuple[tuple[MaintainedKind, str], ...] = (
    ("strategy", "bollinger_band"),
    ("risk_manager", "max_orders_per_run"),
    ("risk_manager", "max_position_usd_per_symbol"),
)
_SOURCE_MODULES = ("trader_standard", "trader")


def maintained_source_manifest() -> dict[str, str]:
    """Hash installed Python source for the explicit maintained dependency boundary.

    Returns:
        Stable module-relative names and SHA256 values; filesystem paths and
        source bodies are excluded. Missing installed source fails closed.
    """
    manifest = {}
    for name in _SOURCE_MODULES:
        module = import_module(name)
        location = Path(str(module.__file__))
        if location.name == "__init__.py":
            files = sorted(location.parent.rglob("*.py"))
            for file in files:
                manifest[name + "/" + file.relative_to(location.parent).as_posix()] = source_hash(file.read_text(encoding="utf-8"))
        else:
            manifest[name] = source_hash(location.read_text(encoding="utf-8"))
    return manifest


def maintained_implementation(kind: MaintainedKind, profile_id: str) -> ImplementationVersion:
    """Build the exact server-owned implementation without executing its factory.

    The adapter source, parameter schema, catalogue version and installed source
    manifest all enter canonical version identity. Unknown profiles raise
    ``ValueError``; caller-supplied imports and code are never accepted.
    """
    if (kind, profile_id) not in MAINTAINED_PROFILES:
        raise ValueError("Unsupported maintained implementation profile")
    catalogue = maintained_catalogue()
    profile = catalogue.get("strategy" if kind == "strategy" else "risk", profile_id)
    if kind == "strategy":
        code = (
            "from trader_standard.strategies import build_bollinger_band_strategy\n\n"
            "def build_strategy(**kwargs):\n    return build_bollinger_band_strategy(**kwargs)\n"
        )
        factory = "build_strategy"
    else:
        class_name = {"max_orders_per_run": "MaxOrdersPerRunRiskManager",
                      "max_position_usd_per_symbol": "MaxPositionUsdPerSymbolRiskManager"}[profile_id]
        code = f"from trader_standard.risk import {class_name}\n\ndef build_risk_manager(**kwargs):\n    return {class_name}(**kwargs)\n"
        factory = "build_risk_manager"
    properties = {}
    for parameter in profile.parameters:
        fields = {"type": parameter.value_type, "default": parameter.default}
        if parameter.minimum is not None:
            fields["minimum"] = parameter.minimum
        if parameter.maximum is not None:
            fields["maximum"] = parameter.maximum
        properties[parameter.name] = fields
    manifest = maintained_source_manifest()
    return build_implementation_version(
        implementation_kind=kind, name=profile.name, version=profile.version,
        source_code=code, class_name=None, factory_name=factory,
        parameter_schema={"type": "object", "properties": properties}, dependencies=("trader_standard",),
        authoring_origin="maintained", capabilities=("backtest_only",), runtime_requirements=None,
        resource_bounds=None, provenance_refs=None,
        metadata={"profile_id": profile_id, "catalogue_version": catalogue.version,
                  "maintained_source_manifest": manifest, "source_manifest_sha256": json_payload_hash(manifest),
                  **({"portfolio_mode": "per_symbol_independent"} if kind == "strategy" else {})},
    )


def verify_maintained_implementation(implementation: ImplementationVersion) -> None:
    """Reject a maintained version when installed source or any declaration differs.

    Supplied implementations retain their own admission contract. A maintained
    marker requires the complete current canonical version; removing its manifest
    or substituting a wrapper is never accepted as a maintained implementation.
    """
    if implementation.authoring_origin != "maintained" and "maintained_source_manifest" not in implementation.metadata:
        return
    kind = implementation.implementation_kind
    profile = str(implementation.metadata.get("profile_id") or "")
    if kind == "strategy":
        expected = maintained_implementation("strategy", profile)
    elif kind == "risk_manager":
        expected = maintained_implementation("risk_manager", profile)
    else:
        raise ValueError("Maintained implementation kind is unsupported")
    if implementation.to_dict() != expected.to_dict():
        raise ValueError("Maintained implementation differs from current server-owned source; refresh and explicitly readmit")
