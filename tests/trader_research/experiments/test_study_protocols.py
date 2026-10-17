"""Prospective study choices and canonical admission gates.

Subject: Immutable protocol revisions and frozen comparison/date/cost scope.
Level: Deterministic application integration with real admitted Python evidence.
Collaborators: In-memory artifact storage and managed implementation validation.
Guarantees: Bad choices and changed run inputs cannot inherit a frozen study claim.
Non-goals: Scientific scoring, final-use ledger, provider suitability or live orders.
"""

from copy import deepcopy
import pytest

from examples.frozen_study import study_design, freeze_example
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.governance import StudyDesign
from trader_research.experiments import freeze_study_protocol, load_study_protocol
from trader_research.experiments.studies import validate_study_binding


@pytest.mark.parametrize("field,value", [
    ("null_hypothesis", ""), ("main_statistic", ""), ("execution_horizon", ""),
    ("fixed_components", {}), ("proposed_split_fractions", [0.6, 0.3, 0.2]),
    ("comparison_budget", 2), ("delay_intervals", True), ("amendment_policy", ""),
])
def test_incomplete_choices_are_not_a_frozen_design(field, value):
    """Required scientific choices and declared budgets cannot be silently defaulted."""
    raw = study_design("strategy", "risk").model_dump(mode="json")
    raw[field] = value
    with pytest.raises(ValueError):
        StudyDesign.model_validate(raw)


def test_splits_and_alternatives_remain_explicit_editable_choices():
    """60/20/20 is editable; overlapping dates or more than two alternatives are rejected."""
    raw = study_design("strategy", "risk").model_dump(mode="json")
    raw["proposed_split_fractions"] = [0.5, 0.25, 0.25]
    assert StudyDesign.model_validate(raw).proposed_split_fractions == (0.5, 0.25, 0.25)
    raw["validation"]["start"] = raw["development"]["end"]
    with pytest.raises(ValueError, match="non-overlapping"):
        StudyDesign.model_validate(raw)
    raw = study_design("strategy", "risk").model_dump(mode="json")
    raw["alternatives"] = [{**raw["primary"], "name": str(i)} for i in range(3)]
    with pytest.raises(ValueError):
        StudyDesign.model_validate(raw)
    raw.pop("null_hypothesis")
    with pytest.raises(ValueError):
        StudyDesign.model_validate(raw)


@pytest.fixture(scope="module")
def frozen():
    """Freeze actual admitted code before any retained dataset exists."""
    store = InMemoryResearchArtifactStore()
    return store, freeze_example(store)


def request_for(protocol):
    """Build explicit matching execution choices; no dataset is claimed actually retained here."""
    return dict(assumptions={"study": {"protocol_id": protocol["protocol_id"], "variant": "threshold", "partition": "development"},
        "fees": {"fixed_per_order": 1}, "slippage": {"bps": 10},
        "recorded_open_policy": {"convention": "full_minute_delay", "delay_intervals": 1}},
        manifest={"equity_snapshot_id": "must-resolve-at-execution", "replay_data_identity": {"must": "resolve"},
            "symbols": ["DEMO"], "timeframe": "1Min", "asset_class": "stocks",
            "time_range": {"start": "2026-01-05T15:00:00Z", "end": "2026-01-05T15:02:00Z"}},
        strategy_validation_ref=protocol["design"]["primary"]["strategy_validation_ref"],
        risk_validation_ref=protocol["design"]["primary"]["risk_validation_ref"], initial_cash=1000, initial_positions=[])


def test_freeze_and_amend_preserve_prior_choices(frozen):
    """New choices require a successor with reason and cannot rewrite the parent's null."""
    store, protocol = frozen
    original = load_study_protocol(protocol_id=protocol["protocol_id"], artifact_store=store)
    raw = deepcopy(protocol["design"])
    raw["null_hypothesis"] = "Changed explicit null"
    design = StudyDesign.model_validate(raw)
    with pytest.raises(ValueError, match="reason"):
        freeze_study_protocol(design=design, owner="human:researcher", artifact_store=store,
                              parent_protocol_id=protocol["protocol_id"])
    child = freeze_study_protocol(design=design, owner="human:researcher", artifact_store=store,
        parent_protocol_id=protocol["protocol_id"], amendment_reason="Prospective correction")["study_protocol"]
    assert child["protocol_id"] != protocol["protocol_id"]
    assert child["parent_protocol_id"] == protocol["protocol_id"]
    assert load_study_protocol(protocol_id=protocol["protocol_id"], artifact_store=store) == original
    with pytest.raises(ValueError, match="same owner"):
        freeze_study_protocol(design=design, owner="human:someone-else", artifact_store=store,
                              parent_protocol_id=protocol["protocol_id"], amendment_reason="Attempt")


@pytest.mark.parametrize("defect", ["cost", "clock", "date", "code", "universe", "unqualified", "final", "variant", "cash"])
def test_changed_choices_block_study_admission(frozen, defect):
    """A run must match the declared scope, and final evaluation needs its separate receipt gate."""
    store, protocol = frozen
    request = request_for(protocol)
    validate_study_binding(**request, artifact_store=store)
    if defect == "cost":
        request["assumptions"]["slippage"]["bps"] = 0
    elif defect == "clock":
        request["assumptions"]["recorded_open_policy"]["delay_intervals"] = 2
    elif defect == "date":
        request["manifest"]["time_range"]["end"] = "2026-07-01T00:00:00Z"
    elif defect == "code":
        request["strategy_validation_ref"] = "different"
    elif defect == "universe":
        request["manifest"]["symbols"] = ["SPY"]
    elif defect == "unqualified":
        request["manifest"].pop("equity_snapshot_id")
    elif defect == "final":
        request["assumptions"]["study"]["partition"] = "final_evaluation"
    elif defect == "variant":
        request["assumptions"]["study"]["variant"] = "unplanned alternative"
    else:
        request["initial_cash"] = 999
    with pytest.raises(ValueError):
        validate_study_binding(**request, artifact_store=store)
