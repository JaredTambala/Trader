"""Exercise research attachments from authenticated HTTP through retained knowledge.

Subject: Admission and lifecycle of one owned PDF lineage.
Level: HTTP and PostgreSQL integration.
Collaborators: Real local Basic authentication, attachment journal, knowledge
    registration and PDF ingestion. Embeddings use a deterministic local fake.
Guarantees: Replays, recovery, immutable editions, publication and owner/scope
    checks hold across fresh application and knowledge-service instances.
Non-goals: External embedding quality, browser rendering and scientific support.
"""

import asyncio
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from pydantic import SecretStr
import pytest

from trader_console_api.authentication import LocalAuthenticationSettings, LocalBasicAuthenticationProvider
from trader_console_api.component_library_contracts import ComponentSourceCheck
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.source_attachments import SourceAttachmentRepository
from trader_console_api.repositories.source_attachments_schema import install_source_attachment_schema
from trader_console_api.repositories.source_documents import book_context
from trader_console_api.routers.source_attachments import router
from trader_console_api.services.source_attachment_evidence import attached_component_evidence
from trader_console_api.services.source_attachments import SourceAttachmentService
from trader_research.foundation import BookLink
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.embeddings import DeterministicEmbeddingProvider
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection


pytestmark = pytest.mark.postgres
PREFIX = "/api/research/source-attachments"
PASSWORD = "attachment-fixture-secret"
ORIGIN = "http://127.0.0.1:34581"


def pdf(text: str | None) -> bytes:
    """Generate one bounded synthetic page with optional searchable words."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=520, height=660)
    if text:
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 17 Tf 35 600 Td ({text}) Tj ET".encode())
        page.replace_contents(stream)
    data = BytesIO()
    writer.write(data)
    return data.getvalue()


def attachment_app(dsn: str, root: Path, scope: str, username: str) -> tuple[FastAPI, SourceAttachmentRepository]:
    """Compose the real HTTP boundary under one explicit synthetic local login."""
    app = FastAPI()
    app.include_router(router)
    repository = SourceAttachmentRepository(dsn, scope)
    app.state.source_attachment_service = SourceAttachmentService(repository, root, DeterministicEmbeddingProvider)
    app.state.authentication_provider = LocalBasicAuthenticationProvider(LocalAuthenticationSettings(
        principal_id=f"human:{username}", password=SecretStr(PASSWORD), scope_id=scope,
        api_origin=ORIGIN, browser_origin=ORIGIN,
    ), scope)
    return app, repository


@pytest.fixture
def attachment_database(development_postgres_settings):
    """Provision only a private test corpus and clean it on the verified worktree database."""
    pytest.importorskip("pypdf")
    settings = development_postgres_settings
    token = uuid4().hex
    schema, scope = f"knowledge_{token}", f"attachment_{token}"
    with psycopg.connect(**settings) as db:
        assert_selected_development_connection(db)
        if not db.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone():
            pytest.skip("Install pgvector in the selected disposable worktree database.")
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        install_source_attachment_schema(db)
    dsn = make_conninfo(**settings, options=f"-c search_path={schema},public")
    try:
        PostgresKnowledgeStore(dsn=dsn).close()
        yield dsn, scope
    finally:
        with psycopg.connect(**settings) as db:
            assert_selected_development_connection(db)
            db.execute("DELETE FROM console_app.source_attachments WHERE scope_id = %s", (scope,))
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _submit(client, operation, data, *, title="Synthetic reference", replaces=None):
    params = {"operation_key": operation, "title": title}
    if replaces:
        params["replaces_attachment_id"] = replaces
    return client.post(PREFIX, params=params, content=data, headers={"Content-Type": "application/pdf"})


def _status(client, identity):
    response = client.get(f"{PREFIX}/{identity}")
    assert response.status_code == 200, response.text
    return response.json()


def test_owned_replacement_remains_searchable_and_original_citation_survives(attachment_database, tmp_path):
    """A new session searches the current edition and reopens the older exact evidence."""
    dsn, scope = attachment_database
    original = pdf("Vintage momentum compares closing prices.")
    replacement = pdf("Current momentum compares median prices.")
    alice = ("alice", PASSWORD)
    app, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get(PREFIX).status_code == 401
        client.auth = alice
        admitted = _submit(client, "original", original)
        assert admitted.status_code == 202, admitted.text
        assert admitted.headers["cache-control"] == "no-store"
        queued = admitted.json()
        assert queued["status"] == "queued" and queued["source_id"] is None
        initial = _status(client, queued["attachment_id"])
        assert initial["status"] == "indexed", initial
        assert initial["is_current"] and initial["content_sha256"] == sha256(original).hexdigest()
        assert _submit(client, "original", original).json() == initial
        assert _submit(client, "original", replacement).status_code == 409
        with psycopg.connect(dsn, row_factory=dict_row) as db:
            evidence = attached_component_evidence(db, owner="human:alice", scope=scope, library=None)
            assert evidence is not None
            found = evidence.search("Vintage momentum")
            assert found.ok, found.errors
            hits = found.data["evidence_retrieval_report"]
            assert hits["embedding_calls"] == 0
            old_id, old_chunk = initial["source_id"], hits["results"][0]["chunk_id"]
            before = evidence.read(old_id, [old_chunk])
            assert before.ok, before.errors
            old = before.data["chunks"][0]
            assert "Vintage momentum" in old["excerpt"] and old["field_bindings"] == {}
        unreadable = _submit(client, "blank-replacement", pdf(None), replaces=initial["attachment_id"])
        bad = _status(client, unreadable.json()["attachment_id"])
        assert bad["status"] == "failed" and not bad["is_current"]
        assert bad["failure_code"] == "unreadable_pdf" and bad["failure_message"]
        assert _status(client, initial["attachment_id"])["is_current"]
        uploaded = _submit(client, "replacement", replacement, replaces=initial["attachment_id"])
        assert uploaded.status_code == 202, uploaded.text
        new_id = uploaded.json()["attachment_id"]
    restarted, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(restarted, base_url=ORIGIN) as client:
        client.auth = alice
        new = _status(client, new_id)
        assert new["status"] == "indexed", new
        assert new["is_current"] and new["source_id"] != old_id
        assert not _status(client, initial["attachment_id"])["is_current"]
        page = client.get(PREFIX, params={"q": "synthetic reference", "limit": 1}).json()
        assert page == {"items": [new], "next_offset": 1}
        assert client.get(PREFIX, params={"q": "unknown"}).json() == {"items": [], "next_offset": None}
        assert _submit(client, "stale", original, replaces=initial["attachment_id"]).status_code == 409
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        reopened = attached_component_evidence(db, owner="human:alice", scope=scope, library=None)
        assert reopened is not None
        found = reopened.search("momentum")
        assert found.ok, found.errors
        report = found.data["evidence_retrieval_report"]
        assert {hit["source_id"] for hit in report["results"]} == {new["source_id"]}
        assert not reopened.search("momentum", source_ids=[old_id]).ok
        assert reopened.read(old_id, [old_chunk]).data["chunks"] == [old]
        assert attached_component_evidence(db, owner="human:bob", scope=scope, library=None) is None
        assert attached_component_evidence(db, owner="human:alice", scope="foreign", library=None) is None
    link = BookLink(
        conversation_id="conversation_0123456789abcdef", source_id=old_id, title=initial["title"],
        file_sha256=old["file_sha256"], generation_sha256=old["generation_sha256"],
        page=1,
    )
    check = ComponentSourceCheck(definition_id="component_0123456789abcdef", rules=[], notes=[], context=[])
    assert book_context(None, None, "human:alice", scope, check, (link,), None, SecretStr(dsn)) is None
    citation = check.context[0]
    assert citation.status == "available"
    assert book_context(None, None, "human:alice", scope, check, (link,), citation.citation_id, SecretStr(dsn)) == original
    foreign, _ = attachment_app(dsn, tmp_path, scope, "bob")
    with TestClient(foreign, base_url=ORIGIN) as client:
        client.auth = ("bob", PASSWORD)
        assert client.get(PREFIX).json() == {"items": [], "next_offset": None}
        assert client.get(f"{PREFIX}/{new_id}").status_code == 404
        assert client.post(f"{PREFIX}/{new_id}/retry").status_code == 404
        assert _submit(client, "foreign", original, replaces=new_id).status_code == 404
    assert book_context(None, None, "human:bob", scope, check, (link,), citation.citation_id, SecretStr(dsn)) is None
    assert check.context[-1].status == "unavailable"


def test_retry_recovers_interrupted_work_and_rejects_unsupported_bytes(attachment_database, tmp_path):
    """Admission and a lost worker lease preserve a single exact, restartable command."""
    dsn, scope = attachment_database
    app, repository = attachment_app(dsn, tmp_path, scope, "alice")
    principal = TraderPrincipal(principal_id="human:alice")
    original = pdf("Interrupted research outlook.")
    queued = asyncio.run(app.state.source_attachment_service.submit(
        principal, operation_key="interrupted", title="Interrupted paper", data=original, replaces=None,
    ))
    with repository.claim(principal.principal_id, queued.attachment_id, retry=False) as claimed:
        assert claimed is not None and claimed.data == original
        with repository.claim(principal.principal_id, queued.attachment_id, retry=True) as duplicate:
            assert duplicate is None
    recovered, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(recovered, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        assert _status(client, queued.attachment_id)["status"] == "indexing"
        assert client.post(f"{PREFIX}/{queued.attachment_id}/retry").status_code == 202
        indexed = _status(client, queued.attachment_id)
        assert indexed["status"] == "indexed", indexed
        assert client.post(f"{PREFIX}/{queued.attachment_id}/retry").json() == indexed
        assert client.post(PREFIX, params={"operation_key": "word", "title": "Word"},
                           content=b"Word", headers={"Content-Type": "application/msword"}).status_code == 415
        assert _submit(client, "garbage", b"Not a PDF").status_code == 415
        assert client.get(PREFIX).json() == {"items": [indexed], "next_offset": None}
