"""Representative Python revision admission.

Subject: Public researcher edit/check/fix boundary.
Level: Component integration with real isolated Python workers.
Collaborators: Canonical in-memory artifacts and researcher-supplied order oracles.
Guarantees: Entry and risk edits change behavior; failures retain evidence;
input identity and source revisions survive canonical resolution.
Non-goals: Scientific E1 acceptance, browser editing, or multi-cycle robustness.
"""

import pytest

from trader.risk import RiskContext
from trader_research.experiments.implementations import (
    BehaviorCase,
    PythonSourceBundle,
    capture_python_environment,
    submit_python_revision,
    load_passed_implementation,
)
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_decision_context import _context, NOW

STRATEGY = """from trader.strategies import DecisionStrategy, DecisionResult
from rules import threshold
class Idea(DecisionStrategy):
    strategy_id = "editable-idea"
    required_lookback = 2
    def decide(self, context):
        orders = [{"symbol": "SPY", "side": "buy", "qty": 4, "order_type": "market"}] if context.windows["SPY"][0].close < threshold else []
        return DecisionResult(orders=orders)
def build_strategy():
    return Idea()
"""
RISK = """from trader.risk import RiskManager
from rules import cap
class Cap(RiskManager):
    def validate(self, orders, context):
        return [dict(order, qty=min(order["qty"], cap)) for order in orders]
def build_risk_manager():
    return Cap()
"""
ORDER = {"symbol": "SPY", "side": "buy", "qty": 4, "order_type": "market"}


def submit(
    store, *, kind="strategy", helper="threshold = 11", expected=(ORDER,), previous=None, source=None
):
    """Submit a real two-module revision with one representative oracle."""
    strategy = kind == "strategy"
    context = (
        _context()
        if strategy
        else RiskContext({}, (), {"SPY": 10}, "run", "cycle", NOW)
    )
    return submit_python_revision(
        name="editable-idea" if strategy else "editable-cap",
        version=helper,
        implementation_kind=kind,
        bundle=PythonSourceBundle(
            {"idea": source or (STRATEGY if strategy else RISK), "rules": helper},
            "idea",
            capture_python_environment(),
            {"fit": 7},
        ),
        factory_name="build_strategy" if strategy else "build_risk_manager",
        behavior_cases=[
            BehaviorCase(
                "representative", context, expected, () if strategy else (ORDER,)
            )
        ],
        artifact_store=store,
        previous_implementation_ref=previous,
    )


def test_entry_edit_retains_failed_revision_then_admits_fixed_oracle():
    """An incorrect expectation blocks; a new threshold revision passes without losing evidence."""
    store = InMemoryResearchArtifactStore()
    failed = submit(store, helper="threshold = 9")
    assert not failed.ok
    old = failed.data["implementation_version"]
    report = failed.data["implementation_validation_report"]
    assert report["fixture"]["behavior_cases"][0]["actual"][0]["orders"] == []
    with pytest.raises(ValueError, match="passed"):
        load_passed_implementation(
            store, report["validation_id"], expected_kind="strategy"
        )
    passed = submit(store, previous=old["implementation_version_id"])
    assert passed.ok, passed
    new = passed.data["implementation_version"]
    assert new["implementation_version_id"] != old["implementation_version_id"]
    assert (
        new["runtime_requirements"]["python_bundle"]
        != old["runtime_requirements"]["python_bundle"]
    )
    assert (
        new["metadata"]["previous_implementation_version_id"]
        == old["implementation_version_id"]
    )
    implementation, canonical = load_passed_implementation(
        store,
        passed.data["implementation_validation_report"]["validation_id"],
        expected_kind="strategy",
    )
    assert implementation.source_hash == new["source_hash"]
    evidence = canonical["fixture"]["behavior_cases"][0]
    assert len(evidence["actual"]) == 2
    assert evidence["actual"][0]["orders"] == [ORDER]


def test_risk_cap_edit_changes_approved_quantity():
    """Researcher risk code clips the same proposed order to each explicitly expected cap."""
    store = InMemoryResearchArtifactStore()
    first = submit(store, kind="risk_manager", helper="cap = 4")
    second = submit(
        store,
        kind="risk_manager",
        helper="cap = 2",
        expected=({**ORDER, "qty": 2},),
        previous=first.data["implementation_version"]["implementation_version_id"],
    )
    assert first.ok and second.ok, (first, second)
    reports = [
        result.data["implementation_validation_report"] for result in (first, second)
    ]
    assert [
        r["fixture"]["behavior_cases"][0]["actual"][0]["approved"][0]["qty"]
        for r in reports
    ] == [4, 2]
    assert reports[0]["validation_id"] != reports[1]["validation_id"]


def test_oracle_changes_validation_identity_without_changing_source():
    """Admission binds expected behavior as well as source and environment identity."""
    store = InMemoryResearchArtifactStore()
    passed = submit(store)
    failed = submit(store, expected=())
    assert passed.ok and not failed.ok
    assert (
        passed.data["implementation_version"] == failed.data["implementation_version"]
    )
    assert (
        passed.data["implementation_validation_report"]["validation_id"]
        != failed.data["implementation_validation_report"]["validation_id"]
    )


def test_invalid_inputs_and_missing_parent_are_actionable():
    """Malformed cases and absent parent artifacts return errors without executing source."""
    store = InMemoryResearchArtifactStore()
    result = submit(store, previous="missing")
    assert not result.ok and result.errors[0]["code"] == "python_revision_invalid"
    with pytest.raises(ValueError, match="nonempty"):
        BehaviorCase("", _context(), ()).to_dict()


def test_static_failure_retains_cases_without_running_source():
    """Disallowed source remains inspectable with its exact input oracle and no runtime output."""
    result = submit(InMemoryResearchArtifactStore(), helper="import os\nthreshold = 11")
    assert not result.ok
    report = result.data["implementation_validation_report"]
    assert report["fixture"]["status"] == "not_run"
    assert report["fixture"]["behavior_cases"][0]["expected_orders"] == [ORDER]


def test_case_collection_rejects_ambiguous_or_unbounded_evidence():
    """Duplicate case names, oversized inputs and wrong kinds fail before workers start."""
    from trader_research.experiments.implementations.authoring import normalize_behavior_cases

    case = BehaviorCase("same", _context(), ())
    with pytest.raises(ValueError, match="unique"):
        normalize_behavior_cases([case, case], "strategy")
    with pytest.raises(ValueError, match="kind"):
        normalize_behavior_cases([case], "risk_manager")
    with pytest.raises(ValueError, match="between"):
        normalize_behavior_cases([], "strategy")
    with pytest.raises(ValueError, match="exceeds"):
        BehaviorCase("large", _context(), ({"blob": "x" * 1_000_001},)).to_dict()


def test_representative_oracle_cannot_override_execution_scope():
    """Even an expected out-of-scope order is rejected by the shared host boundary."""
    source = STRATEGY.replace('"symbol": "SPY"', '"symbol": "QQQ"')
    result = submit(InMemoryResearchArtifactStore(), source=source,
                    expected=({**ORDER, "symbol": "QQQ"},))
    assert not result.ok
    assert "outside its decision scope" in result.data["implementation_validation_report"]["blockers"][0]
