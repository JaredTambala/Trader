"""Verify that a built Trader wheel contains every package-owned document.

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
    stale = sorted(name for name in names if name.endswith('.py')
                   and name.split('/')[0] in PACKAGE_NAMES
                   and not (REPO_ROOT / 'src' / name).is_file())
    if stale:
        raise SystemExit("Wheel contains retired source files:\n" + "\n".join(stale))
    expected: set[str] = set()
    for package_name in PACKAGE_NAMES:
        source_package = REPO_ROOT / "src" / package_name
        expected.add(f"{package_name}/README.md")
        expected.update(
            f"{package_name}/docs/{path.name}"
            for path in (source_package / "docs").iterdir()
            if path.is_file() and path.suffix in {".md", ".ipynb"}
        )
    missing = sorted(expected - names)
    if missing:
        raise SystemExit("Wheel is missing package documentation:\n" + "\n".join(missing))


def main(arguments: list[str] | None = None) -> None:
    """Verify the single wheel path supplied on the command line."""
    values = list(sys.argv[1:] if arguments is None else arguments)
    if len(values) != 1:
        raise SystemExit("usage: verify_wheel_documentation.py PATH_TO_WHEEL")
    verify_wheel(Path(values[0]))


if __name__ == "__main__":
    main()
