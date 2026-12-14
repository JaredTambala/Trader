"""Exercise the Console's owner-scoped source-to-definition handoff.

Subject: Methods reads an approved PostgreSQL passage. The Supervisor selects the checked field.
Level: Application integration using an isolated, explicitly selected development database.
Collaborators: Real Console composition, PostgreSQL text index, MCP, savers and Methods formal checker.
Guarantees: Source evidence reaches the definition. A human can recheck and accept the exact Methods proposal.
Non-goals: Hosted model judgment, embeddings, corpus onboarding and Engineering acceptance.
"""

import asyncio
from dataclasses import replace
import json

import httpx
import psycopg
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_agents import AgentRole, development_model_profiles, first_slice_programs, open_postgres_checkpointer
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from tests.trader_console_api.routers.test_research_authoring_router_postgres import app_for
from trader_research.governance import AttemptStatus, PublicIntent, TurnCommand
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.infrastructure.postgres.knowledge.schema import KNOWLEDGE_SCHEMA_STATEMENTS
from trader_research.knowledge.component_evidence import component_generation_digest
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.component_model_campaign import BUDGET
from tests.trader_agents.application_runtime.support.conversation import delegate, proposal_sequence, propose
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, _scripted_model, authoring_host as authoring_host,
)
from tests.trader_research.knowledge.test_component_evidence import corpus

pytestmark = pytest.mark.postgres


def test_methods_reads_postgres_and_supervisor_delegates_only_verified_fields(authoring_host, tmp_path):
    """Real lexical reads support a typed field and preserve the unaccepted proposal's provenance."""
    host, artifacts = authoring_host
    _, source, chunk = corpus(tmp_path)
    dsn = host.settings.database_url.get_secret_value()
    # The lexical capability uses just the existing source and active chunk tables.
    with psycopg.connect(dsn) as connection:
        for statement in KNOWLEDGE_SCHEMA_STATEMENTS:
            if "CREATE TABLE IF NOT EXISTS knowledge_sources (" in statement or "CREATE TABLE IF NOT EXISTS knowledge_chunks (" in statement:
                connection.execute(statement)
    store = PostgresKnowledgeStore(dsn=dsn, ensure_schema=False)
    try:
        store.save_source(source)
        store.replace_chunks(source.source_id, (chunk,))
    finally:
        store.close()
    grant = tmp_path / "corpus.json"
    grant.write_text(json.dumps({"requested_by": OWNER, "scope_id": SCOPE, "sources": [{
        "source_id": source.source_id, "file_sha256": source.file_hash,
        "generation_sha256": component_generation_digest((chunk,))}]}))
    profiles = development_model_profiles()
    programs = first_slice_programs(model_profile_id=NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    profile = profiles.get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    # Two assignments need room for the final Methods return and the reserved Coordinator review.
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
                                python_quality_guide="src/trader_research/coding/component_authoring.md",
                                budget=replace(BUDGET, max_model_calls=20, max_tool_calls=48))
    note = "The source gives parameters. Economic performance remains untested."

    def read(public):
        report = public["observations"][-1]["summary"]["evidence_retrieval_report"]
        assert report["filters"]["source_ids"] == [source.source_id]
        hit, = report["results"]
        return native_tool_call("research_get_component_evidence",
            {"source_id": hit["source_id"], "chunk_ids": [hit["chunk_id"]]}, call_id="read")

    def investigate(public):
        choice = delegate(public).tool_calls[0]["args"]
        choice["task"].update(task_id="check-source", work_kind="investigate",
                              question="Find the parameters in the approved note.", unresolved_fields=[])
        return native_tool_call("task", choice, call_id="investigate")

    def report(public):
        item, = public["observations"][-1]["summary"]["chunks"]
        assert item["excerpt"] == chunk.text
        return native_final("MethodsFinal", {"conclusion": {"status": "partial", "findings": [note]}})

    def handoff(public):
        assert chunk.text not in repr(public)
        assert "parameters" in str(public["source_review"])
        choice = delegate(public, mutation=True).tool_calls[0]["args"]
        choice["task"].update(unresolved_fields=[], evidence_notes=[note], source_fields=["parameters"])
        return native_tool_call("task", choice, call_id="delegate")

    def define(public):
        entry = public["request"]["entry"]
        rule, = entry["known_rules"]
        args = propose(public).tool_calls[0]["args"]
        args["definition"]["parameters"] = rule["value"]
        args["definition"]["field_origins"].pop("parameters")
        return native_tool_call("research_define_component", args, call_id="define")

    def browse_sections(public):
        directory = public["observations"][-1]["summary"]["directory"]
        edition, = directory["entries"]
        assert edition["source_id"] == source.source_id and directory["embedding_calls"] == 0
        return native_tool_call("research_browse_component_evidence", {"source_id": edition["source_id"]}, call_id="sections")

    def search(public):
        directory = public["observations"][-1]["summary"]["directory"]
        section, = directory["entries"]
        assert section["chunk_id"] == chunk.chunk_id and chunk.text not in repr(directory)
        return native_tool_call("research_search_component_evidence",
            {"query": "parameters", "source_ids": [section["source_id"]]}, call_id="search")

    script = _scripted_model(profile, [investigate, native_tool_call("research_browse_component_evidence", {}, call_id="books"),
        browse_sections, search, read, report, handoff, define, *proposal_sequence()[2:]])
    state, _ = host.conversations.start(TurnCommand(operation_key="source-idea", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Look up the approved note and propose a signal with its supported parameters."))

    async def exercise():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with open_conversation_runtime(settings=host.settings, requested_by=OWNER,
                environment=replace(host.environment, component_corpus_path=grant), policy=policy, checkpoint_dsn=dsn,
                model_environment={}, model=script, programs=programs, model_profiles=profiles) as worker:
            result = await worker.run_pending(state.conversation_id)
            assert result.attempts[0].status is AttemptStatus.SUCCEEDED, result.attempts[0]
            thread_id = result.attempts[0].session_id + ":supervisor:" + script.contexts[0]["invocation_id"]
            count = 0
            async for checkpoint in worker.checkpointer.alist({"configurable": {"thread_id": thread_id}}):
                assert "trader-component-fields" not in repr(checkpoint.checkpoint)
                count += 1
            assert count > 0
            reply = next(turn for turn in reversed(result.turns) if turn.role == "quant_methods_agent")
            pin = next(ref for ref in reply.context.evidence_refs if ref.artifact_type == "component_definition")
            working_id = pin.uri.rsplit("/", 1)[-1]
            async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
                app = app_for(ResearchAuthoringRepository(ConsoleDatabase(pool, host.settings), SCOPE,
                                                         component_corpus_path=grant))
                app.state.authentication_provider.principal = OWNER
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    formal = next(ref for ref in reply.context.evidence_refs if ref.artifact_type == "component_formal_report")
                    before = artifacts.load_artifact_record(formal.artifact_type, formal.uri.rsplit("/", 1)[-1])
                    recheck = await client.post(f"/api/research/components/{working_id}/formal-checks",
                                                json={"definition_ref": pin.to_dict()})
                    assert recheck.status_code == 200, recheck.text
                    assert recheck.json()["formal_report_ref"] == formal.to_dict()
                    assert recheck.json()["report"]["valid"]
                    assert artifacts.load_artifact_record(before.artifact_type, before.artifact_id) == before
                    accepted = await client.post(f"/api/research/components/{working_id}/decisions", json={
                        "operation_key": "accept-source", "expected_revision": 0, "action": "accept_meaning",
                        "definition_ref": pin.to_dict(), "formal_report_ref": formal.to_dict(),
                        "rationale": "The proposed parameters match the intended rule."})
                    assert accepted.status_code == 200, accepted.text
                    assert accepted.json()["working"]["meaning_receipt_id"]
                    proposal = dict(artifacts.load_artifact("component_definition", working_id))
                    original = ("name", "purpose", "kind", "operation", "parameters", "input_contract", "output_contract",
                                "numeric_policy", "missing_policy", "children", "field_origins", "unresolved_fields", "evidence_notes")
                    successor = {key: proposal[key] for key in original}
                    successor["name"] += " reviewed"
                    revised = await client.post(f"/api/research/components/{working_id}/revisions",
                        json={"operation_key": "rename-source", "expected_revision": accepted.json()["working"]["revision"],
                              "base_ref": pin.to_dict(),
                              "rationale": "Rename while preserving the source-backed field.", "definition": successor})
                    assert revised.status_code == 200, revised.text
                    check = await client.post(f"/api/research/components/{working_id}/formal-checks",
                                              json={"definition_ref": revised.json()["working"]["definition_ref"]})
                    assert check.status_code == 200 and check.json()["report"]["valid"], check.text
            return result
    result = asyncio.run(exercise())
    reply = next(turn for turn in reversed(result.turns) if turn.role == "quant_methods_agent")
    pin = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_definition")
    working = host.decisions.read(pin.uri.rsplit("/", 1)[-1])
    assert working.initial_definition_ref == pin and working.meaning_receipt_id is None
    definition = artifacts.load_artifact("component_definition", pin.uri.rsplit("/", 1)[-1])
    assert definition["field_origins"]["parameters"]["origin"] == "source_supported"
    assert definition["evidence_notes"] == [note]
