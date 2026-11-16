"""Managed component admission survives durable publication and process restart.

Subject: Pure-component authoring, exact report reopening and explicit adoption.
Level: Integration with actual Linux workers and a fresh Python interpreter.
Collaborators: Guarded disposable Postgres, real immutable artifacts and decision
    transactions, canonical Methodology and the independent frozen allocation cases.
Guarantees: Completed source checks reopen without relaunch or extra budget;
    adoption joins actual durable evidence after restart.
Non-goals: Provider data, scientific fitness, model capability or real human acceptance.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments import submit_python_revision
from trader_research.infrastructure.postgres import PostgresComponentDecisionStore, PostgresResearchArtifactStore
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.experiments.support.component_authoring import OWNER, SCOPE, _arguments, _setup


pytestmark = [pytest.mark.postgres, pytest.mark.skipif(sys.platform != "linux", reason="actual managed Linux workers")]


@pytest.fixture
def component_database(development_postgres_settings):
    """Confine artifacts and operational receipts to one guarded disposable schema."""
    schema = "component_authoring_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            artifacts.close()
            with psycopg.connect(dsn, autocommit=True) as scoped:
                PostgresComponentDecisionStore(scoped).ensure_schema()
            yield dsn
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_actual_component_check_reopens_and_is_adopted_after_process_restart(component_database):
    """A fresh interpreter reopens exact checked code and adopts it without worker relaunch."""
    with psycopg.connect(component_database, autocommit=True) as connection:
        artifacts = PostgresResearchArtifactStore(dsn=component_database, ensure_schema=False)
        try:
            context = _setup("equal", artifacts=artifacts, decisions=PostgresComponentDecisionStore(connection))
            arguments = _arguments(context)
            result = submit_python_revision(**arguments)
            assert result.ok, result
            assert context["human"].read(context["working_id"]).adoption_receipt_id is None
            retained_request = {name: value for name, value in arguments.items()
                                if name not in {"artifact_store", "component_authority"}}
            retained_request.update(bundle=arguments["bundle"].to_dict(),
                                    definition_ref=arguments["definition_ref"].to_dict(),
                                    formal_report_ref=arguments["formal_report_ref"].to_dict())
        finally:
            artifacts.close()
    program = '''
import json, sys
import psycopg
from trader_research.experiments import PythonSourceBundle, submit_python_revision, load_passed_implementation
from trader_research.foundation import ArtifactReference
from trader_research.governance import ComponentDecisionCommand
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresComponentDecisionStore
from tests.trader_research.governance.support.component_decisions import decision_service
import trader_research.experiments.implementations.isolation.process as worker_module
def forbidden(*args, **kwargs):
    raise AssertionError("a recovered component attempt relaunched source")
worker_module.ManagedProcess = forbidden
payload = json.load(sys.stdin)
artifacts = PostgresResearchArtifactStore(dsn=payload["dsn"], ensure_schema=False)
try:
    with psycopg.connect(payload["dsn"], autocommit=True) as connection:
        store = PostgresComponentDecisionStore(connection)
        executor = decision_service(store, artifacts, requested_by=payload["owner"], scope_id=payload["scope"], actor="strategy_engineering")
        request = payload["request"]
        request["bundle"] = PythonSourceBundle.from_dict(request["bundle"])
        for field in ("definition_ref", "formal_report_ref"):
            request[field] = ArtifactReference(**request[field])
        reopened = submit_python_revision(**request, artifact_store=artifacts, component_authority=executor)
        assert reopened.ok, reopened.errors
        assert reopened.artifacts == payload["expected_artifacts"]
        report = reopened.data["implementation_validation_report"]
        implementation, checked = load_passed_implementation(artifacts, report["validation_id"], expected_kind="allocation", component_authority=executor)
        assert checked == report
        human = decision_service(store, artifacts, requested_by=payload["owner"], scope_id=payload["scope"], actor=payload["owner"])
        before = human.read(request["working_id"])
        adoption = human.decide(before.working_id, ComponentDecisionCommand(
            operation_key="adopt-after-restart", expected_revision=before.revision, action="adopt",
            definition_ref=before.definition_ref,
            implementation_ref=ArtifactReference(**reopened.artifacts["implementation_version"]),
            report_ref=ArtifactReference(**reopened.artifacts["implementation_validation_report"]),
            rationale="Explicit synthetic test operator adopts actual checked durable evidence"))
        after = human.read(before.working_id)
        print(json.dumps({"attempt_count": len(after.attempts), "status": after.attempts[0].status,
                          "adopted": after.adoption_receipt_id == adoption.receipt_id,
                          "implementation_id": implementation.implementation_version_id}))
finally:
    artifacts.close()
'''
    reopened = subprocess.run([sys.executable, "-c", program], input=json.dumps({
        "dsn": component_database, "owner": OWNER, "scope": SCOPE, "request": retained_request,
        "expected_artifacts": result.artifacts,
    }), text=True, capture_output=True, timeout=40, check=False)
    assert reopened.returncode == 0, reopened.stderr
    assert json.loads(reopened.stdout) == {
        "attempt_count": 1, "status": "completed", "adopted": True,
        "implementation_id": result.data["implementation_version"]["implementation_version_id"],
    }
