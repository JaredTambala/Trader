"""Verify the Supervisor's model-facing menu for immutable component evidence.

Subject: Exact component and brief availability across retained reads.
Level: Unit tests of the deterministic menu selection.
Collaborators: Real invocation, evidence, and observation contracts with synthetic payloads.
Guarantees: Only a complete, retained observation of every admitted pin removes a read.
Non-goals: Tool authorization, hosted model behavior, and real MCP service checks.
"""


import pytest

from trader_agents.contracts.authoring import AuthoringCheckpoint, AuthoringInvocation
from trader_agents.contracts.domain import CanonicalEvidenceRef, PublicIssue, ToolObservation
from trader_agents.coordination.authoring import _available_reads
from trader_agents.specialists.methods_policy import tool_reference
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import ConversationContext, PublicIntent


_DEFINITION = "research_get_component"
_BRIEF = "research_get_component_brief"
_CONVERSATION_READS = {"research_get_conversation", "research_get_conversation_history"}


def _pin(kind, version, payload):
    return CanonicalEvidenceRef(
        artifact_type=kind, artifact_id=version, domain_owner="Knowledge/Methodology",
        uri=f"research://postgres/{kind}/{version}", payload_sha256=json_payload_hash(payload),
    )


def _observation(tool_name, pins, summary, *, ok=True):
    return ToolObservation(
        call_id="authoring-read", tool_name=tool_name, command=tool_name, ok=ok,
        agent_owner="Research Coordinator", side_effect="read_only", summary=summary,
        evidence_refs=pins, errors=[] if ok else [PublicIssue(code="read_failed", message="Read failed.")],
    )


def _brief(version, *, wrong_link=False):
    definition = {"definition_id": version, "name": f"definition {version}", "operation": "ranked_session_return"}
    definition_pin = _pin("component_definition", version, definition)
    expected = {"status": "available", "reasons": []}
    cases = {"definition_digest": definition_pin.payload_sha256, "validator_sha256": "a" * 64,
             "case_count": 4, "rejection_count": 1, "required_case_names": ["a", "b", "c", "d", "nonfinite"],
             "representative_cases": [{"name": name, "expected": expected} for name in ("a", "b", "c")],
             "case_outcomes": [{"name": name, **expected, "expected_digest": json_payload_hash(expected)}
                               for name in ("a", "b", "c", "d")],
             "rejection_outcomes": [{"name": "nonfinite", "expected_error": "invalid_input"}]}
    case_pin = _pin("component_reference_cases", version, {"cases": ["a", "b", "c", "d"]})
    report = {"definition": tool_reference(definition_pin), "reference_cases": tool_reference(case_pin),
              "valid": True, "validator_sha256": cases["validator_sha256"]}
    if wrong_link:
        report["definition"] = {**report["definition"], "metadata": {"payload_sha256": "b" * 64}}
    report_pin = _pin("component_formal_report", version, report)
    observation = _observation(_BRIEF, [definition_pin, report_pin, case_pin],
                               {"definition": definition, "formal_report": report, "reference_cases": cases,
                                "operation_meaning": {"operation": "ranked_session_return",
                                    **{key: "Complete fixture description" for key in (
                                        "calculation", "tie_handling", "missing_inputs", "numeric_policy")}},
                                "authoring_allowed": False})
    return definition_pin, report_pin, observation


def _reads(definition, report, observations, *, references=(), validator_sha256="a" * 64):
    invocation = AuthoringInvocation(
        conversation_id="conversation", scope_id="scope", turn_id="turn", turn_revision=1,
        attempt_id="attempt", writer_id="writer", intent=PublicIntent.PROPOSE, text="Review the selected component.",
        context=ConversationContext(
            selected_ref=ArtifactReference(**tool_reference(definition)),
            evidence_refs=(ArtifactReference(**tool_reference(report)),),
        ),
        working_id="work", working_revision=1, meaning_receipt_id="meaning",
        definition_work_authorized=True, validator_sha256=validator_sha256,
    )
    current = AuthoringCheckpoint(invocation=invocation, observations=observations)
    return _available_reads(invocation, references, current)


def test_exact_brief_removes_both_reads_but_keeps_mutable_reads():
    """A retained exact brief covers its definition and report without removing mutable or receipt reads."""
    definition, report, brief = _brief("first")
    assert _reads(definition, report, [brief]) == _CONVERSATION_READS | {
        "research_get_component_work", "research_get_component_receipt",
        "research_search_component_evidence", "research_get_component_evidence",
    }


def test_complete_definition_read_leaves_brief_available():
    """A definition read supplies its meaning without claiming the formal report and cases."""
    definition, report, brief = _brief("first")
    observation = _observation(_DEFINITION, [definition], {"definition": brief.summary["definition"]})
    reads = _reads(definition, report, [observation])
    assert _DEFINITION not in reads and _BRIEF in reads


def test_prior_validator_brief_does_not_cover_current_validation():
    """Matching old report and case pins cannot suppress a read under a different validator."""
    definition, report, brief = _brief("first")
    reads = _reads(definition, report, [brief], validator_sha256="b" * 64)
    assert _DEFINITION not in reads and _BRIEF in reads


@pytest.mark.parametrize("condition", ["failed", "summary_only", "wrong_hash", "evicted", "new_pins"])
def test_incomplete_or_missing_observations_leave_reads_available(condition):
    """A stale pin alone, a failed read, or partial contents cannot suppress an available read."""
    definition, report, brief = _brief("first")
    observations, references = [brief], ()
    if condition == "failed":
        observations = [_observation(_BRIEF, brief.evidence_refs, brief.summary, ok=False)]
    elif condition == "summary_only":
        observations = [_observation(_BRIEF, brief.evidence_refs, {"definition_summary": brief.summary["definition"]})]
    elif condition == "wrong_hash":
        observations = [_observation(_BRIEF, brief.evidence_refs, {**brief.summary, "definition": {"name": "other"}})]
    elif condition == "evicted":
        observations = [_observation("research_get_conversation", [], {}) for _ in range(8)]
    else:
        fresh_definition, fresh_report, _ = _brief("next")
        references = (fresh_definition, fresh_report)
    assert {_DEFINITION, _BRIEF} <= _reads(definition, report, observations, references=references)


@pytest.mark.parametrize("condition", [
    "cross_link", "wrong_report_hash", "short_cases", "pin_only_cases", "new_report", "missing_meaning", "wrong_operation",
])
def test_only_the_brief_for_each_admitted_report_covers_it(condition):
    """A full definition can suppress its read even while a brief or formal report remains missing."""
    definition, report, brief = _brief("first", wrong_link=condition == "cross_link")
    references = ()
    if condition == "short_cases":
        short_cases = {**brief.summary["reference_cases"], "representative_cases": []}
        brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "reference_cases": short_cases})
    if condition == "pin_only_cases":
        pin_only = {**brief.summary["reference_cases"], "representative_cases": [{}, {}, {}]}
        brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "reference_cases": pin_only})
    if condition == "wrong_report_hash":
        changed = {**brief.summary["formal_report"], "validator_sha256": "b" * 64}
        brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "formal_report": changed})
    if condition == "new_report":
        references = (_pin("component_formal_report", "second", {"definition": tool_reference(definition)}),)
    if condition == "missing_meaning":
        brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "operation_meaning": {}})
    if condition == "wrong_operation":
        wrong = {**brief.summary["operation_meaning"], "operation": "capped_positive"}
        brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "operation_meaning": wrong})
    reads = _reads(definition, report, [brief], references=references)
    assert _DEFINITION not in reads and _BRIEF in reads


@pytest.mark.parametrize(("field", "problem"), [
    ("case_outcomes", "missing"), ("case_outcomes", "partial"), ("case_outcomes", "reordered"),
    ("case_outcomes", "invalid_status"), ("case_outcomes", "invalid_reasons"), ("case_outcomes", "invalid_digest"),
    ("rejection_outcomes", "missing"), ("rejection_outcomes", "wrong_name"), ("rejection_outcomes", "missing_error"),
])
def test_incomplete_case_outcomes_leave_exact_brief_available(field, problem):
    """Only the current ordered case and rejection projection can cover the brief."""
    definition, report, brief = _brief("first")
    cases = dict(brief.summary["reference_cases"])
    rows = cases.pop(field)
    if problem == "partial":
        cases[field] = rows[:-1]
    elif problem == "reordered":
        cases[field] = list(reversed(rows))
    elif problem != "missing":
        key, value = {
            "invalid_status": ("status", "unknown"), "invalid_reasons": ("reasons", [False]),
            "invalid_digest": ("expected_digest", "x" * 64), "wrong_name": ("name", "wrong"),
            "missing_error": ("expected_error", ""),
        }[problem]
        cases[field] = [{**rows[0], key: value}, *rows[1:]]
    old_brief = _observation(_BRIEF, brief.evidence_refs, {**brief.summary, "reference_cases": cases})
    reads = _reads(definition, report, [old_brief])
    assert _DEFINITION not in reads and _BRIEF in reads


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
    """Supervisor searches the trusted corpus without supplying a session ID as a source filter."""
    from langchain_core.tools import StructuredTool
    from trader_agents.coordination.source_review import corpus_search_tool
    def search(query: str, source_ids: list[str] | None = None, top_k: int = 5):
        return source_ids
    tool = StructuredTool.from_function(search, name="research_search_component_evidence", description="Search")
    tool = tool.model_copy(update={"args_schema": tool.args_schema.model_json_schema()})
    scoped = corpus_search_tool(tool)
    assert "source_ids" not in scoped.args_schema["properties"]
    assert set(scoped.args_schema["properties"]) == {"query", "top_k"}
    assert "source_ids" in tool.args_schema["properties"]
    assert search(query="sector momentum") is None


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
