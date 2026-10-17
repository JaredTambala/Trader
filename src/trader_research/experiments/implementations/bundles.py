"""Content identities for Python modules and an exact installed research environment.

No dependencies are installed here. A bundle declares code, numerical package
versions, runtime identity and seeds; execution fails if that environment cannot
be reproduced. This is reproducibility validation, not Python sandboxing.
"""

from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
import hashlib
import platform
import sys
from types import MappingProxyType
from typing import Mapping

from trader_research.foundation import stable_research_id


NUMERICAL_PACKAGES = ("numpy", "pandas", "scipy")


def runtime_python_sources(root: Path) -> tuple[Path, ...]:
    """List the exact trusted source set shared by identity and worker copying.

    Args:
        root: Installed or editable distribution source directory.

    Returns:
        Sorted package Python files plus the explicit standalone logging module.
        No checkout data, credentials or unrelated root files are included.
    """
    sources = [root / "trader_logging.py"]
    for package in sorted(root.glob("trader*")):
        if package.is_dir():
            sources.extend(package.rglob("*.py"))
    return tuple(sorted(sources))


def capture_python_environment() -> dict[str, object]:
    """Capture installed distributions and platform/runtime code without network IO.

    Exact versions of all installed distributions are retained so transitive
    dependencies cannot drift silently. Core Trader source content is also pinned
    because an editable checkout may change without a distribution-version bump.
    """
    versions = {
        dist.metadata["Name"].lower().replace("_", "-"): dist.version
        for dist in metadata.distributions()
        if dist.metadata["Name"]
    }
    for name in NUMERICAL_PACKAGES:
        if name not in versions:
            raise ValueError(
                f"Qualified numerical environment unavailable: missing {name}"
            )
    root = Path(__file__).resolve().parents[3]
    digest = hashlib.sha256()
    for path in runtime_python_sources(root):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "distributions": dict(sorted(versions.items())),
        "trader_code_digest": digest.hexdigest(),
    }


@dataclass(frozen=True)
class PythonSourceBundle:
    """Immutable module sources, explicit entry module, environment and random seeds."""

    sources: Mapping[str, str]
    entry_module: str
    environment: Mapping[str, object]
    seeds: Mapping[str, int]

    def __post_init__(self) -> None:
        """Reject ambiguous module names, incomplete locks and unbounded source."""
        if (
            not isinstance(self.sources, Mapping)
            or not isinstance(self.environment, Mapping)
            or not isinstance(self.seeds, Mapping)
        ):
            raise ValueError("Bundle sources, environment and seeds must be mappings")
        if not isinstance(self.entry_module, str):
            raise ValueError("Bundle entry_module must be a string")
        sources = dict(self.sources)
        if not sources or len(sources) > 64 or self.entry_module not in sources:
            raise ValueError(
                "Bundle requires 1–64 modules and an existing entry_module"
            )
        for name, source in sources.items():
            if (
                not isinstance(name, str)
                or not name.isidentifier()
                or name.startswith("_")
            ):
                raise ValueError(
                    "Bundle module names must be plain Python identifiers without leading underscores"
                )
            if (
                name in NUMERICAL_PACKAGES
                or name in sys.stdlib_module_names
                or name.startswith("trader")
            ):
                raise ValueError(f"Bundle module shadows a runtime dependency: {name}")
            if not isinstance(source, str) or not source.strip():
                raise ValueError("Bundle modules require nonempty Python source")
        if sum(len(source.encode()) for source in sources.values()) > 512_000:
            raise ValueError("Bundle exceeds the 512000-byte source limit")
        env = dict(self.environment)
        if set(env) != {
            "python",
            "platform",
            "machine",
            "distributions",
            "trader_code_digest",
        }:
            raise ValueError("Bundle requires a complete captured Python environment")
        if any(not isinstance(env[key], str) or not env[key]
               for key in ("python", "platform", "machine", "trader_code_digest")):
            raise ValueError("Python runtime identity fields must be nonempty strings")
        distributions = env["distributions"]
        if not isinstance(distributions, Mapping) or any(
            not distributions.get(n) for n in NUMERICAL_PACKAGES
        ):
            raise ValueError("Bundle environment must pin numpy, pandas and scipy")
        if any(
            not isinstance(k, str) or not isinstance(v, str) or not v
            for k, v in distributions.items()
        ):
            raise ValueError("Distribution lock must contain exact version strings")
        env["distributions"] = MappingProxyType(dict(distributions))
        if any(
            not isinstance(k, str) or not isinstance(v, int) or isinstance(v, bool)
            for k, v in self.seeds.items()
        ):
            raise ValueError("Bundle seeds must be named integers")
        object.__setattr__(self, "sources", MappingProxyType(sources))
        object.__setattr__(self, "environment", MappingProxyType(env))
        object.__setattr__(self, "seeds", MappingProxyType(dict(self.seeds)))

    def to_dict(self) -> dict[str, object]:
        """Return canonical JSON-compatible content and its identity."""
        distributions = self.environment["distributions"]
        if not isinstance(distributions, Mapping):
            raise ValueError("Bundle distribution lock must be a mapping")
        environment = {**self.environment, "distributions": dict(distributions)}
        payload = {
            "sources": dict(self.sources),
            "entry_module": self.entry_module,
            "environment": environment,
            "environment_digest": stable_research_id("python_environment", environment),
            "seeds": dict(self.seeds),
        }
        return {**payload, "bundle_id": stable_research_id("python_bundle", payload)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> "PythonSourceBundle":
        """Revalidate the complete bundle and reject modified persisted content."""
        if set(payload) != {
            "sources",
            "entry_module",
            "environment",
            "seeds",
            "bundle_id",
            "environment_digest",
        }:
            raise ValueError("Invalid Python bundle fields")
        sources, entry, environment, seeds = (
            payload["sources"], payload["entry_module"], payload["environment"], payload["seeds"]
        )
        if (not isinstance(sources, Mapping) or not isinstance(entry, str)
                or not isinstance(environment, Mapping) or not isinstance(seeds, Mapping)):
            raise ValueError("Invalid Python bundle source, entrypoint, environment or seed types")
        bundle = cls(sources, entry, environment, seeds)
        if (
            bundle.to_dict()["bundle_id"] != payload["bundle_id"]
            or bundle.to_dict()["environment_digest"] != payload["environment_digest"]
        ):
            raise ValueError("Python bundle identity does not match its content")
        return bundle

    def verify_environment(self) -> None:
        """Fail before loading code if validation/execution environments differ."""
        actual = capture_python_environment()
        expected = self.environment
        if actual != expected:
            changed = sorted(key for key in actual if actual[key] != expected[key])
            raise ValueError(
                "Python bundle environment unavailable or changed: "
                + ", ".join(changed)
            )
