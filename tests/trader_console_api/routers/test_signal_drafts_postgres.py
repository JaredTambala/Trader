"""Exercise a local signal draft through authenticated authoring and the Engine workspace.

Subject: Edits from the local workspace to a saved signal definition.
Level: HTTP and PostgreSQL integration.
Collaborators: Real files, workspace custody and an injected principal.
Guarantees: version isolation, exact edited bytes and renewed approval before Engineering.
Non-goals: Numerical execution in the container and model inference.
"""

import asyncio
from hashlib import sha256

import httpx
import pytest

from trader_console_api.services.research_authoring import ResearchAuthoringService
from trader_research.coding import CodingWorkspaceService
from trader_research.coding.investigation_review import editor_revision
from trader_research.foundation import ArtifactReference
from tests.trader_console_api.repositories.test_research_authoring_postgres import (
    OWNER, authoring_database as authoring_database, repository,
)
from tests.trader_console_api.routers.test_research_authoring_router_postgres import PREFIX, app_for, create
from tests.trader_research.coding.test_workspace_lifecycle_and_isolation import _service
from tests.trader_research.experiments.test_numerical_reference_admission import range_definition, SOURCE


@pytest.mark.postgres
def test_editor_changes_require_fresh_review_and_stage_exact_source(authoring_database, tmp_path):
    """Editing alters expected scores only through meaning and freezes bytes independently of later saves."""
    async def exercise():
        async with repository(authoring_database) as (repo, _):
            app = app_for(repo)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                base = await create(client, payload=range_definition())
                conversation = await client.post(PREFIX + "/conversations", json={
                    "text": "Inspect the proposed range signal", "intent": "propose",
                    "operation_key": "draft", "expected_revision": 0,
                })
                cid = conversation.json()["conversation"]["conversation_id"]
                editor = tmp_path / "editor"
                editor.mkdir()
                sources = tmp_path / "sources"
                app.state.research_authoring_service = ResearchAuthoringService(
                    repo, editor_ports={cid: 18847}, workspaces={cid: editor},
                    source_root=sources, draft_image="test",
                )
                async def act(action, fingerprint=None):
                    return await client.post(f"{PREFIX}/conversations/{cid}/signal-draft", json={
                        "action": action, "working_id": base["working_id"],
                        "base_ref": base["definition_ref"], "fingerprint": fingerprint,
                    })

                app.state.authentication_provider.principal = "human:someone-else"
                assert (await act("open")).status_code == 404
                app.state.authentication_provider.principal = OWNER
                opened = (await act("open")).json()
                folder = editor / opened["folder"]
                meaning = folder / "definition.py"
                code = folder / "implementation.py"
                original = meaning.read_text()
                meaning.write_text("import os\n" + original)
                assert (await act("preview")).status_code == 422
                meaning.write_text(original.replace("2*raw-1", "raw"))
                code.unlink()
                code.symlink_to(meaning)
                assert (await act("preview")).status_code == 422
                code.unlink()
                source = SOURCE.replace("display(2 * raw - 1)", "display(raw)")
                code.write_text(source)
                assert (await act("check", opened["fingerprint"])).status_code == 409
                preview = (await act("open")).json()
                assert preview["examples"][0]["score"] == "0.75"
                prepared = (await act("prepare", preview["fingerprint"])).json()["definition"]
                code.write_text("# a later save")
                root = f"{PREFIX}/components/{base['working_id']}"
                body = {k: v for k, v in prepared.items()
                        if k not in {"definition_id", "predecessor", "schema_version", "requested_by", "scope_id"}}
                revised = await client.post(root + "/revisions", json={
                    "base_ref": base["definition_ref"], "operation_key": "revise",
                    "expected_revision": base["revision"], "rationale": "Use the unsigned distance.",
                    "definition": body,
                })
                assert revised.status_code == 200, revised.text
                view = revised.json()["working"]
                assert view["definition"]["definition_id"] == prepared["definition_id"]
                assert view["authorization_receipt_id"] is None and view["meaning_receipt_id"] is None
                checked = (await client.post(root + "/formal-checks", json={
                    "definition_ref": view["definition_ref"],
                })).json()
                assert checked["report"]["valid"]
                brief = await repo.execute(OWNER, lambda session: session.decisions.evidence.get_brief(
                    ArtifactReference(**view["definition_ref"]), ArtifactReference(**checked["formal_report_ref"])))
                directory = editor_revision(sources / cid, brief)
                service = CodingWorkspaceService(_service(tmp_path).policy, investigation_sources=directory)
                created = service.create_workspace(attempt_id="test", build_contract_id="test")
                assert created.ok, created.errors
                workspace = created.data["workspace"]
                assert workspace["implementation_seed"] == sha256(source.encode()).hexdigest()
                saved = directory / workspace["workspace_id"] / "candidate" / "implementation.py"
                assert saved.read_text() == source
    asyncio.run(exercise())
