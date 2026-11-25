"""Compare four illustrative equity signals and retain the family-level result.

Run from the checkout with ``python -m examples.first_signal_review --output-dir DIR``.
The input p-values are supplied teaching data. Only the multiple-testing correction
is calculated. The example needs no prices, credentials, network or database.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from trader_research.knowledge import (
    EvidenceReference,
    MethodCard,
    StoreBackedApprovedMethodCardReader,
)
from trader_research.knowledge.store import JsonKnowledgeStore
from trader_research.methodology import math_run_multiple_testing_report


METHOD_ID = "benjamini_hochberg"
CARD_ID = "tutorial_benjamini_hochberg_v1"
MEASUREMENTS = ((5, 0.01), (10, 0.04), (20, 0.03), (60, 0.20))


def _tutorial_method_card() -> MethodCard:
    """Supply the example's explicitly local approval of the correction method."""
    return MethodCard(
        method_card_id=CARD_ID,
        method_card_set_id="tutorial_multiple_testing",
        revision_number=1,
        method_id=METHOD_ID,
        family="multiple_testing",
        title="Benjamini–Hochberg correction for the four-signal tutorial",
        status="approved",
        approved_by="offline_tutorial_fixture",
        approval_note="Teaching fixture for this exercise only.",
        assumptions=("The four candidates are declared together.",),
        inputs=("One unitless p-value in [0, 1] per candidate.",),
        outputs=("Adjusted p-values and IDs passing the family-level threshold.",),
        failure_modes=("Missing, duplicated or out-of-range p-values.",),
        source_methodology_candidate_id="tutorial_multiple_testing",
        evidence_refs=(
            EvidenceReference(
                source_id="tutorial_maintained_method_contract",
                locator={
                    "path": "src/trader_research/methodology/maintained_method_contracts.json",
                    "method_id": METHOD_ID,
                },
            ),
        ),
        validation_refs=(
            {
                "kind": "repository_example_check",
                "path": "tests/trader_research/methodology/test_multiple_testing.py",
            },
        ),
    )


def run_review(output_dir: Path) -> Path:
    """Apply the research service and return the path to the complete JSON report.

    Args:
        output_dir: Directory in which to retain the multiple-testing report.

    Returns:
        The persisted report path. Rerunning with identical inputs reuses it.

    Raises:
        ValueError: If the research service reports a blocked comparison.
        FileExistsError: If a different file already occupies the report path.
        OSError: If the requested directory cannot be written.
    """
    rows = [
        {
            "candidate_id": f"momentum_{days}d",
            "p_value": p_value,
            "metric_name": "rank_ic_p_value",
            "horizon": 1,
        }
        for days, p_value in MEASUREMENTS
    ]
    family = {
        "candidate_family_id": "tutorial_equity_momentum",
        "candidates": [{"candidate_id": row["candidate_id"]} for row in rows],
        "tested_grid": {
            "lookback_trading_sessions": [days for days, _ in MEASUREMENTS]
        },
        "measurement_provenance": "Supplied synthetic p-values for a stock-signal teaching exercise.",
        "metric": "Test of cross-sectional signal rank association with next-session stock returns.",
        "units": {"horizon": "trading sessions", "p_value": "unitless probability"},
        "method_evidence": {
            "method_card_id": CARD_ID,
            "approval_scope": "offline tutorial only",
        },
    }
    contract = {
        "method_id": METHOD_ID,
        "parameters": {"alpha": 0.05},
        "knowledge_evidence_refs": [{"method_card_id": CARD_ID}],
    }

    report_dir = output_dir / "multiple_testing"
    report_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=report_dir) as scratch:
        workspace = Path(scratch)
        knowledge = JsonKnowledgeStore(workspace)
        knowledge.save_method_card(_tutorial_method_card())
        result = math_run_multiple_testing_report(
            artifact_root=workspace,
            candidate_family_manifest=family,
            metric_matrix=rows,
            method_contract=contract,
            approved_card_reader=StoreBackedApprovedMethodCardReader(knowledge),
        )
        if not result.ok:
            report = result.data["multiple_testing_report"]
            raise ValueError(", ".join(report["blockers"]))
        produced = Path(result.artifacts["multiple_testing_report"]["path"])
        retained = report_dir / produced.name
        # Publish the completed file without replacing a reader's existing evidence.
        try:
            retained.hardlink_to(produced)
        except FileExistsError:
            if retained.read_bytes() != produced.read_bytes():
                raise FileExistsError(
                    f"Different report already exists at {retained}"
                ) from None
    return retained


def main() -> None:
    """Run the example and print the decision and the artifact to inspect."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Directory for the research report.",
    )
    args = parser.parse_args()
    try:
        report_path = run_review(args.output_dir)
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Signal review failed: {error}\n")
    print(f"Supplied synthetic candidates: {report['candidate_count']}")
    print(
        f"Passing at {report['alpha']}: {', '.join(report['accepted_candidate_ids'])}"
    )
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
