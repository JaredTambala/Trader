"""Pin an isolated qualification checkout without invoking a model or database.

The caller creates the isolated checkout. This helper records its exact Python
source and dependency lock once; subsequent readers reject source or lock drift.
The record is development evidence and does not confer release acceptance.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path


def source_inventory(root: Path) -> dict[str, str]:
    """Hash every Python source file using its checkout-relative path."""
    if not (root / "src").is_dir():
        raise ValueError("qualification checkout requires a src directory")
    return {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in sorted((root / "src").rglob("*.py"))}


def _digest(inventory: dict[str, str]) -> str:
    return sha256(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def write_source_identity(root: Path) -> Path:
    """Record exact source and lock pins once, refusing a changed capture.

    Args:
        root: An explicitly selected, already isolated qualification checkout.

    Returns:
        Path to the new verification-source-identity.json record.

    Raises:
        FileExistsError: A prior record exists; never overwrite its provenance.
        ValueError: Source or the lock changed during capture.
    """
    root = root.resolve()
    before = source_inventory(root)
    lock = sha256((root / "uv.lock").read_bytes()).hexdigest()
    record = {"purpose": "isolated development qualification checkout",
              "source_root": str(root), "snapshot": str(root),
              "source_files": before, "source_sha256": _digest(before),
              "dependency_lock_sha256": lock, "release_acceptance": False}
    if before != source_inventory(root) or lock != sha256((root / "uv.lock").read_bytes()).hexdigest():
        raise ValueError("qualification source or dependency lock changed during capture")
    path = root / "verification-source-identity.json"
    with path.open("x", encoding="utf-8") as target:
        target.write(json.dumps(record, indent=2) + "\n")
    return path


def read_source_identity(root: Path) -> dict:
    """Return retained provenance only while its exact source and lock still match."""
    record = json.loads((root / "verification-source-identity.json").read_text())
    actual = source_inventory(root)
    if (actual != record["source_files"] or _digest(actual) != record["source_sha256"]
            or sha256((root / "uv.lock").read_bytes()).hexdigest() != record["dependency_lock_sha256"]):
        raise ValueError("qualification source or dependency lock changed")
    return record


def main() -> None:
    """Pin an explicit checkout; this command performs no inference or provisioning."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    options = parser.parse_args()
    print(write_source_identity(options.root))


if __name__ == "__main__":
    main()
