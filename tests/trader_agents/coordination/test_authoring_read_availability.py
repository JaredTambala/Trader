"""Verify the Supervisor's model-facing menu for immutable component evidence.

Subject: Exact component and brief availability across retained reads.
Level: Unit tests of the deterministic menu selection.
Collaborators: Real invocation, evidence, and observation contracts with synthetic payloads.
Guarantees: Only a complete, retained observation of every admitted pin removes a read.
Non-goals: Tool authorization, hosted model behavior, and real MCP service checks.
"""


import pytest

from trader_agents.contracts.domain import PublicIssue, ToolObservation
from trader_agents.coordination.authoring import AUTHORING_READ_TOOLS


_DEFINITION = "research_get_component"
_BRIEF = "research_get_component_brief"
_CONVERSATION_READS = {"research_get_conversation", "research_get_conversation_history"}


def _observation(tool_name, pins, summary, *, ok=True):
    return ToolObservation(
        call_id="authoring-read", tool_name=tool_name, command=tool_name, ok=ok,
        agent_owner="Research Coordinator", side_effect="read_only", summary=summary,
        evidence_refs=pins, errors=[] if ok else [PublicIssue(code="read_failed", message="Read failed.")],
    )


def test_coordinator_only_exposes_conversation_reads():
    """A selected definition, receipt or source cannot grant a Coordinator specialist read."""
    assert AUTHORING_READ_TOOLS == {"research_get_conversation", "research_get_conversation_history"}


@pytest.mark.parametrize("problem", ["search_only", "truncated", "different_type", "invented", "conflicting", "wrong_kind"])
def test_methods_handoff_rejects_unobserved_or_conflicting_source_values(problem):
    """A citation alone cannot delegate a sourced value, including a bool substituted for an integer."""
    from trader_agents.contracts.authoring import AuthoringDelegationChoice
    from trader_agents.coordination.authoring import _validate_source_rules
    from trader_agents.mcp.policy import PolicyViolation
    from tests.trader_agents.application_runtime.support.conversation import delegate

    choice = delegate({}).tool_calls[0]["args"]
    choice["task"]["source_rules"] = [{"origin": "source_supported", "field_path": "parameters",
                              "value": {"test": True if problem == "different_type" else 1},
                              "source_binding": "invented" if problem == "invented" else "binding"}]
    chunk = {"text_truncated": problem == "truncated", "hash_verified": True,
             "binding_kind": "composite" if problem == "wrong_kind" else "signal",
             "field_bindings": {"parameters": "binding"}, "field_values": {"parameters": {"test": 1}}}
    chunks = [chunk]
    if problem == "conflicting":
        chunks.append({**chunk, "field_values": {"parameters": {"test": 2}}})
    observation = _observation("research_search_component_evidence" if problem == "search_only"
        else "research_get_component_evidence", [], {"chunks": chunks})
    with pytest.raises(PolicyViolation, match="exact supported field|disagree"):
        _validate_source_rules(AuthoringDelegationChoice.model_validate(choice).task, [observation])


@pytest.mark.parametrize("windows", [(63,), (63, 21)])
def test_selecting_an_observed_field_binds_source_or_preserves_disagreement(windows):
    """Do not require a generated citation or let a selection settle conflicting values."""
    from trader_agents.coordination.source_review import bind_source_selection
    from tests.trader_agents.application_runtime.support.conversation import delegate

    args = delegate({}).tool_calls[0]["args"]
    args["task"].update(source_fields=["parameters"], unresolved_fields=["missing_policy"])
    chunks = [{"hash_verified": True, "text_truncated": False, "binding_kind": "signal",
               "source_id": f"source-{window}", "chunk_id": "rule", "field_bindings": {"parameters": f"pin-{window}"},
               "field_values": {"parameters": {"lookback_sessions": window}}} for window in windows]
    task = bind_source_selection(args, [_observation("research_get_component_evidence", [], {"chunks": chunks})]).task
    assert "missing_policy" in task.unresolved_fields
    if len(windows) == 1:
        rule, = task.source_rules
        assert (rule.field_path, rule.value, rule.source_binding) == ("parameters", {"lookback_sessions": 63}, "pin-63")
    else:
        assert not task.source_rules and "parameters" in task.unresolved_fields
        assert all(f"source-{window}/rule" in task.evidence_notes[-1] for window in windows)


def test_model_source_menu_contains_only_observed_field_names():
    """A model cannot select an unobserved path or manufacture a source binding."""
    from trader_agents.coordination.source_review import source_selection_schema
    from tests.trader_agents.application_runtime.support.conversation import delegate
    from pydantic import ValidationError
    chunk = {"hash_verified": True, "text_truncated": False, "binding_kind": "signal",
             "source_id": "note", "chunk_id": "rule", "field_bindings": {"parameters": "pin"},
             "field_values": {"parameters": {"lookback_sessions": 63}}}
    schema = source_selection_schema([_observation("research_get_component_evidence", [], {"chunks": [chunk]})])
    arguments = delegate({}).tool_calls[0]["args"]
    arguments["task"]["source_fields"] = ["parameters"]
    assert schema.model_validate(arguments).task.source_fields == ("parameters",)
    arguments["task"]["source_fields"] = ["missing_policy"]
    with pytest.raises(ValidationError):
        schema.model_validate(arguments)


def test_corpus_search_does_not_request_unavailable_source_identifiers():
    """Methods can restrict a search only to editions from its own directory."""
    from langchain_core.tools import StructuredTool
    from trader_agents.specialists.methods_policy import corpus_search_tool
    def search(query: str, source_ids: list[str] | None = None, top_k: int = 5):
        return source_ids
    tool = StructuredTool.from_function(search, name="research_search_component_evidence", description="Search")
    tool = tool.model_copy(update={"args_schema": tool.args_schema.model_json_schema()})
    scoped = corpus_search_tool(tool)
    assert "source_ids" not in scoped.args_schema["properties"]
    assert set(scoped.args_schema["properties"]) == {"query", "top_k"}
    assert "source_ids" in tool.args_schema["properties"]
    assert search(query="sector momentum") is None
    listed = corpus_search_tool(tool, ("study-a", "study-b"))
    from jsonschema import Draft202012Validator

    validate = Draft202012Validator(listed.args_schema).is_valid
    assert validate({"query": "momentum"})
    assert validate({"query": "momentum", "source_ids": ["study-b"]})
    assert not validate({"query": "momentum", "source_ids": ["another-owner"]})


def test_book_selection_is_bound_to_a_read_and_optional_for_original_ideas():
    """Select a verified bookmark without copying page text or delegating field support."""
    from trader_agents.mcp.policy import PolicyViolation
    from trader_agents.coordination.source_review import bind_source_selection, observed_books
    from tests.trader_agents.application_runtime.support.conversation import delegate

    chunk = dict(hash_verified=True, exploratory_book=True, source_id="book", file_sha256="a"*64,
                 generation_sha256="b"*64, source_title="Study", locator={"page": 17}, excerpt="private")
    read = _observation("research_get_component_evidence", [], {"chunks": [chunk, chunk]})
    books = observed_books([read], "conversation")
    assert len(books) == 1
    assert not observed_books([read.model_copy(update={"tool_name": "research_search_component_evidence"})], "conversation")
    args = delegate({}).tool_calls[0]["args"]
    args["task"]["book_indexes"] = [0]
    task = bind_source_selection(args, [], books).task
    assert task.book_links == books and not task.source_rules
    assert "private" not in task.model_dump_json()
    args["task"]["book_indexes"] = []
    assert not bind_source_selection(args, [], books).task.book_links
    args["task"]["book_indexes"] = [1]
    with pytest.raises(PolicyViolation):
        bind_source_selection(args, [], books)

def test_revision_distinguishes_inheritance_replacement_removal_and_no_reading():
    """Resolve omitted choices from the predecessor and explicit choices only from verified bookmarks."""
    from trader_agents.coordination.source_review import bind_source_selection, observed_books, source_selection_schema
    from trader_agents.mcp.policy import PolicyViolation
    from tests.trader_agents.application_runtime.support.conversation import delegate

    chunks = [dict(hash_verified=True, exploratory_book=True, source_id="book", file_sha256="a"*64,
                   generation_sha256="b"*64, source_title="Study", locator={"page": page}) for page in (39, 102)]
    reads = [_observation("research_get_component_evidence", [], {"chunks": chunks})]
    books = observed_books(reads, "conversation")
    inherited = (books[1],)
    args = delegate({}).tool_calls[0]["args"]
    schema = source_selection_schema(reads, books, inherited)
    assert schema.model_validate(args).task.book_indexes == (1,)
    assert bind_source_selection(args, reads, books, inherited).task.book_links == inherited
    assert not bind_source_selection(args, reads, books, ()).task.book_links
    with pytest.raises(PolicyViolation):
        bind_source_selection(args, reads, books)
    for indexes, selected in (([0], (books[0],)), ([], ())):
        args["task"]["book_indexes"] = indexes
        assert bind_source_selection(args, reads, books, inherited).task.book_links == selected
    args["task"]["book_indexes"] = [2]
    with pytest.raises(PolicyViolation):
        bind_source_selection(args, reads, books, inherited)
