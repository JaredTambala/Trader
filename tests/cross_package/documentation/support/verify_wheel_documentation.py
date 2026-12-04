"""Verify that a built Trader wheel contains only formal package documentation.

This script is documentation-test infrastructure and operates only on the wheel
path supplied by the caller; it does not build or install distributions.
"""

from __future__ import annotations

from pathlib import Path
import sys
from zipfile import ZipFile


PACKAGE_NAMES = (
    "trader",
    "trader_standard",
    "trader_research",
    "trader_mcp",
    "trader_agents",
    "trader_mlflow",
    "trader_console_api",
)
REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFINITION_REVIEW = "trader_agents/skills/definition-review/SKILL.md"


def verify_wheel(wheel_path: Path) -> None:
    """Raise when required package-owned documents are absent from a wheel."""
    with ZipFile(wheel_path) as wheel:
        names = set(wheel.namelist())
        if _DEFINITION_REVIEW not in names:
            raise SystemExit(f"Wheel is missing the reviewed Supervisor skill: {_DEFINITION_REVIEW}")
        if wheel.read(_DEFINITION_REVIEW) != (REPO_ROOT / "src" / _DEFINITION_REVIEW).read_bytes():
            raise SystemExit(f"Wheel contains differing Supervisor skill bytes: {_DEFINITION_REVIEW}")
        glossary = "trader_agents/model_runtime/glossary.md"
        if glossary not in names or wheel.read(glossary) != (REPO_ROOT / "src" / glossary).read_bytes():
            raise SystemExit("Wheel lacks the exact research vocabulary used by the agent runtime")
    stale = sorted(name for name in names if name.endswith('.py')
                   and name.split('/')[0] in PACKAGE_NAMES
                   and not (REPO_ROOT / 'src' / name).is_file())
    if stale:
        raise SystemExit("Wheel contains retired source files:\n" + "\n".join(stale))
    expected = {f"{package}/docs/formal/{page}.md" for package in PACKAGE_NAMES for page in ("index", "api")}
    shipped = {
        name for name in names
        if name.split("/")[0] in PACKAGE_NAMES and name != _DEFINITION_REVIEW
        and ("/docs/" in name or name.endswith("/README.md"))
        and name.endswith((".md", ".ipynb"))
    }
    if shipped != expected:
        raise SystemExit(f"Formal wheel documentation mismatch: missing={sorted(expected - shipped)}, extra={sorted(shipped - expected)}")


def main(arguments: list[str] | None = None) -> None:
    """Verify the single wheel path supplied on the command line."""
    values = list(sys.argv[1:] if arguments is None else arguments)
    if len(values) != 1:
        raise SystemExit("usage: verify_wheel_documentation.py PATH_TO_WHEEL")
    verify_wheel(Path(values[0]))


if __name__ == "__main__":
    main()
