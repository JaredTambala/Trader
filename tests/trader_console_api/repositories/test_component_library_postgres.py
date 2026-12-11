"""Stable private Library membership over real immutable PostgreSQL records.

Subject: Component Library SQL paging, exact reopen and filtered history.
Level: Repository and authenticated HTTP integration.
Collaborators: Guarded development Postgres, real Research definitions/formal checks,
    real async pool and routes; explicit synthetic implementation/decision rows
    test read projections only, never claim managed admission or human adoption.
Guarantees: Late commits cannot change a page sequence; owner/scope and cursor
    filters remain bound, field assertions require original editions, implementation
    evidence omits candidate code and history is bounded.
Non-goals: Agent generation, managed code qualification and deployed authentication.
"""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_console_api.component_library_contracts import ComponentLibraryQuery
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.component_library import (
    ComponentLibraryInvalid, ComponentLibraryNotFound, ComponentLibraryRepository,
)
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.routers.component_library import router
from trader_console_api.services.component_library import ComponentLibraryService
from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore, ResearchArtifactRecord, json_payload_hash
from trader_research.governance.artifacts import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.infrastructure.postgres import PostgresKnowledgeStore, PostgresResearchArtifactStore
from trader_research.infrastructure.postgres.component_decision_store import PostgresComponentDecisionStore
from trader_research.infrastructure.postgres.conversation_store import PostgresConversationStore
from trader_research.infrastructure.postgres.knowledge.schema import KNOWLEDGE_SCHEMA_STATEMENTS
from trader_research.knowledge.component_evidence import component_generation_digest
from trader_research.methodology import ComponentServices
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.knowledge.test_component_evidence import corpus
from tests.trader_research.methodology.component_fixtures import definition_payload

pytestmark = pytest.mark.postgres
OWNER, SCOPE = "human:library-reader", "library-test"


@pytest.fixture
def library_database(development_postgres_settings):
    """Install only a disposable schema and recheck the development guard before cleanup."""
    schema = "library_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            with psycopg.connect(dsn, autocommit=True) as setup:
                PostgresComponentDecisionStore(setup).ensure_schema()
            try:
                yield dsn, artifacts
            finally:
                artifacts.close()
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@asynccontextmanager
async def repository(dsn, scope=SCOPE):
    """Compose a bounded real pool with the same read-only transaction policy as HTTP."""
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": scope, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
        database = ConsoleDatabase(pool, settings)
        yield ComponentLibraryRepository(database, scope), database


def define(store, name, *, owner=OWNER, scope=SCOPE, actor="quant_methods_agent", validate=False, **values):
    """Retain actual immutable canonical meaning, optionally running the formal checker."""
    service = ComponentServices(store, requested_by=owner, scope_id=scope, actor=actor)
    result = service.define(definition_payload(name=name, **values))
    assert result.ok, result.errors
    pin = ArtifactReference(**result.artifacts["definition"])
    if validate:
        service.validate(pin)
    return pin


def insert_record(connection, record):
    """Insert a canonical fixture in the caller's transaction for a late-commit race."""
    fields = asdict(record)
    fields.pop("uri", None)
    fields["payload"], fields["metadata"] = Jsonb(fields["payload"]), Jsonb(fields["metadata"])
    fields["created_at"] = fields["created_at"] or datetime.now(timezone.utc)
    fields["updated_at"] = fields["updated_at"] or fields["created_at"]
    names = list(fields)
    connection.execute(sql.SQL("INSERT INTO research_artifacts ({},immutable) VALUES ({},true)").format(
        sql.SQL(",").join(map(sql.Identifier, names)), sql.SQL(",").join(sql.Placeholder() for _ in names)),
        [fields[key] for key in names])


def test_field_citation_requires_same_value_current_grant_and_exact_original(library_database, tmp_path):
    """A formal field citation reopens original text only under the current scoped corpus grant."""
    dsn, artifacts = library_database
    evidence, source, chunk = corpus(tmp_path, requested_by=OWNER, scope_id=SCOPE)
    with psycopg.connect(dsn) as connection:
        for statement in KNOWLEDGE_SCHEMA_STATEMENTS:
            if any(f"CREATE TABLE IF NOT EXISTS {name} (" in statement
                   for name in ("knowledge_sources", "knowledge_chunks")):
                connection.execute(statement)
    index = PostgresKnowledgeStore(dsn=dsn, ensure_schema=False)
    try:
        index.save_source(source)
        index.replace_chunks(source.source_id, (chunk,))
    finally:
        index.close()
    binding = evidence.read(source.source_id, [chunk.chunk_id]).data["chunks"][0]["field_bindings"]["parameters"]
    origins = definition_payload()["field_origins"]
    origins["parameters"] = {"origin": "source_supported", "reference": binding}
    pin = define(artifacts, "Bound choice", field_origins=origins)
    identity = pin.uri.rsplit("/", 1)[-1]
    changed = define(artifacts, "Changed choice", field_origins=origins,
                     parameters={"lookback_sessions": 24, "negate": False})
    grant = tmp_path / "corpus.json"
    config = dict(requested_by=OWNER, scope_id=SCOPE, sources=[dict(source_id=source.source_id,
        file_sha256=source.file_hash, generation_sha256=component_generation_digest((chunk,)))])
    principal = TraderPrincipal(principal_id=OWNER)

    async def exercise():
        async with repository(dsn) as (_, database):
            repo = ComponentLibraryRepository(database, SCOPE, corpus_path=grant)
            service = ComponentLibraryService(repo)

            async def citation(definition_id=identity):
                review = await service.sources(principal, definition_id)
                return next(rule.citations[0] for rule in review.rules if rule.field == "parameters")

            assert (await citation()).status == "unverified"
            grant.write_text(json.dumps(config))
            target = await citation()
            assert target.status == "available" and target.location == "Line 1"
            assert (await service.passage(principal, identity, target.citation_id)).text == chunk.text
            assert (await citation(changed.uri.rsplit("/", 1)[-1])).status == "unverified"
            grant.write_text(json.dumps({**config, "scope_id": "other"}))
            with pytest.raises(ComponentLibraryInvalid):
                await service.passage(principal, identity, target.citation_id)
            grant.write_text(json.dumps(config))
            (tmp_path / "approved.md").write_text("Changed original")
            with pytest.raises(ComponentLibraryInvalid):
                await service.passage(principal, identity, target.citation_id)

    asyncio.run(exercise())


@pytest.mark.parametrize("sort", ["name", "newest"])
def test_pages_exclude_inserts_and_transactions_committing_after_first_page(library_database, sort):
    """A retained transaction snapshot excludes new and previously active writers without gaps or duplicates."""
    dsn, store = library_database
    initial = [define(store, name) for name in ("Alpha", "Bravo", "Charlie", "Delta", "Echo")]
    isolated = InMemoryResearchArtifactStore()
    define(isolated, "Beta late commit")
    record, = isolated.list_artifacts()

    async def exercise():
        async with repository(dsn) as (repo, _):
            with psycopg.connect(dsn) as pending:
                insert_record(pending, record)
                page = await repo.list(OWNER, ComponentLibraryQuery(limit=2, sort=sort))
                pending.commit()
            define(store, "Aardvark new arrival")
            seen = list(page.items)
            while page.next_cursor:
                page = await repo.list(OWNER, ComponentLibraryQuery(limit=2, sort=sort, cursor=page.next_cursor))
                seen.extend(page.items)
            assert len(seen) == len(initial)
            assert {item.definition_ref.uri for item in seen} == {pin.uri for pin in initial}
            refreshed = await repo.list(OWNER, ComponentLibraryQuery(limit=100))
            assert len(refreshed.items) == 7
    asyncio.run(exercise())


def test_filtered_history_and_exact_reopen_are_private_and_cursor_bound(library_database):
    """Owner-scoped canonical history retains successors and failed formal checks without merging revisions."""
    dsn, store = library_database
    first = define(store, "Sector momentum", validate=True)
    second = define(store, "Revised sector momentum", predecessor=first.to_dict(),
                    unresolved_fields=["parameters"], validate=True)
    define(store, "Other owner", owner="human:other", validate=True)
    define(store, "Other scope", scope="other-scope")
    define(store, "Unrelated allocator", fixture_kind="allocation")
    first_id, second_id = first.uri.rsplit("/", 1)[1], second.uri.rsplit("/", 1)[1]

    async def exercise():
        async with repository(dsn) as (repo, _):
            page = await repo.list(OWNER, ComponentLibraryQuery(search="momentum", limit=1, sort="name"))
            assert page.next_cursor
            for owner, query in (("human:other", ComponentLibraryQuery(search="momentum", limit=1, sort="name", cursor=page.next_cursor)),
                                 (OWNER, ComponentLibraryQuery(search="changed", limit=1, sort="name", cursor=page.next_cursor))):
                with pytest.raises(ComponentLibraryInvalid):
                    await repo.list(owner, query)
            history = await repo.list(OWNER, ComponentLibraryQuery(limit=100), history=second_id)
            assert {item.definition_id for item in history.items} == {first_id, second_id}
            assert {item.lineage_root_id for item in history.items} == {first_id}
            original = await repo.get(OWNER, first_id)
            assert original.item.has_successor and original.item.formal == "passed"
            assert original.item.technical == "unchecked" and original.item.human == "undecided"
            assert original.definition["name"] == "Sector momentum"
            blocked = await repo.list(OWNER, ComponentLibraryQuery(formal="blocked"))
            assert [item.definition_id for item in blocked.items] == [second_id]
            assert (await repo.get(OWNER, second_id)).formal_blockers
            assert all(item.scientific_status == "unassessed" for item in history.items)
            with pytest.raises(ComponentLibraryNotFound):
                await repo.get("human:other", first_id)
            with pytest.raises(ComponentLibraryNotFound):
                await repo.list("human:other", ComponentLibraryQuery(), history=first_id)
        async with repository(dsn, scope="other-scope") as (repo, _):
            with pytest.raises(ComponentLibraryNotFound):
                await repo.get(OWNER, first_id)
    asyncio.run(exercise())


def _projected_implementation(store, definition, status, *, fixture=None, prefix="fixture"):
    """Seed clearly synthetic read-only evidence; this is not an admission workflow."""
    from hashlib import sha256

    source = "# PRIVATE SOURCE MUST NOT REACH HTTP " + prefix
    digest = sha256(source.encode()).hexdigest()
    code_id, report_id = prefix + "-code", prefix + "-report"
    payload = {"artifact_type": "implementation_version", "implementation_version_id": code_id,
        "implementation_kind": "signal", "source_hash": digest, "status": "registered",
        "authoring_origin": "synthetic_read_fixture", "name": "Synthetic Library query fixture", "version": "1", "created_at": datetime.now(timezone.utc).isoformat(),
        "source_code": source,
        "runtime_requirements": {"component": {"definition": definition.to_dict()}}}
    report = {"artifact_type": "implementation_validation_report", "validation_id": report_id,
              "implementation_kind": "signal", "implementation_version_id": code_id, "source_hash": digest,
              "status": status, "blockers": ["Synthetic mismatch"] if status == "blocked" else []}
    if fixture is not None:
        report["fixture"] = fixture
    for kind, identity, value in (("implementation_version", code_id, payload),
                                  ("implementation_validation_report", report_id, report)):
        store.save_immutable_artifact(ResearchArtifactRecord(artifact_type=kind, artifact_id=identity, payload=value,
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[kind], producer_tool="synthetic_library_projection",
            requested_by=OWNER, actor="projection_fixture", status=value["status"], source_hash=json_payload_hash(value),
            metadata={"scope_id": SCOPE, "payload_sha256": json_payload_hash(value)}))


def test_technical_results_do_not_imply_human_adoption_or_leak_source(library_database):
    """HTTP distinguishes a failed code check from meaning validation and excludes stored source payloads."""
    dsn, store = library_database
    pin = define(store, "Projection fixture", validate=True)
    _projected_implementation(store, pin, "blocked")

    class Authentication:
        async def authenticate(self, request):
            return TraderPrincipal(principal_id=request.headers.get("x-test-owner", OWNER))

    async def exercise():
        async with repository(dsn) as (repo, _):
            app = FastAPI()
            app.include_router(router)
            app.state.component_library_service = ComponentLibraryService(repo)
            app.state.authentication_provider = Authentication()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get("/api/library/components", params={"technical": "blocked"})
                assert response.status_code == 200, response.text
                item, = response.json()["items"]
                assert item["technical"] == "blocked" and item["formal"] == "passed" and item["human"] == "undecided"
                detail = await client.get("/api/library/components/" + item["definition_id"])
                assert detail.status_code == 200 and detail.json()["technical_blockers"] == ["Synthetic mismatch"]
                assert "source_code" not in detail.text and "PRIVATE SOURCE" not in response.text + detail.text
                assert response.headers["cache-control"] == "no-store"
                assert (await client.get("/api/library/components", params={"limit": 101})).status_code == 422
                assert (await client.get("/api/library/components", params={"requested_by": OWNER})).status_code == 422
                assert (await client.get("/api/library/components", headers={"x-test-owner": "agent:methods"})).status_code == 403
                assert (await client.get("/api/library/components/" + item["definition_id"],
                                         headers={"x-test-owner": "human:other"})).status_code == 404
    asyncio.run(exercise())


def test_complete_check_evidence_is_paged_bound_and_excludes_worker_diagnostics(library_database):
    """Reopened expected and actual rows retain exact meaning while excluding raw worker diagnostics."""
    dsn, store = library_database
    pin = define(store, "Evidence viewer", validate=True)
    other = define(store, "Different exact meaning")
    service = ComponentServices(store, requested_by=OWNER, scope_id=SCOPE, actor="quant_methods_agent")
    checked = service.validate(pin)
    refs = checked.artifacts
    cases_ref = ArtifactReference(**refs["reference_cases"])
    manifest = store.load_artifact("component_reference_cases", cases_ref.uri.rsplit("/", 1)[-1])
    failure = {"attempt_id": "private-worker", "code": "user_exception", "operation": "component",
               "request_index": 1, "message": "PRIVATE EXCEPTION", "diagnostics": "PRIVATE STDERR SOURCE",
               "exit_code": 1, "status": "failed"}
    actual = manifest["cases"][0]["expected"]
    result = {"name": manifest["cases"][0]["name"], "input_digest": "a" * 64,
              "expected_digest": json_payload_hash(actual), "actual": [actual],
              "failure_receipts": [failure], "blockers": [json.dumps(failure)], "status": "blocked"}
    _projected_implementation(store, pin, "blocked", fixture={"kind": "component_reference",
        "reference_cases": cases_ref.to_dict(), "case_results": [result]})

    async def exercise():
        async with repository(dsn) as (repo, _):
            identity = pin.uri.rsplit("/", 1)[-1]
            evidence_id = cases_ref.uri.rsplit("/", 1)[-1]
            first = await repo.evidence(OWNER, identity, "component_reference_cases", evidence_id, offset=0, limit=1)
            assert first.cases == (manifest["cases"][0],)
            assert first.page.has_more and first.page.total == len(manifest["cases"]) + len(manifest["rejections"])
            second = await repo.evidence(OWNER, identity, "component_reference_cases", evidence_id, offset=1, limit=1)
            assert second.cases == (manifest["cases"][1],)
            technical = await repo.evidence(OWNER, identity, "implementation_validation_report", "fixture-report", offset=0, limit=1)
            assert technical.cases[0]["actual"] == [actual]
            assert technical.cases[0]["failure_receipts"] == [{key: failure[key] for key in
                ("code", "operation", "request_index", "exit_code", "status")}]
            assert "PRIVATE" not in technical.model_dump_json()
            assert "diagnostics" not in technical.model_dump_json()
            for owner, definition_id in (("human:other", identity), (OWNER, other.uri.rsplit("/", 1)[-1])):
                with pytest.raises(ComponentLibraryNotFound):
                    await repo.evidence(owner, definition_id, "component_reference_cases", evidence_id, offset=0, limit=1)
            with pytest.raises(ComponentLibraryInvalid):
                await repo.evidence(OWNER, identity, "component_reference_cases", evidence_id, offset=0, limit=21)
    asyncio.run(exercise())


def test_existing_canonical_readers_ignore_storage_guard_columns(library_database):
    """Existing candidate and admission reads survive immutable and transaction membership columns."""
    dsn, store = library_database
    pin = define(store, "Existing reader integration")
    _projected_implementation(store, pin, "passed")

    async def exercise():
        from trader_console_api.repositories.candidate_authoring import CandidateAuthoringSession
        from trader_console_api.repositories.implementation_admissions import load_implementation_snapshot
        from trader_console_api.repositories.strategy_candidates import StrategyCandidateRepository
        async with repository(dsn) as (_, database):
            async with database.transaction() as connection:
                record = await CandidateAuthoringSession(connection, database, SCOPE).artifact("implementation_version", "fixture-code")
                snapshot = await load_implementation_snapshot(connection, ["fixture-code"])
                assert snapshot.load_artifact_record("implementation_version", "fixture-code") == record
            snapshot, identities, total = await StrategyCandidateRepository(database).implementations("signal", 10, 0)
            assert identities == ("fixture-code",) and total == 1
            assert snapshot.load_artifact_record("implementation_version", "fixture-code").artifact_id == "fixture-code"
    asyncio.run(exercise())


def test_human_decision_filter_retains_first_page_visibility(library_database):
    """Later decision receipts cannot rewrite the human status inside an existing page sequence."""
    dsn, store = library_database
    first = define(store, "Alpha")
    last = define(store, "Zulu")
    _projected_implementation(store, last, "passed")
    implementation = store.load_artifact_record("implementation_version", "fixture-code")
    implementation_ref = ArtifactReference(artifact_type=implementation.artifact_type, uri=implementation.uri,
        metadata={"payload_sha256": implementation.source_hash}).to_dict()

    def projected_receipt(pin, revision, action):
        """Seed a synthetic historical read fact, never invoke human authority or grant work."""
        identity = pin.uri.rsplit("/", 1)[1]
        receipt = {"receipt_id": f"projection-{identity}-{revision}", "requested_by": OWNER, "scope_id": SCOPE,
                   "command": {"action": action, "definition_ref": pin.to_dict(), "implementation_ref": implementation_ref}}
        with psycopg.connect(dsn) as connection:
            connection.execute("INSERT INTO research_component_working "
                "(working_id,scope_id,requested_by,revision,projection) VALUES (%s,%s,%s,0,'{}') ON CONFLICT DO NOTHING",
                [identity, SCOPE, OWNER])
            connection.execute("INSERT INTO research_component_decision_receipts "
                "(receipt_id,working_id,revision,operation_key,created_at,payload) VALUES (%s,%s,%s,%s,now(),%s)",
                [receipt["receipt_id"], identity, revision, str(revision), Jsonb(receipt)])

    projected_receipt(first, 1, "reject")
    projected_receipt(last, 1, "reject")

    async def exercise():
        async with repository(dsn) as (repo, _):
            query = ComponentLibraryQuery(sort="name", human="rejected", limit=1)
            page = await repo.list(OWNER, query)
            assert page.items[0].name == "Alpha" and page.next_cursor
            projected_receipt(last, 2, "adopt")
            following = await repo.list(OWNER, query.model_copy(update={"cursor": page.next_cursor}))
            assert following.items[0].name == "Zulu" and following.items[0].human == "rejected"
            refreshed = await repo.list(OWNER, ComponentLibraryQuery(human="adopted"))
            assert len(refreshed.items) == 1 and refreshed.items[0].definition_ref.uri == last.uri
            assert refreshed.items[0].human_implementation_ref.uri == implementation.uri
    asyncio.run(exercise())


def test_unchecked_definition_reopens_its_own_methods_workspace(library_database):
    """Only the exact scoped Methods producer can reconnect a draft to its conversation."""
    from trader_research.foundation import stable_research_id

    dsn, store = library_database
    delegation = "specialist_delegation_primary"
    attempt = stable_research_id("specialist_attempt", {"delegation_id": delegation, "attempt": 1})
    pin = define(store, "Methods draft", actor=f"agent:{attempt}")
    identity = pin.uri.rsplit("/", 1)[1]

    async def read():
        async with repository(dsn) as (repo, _):
            return await repo.get(OWNER, identity)

    assert asyncio.run(read()).originating_conversation_id is None
    with psycopg.connect(dsn, autocommit=True) as connection:
        PostgresConversationStore(connection).ensure_schema()

        def reply(conversation, *, owner=OWNER, scope=SCOPE, role="quant_methods_agent",
                  delegate=delegation, reference=None):
            request_id = conversation + "-request"
            connection.execute("INSERT INTO research_conversations VALUES (%s,%s,%s,1,'{}')",
                               [conversation, scope, owner])
            request = {"role": "human"}
            result = {"role": role, "in_reply_to_turn_id": request_id, "delegation_id": delegate,
                      "context": {"evidence_refs": [reference or pin.to_dict()]}}
            connection.execute("INSERT INTO research_conversation_turns "
                "(conversation_id,sequence,turn_id,payload) VALUES (%s,1,%s,%s),(%s,2,%s,%s)",
                [conversation, request_id, Jsonb(request), conversation, conversation + "-reply", Jsonb(result)])

        reply("foreign", owner="human:other")
        reply("another-scope", scope="other")
        reply("supervisor", role="research_coordinator")
        reply("later-validation", delegate="specialist_delegation_other")
        reply("different-revision", reference={**pin.to_dict(), "metadata": {"payload_sha256": "0" * 64}})
        assert asyncio.run(read()).originating_conversation_id is None
        reply("author")
        reopened = asyncio.run(read())
        assert reopened.originating_conversation_id == "author"
        assert reopened.checked_workspace_id is None and reopened.item.implementation_ref is None
        reply("ambiguous")
        assert asyncio.run(read()).originating_conversation_id is None


@pytest.mark.parametrize("role,intent", [("strategy_engineering", "execute"), ("system", "check_retained")])
def test_adopted_origin_requires_one_scoped_authoring_reply_with_exact_receipt_pins(library_database, tmp_path, role, intent):
    """Resolve only a unique producer of the adopted evidence, including its digests and owner."""
    dsn, store = library_database
    pin = define(store, "Reopen from Library")
    identity = pin.uri.rsplit("/", 1)[1]
    _projected_implementation(store, pin, "passed")

    async def detail(*, adoption=None, owner=OWNER):
        async with repository(dsn) as (_, database):
            repo = ComponentLibraryRepository(database, SCOPE, source_root=tmp_path,
                                              editor_conversations=frozenset({"original"}))
            return await repo.get(owner, identity, adoption=adoption)

    item = asyncio.run(detail()).item
    implementation = item.implementation_ref.to_dict()
    report = item.technical_report_ref.to_dict()
    receipt = {"requested_by": OWNER, "scope_id": SCOPE, "receipt_id": "adoption",
               "command": {"action": "adopt", "definition_ref": pin.to_dict(),
                           "implementation_ref": implementation, "report_ref": report}}
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("INSERT INTO research_component_working "
            "(working_id,scope_id,requested_by,revision,projection) VALUES (%s,%s,%s,1,'{}')",
            [identity, SCOPE, OWNER])
        connection.execute("INSERT INTO research_component_decision_receipts "
            "(receipt_id,working_id,revision,operation_key,created_at,payload) VALUES ('adoption',%s,1,'adopt',now(),%s)",
            [identity, Jsonb(receipt)])

        without_history = asyncio.run(detail())
        assert without_history.item.human_receipt_id == "adoption"
        assert without_history.originating_conversation_id is None

        PostgresConversationStore(connection).ensure_schema()

        def record_reply(conversation, *, owner=OWNER, scope=SCOPE, intent=intent, check=report,
                         role=role, key="saved-check-test"):
            """Write just the public fields consumed by the read projection."""
            connection.execute("INSERT INTO research_conversations "
                "(conversation_id,scope_id,requested_by,revision,projection) VALUES (%s,%s,%s,2,'{}')",
                [conversation, scope, owner])
            request_id = conversation + "-request"
            context = {"selected_ref": pin.to_dict()}
            request = {"role": "human", "intent": intent, "context": context}
            reply = {"role": role, "operation_key": key, "attempt_id": "test", "in_reply_to_turn_id": request_id,
                     "context": {**context, "evidence_refs": [implementation, check]}}
            connection.execute("INSERT INTO research_conversation_turns "
                "(conversation_id,sequence,turn_id,payload) VALUES (%s,1,%s,%s),(%s,2,%s,%s)",
                [conversation, request_id, Jsonb(request), conversation, conversation + "-reply", Jsonb(reply)])

        record_reply("other-owner", owner="human:other")
        record_reply("other-scope", scope="other-scope")
        record_reply("discussion", intent="explain")
        record_reply("system-discussion", intent="execute", role="system")
        record_reply("unrelated-system", intent="check_retained", role="system", key="other")
        record_reply("wrong-check", check={**report, "metadata": {"payload_sha256": "0" * 64}})
        assert asyncio.run(detail()).originating_conversation_id is None
        record_reply("original")
        assert asyncio.run(detail()).originating_conversation_id == "original"
        root = tmp_path / "original" / identity
        source = root / "coding_workspace_first/candidate/implementation.py"
        source.parent.mkdir(parents=True)
        source.write_text("wrong candidate")
        assert asyncio.run(detail()).checked_workspace_id is None
        source.write_text("# PRIVATE SOURCE MUST NOT REACH HTTP fixture")
        _projected_implementation(store, pin, "blocked", prefix="later")
        reopened = asyncio.run(detail())
        assert reopened.item.technical == "blocked"
        assert reopened.checked_workspace_id == "coding_workspace_first"
        handoff = asyncio.run(detail(adoption="adoption"))
        assert handoff.item.technical == "passed"
        assert handoff.item.implementation_ref.to_dict() == implementation
        assert handoff.item.technical_report_ref.to_dict() == report
        assert handoff.checked_workspace_id == "coding_workspace_first"
        with pytest.raises(ComponentLibraryNotFound):
            asyncio.run(detail(adoption="other-receipt"))
        with pytest.raises(ComponentLibraryNotFound):
            asyncio.run(detail(adoption="adoption", owner="human:other"))
        copy = root / "coding_workspace_second/candidate/implementation.py"
        copy.parent.mkdir(parents=True)
        copy.write_bytes(source.read_bytes())
        assert asyncio.run(detail()).checked_workspace_id is None
        source.unlink()
        copy.rename(tmp_path / "outside.py")
        source.symlink_to(tmp_path / "outside.py")
        assert asyncio.run(detail()).checked_workspace_id is None
        record_reply("also-matches", intent="check_retained")
        ambiguous = asyncio.run(detail())
        assert ambiguous.originating_conversation_id is None
        assert ambiguous.item.human_receipt_id == "adoption"
        rejection = {**receipt, "receipt_id": "later-rejection",
                     "command": {**receipt["command"], "action": "reject"}}
        connection.execute("INSERT INTO research_component_decision_receipts "
            "(receipt_id,working_id,revision,operation_key,created_at,payload) VALUES (%s,%s,2,'reject',now(),%s)",
            ["later-rejection", identity, Jsonb(rejection)])
        assert asyncio.run(detail()).item.human == "rejected"
        assert asyncio.run(detail(adoption="adoption")).item.technical_report_ref.to_dict() == report
        with pytest.raises(ComponentLibraryNotFound):
            asyncio.run(detail(adoption="later-rejection"))
