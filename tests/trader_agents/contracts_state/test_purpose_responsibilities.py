"""Purpose-specific provider choices preserve canonical research task values.

Subject: Legal responsibilities advertised and admitted for each session purpose.
Level: In-process contract.
Collaborators: Actual Pydantic/JSON Schema contracts and strategy agenda policy.
Guarantees: Unsupported roles/work fail before dispatch; canonical persisted
    fields remain unchanged and public responsibilities name the same authority.
Non-goals: Model judgment, specialist execution, provider grammar or persistence.
"""

from jsonschema import Draft202012Validator
import pytest

from trader_agents import CoordinatorAgenda, StrategyResearchAgenda, composite_data_scope_from_session
from trader_agents.contracts.authoring import AuthoringDelegationChoice
from trader_agents.contracts.domain import AgendaTaskProposal, ComponentAuthoringTask, StrategyResearchTask
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.coordination.coordinator import _validate_first_slice_agenda
from tests.trader_agents.support.runtime_contracts import _session


def _task(role, work_kind):
    """Supply the same public task fields for legal and illegal responsibilities."""
    return {"task_id": "bounded-task", "role": role, "work_kind": work_kind,
            "question": "Resolve the admitted question through your actual responsibility.",
            "required_evidence": ["owned_result"], "expected_information_gain": "Resolve the outstanding fact."}


@pytest.mark.parametrize("contract,role,work_kind,allowed", [
    (StrategyResearchTask, "data_research", "complete", True),
    (StrategyResearchTask, "strategy_engineering", "catalogue", True),
    (StrategyResearchTask, "quant_methods_agent", "clarify", False),
    (StrategyResearchTask, "data_research", "clarify", False),
    (ComponentAuthoringTask, "quant_methods_agent", "clarify", True),
    (ComponentAuthoringTask, "strategy_engineering", "construct", True),
    (ComponentAuthoringTask, "data_research", "complete", False),
    (ComponentAuthoringTask, "strategy_engineering", "define", False),
])
def test_provider_and_runtime_agree_on_purpose_and_role_work(contract, role, work_kind, allowed):
    """An unadmitted responsibility is absent from both grammar and task admission."""
    payload = _task(role, work_kind)
    schema = contract.model_json_schema()
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(payload) is allowed
    if allowed:
        assert contract.model_validate(payload).role == role
    else:
        with pytest.raises(ValueError):
            contract.model_validate(payload)


def test_strategy_policy_rejects_methods_even_from_a_canonical_retained_task():
    """The execution boundary rejects Methods independently of provider narrowing."""
    agenda = CoordinatorAgenda(objective_summary="Resolve a material human choice.",
        tasks=[AgendaTaskProposal(**_task("quant_methods_agent", "clarify"))])
    with pytest.raises(ValueError, match="not admitted for strategy_research"):
        _validate_first_slice_agenda(agenda, data_scope=composite_data_scope_from_session(_session()))
    with pytest.raises(ValueError, match="not admitted"):
        StrategyResearchAgenda.model_validate(agenda.model_dump(mode="json"))


def test_authoring_delegation_schema_rejects_data_before_execution():
    """The actual component choice does not advertise an unavailable Data branch."""
    payload = {"task": _task("data_research", "complete")}
    assert not Draft202012Validator(AuthoringDelegationChoice.model_json_schema()).is_valid(payload)
    with pytest.raises(ValueError, match="union_tag_invalid"):
        AuthoringDelegationChoice.model_validate(payload)


@pytest.mark.parametrize("role,fields,allowed", [
    ("quant_methods_agent", {}, False),
    ("quant_methods_agent", {"component_kind": None}, False),
    ("quant_methods_agent", {"component_kind": "signal", "unresolved_fields": ["parameters.lookback_sessions"]}, True),
    ("quant_methods_agent", {"component_kind": "composite"}, True),
    ("quant_methods_agent", {"component_kind": "allocation"}, True),
    ("strategy_engineering", {}, True),
    ("strategy_engineering", {"component_kind": None, "unresolved_fields": []}, False),
    ("strategy_engineering", {"component_kind": "signal"}, False),
    ("strategy_engineering", {"question": "Restate the accepted brief"}, False),
    ("strategy_engineering", {"source_rules": []}, False),
    ("strategy_engineering", {"evidence_notes": []}, False),
    ("strategy_engineering", {"scope_item_ids": []}, False),
    ("quant_methods_agent", {"component_kind": "signal", "join_mode": "soft"}, False),
    ("strategy_engineering", {"unresolved_fields": ["parameters"]}, False),
])
def test_authoring_provider_and_runtime_agree_on_role_specific_inputs(role, fields, allowed):
    """Methods requires a kind, while Engineering cannot submit semantic request fields."""
    task = _task(role, "clarify" if role == "quant_methods_agent" else "construct")
    if role == "strategy_engineering":
        del task["question"]
    payload = {"task": {**task, **fields}}
    schema = AuthoringDelegationChoice.model_json_schema()
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(payload) is allowed
    if allowed:
        assert AuthoringDelegationChoice.model_validate(payload).model_dump(mode="json")
    else:
        with pytest.raises(ValueError):
            AuthoringDelegationChoice.model_validate(payload)


@pytest.mark.parametrize("contract,purpose", [
    (StrategyResearchTask, "strategy_research"), (ComponentAuthoringTask, "component_authoring"),
])
def test_public_authority_and_provider_choices_preserve_one_canonical_shape(contract, purpose):
    """Every advertised pair roundtrips through existing persisted task fields."""
    schema = Draft202012Validator(contract.model_json_schema())
    for responsibility in responsibilities_for(purpose):
        public = responsibility.to_dict()
        assert public["responsibility"]
        for work_kind in public["work_kinds"]:
            payload = _task(public["role"], work_kind)
            assert schema.is_valid(payload)
            scoped = contract.model_validate(payload).model_dump(mode="json")
            assert scoped == AgendaTaskProposal.model_validate(payload).model_dump(mode="json")
            assert "task_purpose" not in scoped and "purpose" not in scoped


def test_unknown_purpose_has_no_default_responsibilities():
    """A misspelled or absent purpose cannot acquire the strategy authority set."""
    with pytest.raises(ValueError, match="unsupported research purpose"):
        responsibilities_for("research")
