"""Pin one packaged domain vocabulary in every registered agent programme.

Subject: Shared glossary delivery and immutable instruction identity.
Level: In-process programme contract.
Collaborators: Actual package resource, registry and content digest.
Guarantees: Every role receives the human-readable definitions once and a glossary
    revision changes its identity; retired programme names are not aliases.
Non-goals: Model comprehension, semantic correctness or live qualification.
"""

from dataclasses import replace
from importlib.resources import files

import pytest

from trader_agents.contracts.domain import AgentRole
from trader_agents.model_runtime.programs import first_slice_programs, _authoring_vocabulary, _methods_vocabulary


@pytest.mark.parametrize("role", list(AgentRole))
def test_packaged_glossary_is_part_of_each_program_identity(role):
    """A changed definition cannot retain the programme identity used for evidence."""
    glossary = files("trader_agents").joinpath("model_runtime/glossary.md").read_text(encoding="utf-8").strip()
    program = first_slice_programs().for_role(role)
    expected = {AgentRole.STRATEGY_ENGINEERING: _authoring_vocabulary(),
                AgentRole.QUANTITATIVE_METHODS: _methods_vocabulary()}.get(role, glossary)
    assert program.system_instruction.startswith(expected)
    assert program.system_instruction.count(expected) == 1
    changed = replace(program, system_instruction=program.system_instruction.replace(
        "A reusable rule that transforms permitted observations",
        "A revised rule that transforms permitted observations", 1,
    ))
    assert changed.program_digest != program.program_digest


def test_supervisor_authoring_context_is_exact_operation_pinned_and_narrower():
    """Authoring retains its purpose and component vocabulary without unrelated trading runtime terms."""
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    context = program.system_instruction_for("component_turn")
    assert "Trader is a platform for researching signals and portfolio strategies for systematic trading" in context
    assert "**Signal.**" in context and "**Capital-allocation method and allocator.**" in context
    assert "**Meaning acceptance, work authorization and adoption.**" in context
    assert "**Run, cycle, StrategyContext and StrategyHost.**" not in context
    assert "Each actual call is checked again on the specialist's" in context
    assert len(context) < len(program.system_instruction) * .7
    assert program.system_instruction_for("strategy_agenda") == program.system_instruction
    changed = replace(program, operation_system_instructions=(("component_turn", context + " Changed meaning."),))
    assert changed.program_digest != program.program_digest
    with pytest.raises(ValueError, match="does not admit operation"):
        program.system_instruction_for("invented_operation")


def test_role_vocabulary_is_selected_verbatim_and_not_a_task_formula():
    """Required terms retain their canonical definitions; example strategies do not become permanent context."""
    glossary = files("trader_agents").joinpath("model_runtime/glossary.md").read_text().strip()
    for text in (_authoring_vocabulary(), _methods_vocabulary()):
        for paragraph in text.split("\n\n"):
            assert paragraph in glossary
        assert "**Momentum and reversal.**" not in text
        assert "**Missing, stale, conflicting and zero.**" in text
    assert "**Component interfaces.**" in _authoring_vocabulary()
    assert "**Field origin and provenance.**" in _methods_vocabulary()


def test_vocabulary_programmes_replace_previous_names_without_aliases():
    """The glossary cutover cannot silently select a previous prompt identity."""
    programs = first_slice_programs().public_manifest()["programs"]
    assert {item["program_id"] for item in programs} == {
        "research-coordinator-v46", "data-research-v15",
        "strategy-engineering-v32", "quantitative-methods-v21",
    }


def test_methods_prompt_distinguishes_missing_and_proposed_values():
    """A complete proposal reaches formal validation before a human accepts its meaning."""
    program = first_slice_programs().for_role(AgentRole.QUANTITATIVE_METHODS)
    system = " ".join(program.system_instruction.split())
    assert "Use `unresolved_fields: []` when every required rule has a specified value." in system
    assert "omit its field from unresolved_fields even while human acceptance is pending." in system
    assert "formal validation before human acceptance" in system
    operation = " ".join(program.instruction_for("methods_turn").split())
    assert "you have no permission to propose, finish with MethodsFinal.question" in operation
    assert "an empty unresolved_fields list" in operation


def test_explore_uses_read_only_investigation_and_its_own_reply_contract():
    """A source question goes to Methods while direct replies use the public answer contract."""
    programs = first_slice_programs()
    program = programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    explore = program.instruction_for("explore")
    assert "call the offered AuthoringDecision tool" in explore
    assert "work_kind investigate" in explore
    assert "dispatch Strategy Engineering" not in explore
    assert "dispatch Strategy Engineering" in program.instruction_for("component_turn")
    methods = programs.for_role(AgentRole.QUANTITATIVE_METHODS)
    assert "read exact passages before citing them" in methods.instruction_for("methods_turn")
