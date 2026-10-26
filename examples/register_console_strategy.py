"""Register the existing repository Python strategy for isolated Console selection."""

import argparse
import json
import math
import os

from trader_research.foundation import ApplicationResult
from trader_research.foundation.artifacts import ResearchArtifactStore
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

from examples.python_research_journey import ORDER, submit_revision


def register_example_strategy(artifact_store: ResearchArtifactStore, *, threshold: float = 105) -> ApplicationResult:
    """Submit the editable strategy/helper with the exact oracle for its known 100-price case."""
    if isinstance(threshold, bool) or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite number")
    value = int(threshold) if float(threshold).is_integer() else threshold
    expected = (ORDER,) if 100 < threshold else ()
    return submit_revision(artifact_store, "strategy", value, expected)


def _finite_threshold(value: str) -> float:
    """Reject nonfinite CLI thresholds before any artifact database is opened."""
    try:
        threshold = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("threshold must be a finite number") from exc
    if not math.isfinite(threshold):
        raise argparse.ArgumentTypeError("threshold must be a finite number")
    return threshold


def main() -> None:
    """Register into an explicitly configured existing artifact database, without running a backtest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=_finite_threshold, default=105,
                        help="Entry threshold retained in the source helper; default 105.")
    arguments = parser.parse_args()
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        raise ValueError("Set TRADER_CONSOLE_DATABASE_URL to the intended existing Console artifact database")
    store = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
    try:
        result = register_example_strategy(store, threshold=arguments.threshold)
        if not result.ok:
            raise ValueError(f"Python registration/admission blocked: {result.errors}")
        implementation = result.data["implementation_version"]
        report = result.data["implementation_validation_report"]
        print(json.dumps({"implementation_version_id": implementation["implementation_version_id"],
                          "implementation_validation_id": report["validation_id"],
                          "source_hash": implementation["source_hash"], "status": report["status"]}))
    finally:
        store.close()


if __name__ == "__main__":
    main()
