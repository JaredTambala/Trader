"""Python authoring evidence consumed by Console.

Subject: Research admission to Console lineage resolver seam.
Level: Integration with real managed admission and canonical artifact lookup.
Collaborators: In-memory research store and actual Console contracts/resolver.
Guarantees: Console accepts exact passed revisions and rejects failed admission.
Non-goals: HTTP/browser candidate creation, specification execution or scientific acceptance.
"""

import pytest

from trader_console_api.contracts import (
    ImplementationLineage,
    ImplementationValidationReport,
)
from trader_console_api.services.implementation_lineage import (
    ResearchArtifactLineageResolver,
)
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_python_authoring import submit


@pytest.mark.parametrize(
    "expected,accepted",
    [
        ((), False),
        (({"symbol": "SPY", "side": "buy", "qty": 4, "order_type": "market"},), True),
    ],
)
def test_console_resolves_representative_admission(expected, accepted):
    """Console re-reads the researcher service's retained report rather than trusting its caller."""
    store = InMemoryResearchArtifactStore()
    result = submit(store, expected=expected)
    implementation = result.data["implementation_version"]
    report = result.data["implementation_validation_report"]
    lineage = ImplementationLineage(
        profile_id="researcher-idea",
        specification_id="fixture-specification-reference",
        implementation_version_id=implementation["implementation_version_id"],
        implementation_kind="strategy",
        implementation_name=implementation["name"],
        implementation_version=implementation["version"],
        source_hash=implementation["source_hash"],
        implementation_validation_id=report["validation_id"],
        decision="new_authorship",
        validation_report=ImplementationValidationReport(
            **{
                key: report[key]
                for key in (
                    "validation_id",
                    "implementation_version_id",
                    "implementation_kind",
                    "source_hash",
                    "status",
                    "valid",
                    "blockers",
                    "warnings",
                )
            }
        ),
    )
    resolver = ResearchArtifactLineageResolver(store)
    if accepted:
        resolved = resolver.resolve(
            lineage, profile_id=lineage.profile_id, expected_kind="strategy"
        )
        assert resolved.validation_report.valid
        assert resolved.implementation_validation_id == report["validation_id"]
    else:
        with pytest.raises(ValueError, match="passed"):
            resolver.resolve(
                lineage, profile_id=lineage.profile_id, expected_kind="strategy"
            )
