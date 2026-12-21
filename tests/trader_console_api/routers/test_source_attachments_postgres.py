"""Exercise research attachments from authenticated HTTP through retained knowledge.

Subject: Admission and lifecycle of one owned PDF lineage.
Level: HTTP and PostgreSQL integration.
Collaborators: Real local Basic authentication, attachment journal, knowledge
    registration and PDF ingestion. Embeddings use a deterministic local fake.
Guarantees: Replays, recovery, immutable editions, publication and owner/scope
    checks hold across fresh applications and a new real conversation channel.
Non-goals: External embedding quality, browser rendering and scientific support.
"""

import asyncio
from hashlib import sha256
from io import BytesIO, StringIO
import json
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
from trader_console_api.diagnostics import console_logging
from trader_console_api.repositories.source_attachments import SourceAttachmentRepository
from trader_console_api.repositories.source_attachments_schema import install_source_attachment_schema
from trader_console_api.repositories.source_documents import book_context
from trader_console_api.routers.source_attachments import router
from trader_console_api.source_attachment_composition import attached_component_evidence
from trader_console_api.services.source_attachments import SourceAttachmentService
from trader_logging import LogConfig, RuntimeLogger
from trader_research.foundation import BookLink
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.embeddings import DeterministicEmbeddingProvider, build_embedding_provider_from_env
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
def attachment_database(development_postgres_settings, tmp_path):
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
            originals = str(tmp_path) + "/"
            entries = db.execute("""
                SELECT source_id FROM console_attachment_knowledge.knowledge_sources
                WHERE starts_with(path, %s)
            """, (originals,)).fetchall()
            sources = [entry[0] for entry in entries]
            db.execute("""
                DELETE FROM console_attachment_knowledge.knowledge_embedding_indexes
                WHERE embedding_manifest_id IN (
                    SELECT embedding_manifest_id FROM console_attachment_knowledge.knowledge_ingestion_runs
                    WHERE source_ids && %s::text[]
                )
            """, (sources,))
            db.execute("""
                DELETE FROM console_attachment_knowledge.knowledge_ingestion_runs WHERE source_ids && %s::text[]
            """, (sources,))
            db.execute("""
                DELETE FROM console_attachment_knowledge.knowledge_sources WHERE source_id = ANY(%s)
            """, (sources,))
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


async def _fresh_conversation_read(dsn, scope, root, *, old_source, old_chunk):
    from trader_agents import AgentRole
    from trader_agents.application.authoring_binding import tool_context
    from trader_agents.contracts.authoring import AuthoringInvocation
    from trader_console_api.configuration import ConsoleApiSettings
    from trader_console_api.conversation_runtime import PostgresAuthoringHost, _services
    from trader_mcp.catalogue.policy import load_local_environment
    from trader_research.governance import PublicIntent, TurnCommand
    from trader_research.infrastructure.postgres import (
        PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
    )
    from trader_research.methodology.component_reference import component_validator_digest

    owner = "human:alice"
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": dsn, "TRADER_CONSOLE_SCOPE_ID": scope,
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest", "TRADER_CONSOLE_SOURCE_ATTACHMENT_ROOT": str(root),
    })
    PostgresResearchArtifactStore(dsn=dsn).close()
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as db:
        PostgresComponentDecisionStore(db).ensure_schema()
        PostgresConversationStore(db).ensure_schema()
        artifacts, decisions, conversations = _services(db, settings, owner, actor="conversation_host")
        state, receipt = conversations.start(TurnCommand(operation_key="fresh-attachment", expected_revision=0,
            intent=PublicIntent.PROPOSE, text="Find the paper's exact momentum passage."))
        attempt = conversations.reserve_attempt(state.conversation_id, turn_id=receipt.turn_id,
            writer_id="attachment-fixture-host", expected_revision=state.revision)
        invocation = AuthoringInvocation(conversation_id=state.conversation_id, scope_id=scope,
            turn_id=receipt.turn_id, turn_revision=receipt.revision, attempt_id=attempt.attempt_id,
            writer_id=attempt.writer_id, intent=PublicIntent.PROPOSE, text=state.turns[0].text,
            context=state.context, definition_work_authorized=True, validator_sha256=component_validator_digest())
        search_tool, read_tool = "research_search_component_evidence", "research_get_component_evidence"
        context = tool_context(invocation, requested_by=owner, role=AgentRole.QUANTITATIVE_METHODS)

        async def reconciliation_ready(invocation):
            return False

        host = PostgresAuthoringHost(settings, owner, load_local_environment("env.template"),
            conversations, decisions, 30, reconciliation_ready)
        try:
            async with host.open_mcp(context, invocation) as binding:
                browser = "research_browse_component_evidence"
                editions = (await binding.session.call_tool(browser, {})).structuredContent
                assert editions["ok"], editions["errors"]
                current, = editions["data"]["directory"]["entries"]
                assert current["source_id"] != old_source
                sections = (await binding.session.call_tool(browser, {"source_id": current["source_id"]})).structuredContent
                assert sections["data"]["directory"]["entries"][0]["page"] == 1
                denied = (await binding.session.call_tool(browser, {"source_id": old_source})).structuredContent
                assert not denied["ok"]
                searched = (await binding.session.call_tool(search_tool, {"query": "momentum"})).structuredContent
                exact = (await binding.session.call_tool(read_tool, {
                    "source_id": old_source, "chunk_ids": [old_chunk],
                })).structuredContent
        finally:
            artifacts.close()
    assert searched["ok"], searched["errors"]
    assert exact["ok"], exact["errors"]
    return searched["data"]["evidence_retrieval_report"], exact["data"]["chunks"]


def _submit(client, operation, data, *, title="Synthetic reference", replaces=None):
    params = {"operation_key": operation, "title": title}
    if replaces:
        params["replaces_attachment_id"] = replaces
    return client.post(PREFIX, params=params, content=data, headers={"Content-Type": "application/pdf"})


def _summary(inspection):
    return {key: value for key, value in inspection.items() if key != "pages_without_text"}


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
        assert _submit(client, "original", original).json() == _summary(initial)
        assert _submit(client, "original", replacement).status_code == 409
        assert _submit(client, "another-browser", original, title="Renamed").json() == _summary(initial)
        assert _submit(client, "another-browser", replacement, title="Renamed").status_code == 409
        assert _submit(client, "another-browser", original, title="Changed").status_code == 409
        assert _submit(client, "another-browser", original, title="Renamed",
                       replaces=initial["attachment_id"]).status_code == 409
        assert len(client.get(PREFIX).json()["items"]) == 1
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
        cited = client.get(PREFIX, params={"source_id": old_id}).json()
        assert cited == {"items": [_summary(_status(client, initial["attachment_id"]))], "next_offset": None}
        assert client.get(PREFIX, params={"source_id": old_id, "q": "unknown"}).json()["items"] == []
        archived = _status(client, initial["attachment_id"])
        assert not archived["is_current"]
        assert _submit(client, "another-browser", original, title="Renamed").json() == _summary(archived)
        assert sorted(row["attachment_id"] for row in client.get(PREFIX).json()["items"]) == sorted(
            [initial["attachment_id"], bad["attachment_id"], new_id]
        )
        page = client.get(PREFIX, params={"q": "synthetic reference", "limit": 1}).json()
        assert page == {"items": [_summary(new)], "next_offset": 1}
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
        from tests.trader_research.knowledge.test_component_evidence import corpus
        configured, note, _ = corpus(tmp_path, requested_by="human:alice", scope_id=scope)
        mixed = attached_component_evidence(db, owner="human:alice", scope=scope, library=configured)
        assert mixed is not None
        entries = mixed.browse().data["directory"]["entries"]
        assert {entry["source_id"] for entry in entries} == {new["source_id"], note.source_id}
        for entry in entries:
            source_id = entry["source_id"]
            section, = mixed.browse(source_id=source_id).data["directory"]["entries"]
            exact, = mixed.read(source_id, [section["chunk_id"]]).data["chunks"]
            assert exact["hash_verified"] and exact["generation_sha256"] == section["generation_sha256"]
            if source_id == new["source_id"]:
                assert exact["exploratory_book"] and not exact["field_bindings"]
        assert not mixed.browse(source_id=old_id).ok
        assert attached_component_evidence(db, owner="human:bob", scope=scope, library=None) is None
        assert attached_component_evidence(db, owner="human:alice", scope="foreign", library=None) is None
    report, archived = asyncio.run(_fresh_conversation_read(
        dsn, scope, tmp_path, old_source=old_id, old_chunk=old_chunk,
    ))
    assert report["embedding_calls"] == 0
    assert {hit["source_id"] for hit in report["results"]} == {new["source_id"]}
    assert archived == [old]
    generic = PostgresKnowledgeStore(dsn=dsn, ensure_schema=False)
    try:
        assert generic.list_sources(status="registered") == ()
        assert generic.load_source(old_id) is None and generic.load_source(new["source_id"]) is None
        assert generic.search_lexical("momentum", approved_only=False) == ()
    finally:
        generic.close()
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
        assert client.get(PREFIX, params={"source_id": old_id}).json()["items"] == []
        assert client.get(f"{PREFIX}/{new_id}").status_code == 404
        assert client.post(f"{PREFIX}/{new_id}/retry").status_code == 404
        assert _submit(client, "foreign", original, replaces=new_id).status_code == 404
    assert book_context(None, None, "human:bob", scope, check, (link,), citation.citation_id, SecretStr(dsn)) is None
    assert check.context[-1].status == "unavailable"


def test_installer_recovers_operation_identity_from_prior_journal(attachment_database, tmp_path):
    """Installing over an existing receipt preserves its key and original digest across reruns."""
    dsn, scope = attachment_database
    app, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(app, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        data = pdf("Historical research receipt.")
        identity = _submit(client, "prior", data).json()["attachment_id"]
        with psycopg.connect(dsn) as db:
            db.execute("DELETE FROM console_app.source_attachment_requests WHERE scope_id = %s", (scope,))
            install_source_attachment_schema(db)
            install_source_attachment_schema(db)
        assert _submit(client, "prior", data).json()["attachment_id"] == identity
        assert _submit(client, "prior", pdf("Different edition.")).status_code == 409


def test_retry_recovers_interrupted_work_and_rejects_unsupported_bytes(attachment_database, tmp_path):
    """Admission and a lost worker lease preserve a single exact, restartable command."""
    dsn, scope = attachment_database
    app, repository = attachment_app(dsn, tmp_path, scope, "alice")
    principal = TraderPrincipal(principal_id="human:alice")
    original = pdf("Interrupted research outlook.")
    queued = asyncio.run(app.state.source_attachment_service.submit(
        principal, operation_key="interrupted", title="Interrupted paper", data=original, replaces=None,
    ))
    with repository.claim(principal.principal_id, queued.attachment_id) as claimed:
        assert claimed is not None and claimed.data == original
        assert repository.retry(principal.principal_id, queued.attachment_id).status == "indexing"
        with repository.claim(principal.principal_id, queued.attachment_id) as duplicate:
            assert duplicate is None
    recovered, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(recovered, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        assert _status(client, queued.attachment_id)["status"] == "indexing"
        retry = client.post(f"{PREFIX}/{queued.attachment_id}/retry")
        assert retry.status_code == 202 and retry.json()["status"] == "queued"
        indexed = _status(client, queued.attachment_id)
        assert indexed["status"] == "indexed", indexed
        assert client.post(f"{PREFIX}/{queued.attachment_id}/retry").json() == _summary(indexed)
        assert client.post(PREFIX, params={"operation_key": "word", "title": "Word"},
                           content=b"Word", headers={"Content-Type": "application/msword"}).status_code == 415
        assert _submit(client, "garbage", b"Not a PDF").status_code == 415
        assert client.get(PREFIX).json() == {"items": [_summary(indexed)], "next_offset": None}


def test_store_loss_returns_a_public_error_and_does_not_advance_queued_work(attachment_database, tmp_path, monkeypatch):
    """Driver failure becomes a bounded HTTP result and a retry can claim the original bytes."""
    dsn, scope = attachment_database
    app, _ = attachment_app(dsn, tmp_path, scope, "alice")
    service = app.state.source_attachment_service
    principal = TraderPrincipal(principal_id="human:alice")
    queued = asyncio.run(service.submit(principal, operation_key="recover", title="Recoverable PDF",
                                        data=pdf("An independent research note."), replaces=None))

    def disconnect(*args, **kwargs):
        raise psycopg.OperationalError("private database connection detail")

    with TestClient(app, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        with monkeypatch.context() as failure:
            failure.setattr(psycopg, "connect", disconnect)
            response = client.get(f"{PREFIX}/{queued.attachment_id}")
            assert response.status_code == 503
            assert response.json()["code"] == "source_attachments_unavailable"
            assert "private database connection detail" not in response.text
            output = StringIO()
            with console_logging(RuntimeLogger("test.console", LogConfig(format="json"), stream=output)):
                service.index(principal, queued.attachment_id)
            warning = json.loads(output.getvalue())
            assert warning["event"] == "console.attachment.status_unconfirmed"
            assert warning["level"] == "WARNING" and warning["correlation"]["operation_id"]
            assert "private database connection detail" not in output.getvalue()
            assert queued.attachment_id not in output.getvalue()
        assert _status(client, queued.attachment_id)["status"] == "queued"
        retry = client.post(f"{PREFIX}/{queued.attachment_id}/retry")
        assert retry.status_code == 202 and retry.json()["status"] == "queued"
        assert _status(client, queued.attachment_id)["status"] == "indexed"


def test_mixed_pdf_receipt_names_missing_pages_and_reopens_exact_owned_bytes(attachment_database, tmp_path):
    """A mixed edition exposes archived physical gaps, including a trailing one, with an honest missing-report state."""
    from pypdf import PdfWriter

    dsn, scope = attachment_database
    writer = PdfWriter()
    for text in ("Indexed evidence.", None, "Another readable page.", None):
        writer.append(BytesIO(pdf(text)))
    stream = BytesIO()
    writer.write(stream)
    original = stream.getvalue()
    app, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(app, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        queued = _submit(client, "mixed", original).json()
        identity = queued["attachment_id"]
        receipt = _status(client, identity)
        assert receipt["status"] == "indexed" and receipt["pages_without_text"] == [2, 4]
        url = f"{PREFIX}/{identity}/document"
        opened = client.get(url)
        assert opened.content == original and opened.headers["cache-control"] == "no-store"
        assert opened.headers["content-type"] == "application/pdf"
        other = _submit(client, "complete", pdf("Replacement evidence."), replaces=identity).json()
        assert _status(client, other["attachment_id"])["pages_without_text"] == []
        assert _status(client, identity)["pages_without_text"] == [2, 4] and client.get(url).content == original
        with psycopg.connect(dsn) as db:
            row = db.execute("SELECT generation_sha256 FROM console_app.source_attachments WHERE attachment_id = %s",
                             (identity,)).fetchone()
            db.execute("UPDATE console_app.source_attachments SET generation_sha256 = %s WHERE attachment_id = %s",
                       ("0" * 64, identity))
        assert _status(client, identity)["pages_without_text"] is None
        with psycopg.connect(dsn) as db:
            db.execute("UPDATE console_app.source_attachments SET generation_sha256 = %s WHERE attachment_id = %s",
                       (row[0], identity))
            db.execute("DELETE FROM console_attachment_knowledge.knowledge_ingestion_runs WHERE source_ids = %s",
                       ([receipt["source_id"]],))
        assert _status(client, identity)["pages_without_text"] is None and client.get(url).content == original
        current = _status(client, other["attachment_id"])
        for warning_field in (None, "null", "42", "[null]", '["unrecognized extractor diagnostic"]'):
            with psycopg.connect(dsn) as db:
                db.execute("""
                    UPDATE console_attachment_knowledge.knowledge_ingestion_runs
                    SET payload = CASE WHEN %s::text IS NULL THEN payload - 'warnings'
                                       ELSE jsonb_set(payload, '{warnings}', %s::jsonb) END
                    WHERE source_ids = %s
                """, (warning_field, warning_field, [current["source_id"]]))
            assert _status(client, current["attachment_id"])["pages_without_text"] is None
        with psycopg.connect(dsn) as db:
            db.execute("UPDATE console_app.source_attachments SET original_bytes = %s WHERE attachment_id = %s",
                       (pdf("Different document."), identity))
        assert client.get(url).status_code == 409
        client.auth = None
        assert client.get(url).status_code == 401
    for other_owner, other_scope in (("bob", scope), ("alice", scope + "-foreign")):
        foreign, _ = attachment_app(dsn, tmp_path, other_scope, other_owner)
        with TestClient(foreign, base_url=ORIGIN) as client:
            client.auth = (other_owner, PASSWORD)
            assert client.get(url).status_code == 404
            assert client.get(f"{PREFIX}/{identity}").status_code == 404


def test_configuration_recovery_reuses_original_and_never_discloses_settings(attachment_database, tmp_path):
    """Missing embeddings are visible before submit and recover on the same edition."""
    dsn, scope = attachment_database
    app, repository = attachment_app(dsn, tmp_path, scope, "alice")
    settings = {"TRADER_RESEARCH_EMBEDDINGS_API_KEY": "private-marker"}
    app.state.source_attachment_service = SourceAttachmentService(
        repository, tmp_path, lambda: build_embedding_provider_from_env(settings),
    )
    path = f"{PREFIX}/readiness"
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get(path).status_code == 401
        client.auth = ("alice", PASSWORD)
        readiness = client.get(path)
        assert readiness.headers["cache-control"] == "no-store"
        assert readiness.json() == {"originals_writable": True, "embeddings_configured": False}
        original = pdf("Research reproducibility example.")
        edition = _submit(client, "missing", original).json()["attachment_id"]
        failure = _status(client, edition)
        assert failure["failure_code"] == "embedding_unavailable"
        assert "private-marker" not in str(failure)
        assert _submit(client, "different-key", original).json()["attachment_id"] == edition
        assert client.get(f"{PREFIX}/{edition}/document").content == original

    restored, _ = attachment_app(dsn, tmp_path, scope, "alice")
    with TestClient(restored, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        assert client.get(path).json() == {"originals_writable": True, "embeddings_configured": True}
        retry = client.post(f"{PREFIX}/{edition}/retry")
        assert retry.status_code == 202
        assert retry.json() == {**_summary(failure), "status": "queued", "failure_code": None, "failure_message": None}
        assert _status(client, edition)["status"] == "indexed"
        assert len(client.get(PREFIX).json()["items"]) == 1


def test_recovered_upload_cannot_duplicate_an_already_published_replacement(attachment_database, tmp_path):
    """A previously failed standalone upload and a later replacement share one discovery edition."""
    dsn, scope = attachment_database
    app, repository = attachment_app(dsn, tmp_path, scope, "alice")
    original = pdf("Earlier reference.")
    revised = pdf("Same bytes after recovery.")
    with TestClient(app, base_url=ORIGIN) as client:
        client.auth = ("alice", PASSWORD)
        active = _submit(client, "previous", original).json()["attachment_id"]
        app.state.source_attachment_service = SourceAttachmentService(
            repository, tmp_path, lambda: build_embedding_provider_from_env({}),
        )
        failed = _submit(client, "standalone", revised).json()["attachment_id"]
        assert _status(client, failed)["failure_code"] == "embedding_unavailable"
        app.state.source_attachment_service = SourceAttachmentService(repository, tmp_path, DeterministicEmbeddingProvider)
        successor = _submit(client, "replacement", revised, replaces=active).json()["attachment_id"]
        assert _status(client, successor)["is_current"]
        assert client.post(f"{PREFIX}/{failed}/retry").status_code == 202
        assert _status(client, failed)["failure_code"] == "replacement_conflict"
        current = [item["attachment_id"] for item in client.get(PREFIX).json()["items"] if item["is_current"]]
        assert current == [successor]
