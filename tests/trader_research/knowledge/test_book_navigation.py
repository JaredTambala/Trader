"""Verify exploratory reading across pinned PDF editions.

Subject: Edition and section navigation, hybrid ranking, and exact passage reads.
Level: Research service integration with a real JSON knowledge store and retrieval algorithm.
Collaborators: Synthetic indexed passages and controlled query vectors with counted calls.
Guarantees: Reading order, page gaps, pagination, exact contrary claims, and scope and generation checks.
Non-goals: PDF extraction, production embedding quality, inference, or evidence of trading performance.
"""

from dataclasses import replace
from hashlib import sha256
import json

import pytest

from trader_research.knowledge.chunking import indexed_passage_id
from trader_research.knowledge.component_evidence import (
    ComponentEvidenceService, ComponentSourcePin, component_generation_digest,
)
from trader_research.knowledge.domain import KnowledgeChunk, KnowledgeEmbeddingManifest, KnowledgeSourceManifest
from trader_research.knowledge.embeddings import DeterministicEmbeddingProvider
from trader_research.knowledge.store import JsonKnowledgeStore, StoredEmbedding


class CountingEmbeddings(DeterministicEmbeddingProvider):
    """Place the paraphrase beside the two related passages independently of their wording."""

    dimension = 2

    def __init__(self):
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        related = any(word in text.lower() for word in ("activity", "turnover", "busier"))
        return (1.0, 0.0) if related else (0.0, 1.0)


@pytest.fixture
def books(tmp_path):
    """Index two permitted editions and an unrelated owner's edition in the same store."""
    store = JsonKnowledgeStore(tmp_path)
    provider = CountingEmbeddings()
    books = {
        "first": [(1, "Contents"), (3, "Higher activity preceded higher returns."), (3, "The observation covered June.")],
        "second": [(7, "Higher turnover preceded lower returns."), (9, "Turnover in staff is a personnel measure.")],
        "private": [(1, "A private observation about activity.")],
    }
    pins = []
    for source_id, pages in books.items():
        chunks = []
        for index, (page, text) in enumerate(pages):
            locator = {"page": page, "section": f"page-{page}", "heading": f"Page {page}"}
            digest = sha256(text.encode()).hexdigest()
            chunks.append(KnowledgeChunk(indexed_passage_id(source_id, index, digest, locator),
                                         source_id, index, text, digest, locator))
        contents = repr(pages).encode()
        source = KnowledgeSourceManifest(source_id=source_id, title=f"Test book {source_id}",
            source_type="method_textbook", path=f"{source_id}.pdf", file_hash=sha256(contents).hexdigest(),
            file_size_bytes=len(contents), status="registered")
        store.save_source(source)
        store.replace_chunks(source_id, chunks)
        vector_manifest = KnowledgeEmbeddingManifest(f"index-{source_id}", provider.provider, provider.model,
            provider.version, provider.dimension, tuple(chunk.chunk_id for chunk in chunks))
        store.index_embeddings(vector_manifest, chunks, tuple(
            StoredEmbedding(chunk.chunk_id, provider.embed(chunk.text)) for chunk in chunks))
        if source_id != "private":
            pins.append(ComponentSourcePin(source_id, source.file_hash, component_generation_digest(chunks)))
    provider.calls.clear()
    service = ComponentEvidenceService(store, requested_by="researcher", scope_id="study",
                                      source_pins=pins, book_embeddings=provider)
    return service, provider


def test_browse_occurs_in_reading_order_without_ranking_or_embeddings(books):
    """A reader discovers a book and opens the first passage of a page across an extraction gap."""
    service, provider = books
    editions = service.browse(limit=1).data["directory"]
    assert editions["kind"] == "editions" and editions["total"] == 2
    assert [row["source_id"] for row in editions["entries"]] == ["first"]
    assert service.browse(offset=editions["next_offset"]).data["directory"]["entries"][0]["source_id"] == "second"
    directory = service.browse(source_id="first", limit=1).data["directory"]
    assert directory["total"] == 2 and directory["entries"][0]["page"] == 1
    later = service.browse(source_id="first", offset=directory["next_offset"]).data["directory"]
    assert later["next_offset"] is None
    section, = later["entries"]
    first = sorted(service.store.load_chunks("first"), key=lambda item: item.ordinal)
    assert section["page"] == 3 and section["chunk_id"] == first[1].chunk_id
    passage, = service.read("first", [section["chunk_id"]]).data["chunks"]
    assert "excerpt" not in section and "Higher activity" not in str(section)
    assert passage["hash_verified"] and passage["excerpt"] == "Higher activity preceded higher returns."
    assert passage["generation_sha256"] == section["generation_sha256"]
    assert not service.browse(source_id="private").ok
    assert not service.browse(offset=-1).ok and not service.browse(limit=17).ok
    assert provider.calls == []


def test_paraphrase_returns_candidates_and_only_exact_read_exposes_disagreement(books):
    """Contrary observations and an irrelevant hit remain separately inspectable in the permitted editions."""
    service, provider = books
    query = "Were securities busier?"
    found = service.search(query, top_k=5)
    assert found.ok and not found.data["source_support_verified"]
    report = found.data["evidence_retrieval_report"]
    assert report["retrieval_mode"] == "hybrid" and report["embedding_calls"] == 1 and provider.calls == [query]
    hits = {hit["chunk_id"]: hit for hit in report["results"]}
    first = sorted(service.store.load_chunks("first"), key=lambda item: item.ordinal)
    second = sorted(service.store.load_chunks("second"), key=lambda item: item.ordinal)
    expected = [first[1].chunk_id, second[0].chunk_id, second[1].chunk_id]
    assert set(expected) == {row["chunk_id"] for row in report["results"][:3]}
    assert all(hit["source_id"] != "private" for hit in hits.values())
    assert hits[expected[0]]["retrieval_scores"]["vector_rank"] is not None
    assert hits[expected[0]]["retrieval_scores"]["lexical_rank"] is None
    opened = [service.read(hits[key]["source_id"], [key]).data["chunks"][0] for key in expected]
    assert [item["locator"]["page"] for item in opened] == [3, 7, 9]
    assert [item["excerpt"] for item in opened] == [
        "Higher activity preceded higher returns.", "Higher turnover preceded lower returns.",
        "Turnover in staff is a personnel measure."]
    assert all(item["hash_verified"] and not item["field_bindings"] for item in opened)
    assert not service.read("second", [expected[0]]).ok
    original = service.store.load_chunks("first")
    service.store.replace_chunks("first", [replace(original[0], chunk_id="new-generation")])
    assert not service.browse(source_id="first").ok
    assert not service.read("first", [expected[0]]).ok
    assert not service.search("activity", source_ids=["first"]).ok
    assert provider.calls == [query]


@pytest.mark.parametrize("change", ["page", "ordinal"])
def test_unmodified_text_cannot_move_to_a_different_page_or_position(books, change):
    """A metadata-only store change cannot move the original passage under its accepted identifier."""
    reader, provider = books
    chunks = list(reader.store.load_chunks("first"))
    original = chunks[0]
    changes = {"ordinal": 100} if change == "ordinal" else {"locator": {**original.locator, "page": 951}}
    chunks[0] = replace(original, **changes)
    reader.store.replace_chunks("first", chunks)
    assert not reader.browse(source_id="first").ok
    assert not reader.read("first", [original.chunk_id]).ok
    assert provider.calls == []


def test_unicode_headings_fit_observation_budget_and_pagination_preserves_every_section(books):
    """Valid non-ASCII headings may shorten a page without skipping or repeating a section."""
    reader, provider = books
    sample = reader.store.load_chunks("first")[0]
    chunks = []
    for index in range(12):
        title = "📖" * 159 + str(index)
        locator = {"section": title, "heading": title}
        chunk_id = indexed_passage_id("first", index, sample.text_hash, locator)
        chunks.append(replace(sample, ordinal=index, chunk_id=chunk_id, locator=locator))
    reader.store.replace_chunks("first", chunks)
    manifest = reader.store.load_source("first")
    pin = ComponentSourcePin("first", manifest.file_hash, component_generation_digest(chunks))
    scoped = ComponentEvidenceService(reader.store, requested_by="researcher", scope_id="study",
                                     source_pins=[pin], book_embeddings=provider)
    offset, observed = 0, []
    while offset is not None:
        result = scoped.browse(source_id="first", offset=offset, limit=8)
        assert len(json.dumps(result.data, ensure_ascii=True).encode()) < 32_000
        directory = result.data["directory"]
        assert 0 < len(directory["entries"]) < 8
        observed.extend(entry["chunk_id"] for entry in directory["entries"])
        offset = directory["next_offset"]
    assert observed == [chunk.chunk_id for chunk in chunks]
    assert provider.calls == []
