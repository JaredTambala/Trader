"""Provider response-schema contracts for Coordinator agenda alternatives.

Subject: The public JSON schema exposes the existing question-or-work invariant.
Level: In-process contract.
Collaborators: Real Pydantic schemas, JSON Schema validator and agenda policy.
Guarantees: A provider cannot satisfy the schema with both unresolved semantics
and executable tasks, or with neither, while either valid alternative remains.
Non-goals: Model judgment, other agenda graph rules, tools or persistence.
"""

from __future__ import annotations

from jsonschema import Draft202012Validator
import pytest

from trader_agents import StrategyResearchAgenda, composite_data_scope_from_session
from trader_agents.coordination.coordinator import _validate_first_slice_agenda
from tests.trader_agents.support.runtime_contracts import _session, _task


@pytest.mark.parametrize(
    ("ambiguities", "include_tasks", "expected_valid"),
    [
        ([], False, False),
        ([], True, True),
        (["Supply the missing failure rule."], False, True),
        (["Supply the missing failure rule."], True, False),
    ],
)
def test_provider_schema_matches_question_or_work_policy(
    ambiguities: list[str],
    include_tasks: bool,
    expected_valid: bool,
) -> None:
    """The provider and execution boundary agree on mutually exclusive work."""
    payload = {
        "objective_summary": "Prepare an implementation without invented rules.",
        "material_ambiguities": ambiguities,
        "tasks": (
            [_task("implementation", "strategy_engineering").model_dump(mode="json")]
            if include_tasks
            else []
        ),
    }
    schema = StrategyResearchAgenda.model_json_schema()
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(payload) is expected_valid

    def validate_runtime() -> None:
        agenda = StrategyResearchAgenda.model_validate(payload)
        _validate_first_slice_agenda(
            agenda,
            data_scope=composite_data_scope_from_session(_session()),
        )

    if expected_valid:
        validate_runtime()
    else:
        with pytest.raises(ValueError):
            validate_runtime()


def test_provider_schema_cannot_use_omitted_defaults_to_avoid_a_decision() -> None:
    """Omitted alternatives cannot bypass the required question or work."""
    validator = Draft202012Validator(StrategyResearchAgenda.model_json_schema())
    assert not validator.is_valid({"objective_summary": "No decision supplied."})
    for empty_field in ("material_ambiguities", "tasks"):
        assert not validator.is_valid(
            {"objective_summary": "No decision supplied.", empty_field: []}
        )
    assert validator.is_valid(
        {
            "objective_summary": "Ask for the missing failure rule.",
            "material_ambiguities": ["Supply the missing failure rule."],
        }
    )


def test_each_provider_alternative_preserves_common_fields_and_unknown_field_denial() -> None:
    """Selecting a grammar branch cannot omit public identity or add private data."""
    schema = StrategyResearchAgenda.model_json_schema()
    for alternative in schema["oneOf"]:
        validator = Draft202012Validator({"$defs": schema["$defs"], **alternative})
        assert not validator.is_valid(
            {"material_ambiguities": ["Supply the missing failure rule."]}
        )
        assert not validator.is_valid(
            {
                "objective_summary": "Ask a question.",
                "material_ambiguities": ["Supply the missing failure rule."],
                "hidden_reasoning": "Not public product state.",
            }
        )
