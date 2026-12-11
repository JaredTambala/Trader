"""Authenticated human authoring and dialogue over actual PostgreSQL domain services.

Subject: New workbench HTTP command/query boundary and immutable retry semantics.
Level: ASGI transport through real service, repository, async pool and database.
Collaborators: Guarded disposable Research schemas, actual formal checks/decisions;
    explicit synthetic authentication provider, no model or worker impersonation.
Guarantees: Exact accepted meaning, atomic successor, private paged history,
    typed conflict/authority failures and no automatic worker/adoption claims.
Non-goals: Production authentication, browser UX or real generated-code admission.
"""

import asyncio
from copy import deepcopy

from fastapi import FastAPI
import httpx
import pytest

from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from trader_console_api.routers.research_authoring import router
from trader_console_api.services.research_authoring import ResearchAuthoringService
from tests.trader_console_api.repositories.test_research_authoring_postgres import (
    OWNER, accept_actual_rule, authoring_database as authoring_database, counts, repository,
)
from trader_research.governance import AuthoringBudget, ComponentDecisionCommand
from trader_research.governance.agentic import QuestionReference, TurnCommand
from tests.trader_research.methodology.component_fixtures import definition_payload

pytestmark = pytest.mark.postgres
PREFIX = "/api/research"


class PrincipalProvider:
    """Explicit test-only principal injection; never use this provider in deployment."""

    def __init__(self):
        self.principal = OWNER

    async def authenticate(self, request):
        """Return only the fixture's configured principal, never a body/header claim."""
        return TraderPrincipal(principal_id=self.principal)


def app_for(repo):
    """Use the real router/service/repository while keeping deployment health setup separate."""
    app = FastAPI()
    app.state.research_authoring_service = ResearchAuthoringService(repo)
    app.state.authentication_provider = PrincipalProvider()
    app.include_router(router)
    return app


async def create(client, *, payload=None):
    response = await client.post(PREFIX + "/components", json={"definition": payload or definition_payload("allocation")})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("bar", [True, False], ids=["core-bars", "retained-session-ranking"])
def test_console_authorizes_only_an_accepted_core_signal(authoring_database, bar):
    """The HTTP grant enforces the reviewed input contract and preserves the prior meaning decision."""
    from tests.trader_research.experiments.support.component_authoring import bar_payload

    async def exercise():
        async with repository(authoring_database) as (repo, _):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_for(repo)), base_url="http://test") as client:
                created = await create(client, payload=bar_payload() if bar else definition_payload("signal"))
                base = f"{PREFIX}/components/{created['working_id']}"
                pin = created["definition_ref"]
                checked = await client.post(base + "/formal-checks", json={"definition_ref": pin})
                assert checked.status_code == 200, checked.text
                accepted = await client.post(base + "/decisions", json={"action": "accept_meaning",
                    "definition_ref": pin, "formal_report_ref": checked.json()["formal_report_ref"],
                    "expected_revision": 0, "operation_key": "meaning", "rationale": "Reviewed the exact calculation"})
                assert accepted.status_code == 200, accepted.text
                grant = await client.post(base + "/decisions", json={"action": "authorize_work", "definition_ref": pin,
                    "expected_revision": 1, "operation_key": "work", "rationale": "Check the exact factory",
                    "budget": {"max_attempts": 1, "max_wall_time_seconds": 120}})
                assert grant.status_code == (200 if bar else 409), grant.text
                if bar:
                    assert grant.json()["working"]["authorization_receipt_id"]
                else:
                    assert "OHLCV" in grant.text
    asyncio.run(exercise())


def test_human_acceptance_and_manual_successor_are_atomic_and_retryable(authoring_database):
    """The real API separates formal checks, human meaning and bounded authoring, then invalidates old grants on edit."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                created = await create(client)
                root, pin = created["working_id"], created["definition_ref"]
                assert created["revision"] == 0 and created["meaning_receipt_id"] is None
                base = f"{PREFIX}/components/{root}"
                checked = await client.post(base + "/formal-checks", json={"definition_ref": pin})
                assert checked.status_code == 200, checked.text
                assert checked.json()["report"]["valid"] and checked.json()["working"]["adoption_receipt_id"] is None
                acceptance = {"operation_key": "accept", "expected_revision": 0, "action": "accept_meaning",
                    "definition_ref": pin, "formal_report_ref": checked.json()["formal_report_ref"],
                    "rationale": "Synthetic operator reviewed the exact rule"}
                accepted = await client.post(base + "/decisions", json=acceptance)
                assert accepted.status_code == 200, accepted.text
                digest = checked.json()["formal_report_ref"]["metadata"]["payload_sha256"]
                assert accepted.json()["working"]["accepted_formal_report_sha256"] == digest
                assert (await client.get(base)).json()["accepted_formal_report_sha256"] == digest
                authorization = {"operation_key": "authorize", "expected_revision": 1, "action": "authorize_work",
                    "definition_ref": pin, "budget": {"max_attempts": 2, "max_wall_time_seconds": 120},
                    "rationale": "Synthetic bounded source checks"}
                authorized = await client.post(base + "/decisions", json=authorization)
                assert authorized.status_code == 200, authorized.text
                assert authorized.json()["working"]["remaining_checks"] == 2
                retried = await client.post(base + "/decisions", json=acceptance)
                assert retried.json()["receipt"] == accepted.json()["receipt"]
                assert retried.json()["working"]["revision"] == 2
                assert retried.headers["cache-control"] == "no-store"
                revised_payload = definition_payload("allocation", name="Capped allocation revised")
                revised_payload["parameters"]["cap"] = "0.3"
                revision = {"operation_key": "manual", "expected_revision": 2, "base_ref": pin,
                    "definition": revised_payload, "rationale": "Synthetic operator lowers the cap"}
                revised = await client.post(base + "/revisions", json=revision)
                assert revised.status_code == 200, revised.text
                current = revised.json()["working"]
                assert current["revision"] == 3 and current["definition"]["parameters"]["cap"] == "0.3"
                assert current["meaning_receipt_id"] is current["authorization_receipt_id"] is current["adoption_receipt_id"] is None
                assert current["definition"]["predecessor"] == pin
                retry = await client.post(base + "/revisions", json=revision)
                assert retry.json()["receipt"] == revised.json()["receipt"]
                reopened = await client.post(PREFIX + "/components/open", json={"definition_ref": pin})
                assert reopened.status_code == 200 and reopened.json()["revision"] == 3
                assert reopened.json()["definition_ref"] == current["definition_ref"]
                fork = await client.post(PREFIX + "/components/open", json={"definition_ref": current["definition_ref"]})
                assert fork.status_code == 409
                before = counts(authoring_database)
                stale = await client.post(base + "/revisions", json={**revision,
                    "operation_key": "stale", "definition": {**revised_payload, "name": "Would leak if not atomic"}})
                assert stale.status_code == 409, stale.text
                assert counts(authoring_database) == before
                first = (await client.get(base + "/receipts", params={"limit": 2})).json()
                second = (await client.get(base + "/receipts", params={"limit": 2, "after_revision": first["next_after_revision"]})).json()
                assert [row["revision"] for row in first["items"] + second["items"]] == [1, 2, 3]
                assert second["next_after_revision"] is None
                assert (await client.get(base + "/attempts")).json()["items"] == []
                assert counts(authoring_database) == (4, 1, 3)
    asyncio.run(exercise())


def test_authentication_owner_scope_and_body_identity_fail_closed(authoring_database):
    """Agents cannot use human routes, another owner cannot read them, and requests cannot set attribution."""
    async def exercise():
        async with repository(authoring_database) as (repo, database):
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                created = await create(client)
                base = f"{PREFIX}/components/{created['working_id']}"
                app.state.authentication_provider.principal = "quantitative_methods"
                assert (await client.get(base)).status_code == 403
                assert (await client.post(PREFIX + "/components", json={"definition": definition_payload()})).status_code == 403
                app.state.authentication_provider.principal = "human:other"
                assert (await client.get(base)).status_code == 404
                assert (await client.get(base + "/receipts")).status_code == 404
                app.state.authentication_provider.principal = OWNER
                app.state.research_authoring_service = ResearchAuthoringService(ResearchAuthoringRepository(database, "other-scope"))
                assert (await client.get(base)).status_code == 404
                app.state.research_authoring_service = ResearchAuthoringService(repo)
                forged = await client.post(PREFIX + "/components", json={
                    "definition": {**definition_payload(), "requested_by": "human:other"}})
                assert forged.status_code == 422, forged.text
                command = {"operation_key": "agent", "expected_revision": 0, "action": "revoke_authority",
                    "definition_ref": created["definition_ref"], "rationale": "Forged actor", "actor": OWNER}
                assert (await client.post(base + "/decisions", json=command)).status_code == 422
                app.state.authentication_provider = None
                assert (await client.get(base)).status_code == 401
                assert counts(authoring_database) == (1, 1, 0)
    asyncio.run(exercise())


def test_actual_reserved_and_ambiguous_attempt_states_remain_explicit(authoring_database):
    """A real consumed reservation is visible without pretending a worker started or succeeded."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            def reserve(session):
                root, acceptance = accept_actual_rule(session)
                authority = session.decisions.decide(root, ComponentDecisionCommand(
                    operation_key="grant", expected_revision=1, action="authorize_work",
                    definition_ref=acceptance.command.definition_ref,
                    budget=AuthoringBudget(max_attempts=2, max_wall_time_seconds=30),
                    rationale="Synthetic operator authorizes a bounded attempt"))
                attempt = session.decisions.reserve_attempt(working_id=root, expected_revision=2,
                    operation_key="reserved", authorization_receipt_id=authority.receipt_id,
                    definition_ref=authority.pins.definition_ref, formal_report_ref=authority.pins.formal_report_ref,
                    case_set_ref=authority.pins.case_set_ref, request_digest="a" * 64, timeout_seconds=30)
                return root, attempt.reservation.reservation_id
            root, attempt_id = await repo.execute(OWNER, reserve)
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                base = f"{PREFIX}/components/{root}"
                current = (await client.get(base)).json()
                assert current["latest_attempt"]["status"] == "reserved"
                assert current["remaining_checks"] == 1
                assert current["adoption_receipt_id"] is None
                await repo.execute(OWNER, lambda session: session.decisions.finish_attempt(root, attempt_id,
                    status="ambiguous", reason="Synthetic interrupted dispatch has no observable worker receipt"))
                history = (await client.get(base + "/attempts", params={"limit": 1})).json()
                assert len(history["items"]) == 1 and history["items"][0]["status"] == "ambiguous"
                assert history["items"][0]["implementation_ref"] is None
                assert (await client.get(base)).json()["latest_attempt"]["status"] == "ambiguous"
                assert (await client.get(base + "/attempts", params={"limit": 101})).status_code == 422
    asyncio.run(exercise())


def test_question_disposition_resolves_answers_outside_the_requested_history_page(authoring_database):
    """Earlier questions stay answered or stale using canonical history, without returning later turns."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            def ask_questions(session):
                state, receipt = session.conversations.start(TurnCommand(operation_key="idea", expected_revision=0,
                    intent="propose", text="Synthetic operator asks to investigate missing signals"))
                attempt = session.conversations.reserve_attempt(state.conversation_id, turn_id=receipt.turn_id,
                    writer_id="synthetic-question-publisher", expected_revision=1)
                questions = []
                for index in range(2):
                    question = QuestionReference(question_id=f"missing-{index}", owner_role="quantitative_methods",
                        delegation_id="synthetic-methods-delegation", asked_against_revision=2 + index,
                        unresolved_field=f"missing_policy_{index}")
                    session.conversations.record_reply(state.conversation_id, operation_key=f"question-{index}",
                        expected_revision=2 + index, basis_turn_id=receipt.turn_id, role=question.owner_role,
                        delegation_id=question.delegation_id, text="Synthetic specialist question about missing input",
                        context=state.context, question=question, attempt_id=attempt.attempt_id,
                        writer_id=attempt.writer_id)
                    questions.append(question)
                return state.conversation_id, questions
            identity, questions = await repo.execute(OWNER, ask_questions)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_for(repo)), base_url="http://test") as client:
                base = PREFIX + f"/conversations/{identity}"
                first_page = await client.get(base + "/turns", params={"after_sequence": 1, "limit": 1})
                assert first_page.json()["items"][0]["question_status"] == "open"
                answered = await client.post(base + "/turns", json={"operation_key": "answer", "expected_revision": 4,
                    "intent": "answer", "text": "Synthetic operator chooses abstention", "question": questions[0].model_dump(mode="json")})
                assert answered.status_code == 200, answered.text
                first_page = (await client.get(base + "/turns", params={"after_sequence": 1, "limit": 1})).json()
                assert len(first_page["items"]) == 1
                assert first_page["items"][0]["question_status"] == "answered"
                other = await create(client)
                changed = await client.post(base + "/turns", json={"operation_key": "select-new", "expected_revision": 5,
                    "intent": "propose", "text": "Investigate a different exact definition",
                    "context": {"selected_ref": other["definition_ref"]}})
                assert changed.status_code == 200, changed.text
                second_page = (await client.get(base + "/turns", params={"after_sequence": 2, "limit": 1})).json()
                assert second_page["items"][0]["question_status"] == "stale"
                retained = (await client.get(base + "/turns", params={"after_sequence": 1, "limit": 1})).json()
                assert retained["items"][0]["question_status"] == "answered"
    asyncio.run(exercise())


def test_idea_first_dialogue_replays_pages_and_rejects_changed_context(authoring_database):
    """Public turns retain exact context and retry receipts without a fake implementation or model attempt."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                idea = {"operation_key": "idea", "expected_revision": 0, "intent": "propose",
                        "text": "Combine momentum and reversal, then inspect capped allocation."}
                started = await client.post(PREFIX + "/conversations", json=idea)
                assert started.status_code == 201, started.text
                data = started.json()
                assert data["receipt"]["disposition"] == "ready"
                assert data["conversation"]["active_attempt"] is None
                assert data["conversation"]["context"]["selected_ref"] is None
                assert counts(authoring_database) == (0, 0, 0)
                retry = await client.post(PREFIX + "/conversations", json=idea)
                assert retry.json()["receipt"] == data["receipt"]
                conversation = data["conversation"]["conversation_id"]
                base = f"{PREFIX}/conversations/{conversation}"
                created = await create(client)
                proposal = {"operation_key": "continue", "expected_revision": 1, "intent": "propose",
                    "text": "Use this exact cap rule.", "context": {"selected_ref": created["definition_ref"]}}
                continued = await client.post(base + "/turns", json=proposal)
                assert continued.status_code == 200, continued.text
                tampered = deepcopy(proposal)
                tampered.update(operation_key="tampered", expected_revision=2)
                tampered["context"]["selected_ref"]["metadata"]["payload_sha256"] = "0" * 64
                bad = await client.post(base + "/turns", json=tampered)
                assert bad.status_code == 422, bad.text
                current = (await client.get(base)).json()
                assert current["revision"] == 2 and "turns" not in current
                first = (await client.get(base + "/turns", params={"limit": 1})).json()
                second = (await client.get(base + "/turns", params={"limit": 1,
                    "after_sequence": first["next_after_sequence"]})).json()
                assert [row["turn"]["sequence"] for row in first["items"] + second["items"]] == [1, 2]
                stop = {"operation_key": "stop", "expected_revision": 2, "intent": "stop", "text": "Stop pending work."}
                stopped = await client.post(base + "/turns", json=stop)
                assert stopped.status_code == 200, stopped.text
                history = (await client.get(base + "/turns")).json()
                assert [row["dispatch"]["status"] for row in history["items"] if row["dispatch"]] == ["cancelled", "cancelled"]
                assert stopped.json()["conversation"]["active_attempt"] is None
                app.state.authentication_provider.principal = "human:other"
                assert (await client.get(base)).status_code == 404
                assert (await client.get(base + "/turns")).status_code == 404
    asyncio.run(exercise())


def test_blocked_formal_check_remains_actual_evidence_without_acceptance(authoring_database):
    """Incomplete meaning returns the real blocked report and cannot be accepted by a success claim."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                created = await create(client, payload=definition_payload(unresolved_fields=["parameters"]))
                base = f"{PREFIX}/components/{created['working_id']}"
                checked = await client.post(base + "/formal-checks", json={"definition_ref": created["definition_ref"]})
                assert checked.status_code == 200, checked.text
                assert not checked.json()["report"]["valid"] and checked.json()["reference_cases_ref"] is None
                rejected = await client.post(base + "/decisions", json={"operation_key": "accept-blocked",
                    "expected_revision": 0, "action": "accept_meaning", "definition_ref": created["definition_ref"],
                    "formal_report_ref": checked.json()["formal_report_ref"], "rationale": "Cannot bypass actual checks"})
                assert rejected.status_code == 409, rejected.text
                assert (await client.get(base)).json()["meaning_receipt_id"] is None
                assert counts(authoring_database) == (2, 1, 0)
    asyncio.run(exercise())


def test_console_reopens_independent_answers_for_a_relative_return_signal(authoring_database):
    """The Console returns the exact case policy and worked outputs before any coding grant or adoption."""
    from trader_console_api.repositories.component_library import ComponentLibraryRepository
    from trader_console_api.routers.component_library import router as library_router
    from trader_console_api.services.component_library import ComponentLibraryService
    from tests.trader_console_api.repositories.test_research_authoring_postgres import SCOPE

    payload = definition_payload(operation="numerical_signal_v1", name="One-session relative return",
        parameters={"selected": "relative", "observations": {"stock": "Stock return", "index": "Benchmark return"},
                    "variants": [{"key": "relative", "label": "Relative return", "raw": "stock-index", "score": "raw"}],
                    "examples": [{"label": "Outperformance", "values": {"stock": "0.04", "index": "0.01"}}]},
        input_contract={"kind": "named_observations", "clock": "completed_session_close", "history_sessions": 1,
                        "horizon_sessions": 1}, output_contract={"kind": "scalar_score", "units": "dimensionless"},
        numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable")

    async def exercise():
        async with repository(authoring_database) as (repo, database):
            app = app_for(repo)
            app.include_router(library_router)
            app.state.component_library_service = ComponentLibraryService(ComponentLibraryRepository(database, SCOPE))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                created = await create(client, payload=payload)
                pin = created["definition_ref"]
                response = await client.post(f"{PREFIX}/components/{created['working_id']}/formal-checks",
                                             json={"definition_ref": pin})
                assert response.status_code == 200, response.text
                checked = response.json()
                assert checked["working"]["meaning_receipt_id"] is None
                assert checked["working"]["authorization_receipt_id"] is None
                library = "/api/library/components/" + pin["uri"].rsplit("/", 1)[1]
                detail = await client.get(library)
                assert detail.status_code == 200, detail.text
                assert detail.json()["independent_numerical_cases"] is True
                reference = checked["report"]["reference_cases"]
                case_id = reference["uri"].rsplit("/", 1)[1]
                page = await client.get(f"{library}/evidence/{case_id}",
                                        params={"artifact_type": reference["artifact_type"], "limit": 20})
                assert page.status_code == 200, page.text
                evidence = page.json()
                assert evidence["artifact_ref"] == reference
                formal_ref = checked["formal_report_ref"]
                formal_id = formal_ref["uri"].rsplit("/", 1)[1]
                report_url = f"/api/library/components/formal-reports/{formal_id}"
                reopened = await client.get(report_url)
                assert reopened.status_code == 200
                assert reopened.json()["artifact_ref"] == formal_ref and reopened.json()["definition_ref"] == pin
                assert reopened.json()["metadata"]["valid"] is True
                app.state.authentication_provider.principal = "human:other"
                assert (await client.get(report_url)).status_code == 404
                assert "half-even" in evidence["metadata"]["provenance"]["comparison"]
                anchor = next(case for case in evidence["cases"] if case["name"] == "review_input")
                assert anchor["expected"] == {"raw": "0.03", "score": "0.03", "status": "available"}
    asyncio.run(exercise())


def test_manual_save_preserves_the_prepared_bookmarked_draft(authoring_database):
    """HTTP edits cannot forge readings and must save the same identity as Code workspace."""
    from dataclasses import asdict

    from trader_research.coding.signal_draft import definition_file, draft_definition
    from trader_research.foundation import ArtifactReference, BookLink
    from trader_research.methodology import ComponentDefinition
    from tests.trader_research.methodology.test_numerical_review import proposal

    async def exercise():
        async with repository(authoring_database) as (repo, _):
            link = asdict(BookLink("chat", "study", "a" * 64, "b" * 64, "Study", 17))
            payload = definition_payload(operation="numerical_signal_v1", book_links=[link],
                parameters={**proposal(), "selected": "change"}, numeric_policy="rational_half_even_12",
                missing_policy="required_input_unavailable", input_contract={"kind": "named_observations",
                    "clock": "completed_session_close", "history_sessions": 2, "horizon_sessions": 1},
                output_contract={"kind": "scalar_score", "units": "dimensionless"})
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_for(repo)), base_url="http://test") as client:
                route = PREFIX + "/components"
                assert (await client.post(route, json={"definition": payload})).status_code == 422
                saved = await repo.execute(OWNER, lambda session: session.methods.define(payload))
                base = ComponentDefinition.from_dict(saved.data["definition"])
                pin = saved.artifacts["definition"]
                await client.post(route + "/open", json={"definition_ref": pin})
                source = definition_file(base).replace("score = -sign(raw)*ret", "score = sign(raw)*ret")
                expected = draft_definition(base, ArtifactReference(**pin), source).to_dict()
                assert expected["definition_id"] != base.definition_id
                editable = {k: v for k, v in expected.items()
                            if k not in {"scope_id", "requested_by", "predecessor", "schema_version", "definition_id"}}
                command = {"operation_key": "save", "expected_revision": 0, "base_ref": pin,
                           "definition": editable, "rationale": "Change the score direction"}
                url = f"{route}/{base.definition_id}/revisions"
                editable["book_links"] = []
                assert (await client.post(url, json=command)).status_code == 422
                del editable["book_links"]
                response = await client.post(url, json=command)
                assert response.status_code == 200, response.text
                assert response.json()["working"]["definition"] == expected
                assert expected["book_links"] == [link]

    asyncio.run(exercise())
