"""Durable component meanings, formal evidence and atomic immutable insertion.

Subject: Component persistence through the real Postgres artifact adapter.
Level: Integration, concurrent connections and fresh interpreter.
Collaborators: Guarded test database; actual service, schema and projection registry.
Guarantees: Reopen, replay, owner scope and conflict protection survive process boundaries.
Non-goals: Human adoption, agent execution or generated-component qualification.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
import pytest

from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.foundation.artifacts import ResearchArtifactConflict
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.methodology import ComponentServices
from tests.trader_research.methodology.component_fixtures import definition_payload
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection


@pytest.fixture
def component_database(development_postgres_settings):
    """Isolate all writes to a disposable schema in the guarded test database."""
    schema = "component_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            store = PostgresResearchArtifactStore(dsn=dsn)
            store.close()
            yield dsn
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.postgres
def test_component_reopens_with_exact_predecessor_and_formal_cases(component_database):
    """A new interpreter sees identical definitions, lineage and independent review evidence."""
    store = PostgresResearchArtifactStore(dsn=component_database, ensure_schema=False)
    service = ComponentServices(store, requested_by="researcher", scope_id="workspace", actor="methods")
    try:
        first = service.define(definition_payload())
        pin = ArtifactReference(**first.artifacts["definition"])
        report = service.validate(pin)
        assert report.ok
        successor = service.define(definition_payload(name="New meaning", predecessor=pin.to_dict()))
        request = {"dsn": component_database, "definition": pin.to_dict(),
                   "formal_report": report.artifacts["formal_report"],
                   "successor": successor.artifacts["definition"]}
    finally:
        store.close()
    code = '''import json, sys
from trader_research.foundation import ArtifactReference
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.methodology import ComponentServices
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    service = ComponentServices(store, requested_by="researcher", scope_id="workspace", actor="methods")
    result = service.get_brief(ArtifactReference(**request["definition"]), ArtifactReference(**request["formal_report"]))
    assert result.ok and result.data["authoring_allowed"] is False
    assert len(result.data["reference_cases"]["cases"]) >= 6
    successor = service.get(ArtifactReference(**request["successor"]))
    assert successor.data["definition"]["predecessor"] == request["definition"]
    other = ComponentServices(store, requested_by="other", scope_id="workspace", actor="methods")
    assert not other.get(ArtifactReference(**request["definition"])).ok
    print("PASS: immutable components and independent cases reopen")
finally:
    store.close()
'''
    result = subprocess.run([sys.executable, "-c", code], input=json.dumps(request),
                            capture_output=True, text=True, timeout=60, check=True)
    assert result.stdout.startswith("PASS:")


@pytest.mark.postgres
def test_concurrent_replay_inserts_once_and_cannot_be_upserted(component_database):
    """Concurrent identical writers retain one row; conflicting and mutable writers cannot replace it."""
    def write():
        store = PostgresResearchArtifactStore(dsn=component_database, ensure_schema=False)
        try:
            service = ComponentServices(store, requested_by="researcher", scope_id="workspace", actor="methods")
            result = service.define(definition_payload())
            assert result.ok
            record, = store.list_artifacts(artifact_type="component_definition")
            return record
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=4) as executor:
        records = list(executor.map(lambda _: write(), range(8)))
    assert len({record.created_at for record in records}) == 1
    store = PostgresResearchArtifactStore(dsn=component_database, ensure_schema=False)
    try:
        record = records[0]
        changed = dict(record.payload) | {"purpose": "Unauthorized replacement"}
        with pytest.raises(ResearchArtifactConflict):
            store.save_immutable_artifact(replace(record, payload=changed, source_hash=json_payload_hash(changed)))
        with pytest.raises(ResearchArtifactConflict):
            store.save_artifact(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
                                domain_owner=record.domain_owner, producer_tool=record.producer_tool, payload=changed)
        assert store.load_artifact_record(record.artifact_type, record.artifact_id).payload == record.payload
        with psycopg.connect(component_database, autocommit=True) as raw:
            with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
                raw.execute("UPDATE research_artifacts SET payload = '{}'::jsonb WHERE artifact_id = %s",
                            [record.artifact_id])
            with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
                raw.execute("DELETE FROM research_artifacts WHERE artifact_id = %s", [record.artifact_id])
        store.ensure_schema()
        assert store.load_artifact_record(record.artifact_type, record.artifact_id).created_at == record.created_at
    finally:
        store.close()


@pytest.mark.postgres
def test_borrowed_artifact_store_preserves_outer_transaction_and_connection(component_database):
    """Canonical writes commit or roll back with the caller and cannot close its borrowed pool connection."""
    with psycopg.connect(component_database, autocommit=True, row_factory=dict_row) as connection:
        store = PostgresResearchArtifactStore.from_connection(connection)
        service = ComponentServices(store, requested_by="researcher", scope_id="workspace", actor="methods")
        with pytest.raises(RuntimeError, match="outer rollback"):
            with connection.transaction():
                result = service.define(definition_payload(name="Rolled back"))
                assert result.ok
                with psycopg.connect(component_database) as reader:
                    assert reader.execute("SELECT count(*) FROM research_artifacts").fetchone()[0] == 0
                store.close()
                assert not connection.closed and connection.autocommit
                raise RuntimeError("outer rollback")
        assert connection.execute("SELECT count(*) AS count FROM research_artifacts").fetchone()["count"] == 0
        with connection.transaction():
            result = service.define(definition_payload(name="Committed together"))
            assert result.ok
        with psycopg.connect(component_database) as reader:
            assert reader.execute("SELECT count(*) FROM research_artifacts").fetchone()[0] == 1
        store.close()
        assert not connection.closed
