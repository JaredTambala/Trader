"""Source check on an authenticated, immutable Library definition.

Subject: Per-field origins and operator-linked original passages.
Level: HTTP contract and local file adapter integration.
Collaborators: Real Research definition, Library projection, routes and renderer.
    The in-memory store and human principal are explicit test doubles.
Guarantees: Exact revision and location, separate origins and context, fail-closed
    disclosure when the edition, authority or location changes.
Non-goals: Search, ingestion, policy grants to models and release qualification.
"""

import base64
import io
import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.component_library import (
    ComponentLibraryNotFound, ComponentLibraryRepository, _detail,
)
from trader_console_api.routers import authentication, component_library, context
from trader_console_api.services import ContextService
from trader_console_api.services.component_library import ComponentLibraryService
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_console_api.repositories.test_component_library_postgres import OWNER, SCOPE, define
from tests.trader_research.methodology.component_fixtures import definition_payload


def _pdf() -> bytes:
    pytest.importorskip("pypdf", reason="The mixed source fixture needs Trader's knowledge extra")
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    for text in ("Synthetic study", "Compare the closing values across a fixed window."):
        page = writer.add_blank_page(width=520, height=660)
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 17 Tf 35 600 Td ({text}) Tj ET".encode())
        page.replace_contents(stream)
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def _word() -> bytes:
    data = io.BytesIO()
    with ZipFile(data, "w") as doc:
        doc.writestr("word/document.xml", '''
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>First paragraph.</w:t></w:r></w:p>
              <w:p><w:r><w:t>Rank sectors by </w:t></w:r>
              <w:r><w:t>their trailing return.</w:t></w:r></w:p></w:body></w:document>''')
    return data.getvalue()


class _Human:
    principal = OWNER

    async def authenticate(self, request):
        return TraderPrincipal(principal_id=self.principal)


class _MemoryLibrary:
    def __init__(self, store):
        self.store = store

    async def get(self, owner, definition_id):
        record = self.store.load_artifact_record("component_definition", definition_id)
        if not record or record.requested_by != owner:
            raise ComponentLibraryNotFound("Component is unavailable in this owner/scope")
        row = dict(definition=asdict(record), lineage_root_id=definition_id, formal_record=None,
                   technical_record=None, implementation_record=None, human_receipt=None, has_successor=False,
                   formal_status="unchecked", technical_status="unchecked", human_status="undecided")
        return _detail(row, owner, SCOPE)


def fixture_app(directory: Path, *, database=None, store=None) -> FastAPI:
    """Mount real reads over original synthetic files and optionally a disposable database."""
    assert (store is None) == (database is None)
    store = store if database else InMemoryResearchArtifactStore()
    repo = ComponentLibraryRepository(database, SCOPE) if database else _MemoryLibrary(store)
    notes = ["The study compares closing values.", "The note describes ranking.",
             "A third reference is missing. The 63-session window is Trader's proposal."]
    origins = definition_payload()["field_origins"]
    origins["parameters"] = {"origin": "trader_proposed", "reference": "Use 63 completed sessions."}
    pin = define(store, "Sector study", evidence_notes=notes, field_origins=origins)
    identity = pin.uri.rsplit("/", 1)[-1]
    locations = []
    for index, (title, fmt, data) in enumerate([("Synthetic study", "pdf", _pdf()),
                                               ("Ranking note", "docx", _word()),
                                               ("Missing reference", "docx", b"")]):
        digest = sha256(data).hexdigest()
        if data:
            (directory / f"{digest}.{fmt}").write_bytes(data)
        locations.append(dict(definition_id=identity, note_index=index, title=title, edition="First edition",
                              sha256=digest, format=fmt, number=2))
    grant = directory / "read.json"
    grant.write_text(json.dumps(dict(requested_by=OWNER, scope_id=SCOPE, passages=locations)))
    app = FastAPI()
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": "postgresql://unused.invalid/fixture",
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
        "TRADER_CONSOLE_SOURCE_REVIEW_PATH": str(grant),
    })
    app.state.scope = settings.scope
    app.state.definition_id = identity
    app.state.authentication_provider = _Human()
    app.state.context_service = ContextService(settings.scope)
    app.state.component_library_service = ComponentLibraryService(repo, source_review_path=settings.source_review_path)
    for module in (authentication, context, component_library):
        app.include_router(module.router)
    return app


@pytest.fixture
def reading(tmp_path):
    """Select the revision through its ordinary HTTP path."""
    app = fixture_app(tmp_path)
    with TestClient(app) as client:
        yield client, f"/api/library/components/{app.state.definition_id}/sources"


def test_mixed_choices_and_context_are_independent(reading):
    """A readable document does not promote a proposed rule to source support."""
    client, url = reading
    response = client.get(url)
    assert response.headers["cache-control"] == "no-store"
    rules = {r["field"]: r for r in response.json()["rules"]}
    assert rules["parameters"]["origin"] == "trader_proposed"
    assert rules["parameters"]["value"]["lookback_sessions"] == 63
    assert rules["operation"]["origin"] == "operator_specified"
    _, word, missing = response.json()["context"]
    assert word["status"] == "available" and word["location"] == "Word paragraph 2"
    assert missing["status"] == "unavailable"
    passage = client.get(f'{url}/{word["citation_id"]}')
    assert passage.headers["cache-control"] == "no-store"
    assert passage.json()["text"] == "Rank sectors by their trailing return."


def test_original_proposal_needs_no_document(reading):
    """A new idea without notes shows the research choice and borrows no book references."""
    client, _ = reading
    store = client.app.state.component_library_service._repository.store
    origins = definition_payload()["field_origins"]
    origins["parameters"] = {"origin": "trader_proposed", "reference": "Try a quarter of returns."}
    pin = define(store, "Original idea", evidence_notes=[], field_origins=origins)
    review = client.get(f"/api/library/components/{pin.uri.rsplit('/', 1)[-1]}/sources").json()
    assert review["context"] == review["notes"] == []
    assert all(not rule["citations"] for rule in review["rules"])
    rule = next(rule for rule in review["rules"] if rule["field"] == "parameters")
    assert rule["origin"] == "trader_proposed" and rule["reference"] == "Try a quarter of returns."


@pytest.mark.skipif(not Path("/usr/bin/gs").is_file(), reason="PDF preview needs Ghostscript")
def test_one_exact_pdf_page_is_a_passive_image(reading, tmp_path):
    """The selected PDF page is a PNG and a changed locator invalidates the old ID."""
    client, url = reading
    pdf = client.get(url).json()["context"][0]
    path = f'{url}/{pdf["citation_id"]}'
    assert pdf["location"] == "PDF page 2"
    second = base64.b64decode(client.get(path).json()["image_base64"])
    assert second.startswith(b"\x89PNG")
    grant = tmp_path / "read.json"
    config = json.loads(grant.read_text())
    config["passages"][0]["number"] = 1
    grant.write_text(json.dumps(config))
    assert client.get(path).status_code == 404
    first = client.get(url).json()["context"][0]
    assert base64.b64decode(client.get(f'{url}/{first["citation_id"]}').json()["image_base64"]) != second


def test_changed_or_redirected_original_fails_closed(reading, tmp_path):
    """Hash checks and file policy run again on open and never expose a local path."""
    client, url = reading
    word = client.get(url).json()["context"][1]
    original = next(tmp_path.glob("*.docx"))
    copy = tmp_path / "alternate"
    original.rename(copy)
    original.write_bytes(b"not this edition")
    path = f'{url}/{word["citation_id"]}'
    assert client.get(path).status_code == 409
    assert client.get(url).json()["context"][1]["status"] == "unverified"
    original.unlink()
    original.symlink_to(copy)
    response = client.get(path)
    assert response.status_code == 409 and str(tmp_path) not in response.text


def test_authority_and_exact_revision_bind_both_reads(reading, tmp_path):
    """Another principal, changed scope or remapped revision cannot reuse a citation."""
    client, url = reading
    word = client.get(url).json()["context"][1]
    path = f'{url}/{word["citation_id"]}'
    for principal, status in (("agent:methods", 403), ("human:another", 404)):
        client.app.state.authentication_provider.principal = principal
        assert client.get(path).status_code == client.get(url).status_code == status
    client.app.state.authentication_provider.principal = OWNER
    grant = tmp_path / "read.json"
    config = json.loads(grant.read_text())
    config["passages"][1]["definition_id"] = "component_0000000000000000"
    grant.write_text(json.dumps(config))
    assert client.get(path).status_code == 404
    config["scope_id"] = "another-scope"
    grant.write_text(json.dumps(config))
    assert client.get(url).json()["context"] == []


def test_multiple_sources_are_allowed_but_do_not_change_the_rule(reading, tmp_path):
    """Even two references to a proposal cannot establish its meaning or authorship."""
    client, url = reading
    grant = tmp_path / "read.json"
    config = json.loads(grant.read_text())
    for entry in config["passages"][:2]:
        entry.update(field="parameters", number=17)
    grant.write_text(json.dumps(config))
    rules = client.get(url).json()["rules"]
    rule = next(r for r in rules if r["field"] == "parameters")
    assert rule["origin"] == "trader_proposed"
    assert [c["status"] for c in rule["citations"]] == ["unverified", "unverified"]
    for c in rule["citations"]:
        assert client.get(f'{url}/{c["citation_id"]}').status_code == 409


def link_test_book(app, store, tmp_path, monkeypatch):
    """Grant a second revision access to the whole synthetic book through a test registry."""
    from pydantic import SecretStr
    from trader_console_api.repositories import source_documents
    from trader_research.foundation import BookLink

    repo = app.state.component_library_service._repository
    path, = tmp_path.glob("*.pdf")
    link = BookLink("chat", "study", path.stem, "a"*64, "Study", 2)
    pin = define(store, "Book proposal", book_links=[asdict(link)])
    identity = pin.uri.rsplit("/", 1)[-1]
    grant = tmp_path / "books.json"
    grant.write_text(json.dumps(dict(requested_by=OWNER, scope_id=SCOPE, purpose="exploratory_book",
        conversation_id="chat", sources=[dict(source_id="study", file_sha256=path.stem, generation_sha256="a"*64)])))
    monkeypatch.setattr(source_documents, "_registered_path", lambda *args: path)
    app.state.component_library_service = ComponentLibraryService(repo, corpus_path=grant,
        book_dsn=SecretStr("unused"), source_review_path=tmp_path / "read.json")
    return identity, grant, path


def test_bookmark_returns_the_complete_original_and_rechecks_permission(tmp_path, monkeypatch):
    """A whole-book read is bound to one authorised edition and never extends a passage grant."""
    app = fixture_app(tmp_path)
    identity, grant, path = link_test_book(app, app.state.component_library_service._repository.store,
                                          tmp_path, monkeypatch)
    before = set(tmp_path.iterdir())
    client = TestClient(app)
    url = f"/api/library/components/{identity}/sources"
    context, = client.get(url).json()["context"]
    assert context["document_start"] == 2
    target = url + "/" + context["citation_id"] + "/document"
    original = client.get(target)
    assert original.headers["cache-control"] == "no-store"
    assert original.headers["content-type"] == "application/pdf"
    assert original.content == path.read_bytes()
    assert before == set(tmp_path.iterdir())
    legacy = f"/api/library/components/{app.state.definition_id}/sources"
    old = client.get(legacy).json()["context"][0]["citation_id"]
    assert client.get(legacy + "/" + old + "/document").status_code == 404
    assert client.get(legacy + "/" + context["citation_id"] + "/document").status_code == 404
    app.state.authentication_provider.principal = "human:other"
    assert client.get(target).status_code == 404
    app.state.authentication_provider.principal = OWNER
    path.write_bytes(b"Changed")
    assert client.get(target).status_code == 409
    path.write_bytes(original.content)
    grant.unlink()
    assert client.get(target).status_code == 409
    assert client.get(url).json()["context"][0]["status"] == "unavailable"
