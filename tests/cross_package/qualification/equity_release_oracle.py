"""Reexecute the independent E1–E8 known answers under an explicitly imported revision.

Subject: Financial and causal extension-point results across the hot-path release.
Level: Local integration qualification. Collaborators: Real runtime and DuckDB evidence store.
Guarantees: Independent known answers and complete economic result digests are retained.
Non-goals: PostgreSQL durability, fitted models, profitability or source identity inference.
"""

import argparse
import json
from pathlib import Path
import sys
import tempfile

# Use these exact shared fixtures with either source tree first on PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.cross_package.qualification.equity_extension_campaign import run_profile  # noqa: E402
from tests.cross_package.qualification.equity_extension_inputs import PROFILES  # noqa: E402
from tests.cross_package.qualification.test_equity_programme_extension_points import MemoryCaptures, check_profile  # noqa: E402
from tests.support.duckdb_store import DuckDBEventStore  # noqa: E402
from trader_research.foundation import InMemoryResearchArtifactStore  # noqa: E402
import trader.backtest.core as core  # noqa: E402


def main():
    """Execute each profile once and fail immediately on an independent known-answer mismatch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    reports = []
    with tempfile.TemporaryDirectory(prefix='equity-release-') as temporary:
        for profile in PROFILES:
            store = DuckDBEventStore(str(Path(temporary)/(profile+'.duckdb')))
            try:
                report = run_profile(profile, event_store=store, artifact_store=InMemoryResearchArtifactStore(),
                                     snapshot_store=MemoryCaptures())
                check_profile(report)
                reports.append(report)
            finally:
                store.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({'imported_source': str(Path(core.__file__).resolve()),
        'known_answers': 'all_eight_passed', 'profiles': reports,
        'classification': 'Engineering known answers; not scientific experiment acceptance'}, indent=2)+'\n')


if __name__ == '__main__':
    main()
