"""Exercise book discovery, human choice and the ordinary Methods handoff.

Subject: The public Explore books turn on the native Coordinator runtime.
Level: Application integration with the real MCP SDK, services and public ledger.
Collaborators: Synthetic pinned editions in the real local Knowledge index,
    deterministic embeddings and explicitly scripted provider choices.
Guarantees: Methods reads both books. Only checked findings and bookmarks
    reach the Coordinator. Human choice gates the proposal handoff.
Non-goals: Provider prose quality, ingesting PDFs, UI rendering and market claims.
"""

from hashlib import sha256

import anyio
import pytest

from trader_research.governance import AttemptStatus, DispatchStatus, PublicIntent, TurnCommand
from trader_research.knowledge.component_evidence import (
    ComponentEvidenceService, ComponentSourcePin, component_generation_digest,
)
from trader_research.knowledge.domain import KnowledgeChunk, KnowledgeEmbeddingManifest, KnowledgeSourceManifest
from trader_research.knowledge.embeddings import DeterministicEmbeddingProvider
from trader_research.knowledge.store import JsonKnowledgeStore, StoredEmbedding
from tests.trader_agents.application_runtime.support.conversation import (
    delegate, proposal_sequence, propose, setup,
)
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_research.governance.support.component_decisions import OWNER, SCOPE


def _edition(store, root, *, key, title, page, passage):
    """Seed one frozen page in a synthetic indexed edition."""
    path = root / f"{key}.pdf"
    original = f"Synthetic indexed original of {title}".encode()
    path.write_bytes(original)
    source = KnowledgeSourceManifest(source_id=key, title=title, source_type="method_textbook",
        path=str(path), file_hash=sha256(original).hexdigest(), file_size_bytes=len(original), status="registered")
    chunk = KnowledgeChunk(f"{key}-page-{page}", key, 0, passage, sha256(passage.encode()).hexdigest(), {"page": page})
    store.save_source(source)
    store.replace_chunks(key, (chunk,))
    return ComponentSourcePin(key, source.file_hash, component_generation_digest((chunk,))), chunk


def _investigate(public):
    call = delegate(public)
    task = call.tool_calls[0]["args"]["task"]
    task.update(work_kind="investigate", question=public["turn"]["text"], unresolved_fields=[])
    return call


def _findings(summary):
    return native_final("MethodsFinal", {"conclusion": {"status": "partial", "findings": [summary]}})


def _reply(public, summary):
    return native_final("AuthoringDecision", {
        "action": "reply", "summary": summary, "criteria_applied": ["Reviewed the Methods investigation"],
        "reviewed_delegation_ids": [r["delegation_id"] for r in public["specialist_returns"]],
    })


@pytest.mark.parametrize("pause", [PublicIntent.DEFER, PublicIntent.DECLINE])
def test_real_book_reads_change_the_shortlist_before_explicit_handoff(tmp_path, pause):
    """The owner revisits a paused shortlist after contradictory source evidence in the same conversation."""
    corpus = JsonKnowledgeStore(tmp_path / "knowledge")
    embeddings = DeterministicEmbeddingProvider()
    rising = "Momentum persisted for high-turnover instruments in this sample."
    falling = "Momentum reversed for low-turnover instruments in a later sample."
    first, a = _edition(corpus, tmp_path, key="liquid-study", title="Liquid instruments", page=17, passage=rising)
    second, b = _edition(corpus, tmp_path, key="thin-study", title="Thinly traded instruments", page=41, passage=falling)
    corpus.index_embeddings(KnowledgeEmbeddingManifest("books", embeddings.provider, embeddings.model,
        embeddings.version, embeddings.dimension, (a.chunk_id, b.chunk_id)), (a, b),
        (StoredEmbedding(a.chunk_id, embeddings.embed(a.text)), StoredEmbedding(b.chunk_id, embeddings.embed(b.text))))
    pins = [first]

    def evidence(context):
        assert (context.requested_by, context.scope_id) == (OWNER, SCOPE)
        return ComponentEvidenceService(corpus, requested_by=OWNER, scope_id=SCOPE,
                                        source_pins=pins, book_embeddings=embeddings)

    shortlist = "1. Test persistence in liquid instruments (Liquid instruments, PDF page 17). The author observed one sample."
    compared = ("Liquid instruments (PDF page 17) reports persistence. Thinly traded instruments (PDF page 41) "
                "reports reversal. Test the liquidity interaction before either is used as a general rule.")
    user_choice = "Choose the liquidity-conditioned momentum idea and ask Methods to draft a signal."

    def read(public, expected, *, result_page):
        report = public["observations"][-1]["summary"]["evidence_retrieval_report"]
        assert {item["source_id"] for item in report["results"]} == expected
        return native_tool_call("research_get_component_evidence",
            {"source_id": result_page.source_id, "chunk_ids": [result_page.chunk_id]}, call_id=result_page.chunk_id)

    def first_summary(public):
        assert public["observations"][-1]["summary"]["chunks"][0]["excerpt"] == rising
        return _findings(shortlist)

    def revisit(public):
        prior = public["turn"]["prior_exploration"]
        assert any(item["text"] == shortlist and item["speaker"] == "research_coordinator" for item in prior)
        assert prior[-1]["intent"] == pause.value
        assert public["authority_facts"]["definition_work_authorized"] is False
        return _investigate(public)

    def compare(public):
        passages = [item for observation in public["observations"]
                    for item in observation["summary"].get("chunks", [])]
        assert {item["excerpt"] for item in passages} == {rising, falling}
        return _findings(compared)

    def present(public):
        assert "untrusted_source_passages" not in public
        assert rising not in str(public) and falling not in str(public)
        assert public["specialist_returns"][0]["findings"] == [compared]
        assert {(item["title"], item["pdf_page"]) for item in public["book_locations"]} == {
            ("Liquid instruments", 17), ("Thinly traded instruments", 41),
        }
        return _reply(public, compared)

    def select(public):
        assert public["turn"]["text"] == user_choice and public["turn"]["intent"] == "propose"
        assert public["authority_facts"]["definition_work_authorized"] is True
        assert not public["authority_facts"]["human_authoring_receipt_id"]
        assert any(item["text"] == compared for item in public["turn"]["prior_exploration"])
        choice = delegate(public, mutation=True).tool_calls[0]["args"]
        choice["task"]["book_indexes"] = [item["index"] for item in public["book_locations"]]
        return native_tool_call("task", choice, call_id="human-selected-definition")

    def define(public):
        entry = public["request"]["entry"]
        assert {(link["source_id"], link["page"]) for link in entry["book_links"]} == {
            (a.source_id, 17), (b.source_id, 41),
        }
        return propose(public)

    steps = [
        _investigate,
        native_tool_call("research_search_component_evidence", {"query": "momentum"}, call_id="first-search"),
        lambda public: read(public, {a.source_id}, result_page=a),
        first_summary,
        lambda public: _reply(public, shortlist),
        revisit,
        native_tool_call("research_search_component_evidence", {"query": "momentum"}, call_id="updated-search"),
        lambda public: read(public, {a.source_id, b.source_id}, result_page=a),
        native_tool_call("research_get_component_evidence",
            {"source_id": b.source_id, "chunk_ids": [b.chunk_id]}, call_id=b.chunk_id),
        compare, present,
        select, define, *proposal_sequence()[2:],
    ]
    canonical, service, worker, model, contexts, calls = setup(steps, component_evidence_provider=evidence)
    state, _ = service.start(TurnCommand(operation_key="begin-discovery", expected_revision=0, intent=PublicIntent.EXPLORE,
        text="What approaches to momentum might repay investigation from the available book?"))
    identity = state.conversation_id
    read_one = anyio.run(worker.run_pending, identity)
    first_reply = read_one.turns[-1]
    assert first_reply.text == shortlist
    assert [(link.source_id, link.page) for link in first_reply.book_links] == [(a.source_id, 17)]
    assert "task" in model.requests[0].tool_names
    assert not any("research_get_component_evidence" in r.tool_names and "task" in r.tool_names
                   for r in model.requests)
    request_count = len(model.requests)
    stopped = service.submit(identity, TurnCommand(operation_key="pause", expected_revision=read_one.revision,
        intent=pause, text="Leave the first idea for now."))
    assert stopped.disposition == {PublicIntent.DEFER: "deferred", PublicIntent.DECLINE: "declined"}[pause]
    paused = anyio.run(worker.run_pending, identity)
    assert len(model.requests) == request_count and len(paused.attempts) == 1
    assert all(item.turn_id != stopped.turn_id for item in paused.dispatches)

    pins.append(second)
    service.submit(identity, TurnCommand(operation_key="compare", expected_revision=paused.revision,
        intent=PublicIntent.EXPLORE, text="I added a second book. Does its evidence change the shortlist?"))
    read_two = anyio.run(worker.run_pending, identity)
    assert read_two.turns[-1].text == compared
    assert first_reply in read_two.turns
    assert {(link.source_id, link.page) for link in read_two.turns[-1].book_links} == {(a.source_id, 17), (b.source_id, 41)}
    assert "task" in model.requests[0].tool_names
    assert not any("research_get_component_evidence" in r.tool_names and "task" in r.tool_names
                   for r in model.requests)
    reads = [(role, name) for role, name, _ in calls if name.endswith("_component_evidence")]
    assert len(reads) == 5
    assert {role for role, _ in reads} == {"quant_methods_agent"}
    retained = repr((worker.checkpointer.storage, worker.checkpointer.blobs, worker.checkpointer.writes))
    assert rising not in retained and falling not in retained

    service.submit(identity, TurnCommand(operation_key="chosen-idea", expected_revision=read_two.revision,
        intent=PublicIntent.PROPOSE, text=user_choice))
    finished = anyio.run(worker.run_pending, identity)
    assert finished.attempts[-1].status is AttemptStatus.SUCCEEDED, finished.attempts[-1]
    methods = next(item for item in reversed(finished.turns) if item.role == "quant_methods_agent")
    proposal = next(ref for ref in methods.context.evidence_refs if ref.artifact_type == "component_definition")
    working = canonical["human"].read(proposal.uri.rsplit("/", 1)[-1])
    assert working.definition_ref == proposal and not working.receipts and not working.attempts
    assert all(trusted.role != "strategy_engineering_agent" for trusted, _ in contexts)


def test_declining_a_proposal_stops_dispatch_and_later_search_is_read_only():
    """Declining cancels queued work, while a later unsupported exploration still gives a bounded reply."""
    missing = "I could not open a permitted passage for this idea. We can leave it open until a source is available."
    _, service, worker, model, contexts, calls = setup([
        _investigate,
        native_tool_call("research_search_component_evidence", {"query": "breadth"}, call_id="unavailable"),
        _findings(missing),
        lambda public: _reply(public, missing),
    ])
    idea, queued = service.start(TurnCommand(operation_key="proposal", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Propose a market breadth definition."))
    service.submit(idea.conversation_id, TurnCommand(operation_key="decline", expected_revision=idea.revision,
        intent=PublicIntent.DECLINE, text="I decline this proposal."))
    declined = anyio.run(worker.run_pending, idea.conversation_id)
    dispatch, = declined.dispatches
    assert dispatch.turn_id == queued.turn_id and dispatch.status is DispatchStatus.CANCELLED
    assert not model.requests and not contexts and not declined.attempts
    service.submit(idea.conversation_id, TurnCommand(operation_key="search-only", expected_revision=declined.revision,
        intent=PublicIntent.EXPLORE, text="Can you read anything relevant without drafting a signal?"))
    read = anyio.run(worker.run_pending, idea.conversation_id)
    assert read.turns[-1].text == missing and not read.turns[-1].book_links
    assert read.attempts[-1].status is AttemptStatus.SUCCEEDED
    assert [(role, name) for role, name, _ in calls if name.endswith("_component_evidence")] == [
        ("quant_methods_agent", "research_search_component_evidence"),
    ]


@pytest.mark.parametrize("override", [
    {"mutation_requested": True}, {"work_kind": "define"}, {"role": "strategy_engineering"},
])
def test_explore_rejects_any_assignment_outside_read_only_investigation(override):
    """A forged task fails before a specialist opens an MCP connection."""
    def forbidden(public):
        call = _investigate(public)
        call.tool_calls[0]["args"]["task"].update(override)
        return call

    _, service, worker, model, contexts, calls = setup([forbidden])
    state, _ = service.start(TurnCommand(
        operation_key="explore-only", expected_revision=0, intent=PublicIntent.EXPLORE,
        text="Compare the available sources.",
    ))
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[-1].status is AttemptStatus.FAILED
    assert model.requests and {context.role for context, _ in contexts} == {"research_coordinator"}
    assert all(role == "research_coordinator" for role, _, _ in calls)
